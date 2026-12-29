"""Multi-event corporate actions segmenter.

Splits consolidated custodian digest emails or multi-section PDFs into discrete
`CorporateActionEventSegment` records so Jev AI evaluates each corporate action
independently (separate event_type, is_actionable, urgency_score, and route).
"""

from __future__ import annotations
import re
from typing import List, Optional

from src.models import CorporateActionEventSegment, EmailMessage

_EVENT_MARKER_RE = re.compile(
    r"(?im)^(?:\s*(?:===+|---+)\s*)?(?:\[?\s*EVENT\s*(?:#?\d+)\s*[:\-–\]]|\#{1,3}\s*Event\s+\d+)",
)

_ISIN_RE = re.compile(r"\b([A-Z]{2}[A-Z0-9]{9}[0-9])\b")


def detect_multiple_event_structure(text: str) -> bool:
    """Quick deterministic check for explicit multi-event bulletin structure."""
    if not text:
        return False
    markers = _EVENT_MARKER_RE.findall(text)
    if len(markers) >= 2:
        return True
    # Repeated "Event Type:" headers across distinct blocks
    event_type_hits = re.findall(r"(?im)^\s*event\s*type\s*:", text)
    if len(event_type_hits) >= 2:
        return True
    return False


def _extract_segment_title(block: str, index: int) -> str:
    """Derive a compact, human-readable title for an isolated event segment."""
    first_non_empty = ""
    for line in block.splitlines():
        clean = line.strip(" =-—#*\t")
        if not clean:
            continue
        if not first_non_empty:
            first_non_empty = clean
        if re.match(r"(?i)^(issuer|security|target\s+security)\s*:", clean):
            val = clean.split(":", 1)[1].strip()
            if val:
                return val[:70]
        if re.match(r"(?i)^event\s*\d*\s*[:\-–]", clean):
            return re.sub(r"(?i)^event\s*#?\d*\s*[:\-–]\s*", "", clean)[:70]
    return first_non_empty[:70] if first_non_empty else f"Event {index}"


def _extract_security_id(block: str) -> Optional[str]:
    isin_match = _ISIN_RE.search(block)
    if isin_match:
        return isin_match.group(1)
    cusip_match = re.search(r"CUSIP\s*:\s*([A-Z0-9]{9})", block, re.IGNORECASE)
    return cusip_match.group(1) if cusip_match else None


def segment_events(
    email_msg: EmailMessage,
    normalized_text: str,
    contains_multiple_events_hint: bool = False,
) -> List[CorporateActionEventSegment]:
    """Split a normalized email matrix into 1 or more isolated corporate action segments."""
    body = (normalized_text or email_msg.body or "").strip()

    raw_blocks: List[str] = []
    if contains_multiple_events_hint or detect_multiple_event_structure(body):
        # Try explicit EVENT #N markers first
        matches = list(_EVENT_MARKER_RE.finditer(body))
        if len(matches) >= 2:
            for idx, m in enumerate(matches):
                start = m.start()
                end = matches[idx + 1].start() if idx + 1 < len(matches) else len(body)
                chunk = body[start:end].strip(" \n=-")
                if chunk:
                    raw_blocks.append(chunk)
        else:
            # Fallback: split on horizontal rules containing distinct Event Type / ISIN blocks
            parts = [p.strip() for p in re.split(r"\n\s*(?:={3,}|-{3,})\s*\n", body) if p.strip()]
            event_parts = [
                p for p in parts
                if re.search(r"(?i)(event\s*type|dividend|tender\s*offer|rights\s*issue|stock\s*split|spin-off|merger|isin\s*:)", p)
            ]
            if len(event_parts) >= 2:
                raw_blocks = event_parts

    if len(raw_blocks) < 2:
        return [
            CorporateActionEventSegment(
                segment_id=f"{email_msg.id}#evt-1",
                parent_email_id=email_msg.id,
                event_index=1,
                total_events=1,
                title=email_msg.subject[:70] or "Corporate Action Event",
                security_id=_extract_security_id(body),
                segment_text=body,
            )
        ]

    total = len(raw_blocks)
    segments: List[CorporateActionEventSegment] = []
    for idx, block in enumerate(raw_blocks, 1):
        segments.append(
            CorporateActionEventSegment(
                segment_id=f"{email_msg.id}#evt-{idx}",
                parent_email_id=email_msg.id,
                event_index=idx,
                total_events=total,
                title=_extract_segment_title(block, idx),
                security_id=_extract_security_id(block),
                segment_text=block,
            )
        )
    return segments
