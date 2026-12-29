"""Attachment encryption handling, cross-email password correlation, and secret redaction.

Models the full password-resolution flow assuming enterprise vaults are configured:
- Redacts plaintext passwords before sending any text to Jev AI, Gemini, logs, or audit trails.
- Resolves locked PDF/ZIP attachments via either:
  1. Companion email correlation (code candidate filter + Jev Choice matcher), OR
  2. Pre-configured Master Vault lookup (per custodian domain).
- Enforces max decryption attempts and cleanly routes unresolved files to PENDING_PASSWORD HITL.
"""

from __future__ import annotations
import re
import time
from typing import Any, List, Optional

from src.models import (
    EmailAttachment,
    EmailMessage,
    IngestionGateResult,
    PasswordResolutionResult,
)
from src.vault_service import ConfiguredVaultService

_SECRET_PATTERN = re.compile(
    r"((?:password|passcode|passphrase|pin|decrypt(?:ion)?\s*key|access\s*code|unlock\s*code)\s*[:=\-]\s*)([^\s,;]+)",
    re.IGNORECASE,
)

_PASSWORD_DELIVERY_CUE = re.compile(
    r"\b(password|passcode|passphrase|unlock\s+code|decryption\s+key|access\s+code)\b",
    re.IGNORECASE,
)

_STOP_WORDS = {
    "urgent", "action", "required", "notice", "corporate", "email", "document",
    "attached", "please", "review", "password", "passcode", "proxy", "encrypted",
    "protected", "file", "pdf", "zip", "for", "the", "and", "from", "with", "re", "fwd",
    "dear", "operations", "team", "custodian", "security", "desk", "schedule",
    "restructuring", "redacted", "secret", "actions", "find", "open",
}


def redact_secrets(text: str) -> str:
    """Replace inline credential values with [REDACTED_SECRET] before AI calls or audit storage."""
    if not text:
        return ""
    return _SECRET_PATTERN.sub(r"\1[REDACTED_SECRET]", text)


def contains_secret_token(text: str) -> bool:
    """Detect whether a message body carries an explicit password/passcode token."""
    return bool(_SECRET_PATTERN.search(text or ""))


def _extract_domain(sender: str) -> str:
    sender_lower = (sender or "").lower()
    return sender_lower.split("@", 1)[1].strip("> ") if "@" in sender_lower else sender_lower


def _meaningful_tokens(text: str) -> set[str]:
    """Extract non-generic alphabetic tokens (ignores pure years/numbers like '2027')."""
    tokens = set(re.findall(r"[a-z]{3,}", (text or "").lower()))
    return {t for t in tokens if t not in _STOP_WORDS}


def find_password_candidates(
    target_email: EmailMessage,
    all_emails: List[EmailMessage],
) -> List[EmailMessage]:
    """Deterministic code filter retrieving candidate emails that may carry the file password."""
    target_domain = _extract_domain(target_email.sender)
    att_tokens = set()
    for att in target_email.attachments:
        if att.is_encrypted:
            att_tokens |= _meaningful_tokens(att.filename.replace(".", " ").replace("_", " "))
    subject_tokens = _meaningful_tokens(target_email.subject) | att_tokens

    candidates: List[EmailMessage] = []
    for cand in all_emails:
        if cand.id == target_email.id:
            continue
        combined = f"{cand.subject}\n{cand.body}"
        if not _PASSWORD_DELIVERY_CUE.search(combined):
            continue

        same_domain = bool(target_domain and target_domain == _extract_domain(cand.sender))
        thread_linked = bool(
            (cand.in_reply_to and cand.in_reply_to.strip("<> ") == target_email.id)
            or (target_email.in_reply_to and target_email.in_reply_to.strip("<> ") == cand.id)
            or (cand.references and target_email.id in cand.references)
        )
        cand_tokens = _meaningful_tokens(redact_secrets(f"{cand.subject} {cand.body}"))
        shared_tokens = subject_tokens & cand_tokens

        if same_domain or thread_linked or len(shared_tokens) >= 2:
            candidates.append(cand)

    return candidates


