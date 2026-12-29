"""Export processed Corporate Actions dataset for the mobile/Capacitor web app."""

from __future__ import annotations
import json
from pathlib import Path
from typing import Any, Dict, List

from src.attachment_security import redact_secrets
from src.dataset_generator import CORPORATE_ACTIONS_DIR, generate_corporate_actions_dataset
from src.flow_orchestrator import CorporateActionsFlowOrchestrator
from src.gemini_service import GeminiService
from src.jev_client import JevEmailClassifier
from src.parser import load_emails_from_directory

MOBILE_DATASET_PATH = Path(__file__).resolve().parent.parent / "mobile" / "src" / "dataset.json"


def export_mobile_dataset(output_path: Path = MOBILE_DATASET_PATH) -> List[Dict[str, Any]]:
    """Run the 6-stage orchestrator over the Corporate Actions emails and save mobile dataset.json."""
    if not CORPORATE_ACTIONS_DIR.exists() or not list(CORPORATE_ACTIONS_DIR.glob("*")):
        generate_corporate_actions_dataset(CORPORATE_ACTIONS_DIR)

    emails = load_emails_from_directory(CORPORATE_ACTIONS_DIR)
    email_by_id = {e.id: e for e in emails}

    orchestrator = CorporateActionsFlowOrchestrator(
        jev_classifier=JevEmailClassifier(force_mock=True, domain="corporate_actions"),
        gemini_service=GeminiService(force_mock=True),
    )
    results = orchestrator.process_batch(emails)

    payload: List[Dict[str, Any]] = []
    for res in results:
        em = email_by_id.get(res.email_id)
        payload.append(
            {
                "id": res.email_id,
                "subject": res.subject,
                "sender": res.sender,
                "body": redact_secrets(em.body) if em else res.normalized_text_preview,
                "date": em.date if em else None,
                "has_attachments": em.has_attachments if em else False,
                "has_encrypted_attachment": res.has_encrypted_attachment,
                "is_credential_only": res.is_credential_only,
                "is_multi_event": res.is_multi_event,
                "event_count": res.event_count,
                "ocr_applied": res.ocr_applied,
                "ocr_extracted_text": em.ocr_extracted_text if em else "",
                "normalized_preview": redact_secrets(res.normalized_text_preview),
                "password_resolutions": [pr.model_dump() for pr in res.password_resolutions],
                "gate": {
                    "requires_heavy_ocr": res.ingestion_gate.requires_heavy_ocr,
                    "ocr_probability": res.ingestion_gate.ocr_probability,
                    "contains_multiple_events": res.ingestion_gate.contains_multiple_events,
                    "multiple_events_probability": res.ingestion_gate.multiple_events_probability,
                    "event_count_bucket": res.ingestion_gate.event_count_bucket,
                    "is_password_delivery_email": res.ingestion_gate.is_password_delivery_email,
                    "mentions_external_password": res.ingestion_gate.mentions_external_password,
                    "reasoning": res.ingestion_gate.reasoning,
                    "latency_ms": res.ingestion_gate.latency_ms,
                },
                "decision": {
                    "event_type": res.core_decision.event_type,
                    "event_type_confidence": res.core_decision.event_type_confidence,
                    "event_type_probabilities": res.core_decision.event_type_probabilities,
                    "is_actionable": res.core_decision.is_actionable,
                    "is_actionable_probability": res.core_decision.is_actionable_probability,
                    "urgency_score": res.core_decision.urgency_score,
                    "urgency_confidence": res.core_decision.urgency_confidence,
                    "latency_ms": res.core_decision.latency_ms,
                },
                "routing": {
                    "route": res.route,
                    "client_notice": res.client_notice.model_dump() if res.client_notice else None,
                    "hitl_item": res.hitl_item.model_dump() if res.hitl_item else None,
                },
                "events": [
                    {
                        "segment": ev.segment.model_dump(),
                        "core_decision": ev.core_decision.model_dump(),
                        "route": ev.route,
                        "client_notice": ev.client_notice.model_dump() if ev.client_notice else None,
                        "hitl_item": ev.hitl_item.model_dump() if ev.hitl_item else None,
                    }
                    for ev in res.events
                ],
                "audit_trail": [s.model_dump() for s in res.audit_trail],
                "total_latency_ms": res.total_latency_ms,
            }
        )

    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    print(f"Exported {len(payload)} processed records to {output_path}")
    return payload


if __name__ == "__main__":
    export_mobile_dataset()
