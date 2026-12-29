"""Tests for encrypted attachment resolution, secret redaction, vault flow, and multi-event emails."""

import json
import pytest

from src.attachment_security import redact_secrets
from src.dataset_generator import CORPORATE_ACTIONS_DIR, generate_corporate_actions_dataset
from src.flow_orchestrator import CorporateActionsFlowOrchestrator
from src.gemini_service import GeminiService
from src.models import EmailAttachment, EmailMessage
from src.parser import load_emails_from_directory


def test_secret_redaction():
    """Plaintext passwords must always be masked before AI calls or audit logs."""
    raw = "Please unlock with Passcode: SuperSecret2027! and password=TopSecret99."
    redacted = redact_secrets(raw)
    assert "SuperSecret2027!" not in redacted
    assert "TopSecret99" not in redacted
    assert "[REDACTED_SECRET]" in redacted


def test_refuse_ocr_on_locked_attachment():
    """GeminiService must refuse OCR while an attachment remains encrypted."""
    gemini = GeminiService(force_mock=True)
    msg = EmailMessage(
        id="locked-1",
        sender="alerts@unknown-custodian.example",
        subject="Encrypted notice",
        body="Attached file is locked.",
        attachments=[
            EmailAttachment(
                filename="locked.pdf",
                is_encrypted=True,
                encryption_type="PDF-AES256",
                decryption_status="PENDING_PASSWORD",
            )
        ],
    )
    with pytest.raises(ValueError, match="Refusing OCR on locked attachment"):
        gemini.perform_ocr(msg)


def test_companion_email_out_of_order_and_redaction():
    """Locked attachment matches companion password email even when password email arrives later."""
    orchestrator = CorporateActionsFlowOrchestrator()

    locked_msg = EmailMessage(
        id="merger-locked",
        sender="proxy-alerts@custodian.com",
        subject="Urgent: Action Required for ABC Corp Merger",
        body="Please review the attached password-protected corporate proxy document. The password will follow in a separate email.",
        attachments=[
            EmailAttachment(
                filename="abc_corp_merger_proxy.pdf",
                is_encrypted=True,
                encryption_type="PDF-AES256",
                decryption_status="PENDING_PASSWORD",
            )
        ],
    )
    pwd_msg = EmailMessage(
        id="merger-pwd",
        sender="proxy-alerts@custodian.com",
        subject="Password for ABC Corp Merger Proxy Document (abc_corp_merger_proxy.pdf)",
        in_reply_to="merger-locked",
        body="Use this passcode to unlock abc_corp_merger_proxy.pdf.\nPasscode: UltraSecretPass2027!",
    )

    results = orchestrator.process_batch([locked_msg, pwd_msg])
    by_id = {r.email_id: r for r in results}

    merger_res = by_id["merger-locked"]
    assert merger_res.password_resolutions[0].status == "UNLOCKED"
    assert merger_res.password_resolutions[0].source == "COMPANION_EMAIL"
    assert merger_res.password_resolutions[0].matched_email_id == "merger-pwd"
    assert merger_res.ocr_applied is True
    assert merger_res.route == "GEMINI_CLIENT_NOTICE"

    pwd_res = by_id["merger-pwd"]
    assert pwd_res.is_credential_only is True
    assert pwd_res.route == "CREDENTIAL_ONLY"

    # Zero plaintext secret leakage anywhere in serialized outputs
    assert "UltraSecretPass2027!" not in json.dumps([r.model_dump() for r in results])


