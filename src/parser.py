"""Email parsing module supporting .eml, .json, and raw text files with attachment & encryption detection."""

from __future__ import annotations
import email
from email import policy
from email.message import EmailMessage as PyEmailMessage
import json
from pathlib import Path
import re
from typing import List, Optional, Union
import uuid

from src.models import EmailAttachment, EmailMessage


def _strip_html(html_content: str) -> str:
    """Strip basic HTML tags and normalize whitespace."""
    clean = re.sub(r"<[^>]+>", " ", html_content)
    clean = re.sub(r"\s+", " ", clean)
    return clean.strip()


def _detect_encryption_hint(
    filename: str,
    payload: Optional[bytes],
    headers: dict[str, str],
    body: str,
    subject: str,
) -> tuple[bool, Optional[str]]:
    """Detect password-protected/encrypted attachments from headers, payload markers, or email cues."""
    fn_lower = (filename or "").lower()
    is_zip = fn_lower.endswith(".zip")
    enc_type = "ZIP-AES256" if is_zip else "PDF-AES256"

    # Explicit header marker used by custodian feeds / demo fixtures
    hdr_enc = headers.get("X-Attachment-Encrypted", headers.get("x-attachment-encrypted", "")).lower()
    if hdr_enc in ("true", "1", "yes", "aes256", "pdf-aes256", "zip-aes256"):
        resolved_type = "ZIP-AES256" if ("zip" in hdr_enc or is_zip) else "PDF-AES256"
        return True, resolved_type

    # Payload encryption marker (PDF /Encrypt dictionary or simulated encrypted fixture header)
    if payload:
        head = payload[:2048]
        if b"/Encrypt" in head or b"ENCRYPTED" in head:
            return True, enc_type

    # Textual cues referencing encrypted / password-protected attached document
    text = f"{subject}\n{body}".lower()
    if re.search(r"\b(password[\s\-]protected|encrypted\s+(?:pdf|zip|file|document|attachment|proxy)|requires\s+a?\s*password|master\s+password)\b", text):
        return True, enc_type

    return False, None


def _infer_attachments_from_text(
    body: str,
    subject: str,
    headers: Optional[dict[str, str]] = None,
) -> List[EmailAttachment]:
    """Detect explicit mentions of attached PDFs/ZIPs/documents in context."""
    text = f"{subject}\n{body}".lower()
    inferred: List[EmailAttachment] = []
    hdrs = headers or {}

    pdf_match = re.search(r"attached\s+([a-zA-Z0-9_\-\s]{3,40}\.(?:pdf|zip|png|jpg|tiff|tif|docx))", text, re.IGNORECASE)
    if pdf_match:
        fn = pdf_match.group(1).strip()
        ctype = "application/zip" if fn.lower().endswith(".zip") else "application/pdf"
        is_enc, enc_type = _detect_encryption_hint(fn, None, hdrs, body, subject)
        inferred.append(
            EmailAttachment(
                filename=fn,
                content_type=ctype,
                is_mock=True,
                is_encrypted=is_enc,
                encryption_type=enc_type,
                decryption_status="PENDING_PASSWORD" if is_enc else "NOT_REQUIRED",
            )
        )
    elif re.search(r"\b(attached\s+(corporate\s+proxy\s+document|tender\s+document|prospectus|ballot|pdf|zip|file|form))\b", text, re.IGNORECASE):
        if "proxy" in text:
            fn = "corporate_proxy_restructuring_document.pdf"
        elif "tender" in text:
            fn = "tender_offer_terms_prospectus.pdf"
        elif "rights" in text:
            fn = "rights_offering_circular.pdf"
        elif "merger" in text:
            fn = "merger_proxy_statement.pdf"
        elif "redemption" in text or "bond" in text:
            fn = "bond_redemption_notice.pdf"
        else:
            fn = "corporate_action_details.pdf"
        is_enc, enc_type = _detect_encryption_hint(fn, None, hdrs, body, subject)
        inferred.append(
            EmailAttachment(
                filename=fn,
                content_type="application/pdf",
                is_mock=True,
                is_encrypted=is_enc,
                encryption_type=enc_type,
                decryption_status="PENDING_PASSWORD" if is_enc else "NOT_REQUIRED",
            )
        )

    return inferred