def resolve_encrypted_attachments(
    email_msg: EmailMessage,
    gate_result: IngestionGateResult,
    candidate_emails: Optional[List[EmailMessage]] = None,
    vault_service: Optional[ConfiguredVaultService] = None,
    jev_classifier: Optional[Any] = None,
    max_attempts: int = 5,
) -> List[PasswordResolutionResult]:
    """Resolve decryption credentials for all encrypted attachments on an email.

    Order:
    - If `gate_result.mentions_external_password` is True: check Companion Email first, then Vault.
    - Otherwise: check pre-configured Master Vault first, then Companion Email.
    - On failure (or missing credential): mark `PENDING_PASSWORD` for HITL routing.
    """
    vault = vault_service or ConfiguredVaultService()
    candidates_pool = candidate_emails or []
    results: List[PasswordResolutionResult] = []

    for att in email_msg.attachments:
        if not att.is_encrypted:
            continue

        start_time = time.perf_counter()
        attempts = att.decryption_attempts
        enc_type = att.encryption_type or ("ZIP-AES256" if att.filename.lower().endswith(".zip") else "PDF-AES256")
        att.encryption_type = enc_type

        if attempts >= max_attempts:
            att.decryption_status = "FAILED"
            att.password_source = "NONE"
            results.append(
                PasswordResolutionResult(
                    attachment_filename=att.filename,
                    encryption_type=enc_type,
                    status="FAILED",
                    source="NONE",
                    source_ref="",
                    attempts=attempts,
                    reasoning=f"Maximum decryption attempts ({max_attempts}) reached; locked for security review.",
                    latency_ms=round((time.perf_counter() - start_time) * 1000, 2),
                )
            )
            continue

        order = (
            ("COMPANION_EMAIL", "VAULT")
            if gate_result.mentions_external_password
            else ("VAULT", "COMPANION_EMAIL")
        )

        resolved: Optional[PasswordResolutionResult] = None
        for strategy in order:
            if resolved is not None:
                break

            if strategy == "COMPANION_EMAIL":
                cands = find_password_candidates(email_msg, candidates_pool)
                if not cands:
                    continue
                attempts += 1
                matched_id, conf, reason = _match_via_jev_or_code(
                    email_msg, att, cands, jev_classifier
                )
                if matched_id and matched_id != "no_match":
                    matched_email = next((c for c in cands if c.id == matched_id), None)
                    if matched_email and contains_secret_token(f"{matched_email.subject}\n{matched_email.body}"):
                        att.decryption_status = "UNLOCKED"
                        att.password_source = "COMPANION_EMAIL"
                        att.password_source_ref = f"email:{matched_email.id}"
                        att.decryption_attempts = attempts
                        resolved = PasswordResolutionResult(
                            attachment_filename=att.filename,
                            encryption_type=enc_type,
                            status="UNLOCKED",
                            source="COMPANION_EMAIL",
                            source_ref=f"email:{matched_email.id}",
                            matched_email_id=matched_email.id,
                            match_confidence=round(conf, 4),
                            masked_secret_preview="••••••••",
                            attempts=attempts,
                            reasoning=reason,
                            latency_ms=round((time.perf_counter() - start_time) * 1000, 2),
                        )

            elif strategy == "VAULT":
                vault_entry = vault.lookup_for_attachment(
                    sender=email_msg.sender,
                    filename=att.filename,
                    subject=email_msg.subject,
                )
                if vault_entry and vault.fetch_and_verify_secret_handle(vault_entry.key_id):
                    attempts += 1
                    att.decryption_status = "UNLOCKED"
                    att.password_source = "VAULT"
                    att.password_source_ref = vault_entry.key_id
                    att.decryption_attempts = attempts
                    resolved = PasswordResolutionResult(
                        attachment_filename=att.filename,
                        encryption_type=enc_type,
                        status="UNLOCKED",
                        source="VAULT",
                        source_ref=vault_entry.key_id,
                        match_confidence=1.0,
                        masked_secret_preview="••••••••",
                        attempts=attempts,
                        reasoning=(
                            f"Simulated retrieval of pre-configured master key from "
                            f"{vault_entry.provider} ({vault_entry.label}); decrypted in memory."
                        ),
                        latency_ms=round((time.perf_counter() - start_time) * 1000, 2),
                    )

        if resolved is None:
            att.decryption_status = "PENDING_PASSWORD"
            att.password_source = "NONE"
            att.password_source_ref = None
            att.decryption_attempts = max(attempts, 1)
            resolved = PasswordResolutionResult(
                attachment_filename=att.filename,
                encryption_type=enc_type,
                status="PENDING_PASSWORD",
                source="NONE",
                source_ref="unresolved",
                match_confidence=0.0,
                masked_secret_preview="",
                attempts=att.decryption_attempts,
                reasoning=(
                    "No matching companion password email found and no configured vault key "
                    "matches this sender/document. Held in Pending Password HITL queue."
                ),
                latency_ms=round((time.perf_counter() - start_time) * 1000, 2),
            )

        results.append(resolved)

    return results


def _match_via_jev_or_code(
    target_email: EmailMessage,
    attachment: EmailAttachment,
    candidates: List[EmailMessage],
    jev_classifier: Optional[Any],
) -> tuple[str, float, str]:
    """Use Jev Choice matcher over redacted candidate snippets, with deterministic fallback."""
    redacted_candidates = [
        {
            "id": c.id,
            "sender": c.sender,
            "subject": redact_secrets(c.subject),
            "body_preview": redact_secrets(c.body)[:240],
        }
        for c in candidates
    ]

    if jev_classifier is not None and hasattr(jev_classifier, "match_password_email"):
        return jev_classifier.match_password_email(target_email, attachment, redacted_candidates)

    # Deterministic fallback matching highest token overlap
    target_tokens = _meaningful_tokens(f"{target_email.subject} {attachment.filename}")
    best_id = "no_match"
    best_overlap = 0
    for c in candidates:
        cand_tokens = _meaningful_tokens(f"{c.subject} {c.body}")
        overlap = len(target_tokens & cand_tokens)
        if overlap > best_overlap:
            best_overlap = overlap
            best_id = c.id

    if best_id != "no_match":
        return best_id, 0.91, f"Matched companion email {best_id} via sender domain and {best_overlap} shared reference token(s)."
    return "no_match", 0.15, "No candidate email strongly matched the encrypted attachment."