def test_vault_master_password_unlock_and_missing_password_hold():
    """Configured custodian vault unlocks BNY Mellon PDF; unknown custodian holds in PENDING_PASSWORD."""
    orchestrator = CorporateActionsFlowOrchestrator()

    vault_msg = EmailMessage(
        id="bny-vault-01",
        sender="custody-notifications@bnymellon.com",
        subject="Encrypted Notice: Early Bond Redemption — Meridian Industrial",
        body="Please review the attached password-protected PDF. Decrypt using the pre-shared BNY Mellon vault master password.",
        attachments=[
            EmailAttachment(
                filename="meridian_bond_redemption_2027.pdf",
                is_encrypted=True,
                encryption_type="PDF-AES256",
                decryption_status="PENDING_PASSWORD",
            )
        ],
    )
    missing_msg = EmailMessage(
        id="unknown-01",
        sender="alerts@unknown-custodian.example",
        subject="Encrypted ZIP: Corporate Action Restructuring Schedule",
        body="A password is required to open the attached zip file.",
        attachments=[
            EmailAttachment(
                filename="restructuring_schedule_2027.zip",
                content_type="application/zip",
                is_encrypted=True,
                encryption_type="ZIP-AES256",
                decryption_status="PENDING_PASSWORD",
            )
        ],
    )

    res_vault = orchestrator.process_email(vault_msg, candidate_emails=[vault_msg, missing_msg])
    assert res_vault.password_resolutions[0].status == "UNLOCKED"
    assert res_vault.password_resolutions[0].source == "VAULT"
    assert res_vault.password_resolutions[0].source_ref == "vault:bny-mellon-master"
    assert res_vault.ocr_applied is True
    assert res_vault.route == "GEMINI_CLIENT_NOTICE"

    res_missing = orchestrator.process_email(missing_msg, candidate_emails=[vault_msg, missing_msg])
    assert res_missing.password_resolutions[0].status == "PENDING_PASSWORD"
    assert res_missing.ocr_applied is False
    assert res_missing.route == "PENDING_PASSWORD"
    assert res_missing.hitl_item is not None


def test_max_decryption_attempts_cap():
    """Exceeding max_decrypt_attempts locks the attachment as FAILED."""
    orchestrator = CorporateActionsFlowOrchestrator(max_decrypt_attempts=3)
    msg = EmailMessage(
        id="attempts-cap",
        sender="alerts@unknown-custodian.example",
        subject="Encrypted PDF",
        body="Password protected file.",
        attachments=[
            EmailAttachment(
                filename="secret.pdf",
                is_encrypted=True,
                decryption_status="PENDING_PASSWORD",
                decryption_attempts=3,
            )
        ],
    )
    res = orchestrator.process_email(msg)
    assert res.password_resolutions[0].status == "FAILED"
    assert res.route == "PENDING_PASSWORD"


def test_multi_event_digest_split_and_flattened_queue():
    """Single digest with 3 events splits into 3 independently routed and ranked queue rows."""
    if not CORPORATE_ACTIONS_DIR.exists():
        generate_corporate_actions_dataset(CORPORATE_ACTIONS_DIR)

    emails = load_emails_from_directory(CORPORATE_ACTIONS_DIR)
    digest = next(e for e in emails if "Daily Corporate Actions Digest" in e.subject)

    orchestrator = CorporateActionsFlowOrchestrator()
    res = orchestrator.process_email(digest, candidate_emails=emails)

    assert res.ingestion_gate.contains_multiple_events is True
    assert res.is_multi_event is True
    assert res.event_count == 3
    assert len(res.events) == 3

    ev1, ev2, ev3 = res.events
    assert ev1.core_decision.event_type == "Merger_Acquisition"
    assert ev1.core_decision.urgency_score == 10
    assert ev1.route == "GEMINI_CLIENT_NOTICE"

    assert ev2.core_decision.event_type == "Cash_Dividend"
    assert ev2.core_decision.is_actionable is False
    assert ev2.route == "HUMAN_IN_THE_LOOP"

    assert ev3.core_decision.event_type == "Stock_Dividend"
    assert ev3.core_decision.is_actionable is True
    assert ev3.route == "GEMINI_CLIENT_NOTICE"

    flat = orchestrator.flatten_event_queue([res])
    assert len(flat) == 3
    assert flat[0]["urgency_score"] >= flat[1]["urgency_score"] >= flat[2]["urgency_score"]
