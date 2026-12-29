"""Corporate Actions 6-Stage Flow Orchestrator.

Pipeline stages:
1. Ingestion & Triage Gate (Parse + Encryption Detection + Jev speculative fan-out)
2. Password Resolution & Decryption (Cross-Email Companion Match OR Pre-Configured Vault Lookup;
   unresolved files route safely to Pending Password HITL queue; credential-only emails indexed)
3. Conditional Gemini Vision OCR & Envelope Normalization
4. Multi-Event Detection & Segmentation (splits digest/multi-event notices into isolated segments)
5. Per-Event Jev Core Decision Fan-Out (event_type Choice, is_actionable Noul, urgency Score 1-10)
6. Application Router & Urgency Queue (per event, linked back to parent email ID)
"""

from __future__ import annotations
import time
from typing import Dict, List, Optional
import uuid

from src.attachment_security import redact_secrets, resolve_encrypted_attachments
from src.event_segmenter import segment_events
from src.gemini_service import GeminiService
from src.jev_client import JevEmailClassifier
from src.models import (
    AuditTrailStep,
    ClientNoticeDraft,
    CoreDecisionResult,
    CorporateActionEventResult,
    CorporateActionEventSegment,
    CorporateActionFlowResult,
    EmailMessage,
    HumanInTheLoopItem,
    IngestionGateResult,
    PasswordResolutionResult,
)
from src.vault_service import ConfiguredVaultService