def parse_eml_bytes(data: bytes, file_path: Optional[str] = None) -> EmailMessage:
    """Parse raw bytes of an .eml RFC 822 / MIME email."""
    msg: PyEmailMessage = email.message_from_bytes(data, policy=policy.default)

    subject = str(msg.get("subject", "") or "")
    sender = str(msg.get("from", "") or "")
    recipient = str(msg.get("to", "") or "")
    date_str = str(msg.get("date", "") or "")
    in_reply_to = str(msg.get("in-reply-to", "") or "").strip("<> ") or None
    references = str(msg.get("references", "") or "").strip() or None

    headers = {k: str(v) for k, v in msg.items()}

    body_text = ""
    raw_attachments: List[tuple[str, str, Optional[bytes]]] = []

    if msg.is_multipart():
        for part in msg.walk():
            content_type = part.get_content_type()
            content_disposition = str(part.get("Content-Disposition") or "")
            filename = part.get_filename()

            if "attachment" in content_disposition.lower() or filename:
                att_fn = filename or f"attachment_{len(raw_attachments)+1}.pdf"
                payload = part.get_payload(decode=True)
                raw_attachments.append((att_fn, content_type or "application/pdf", payload))
                continue

            if content_type == "text/plain":
                part_body = part.get_content()
                if isinstance(part_body, str):
                    body_text += part_body + "\n"
            elif content_type == "text/html" and not body_text:
                part_body = part.get_content()
                if isinstance(part_body, str):
                    body_text += _strip_html(part_body) + "\n"
    else:
        content_type = msg.get_content_type()
        part_body = msg.get_content()
        if isinstance(part_body, str):
            if content_type == "text/html":
                body_text = _strip_html(part_body)
            else:
                body_text = part_body

    msg_id = headers.get("Message-ID") or f"eml-{uuid.uuid4().hex[:8]}"
    cleaned_body = body_text.strip()

    attachments: List[EmailAttachment] = []
    for att_fn, content_type, payload in raw_attachments:
        size_bytes = len(payload) if payload else 0
        is_enc, enc_type = _detect_encryption_hint(att_fn, payload, headers, cleaned_body, subject)
        attachments.append(
            EmailAttachment(
                filename=att_fn,
                content_type=content_type,
                size_bytes=size_bytes,
                is_encrypted=is_enc,
                encryption_type=enc_type,
                decryption_status="PENDING_PASSWORD" if is_enc else "NOT_REQUIRED",
            )
        )

    if not attachments:
        attachments = _infer_attachments_from_text(cleaned_body, subject, headers=headers)

    return EmailMessage(
        id=str(msg_id).strip("<> "),
        subject=subject.strip(),
        sender=sender.strip(),
        recipient=recipient.strip(),
        date=date_str.strip() or None,
        body=cleaned_body,
        raw_headers=headers,
        source_file=file_path,
        in_reply_to=in_reply_to,
        references=references,
        attachments=attachments,
    )