class CorporateActionsFlowOrchestrator:
    """Orchestrates the 6-stage Corporate Action email pipeline."""

    def __init__(
        self,
        jev_classifier: Optional[JevEmailClassifier] = None,
        gemini_service: Optional[GeminiService] = None,
        vault_service: Optional[ConfiguredVaultService] = None,
        confidence_threshold: float = 0.70,
        max_decrypt_attempts: int = 5,
    ):
        self.jev_classifier = jev_classifier or JevEmailClassifier(domain="corporate_actions")
        self.gemini_service = gemini_service or GeminiService()
        self.vault_service = vault_service or ConfiguredVaultService()
        self.confidence_threshold = confidence_threshold
        self.max_decrypt_attempts = max_decrypt_attempts

    def process_email(
        self,
        email_msg: EmailMessage,
        candidate_emails: Optional[List[EmailMessage]] = None,
    ) -> CorporateActionFlowResult:
        """Execute the full 6-stage pipeline for a single email (with optional companion email pool)."""
        start_time = time.perf_counter()
        audit_trail: List[AuditTrailStep] = []

        # ─────────────────────────────────────────────────────────────
        # STAGE 1: Parse, Encryption Detection & Jev Triage Gate
        # ─────────────────────────────────────────────────────────────
        gate_result: IngestionGateResult = self.jev_classifier.evaluate_ingestion_gate(email_msg)
        has_encrypted = email_msg.has_encrypted_attachments

        gate_opts = [
            {
                "option": "Requires Heavy OCR",
                "value": True,
                "score": f"{gate_result.ocr_probability:.1%}",
                "description": "Context lacks full terms; points to attached PDF/ZIP file",
            },
            {
                "option": "Raw Text Envelope",
                "value": False,
                "score": f"{(1.0 - gate_result.ocr_probability):.1%}",
                "description": "Complete corporate action terms present in email text",
            },
        ]
        gate_action = (
            f"Fan-out complete (OCR={gate_result.ocr_probability:.0%}, "
            f"Multi-Event={gate_result.multiple_events_probability:.0%} [{gate_result.event_count_bucket}], "
            f"Password Delivery={gate_result.password_delivery_probability:.0%}, "
            f"Encrypted Attachment={has_encrypted})."
        )
        audit_trail.append(
            AuditTrailStep(
                step=1,
                stage="Stage 1: Ingestion & Triage Gate",
                name="Encryption Check & Jev Speculative Fan-Out",
                primitive="Noul / Choice Fan-Out",
                question="Are attachments/OCR required, are multiple events bundled, or is this a password email?",
                options=gate_opts,
                selected_option="Requires Heavy OCR" if gate_result.requires_heavy_ocr else "Raw Text Envelope",
                selected_score=f"{gate_result.ocr_probability:.1%}",
                scores={
                    "requires_heavy_ocr": gate_result.ocr_probability,
                    "contains_multiple_events": gate_result.multiple_events_probability,
                    "is_password_delivery_email": gate_result.password_delivery_probability,
                    "mentions_external_password": gate_result.external_password_probability,
                },
                decision=f"requires_heavy_ocr = {gate_result.requires_heavy_ocr} ({gate_result.ocr_probability:.1%})",
                action_taken=gate_action,
                latency_ms=gate_result.latency_ms,
            )
        )

        # Short-circuit: credential-only companion email (never run CA classification on password notices!)
        if gate_result.is_password_delivery_email and not has_encrypted:
            safe_preview = redact_secrets(email_msg.body.strip())[:180]
            cred_decision = CoreDecisionResult(
                event_type="Spam_Or_Irrelevant",
                event_type_confidence=1.0,
                event_type_probabilities={
                    "Cash_Dividend": 0.0,
                    "Stock_Dividend": 0.0,
                    "Merger_Acquisition": 0.0,
                    "Ticker_Change": 0.0,
                    "Spam_Or_Irrelevant": 1.0,
                },
                is_actionable=False,
                is_actionable_probability=0.0,
                urgency_score=1,
                urgency_confidence=1.0,
                urgency_probabilities={i: (1.0 if i == 1 else 0.0) for i in range(1, 11)},
                latency_ms=0.0,
                mode=gate_result.mode,
            )
            audit_trail.append(
                AuditTrailStep(
                    step=2,
                    stage="Stage 2: Password Resolution",
                    name="Credential Index Registration",
                    primitive="Security Index",
                    question="Index redacted credential reference for matching encrypted notices?",
                    selected_option="CREDENTIAL_ONLY",
                    selected_score="100%",
                    decision="Stored as redacted companion credential reference.",
                    action_taken="Secret masked as [REDACTED_SECRET]; available for cross-email attachment unlock and excluded from client alerts.",
                    latency_ms=1.0,
                )
            )
            seg = CorporateActionEventSegment(
                segment_id=f"{email_msg.id}#cred-1",
                parent_email_id=email_msg.id,
                event_index=1,
                total_events=1,
                title="Companion Password Notice (Redacted)",
                segment_text=safe_preview,
            )
            cred_event = CorporateActionEventResult(
                segment=seg,
                core_decision=cred_decision,
                route="CREDENTIAL_ONLY",
                audit_trail=list(audit_trail),
            )
            return CorporateActionFlowResult(
                email_id=email_msg.id,
                subject=email_msg.subject,
                sender=email_msg.sender,
                ingestion_gate=gate_result,
                ocr_applied=False,
                normalized_text_preview=safe_preview,
                core_decision=cred_decision,
                route="CREDENTIAL_ONLY",
                total_latency_ms=round((time.perf_counter() - start_time) * 1000, 2),
                audit_trail=audit_trail,
                is_credential_only=True,
                has_encrypted_attachment=False,
                password_resolutions=[],
                is_multi_event=False,
                event_count=0,
                events=[cred_event],
            )

        # ─────────────────────────────────────────────────────────────
        # STAGE 2: Password Resolution & In-Memory Decryption
        # ─────────────────────────────────────────────────────────────
        password_resolutions: List[PasswordResolutionResult] = []
        if has_encrypted:
            password_resolutions = resolve_encrypted_attachments(
                email_msg=email_msg,
                gate_result=gate_result,
                candidate_emails=candidate_emails,
                vault_service=self.vault_service,
                jev_classifier=self.jev_classifier,
                max_attempts=self.max_decrypt_attempts,
            )
            any_locked = any(r.status != "UNLOCKED" for r in password_resolutions)
            pwd_opts = [
                {
                    "option": r.attachment_filename,
                    "label": f"{r.attachment_filename} ({r.source})",
                    "score": r.status,
                    "description": r.source_ref or "unresolved",
                }
                for r in password_resolutions
            ]
            pwd_summary = "; ".join(
                f"{r.attachment_filename}: {r.status} via {r.source} ({r.source_ref or 'none'})"
                for r in password_resolutions
            )
            audit_trail.append(
                AuditTrailStep(
                    step=2,
                    stage="Stage 2: Password Resolution & Decrypt",
                    name="Cross-Email / Vault Credential Lookup",
                    primitive="Choice / Vault",
                    question="Resolve decryption password via companion email correlation or pre-configured vault.",
                    options=pwd_opts,
                    selected_option="UNLOCKED" if not any_locked else "PENDING_PASSWORD",
                    selected_score="100%" if not any_locked else "0%",
                    decision=pwd_summary,
                    action_taken=(
                        "Decrypted attachment in memory with masked secret (••••••••); safe to proceed to OCR."
                        if not any_locked
                        else "Password unresolved; refused OCR on ciphertext and routed to Pending Password HITL queue."
                    ),
                    latency_ms=round(sum(r.latency_ms for r in password_resolutions), 2),
                )
            )

            if any_locked:
                safe_preview = redact_secrets(email_msg.body.strip())[:180]
                locked_files = ", ".join(r.attachment_filename for r in password_resolutions if r.status != "UNLOCKED")
                pending_decision = CoreDecisionResult(
                    event_type="Spam_Or_Irrelevant",
                    event_type_confidence=0.0,
                    event_type_probabilities={
                        "Cash_Dividend": 0.0,
                        "Stock_Dividend": 0.0,
                        "Merger_Acquisition": 0.0,
                        "Ticker_Change": 0.0,
                        "Spam_Or_Irrelevant": 0.0,
                    },
                    is_actionable=False,
                    is_actionable_probability=0.0,
                    urgency_score=7,
                    urgency_confidence=0.70,
                    urgency_probabilities={i: (0.70 if i == 7 else 0.033) for i in range(1, 11)},
                    latency_ms=0.0,
                    mode=gate_result.mode,
                )
                hitl_item = HumanInTheLoopItem(
                    queue_id=f"PWD-{uuid.uuid4().hex[:6].upper()}",
                    reason=f"Pending Password — Locked Attachment ({locked_files})",
                    risk_level="HIGH",
                    clarification_needed=(
                        f"No matching companion password email or configured vault key found for {email_msg.sender}. "
                        "Await follow-up password email or configure custodian vault entry."
                    ),
                    suggested_action="Request decryption key from custodian or map master key in secret vault, then re-run.",
                )
                seg = CorporateActionEventSegment(
                    segment_id=f"{email_msg.id}#locked-1",
                    parent_email_id=email_msg.id,
                    event_index=1,
                    total_events=1,
                    title=email_msg.subject[:70],
                    segment_text=safe_preview,
                )
                locked_ev = CorporateActionEventResult(
                    segment=seg,
                    core_decision=pending_decision,
                    route="PENDING_PASSWORD",
                    hitl_item=hitl_item,
                    audit_trail=list(audit_trail),
                )
                return CorporateActionFlowResult(
                    email_id=email_msg.id,
                    subject=email_msg.subject,
                    sender=email_msg.sender,
                    ingestion_gate=gate_result,
                    ocr_applied=False,
                    normalized_text_preview=safe_preview,
                    core_decision=pending_decision,
                    route="PENDING_PASSWORD",
                    hitl_item=hitl_item,
                    total_latency_ms=round((time.perf_counter() - start_time) * 1000, 2),
                    audit_trail=audit_trail,
                    has_encrypted_attachment=True,
                    password_resolutions=password_resolutions,
                    is_multi_event=False,
                    event_count=1,
                    events=[locked_ev],
                )
        else:
            audit_trail.append(
                AuditTrailStep(
                    step=2,
                    stage="Stage 2: Password Resolution & Decrypt",
                    name="Encryption Check",
                    primitive="Security Gate",
                    question="Are any attachments password-protected?",
                    selected_option="Not Encrypted",
                    selected_score="100%",
                    decision="No encrypted attachments detected; bypassed decryption stage.",
                    action_taken="Proceeded directly to Stage 3 normalization/OCR.",
                    latency_ms=0.0,
                )
            )

        # ─────────────────────────────────────────────────────────────
        # STAGE 3: Conditional Gemini OCR & Envelope Normalization
        # ─────────────────────────────────────────────────────────────
        safe_body = redact_secrets(email_msg.body.strip())
        if gate_result.ocr_probability > 0.50:
            ocr_text = self.gemini_service.perform_ocr(email_msg)
            email_msg.ocr_applied = True
            email_msg.ocr_extracted_text = ocr_text
            normalized_matrix = (
                f"{safe_body}\n\n"
                f"--- [FLATTENED ATTACHMENT TEXT (GEMINI VISION OCR)] ---\n"
                f"{ocr_text.strip()}"
            )
            email_msg.normalized_text = normalized_matrix
            ocr_applied = True
        else:
            email_msg.ocr_applied = False
            email_msg.ocr_extracted_text = ""
            email_msg.normalized_text = safe_body
            ocr_applied = False

        audit_trail.append(
            AuditTrailStep(
                step=3,
                stage="Stage 3: OCR & Normalization",
                name="Document OCR Flattening & Text Matrix Assembly",
                primitive="Normalization",
                question="Synthesize envelope and extract attachment content",
                options=[
                    {"option": "Gemini Vision OCR", "description": "Multimodal visual OCR extraction for unlocked documents"},
                    {"option": "Raw Text Envelope", "description": "Direct plain text envelope synthesis without vision OCR"},
                ],
                selected_option="Gemini Vision OCR" if ocr_applied else "Raw Text Envelope",
                selected_score="100%",
                scores={"Applied": 1.0 if ocr_applied else 0.0},
                decision="Document flattened and synthesized into normalized text envelope." if ocr_applied else "Compiled raw text envelope directly.",
                action_taken=(
                    "Gemini Vision OCR flattened unlocked attachment into normalized evaluation matrix."
                    if ocr_applied
                    else "Compiled redacted raw text envelope without vision OCR overhead."
                ),
                latency_ms=180.0 if ocr_applied else 0.0,
            )
        )

        # ─────────────────────────────────────────────────────────────
        # STAGE 4: Multi-Event Detection & Segmentation
        # ─────────────────────────────────────────────────────────────
        segments = segment_events(
            email_msg=email_msg,
            normalized_text=email_msg.normalized_text,
            contains_multiple_events_hint=gate_result.contains_multiple_events,
        )
        is_multi_event = len(segments) > 1

        audit_trail.append(
            AuditTrailStep(
                step=4,
                stage="Stage 4: Multi-Event Segmentation",
                name="Event Boundary Detection & Splitting",
                primitive="Splitter",
                question="Does this email bundle multiple corporate action event instructions?",
                options=[
                    {
                        "option": f"Event {s.event_index}/{s.total_events}",
                        "label": f"Event {s.event_index}: {s.title[:36]}",
                        "score": s.security_id or "—",
                    }
                    for s in segments
                ],
                selected_option=f"{len(segments)} Events Isolated" if is_multi_event else "Single Event",
                selected_score=f"{len(segments)} event(s)",
                decision=f"Split normalized text into {len(segments)} isolated event segment(s).",
                action_taken=(
                    f"Fan-out queued: each of the {len(segments)} events will receive independent Jev evaluation, urgency ranking, and routing."
                    if is_multi_event
                    else "Single corporate action event passed directly to Stage 5 Core Decision."
                ),
                latency_ms=2.0 if is_multi_event else 0.5,
            )
        )

        # ─────────────────────────────────────────────────────────────
        # STAGE 5 & STAGE 6: Per-Event Jev Core Decision & Routing
        # ─────────────────────────────────────────────────────────────
        event_results: List[CorporateActionEventResult] = []
        for seg in segments:
            ev_res = self._evaluate_and_route_segment(
                email_msg=email_msg,
                segment=seg,
                base_audit=audit_trail,
            )
            event_results.append(ev_res)

        # Primary summary fields come from the highest-urgency event (backward compatibility)
        primary = max(event_results, key=lambda ev: ev.core_decision.urgency_score)
        total_latency = round((time.perf_counter() - start_time) * 1000, 2)

        return CorporateActionFlowResult(
            email_id=email_msg.id,
            subject=email_msg.subject,
            sender=email_msg.sender,
            ingestion_gate=gate_result,
            ocr_applied=ocr_applied,
            normalized_text_preview=email_msg.normalized_text[:180] + ("..." if len(email_msg.normalized_text) > 180 else ""),
            core_decision=primary.core_decision,
            route=primary.route,
            client_notice=primary.client_notice,
            hitl_item=primary.hitl_item,
            total_latency_ms=total_latency,
            audit_trail=primary.audit_trail,
            is_credential_only=False,
            has_encrypted_attachment=has_encrypted,
            password_resolutions=password_resolutions,
            is_multi_event=is_multi_event,
            event_count=len(event_results),
            events=event_results,
        )

    def _evaluate_and_route_segment(
        self,
        email_msg: EmailMessage,
        segment: CorporateActionEventSegment,
        base_audit: List[AuditTrailStep],
    ) -> CorporateActionEventResult:
        """Run Stage 5 (Jev Core Decision) and Stage 6 (Application Router) on one isolated event."""
        core_decision = self.jev_classifier.evaluate_core_decision(email_msg, segment.segment_text)

        seg_text_lower = segment.segment_text.lower()
        subj_lower = email_msg.subject.lower()
        is_reconciliation = (
            "reconciliation" in seg_text_lower
            or "variance" in seg_text_lower
            or (segment.total_events == 1 and "reconciliation" in subj_lower)
        )
        is_high_risk = core_decision.event_type_confidence < self.confidence_threshold or is_reconciliation
        is_actionable = core_decision.is_actionable and core_decision.is_actionable_probability > 0.50
        is_high_confidence = core_decision.event_type_confidence >= self.confidence_threshold

        client_notice: Optional[ClientNoticeDraft] = None
        hitl_item: Optional[HumanInTheLoopItem] = None

        if is_actionable and is_high_confidence and not is_high_risk:
            route = "GEMINI_CLIENT_NOTICE"
            client_notice = self.gemini_service.draft_client_notice(
                email_msg, core_decision, segment.segment_text
            )
        else:
            route = "HUMAN_IN_THE_LOOP"
            if not is_actionable:
                reason = "Informational Notice (No beneficial election required)"
                risk_level = "LOW" if core_decision.event_type != "Spam_Or_Irrelevant" else "INFO"
                clarification = "Verify entitlement schedule and auto-post to custody/accounting ledger."
                suggested_act = "Auto-archive or verify automated entitlement schedule."
            elif is_high_risk:
                reason = "High Risk / Discrepancy Exception (Operational Review Required)"
                risk_level = "CRITICAL" if core_decision.urgency_score >= 8 else "HIGH"
                clarification = "Investigate reconciliation variance or ambiguous terms directly with custodian."
                suggested_act = "Open investigation ticket with custodian desk and review account position."
            else:
                reason = f"Low Confidence Classification ({core_decision.event_type_confidence:.1%} < {self.confidence_threshold:.0%})"
                risk_level = "MEDIUM"
                clarification = "Manual review required to verify event classification and terms before client solicitation."
                suggested_act = "Desk operator to confirm corporate action type and manually authorize solicitation."

            hitl_item = HumanInTheLoopItem(
                queue_id=f"HITL-{uuid.uuid4().hex[:6].upper()}",
                reason=reason,
                risk_level=risk_level,
                clarification_needed=clarification,
                suggested_action=suggested_act,
            )

        ev_audit = list(base_audit)
        tag = f" [Event {segment.event_index}/{segment.total_events}]" if segment.total_events > 1 else ""

        ev_types = [
            ("Cash_Dividend", "Cash Dividend", "Mandatory or cash dividend distribution declaration"),
            ("Stock_Dividend", "Stock Dividend", "Stock dividend, scrip dividend, bonus share issue, or rights issue"),
            ("Merger_Acquisition", "M&A / Tender Offer", "Merger, acquisition, voluntary tender offer, bond redemption, or restructuring"),
            ("Ticker_Change", "Ticker Change", "Security ticker symbol, name, or ISIN/CUSIP reclassification, split, or spin-off"),
            ("Spam_Or_Irrelevant", "Spam / Irrelevant", "Unsolicited promotional sales, newsletter, spam, or non-corporate notice"),
        ]
        ev_opts = [
            {
                "option": k,
                "label": lbl,
                "description": desc,
                "score": f"{core_decision.event_type_probabilities.get(k, 0.02):.1%}",
            }
            for k, lbl, desc in ev_types
        ]
        ev_audit.append(
            AuditTrailStep(
                step=5,
                stage=f"Stage 5: Jev Core Decision{tag}",
                name="Event Type, Actionability & Urgency (1-10)",
                primitive="Choice / Noul / Score",
                question=f"Evaluate isolated segment '{segment.title}'",
                options=ev_opts,
                selected_option=core_decision.event_type,
                selected_score=f"{core_decision.event_type_confidence:.1%} · Urgency {core_decision.urgency_score}/10",
                scores=core_decision.event_type_probabilities,
                decision=(
                    f"{core_decision.event_type} ({core_decision.event_type_confidence:.1%}), "
                    f"actionable={core_decision.is_actionable} ({core_decision.is_actionable_probability:.1%}), "
                    f"urgency={core_decision.urgency_score}/10"
                ),
                action_taken=(
                    f"Evaluated {'isolated event segment' if segment.total_events > 1 else 'full normalized matrix'}; "
                    f"forwarded to Stage 6 Router."
                ),
                latency_ms=core_decision.latency_ms,
            )
        )
        ev_audit.append(
            AuditTrailStep(
                step=6,
                stage=f"Stage 6: Router Execution{tag}",
                name="Application Routing & Dispatch",
                primitive="Router",
                question="Route isolated event based on actionability, confidence & risk",
                options=[
                    {"option": "GEMINI_CLIENT_NOTICE", "description": "Actionable & High Confidence -> Gemini drafts client notice"},
                    {"option": "HUMAN_IN_THE_LOOP", "description": "Informational or Low Confidence/High Risk -> Operations desk review"},
                ],
                selected_option=route,
                selected_score="100%",
                scores={
                    "GEMINI_CLIENT_NOTICE": 1.0 if route == "GEMINI_CLIENT_NOTICE" else 0.0,
                    "HUMAN_IN_THE_LOOP": 1.0 if route == "HUMAN_IN_THE_LOOP" else 0.0,
                },
                decision=f"Selected route: {route}",
                action_taken=(
                    f"Gemini drafted structured client notice ({client_notice.deadline if client_notice else 'N/A'})."
                    if route == "GEMINI_CLIENT_NOTICE"
                    else f"Created HITL ticket {hitl_item.queue_id if hitl_item else 'HITL'} ({hitl_item.reason if hitl_item else 'Review'})."
                ),
                latency_ms=1.0,
            )
        )

        return CorporateActionEventResult(
            segment=segment,
            core_decision=core_decision,
            route=route,
            client_notice=client_notice,
            hitl_item=hitl_item,
            audit_trail=ev_audit,
        )

    def process_batch(self, emails: List[EmailMessage]) -> List[CorporateActionFlowResult]:
        """Process batch of emails passing the full pool for out-of-order companion password matching."""
        results = [self.process_email(e, candidate_emails=emails) for e in emails]
        results.sort(key=lambda r: (0 if r.is_credential_only else 1, r.core_decision.urgency_score), reverse=True)
        return results

    @staticmethod
    def flatten_event_queue(results: List[CorporateActionFlowResult]) -> List[Dict[str, object]]:
        """Flatten batch results into one ranked queue row per corporate action event."""
        rows: List[Dict[str, object]] = []
        for res in results:
            if res.is_credential_only:
                continue
            for ev in res.events:
                rows.append(
                    {
                        "email_id": res.email_id,
                        "segment_id": ev.segment.segment_id,
                        "title": ev.segment.title or res.subject,
                        "parent_subject": res.subject,
                        "sender": res.sender,
                        "security_id": ev.segment.security_id or "—",
                        "event_index": ev.segment.event_index,
                        "total_events": ev.segment.total_events,
                        "event_type": ev.core_decision.event_type,
                        "is_actionable": ev.core_decision.is_actionable,
                        "urgency_score": ev.core_decision.urgency_score,
                        "route": ev.route,
                        "ocr_applied": res.ocr_applied,
                        "has_encrypted": res.has_encrypted_attachment,
                        "password_status": (
                            res.password_resolutions[0].status if res.password_resolutions else "NOT_REQUIRED"
                        ),
                        "password_source": (
                            res.password_resolutions[0].source if res.password_resolutions else "NONE"
                        ),
                        "password_source_ref": (
                            res.password_resolutions[0].source_ref if res.password_resolutions else ""
                        ),
                        "latency_ms": res.total_latency_ms,
                    }
                )
        rows.sort(key=lambda r: int(r["urgency_score"]), reverse=True)
        return rows