def parse_json_data(data: Union[str, dict], file_path: Optional[str] = None) -> List[EmailMessage]:
    """Parse JSON string or dictionary / list of dictionaries into EmailMessage objects."""
    if isinstance(data, str):
        parsed = json.loads(data)
    else:
        parsed = data

    items = parsed if isinstance(parsed, list) else [parsed]
    results: List[EmailMessage] = []

    for item in items:
        msg_id = (
            item.get("id")
            or item.get("message_id")
            or f"json-{uuid.uuid4().hex[:8]}"
        )
        body = item.get("body") or item.get("content", "")
        subject = item.get("subject", "")
        headers = item.get("headers", {}) or {}

        attachments: List[EmailAttachment] = []
        raw_att = item.get("attachments", [])
        for att in raw_att:
            if isinstance(att, dict):
                fn = att.get("filename", "document.pdf")
                is_enc = bool(att.get("is_encrypted", False))
                enc_type = att.get("encryption_type")
                if not is_enc:
                    is_enc, enc_type = _detect_encryption_hint(fn, None, headers, body, subject)
                elif not enc_type:
                    enc_type = "ZIP-AES256" if fn.lower().endswith(".zip") else "PDF-AES256"
                attachments.append(
                    EmailAttachment(
                        filename=fn,
                        content_type=att.get("content_type", "application/pdf"),
                        size_bytes=att.get("size_bytes", 0),
                        extracted_text=att.get("extracted_text"),
                        is_encrypted=is_enc,
                        encryption_type=enc_type,
                        decryption_status="PENDING_PASSWORD" if is_enc else "NOT_REQUIRED",
                    )
                )
            elif isinstance(att, str):
                is_enc, enc_type = _detect_encryption_hint(att, None, headers, body, subject)
                attachments.append(
                    EmailAttachment(
                        filename=att,
                        is_encrypted=is_enc,
                        encryption_type=enc_type,
                        decryption_status="PENDING_PASSWORD" if is_enc else "NOT_REQUIRED",
                    )
                )

        if not attachments:
            attachments = _infer_attachments_from_text(body, subject, headers=headers)

        msg = EmailMessage(
            id=str(msg_id),
            subject=subject,
            sender=item.get("sender") or item.get("from", ""),
            recipient=item.get("recipient") or item.get("to", ""),
            date=item.get("date"),
            body=body,
            raw_headers=headers,
            source_file=file_path,
            in_reply_to=item.get("in_reply_to"),
            references=item.get("references"),
            attachments=attachments,
        )
        results.append(msg)

    return results


def parse_raw_text(text: str, file_path: Optional[str] = None) -> EmailMessage:
    """Parse raw text string, attempting basic header extraction (Subject:, From:, etc.)."""
    lines = text.strip().splitlines()
    headers = {}
    body_lines = []
    in_headers = True

    for line in lines:
        if in_headers:
            if not line.strip():
                in_headers = False
                continue
            if ":" in line:
                key, val = line.split(":", 1)
                headers[key.strip().lower()] = val.strip()
            else:
                in_headers = False
                body_lines.append(line)
        else:
            body_lines.append(line)

    subject = headers.get("subject", "")
    sender = headers.get("from", "")
    recipient = headers.get("to", "")
    date_str = headers.get("date")

    body = "\n".join(body_lines).strip()
    if not body and not headers:
        body = text.strip()

    if not subject and body:
        first_line = body.splitlines()[0]
        subject = first_line[:60]

    attachments = _infer_attachments_from_text(body, subject, headers=headers)

    return EmailMessage(
        id=headers.get("message-id", f"txt-{uuid.uuid4().hex[:8]}").strip("<> "),
        subject=subject,
        sender=sender,
        recipient=recipient,
        date=date_str,
        body=body,
        raw_headers=headers,
        source_file=file_path,
        in_reply_to=headers.get("in-reply-to"),
        references=headers.get("references"),
        attachments=attachments,
    )


def load_email_file(file_path: Union[str, Path]) -> List[EmailMessage]:
    """Detect file extension and parse into EmailMessage(s)."""
    p = Path(file_path)
    if not p.exists():
        raise FileNotFoundError(f"File not found: {file_path}")

    ext = p.suffix.lower()
    if ext == ".eml":
        return [parse_eml_bytes(p.read_bytes(), file_path=str(p))]
    elif ext == ".json":
        return parse_json_data(p.read_text(encoding="utf-8"), file_path=str(p))
    elif ext in [".txt", ".msg"]:
        return [parse_raw_text(p.read_text(encoding="utf-8", errors="ignore"), file_path=str(p))]
    else:
        return [parse_raw_text(p.read_text(encoding="utf-8", errors="ignore"), file_path=str(p))]


def load_emails_from_directory(dir_path: Union[str, Path]) -> List[EmailMessage]:
    """Scan directory for supported email files and parse them."""
    p = Path(dir_path)
    if not p.exists() or not p.is_dir():
        return []

    emails: List[EmailMessage] = []
    for ext in ("*.eml", "*.json", "*.txt"):
        for file in sorted(p.glob(ext)):
            try:
                emails.extend(load_email_file(file))
            except Exception as err:
                print(f"Warning: could not parse {file}: {err}")

    return emails
