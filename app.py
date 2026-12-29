"""Streamlit dashboard for Jev AI Corporate Actions & Email Flow Automation.

Antigravity-inspired minimalistic UI (light theme default, optional dark mode toggle)
implementing the 6-stage intelligent pipeline:
1. Ingestion & Triage Gate (parse, encryption check, Jev speculative fan-out)
2. Password Resolution & In-Memory Decryption (companion email correlation / configured vault)
3. Conditional Gemini Vision OCR & Envelope Normalization
4. Multi-Event Detection & Segmentation
5. Per-Event Jev Core Decision Fan-Out (Choice, Noul, Score 1-10)
6. Application Router & Urgency Queue
"""

from __future__ import annotations
import os
from pathlib import Path
import pandas as pd
import streamlit as st

from src.attachment_security import redact_secrets
from src.dataset_generator import (
    CORPORATE_ACTIONS_DIR,
    SAMPLE_DIR,
    generate_corporate_actions_dataset,
    generate_sample_dataset,
)
from src.flow_orchestrator import CorporateActionsFlowOrchestrator
from src.gemini_service import GeminiService
from src.jev_client import JevEmailClassifier
from src.models import CorporateActionFlowResult, EmailAttachment, EmailMessage
from src.parser import load_emails_from_directory, parse_raw_text
from src.vault_service import ConfiguredVaultService
from src.workflow_engine import (
    CORPORATE_ACTIONS_QUEUE_MAP,
    GENERAL_QUEUE_MAP,
    WorkflowEngine,
)

st.set_page_config(
    page_title="Jev AI — Corporate Actions Flow",
    page_icon=":material/bolt:",
    layout="wide",
    initial_sidebar_state="expanded",
)

# Load minimalist Antigravity-inspired CSS
_CSS_PATH = Path(__file__).resolve().parent / "assets" / "streamlit_theme.css"
if _CSS_PATH.exists():
    st.markdown(f"<style>{_CSS_PATH.read_text(encoding='utf-8')}</style>", unsafe_allow_html=True)

# --- Sidebar ---
with st.sidebar:
    st.markdown("### Jev AI Flow")
    st.caption("System One decision engine & Gemini Vision")

    appearance = st.segmented_control(
        "Appearance",
        options=["Light", "Dark"],
        default="Light",
        key="ui_appearance",
    )
    if appearance == "Dark":
        st.markdown(
            """
            <style>
            :root {
                --ag-bg: #0E0E10;
                --ag-surface: #161619;
                --ag-surface-alt: #1E1E22;
                --ag-border: rgba(255,255,255,0.10);
                --ag-border-strong: rgba(255,255,255,0.18);
                --ag-text: #F4F4F5;
                --ag-text-secondary: #C4C4CC;
                --ag-text-muted: #9CA3AF;
            }
            html, body, .stApp, [data-testid="stAppViewContainer"], [data-testid="stMain"] {
                background-color: #0E0E10 !important;
                color: #F4F4F5 !important;
            }
            header[data-testid="stHeader"] {
                background-color: #0E0E10 !important;
                border-bottom: 1px solid rgba(255,255,255,0.06) !important;
            }
            section[data-testid="stSidebar"],
            section[data-testid="stSidebar"] > div,
            [data-testid="stSidebarContent"] {
                background-color: #121215 !important;
                color: #E4E4E7 !important;
                border-right: 1px solid rgba(255,255,255,0.08) !important;
            }
            section[data-testid="stSidebar"] * {
                color: #D4D4D8 !important;
            }
            section[data-testid="stSidebar"] h3 {
                color: #F4F4F5 !important;
            }
            section[data-testid="stSidebar"] input,
            section[data-testid="stSidebar"] [data-baseweb="select"] > div {
                background-color: #1B1B1F !important;
                border-color: rgba(255,255,255,0.14) !important;
                color: #F4F4F5 !important;
            }
            div[data-testid="stVerticalBlockBorderWrapper"],
            div[data-testid="stMetric"],
            div[data-testid="stExpander"],
            div[data-testid="stExpander"] details,
            div[data-testid="stExpander"] summary,
            div[data-testid="stExpanderDetails"] {
                background-color: #161619 !important;
                border-color: rgba(255,255,255,0.10) !important;
                color: #E4E4E7 !important;
            }
            div[data-testid="stExpander"] summary:hover {
                background-color: #1D1D22 !important;
            }
            div[data-testid="stExpander"] summary span,
            div[data-testid="stExpander"] summary p {
                color: #F4F4F5 !important;
            }
            [data-baseweb="select"] > div,
            [data-baseweb="input"] > div,
            textarea, input {
                background-color: #161619 !important;
                border-color: rgba(255,255,255,0.14) !important;
                color: #F4F4F5 !important;
            }
            h1, h2, h3, h4, .ag-brand, .ag-stage-title, div[data-testid="stMetricValue"] {
                color: #F4F4F5 !important;
            }
            .ag-subtitle, .ag-kv-line, p, label, span, div[data-testid="stCaptionContainer"] {
                color: #C4C4CC;
            }
            .ag-stage-label, div[data-testid="stMetricLabel"] {
                color: #9CA3AF !important;
            }
            .ag-chip, .ag-vault-row {
                background-color: #161619 !important;
                border-color: rgba(255,255,255,0.12) !important;
                color: #C4C4CC !important;
            }
            .ag-chip.ok { background-color: rgba(52,211,153,0.14) !important; border-color: rgba(52,211,153,0.32) !important; color: #34D399 !important; }
            .ag-chip.warn { background-color: rgba(251,191,36,0.14) !important; border-color: rgba(251,191,36,0.32) !important; color: #FBBF24 !important; }
            .ag-chip.danger { background-color: rgba(248,113,113,0.14) !important; border-color: rgba(248,113,113,0.32) !important; color: #F87171 !important; }
            .ag-chip.accent { background-color: rgba(110,158,246,0.14) !important; border-color: rgba(110,158,246,0.32) !important; color: #6E9EF6 !important; }
            .ag-vault-key { color: #F4F4F5 !important; }
            .ag-vault-meta { color: #9CA3AF !important; }
            .stTabs [data-baseweb="tab"] { color: #9CA3AF !important; }
            .stTabs [aria-selected="true"] { color: #F4F4F5 !important; }
            .stButton > button {
                background-color: #1E1E22 !important;
                color: #F4F4F5 !important;
                border-color: rgba(255,255,255,0.14) !important;
            }
            .stButton > button[kind="primary"] {
                background-color: #F4F4F5 !important;
                border-color: #F4F4F5 !important;
                color: #0E0E10 !important;
            }
            .ag-table, .ag-table tbody, .ag-table tbody tr {
                width: 100%; border-collapse: collapse; background: #161619 !important;
                border: 1px solid rgba(255,255,255,0.10); border-radius: 10px; overflow: hidden;
            }
            .ag-table th { background: #1D1D22 !important; color: #A1A1AA !important; border-bottom: 1px solid rgba(255,255,255,0.10) !important; }
            .ag-table td { background: #161619 !important; color: #E4E4E7 !important; border-bottom: 1px solid rgba(255,255,255,0.06) !important; }
            .ag-table tbody tr:hover td { background: #1D1D22 !important; }
            code, section[data-testid="stSidebar"] code {
                background-color: #222228 !important;
                color: #E4E4E7 !important;
                border: 1px solid rgba(255,255,255,0.10) !important;
            }
            div[data-testid="stSegmentedControl"] button,
            button[data-testid^="stBaseButton-segmented_control"],
            section[data-testid="stSidebar"] button[data-testid^="stBaseButton-segmented_control"] {
                background-color: #1B1B1F !important;
                color: #D4D4D8 !important;
                border-color: rgba(255,255,255,0.14) !important;
            }
            div[data-testid="stSegmentedControl"] button[aria-checked="true"],
            div[data-testid="stSegmentedControl"] button[aria-pressed="true"],
            button[data-testid="stBaseButton-segmented_controlActive"],
            section[data-testid="stSidebar"] button[data-testid="stBaseButton-segmented_controlActive"] {
                background-color: #2B2B33 !important;
                color: #F4F4F5 !important;
                border-color: rgba(255,255,255,0.28) !important;
            }
            </style>
            """,
            unsafe_allow_html=True,
        )

    st.divider()
    st.caption("WORKSPACE")
    solution_options = [
        "Corporate Actions",
        "General IT & Support",
        "Custom Directory",
    ]
    selected_solution = st.selectbox("Workflow Solution", solution_options, index=0)

    if selected_solution == "Corporate Actions":
        current_dir = CORPORATE_ACTIONS_DIR
        active_domain = "corporate_actions"
        domain_label = "Corporate Actions"
        if not current_dir.exists() or not list(current_dir.glob("*")):
            generate_corporate_actions_dataset()
    elif selected_solution == "General IT & Support":
        current_dir = SAMPLE_DIR
        active_domain = "general"
        domain_label = "General IT / Ops"
        if not current_dir.exists() or not list(current_dir.glob("*")):
            generate_sample_dataset()
    else:
        custom_path_str = st.text_input("Folder Path", value=str(CORPORATE_ACTIONS_DIR))
        current_dir = Path(custom_path_str)
        domain_choice = st.radio("Domain Schema", ["Corporate Actions", "General IT / Ops"], index=0)
        active_domain = "corporate_actions" if domain_choice == "Corporate Actions" else "general"
        domain_label = f"Custom ({domain_choice})"

    current_folder_key = f"{selected_solution}:{str(current_dir)}"
    if "active_folder_key" not in st.session_state or st.session_state.active_folder_key != current_folder_key:
        st.session_state.active_folder_key = current_folder_key
        st.session_state.emails = load_emails_from_directory(current_dir)
        st.session_state.processed_records = {}
        st.session_state.ca_flow_results = {}

    st.caption(f"Folder: `{current_dir.name}` · {len(st.session_state.emails)} messages · Ref `15 Jan 2027`")

    st.divider()
    st.caption("CREDENTIALS & MODE")
    typesafe_key_input = st.text_input(
        "TypeSafe API Key (Jev)",
        value=os.getenv("TYPESAFE_API_KEY", ""),
        type="password",
        help="Leave blank to run the deterministic simulator.",
    )
    gemini_key_input = st.text_input(
        "Gemini API Key (OCR & Notices)",
        value=os.getenv("GEMINI_API_KEY", ""),
        type="password",
        help="Leave blank to run the simulated Vision OCR & notice drafter.",
    )
    execution_mode = st.radio("Execution Mode", ["Auto-detect", "Force Simulator", "Force Live API"], index=0)
    force_mock = True if execution_mode == "Force Simulator" else (False if execution_mode == "Force Live API" else None)

    st.divider()
    st.caption("SECRET VAULTS (CONFIGURED · METADATA ONLY)")
    vault_service = ConfiguredVaultService()
    for vk in vault_service.list_metadata():
        st.markdown(
            f"""<div class="ag-vault-row">
                <div class="ag-vault-key">{vk.key_id}</div>
                <div class="ag-vault-meta">{vk.provider} · Rotated {vk.last_rotated} · Configured</div>
            </div>""",
            unsafe_allow_html=True,
        )

    st.divider()
    st.caption("THRESHOLDS")
    confidence_threshold = st.slider("Actionable Confidence", 0.50, 0.95, 0.70, 0.05)
    urgency_thresh = st.slider("Urgency Tag Threshold (Noul)", 0.10, 1.00, float(os.getenv("URGENCY_THRESHOLD", 0.75)), 0.05)

    c_r1, c_r2 = st.columns(2)
    with c_r1:
        if st.button("Reload", icon=":material/refresh:", use_container_width=True):
            st.session_state.emails = load_emails_from_directory(current_dir)
            st.session_state.processed_records = {}
            st.session_state.ca_flow_results = {}
            st.rerun()
    with c_r2:
        if st.button("Regenerate", icon=":material/sync:", use_container_width=True):
            if active_domain == "corporate_actions":
                generate_corporate_actions_dataset(current_dir)
            else:
                generate_sample_dataset(current_dir)
            st.session_state.emails = load_emails_from_directory(current_dir)
            st.session_state.processed_records = {}
            st.session_state.ca_flow_results = {}
            st.rerun()

# Initialize pipeline services
classifier = JevEmailClassifier(api_key=typesafe_key_input, force_mock=force_mock, domain=active_domain)
gemini_service = GeminiService(api_key=gemini_key_input, force_mock=force_mock)
orchestrator = CorporateActionsFlowOrchestrator(
    jev_classifier=classifier,
    gemini_service=gemini_service,
    vault_service=vault_service,
    confidence_threshold=confidence_threshold,
)
engine = WorkflowEngine(urgency_threshold=urgency_thresh, domain=active_domain)

# --- Minimal Header ---
jev_cls = "ok" if classifier.is_live else ""
jev_txt = "Jev · Live" if classifier.is_live else "Jev · Sim"
gem_cls = "ok" if gemini_service.is_live else ""
gem_txt = "Gemini · Live" if gemini_service.is_live else "Gemini · Sim"

st.markdown(
    f"""
    <div class="ag-header-bar">
        <div class="ag-brand">Corporate Actions Flow <span class="ag-brand-muted">/ Jev AI</span></div>
    </div>
    <div class="ag-subtitle">
        Six-stage autonomous email triage with encrypted attachment unlocking (cross-email match &amp; configured vault),
        conditional OCR, multi-event splitting, and calibrated System One decisions.
    </div>
    <div class="ag-status-strip">
        <span class="ag-chip {jev_cls}"><span class="ag-dot"></span>{jev_txt}</span>
        <span class="ag-chip {gem_cls}"><span class="ag-dot"></span>{gem_txt}</span>
        <span class="ag-chip ok"><span class="ag-dot"></span>Vault · {len(vault_service.list_metadata())} keys configured</span>
        <span class="ag-chip"><span class="ag-dot"></span>Demo Date · 15 Jan 2027</span>
        <span class="ag-chip"><span class="ag-dot"></span>Inbox · {len(st.session_state.emails)} messages</span>
    </div>
    """,
    unsafe_allow_html=True,
)

tab_pipeline, tab_inbox, tab_inspector, tab_workflow = st.tabs([
    "Pipeline",
    "Inbox",
    "Inspector",
    "Desks",
])


def _pill(text: str, tone: str = "") -> str:
    return f'<span class="ag-chip {tone}"><span class="ag-dot"></span>{text}</span>'


# ─────────────────────────────────────────────────────────────────────────────
# TAB 1: 6-STAGE PIPELINE
# ─────────────────────────────────────────────────────────────────────────────
with tab_pipeline:
    with st.expander("Architecture flow & Jev payload contracts", expanded=False):
        st.markdown(
            """
```mermaid
flowchart TD
    A["Incoming Emails Batch / Stream"] --> B["Stage 1: Parse, Detect Encryption & Jev Triage Gate<br/>(Code MIME check + single Jev fan-out call)"]
    B -->|"Password-only email"| P0["Credential Index<br/>(Secrets redacted in logs/prompts)"]
    P0 -.->|"Match & unlock"| C2
    B -->|"Encrypted attachment"| C1["Stage 2: Password Resolution & Decrypt<br/>(Ordered lookup, attempt cap)"]
    C1 --> C2["2a. Cross-Email Match<br/>(Code filter + Jev Choice matcher)"]
    C1 --> C3["2b. Configured Vault Lookup<br/>(Azure Key Vault / HashiCorp Vault)"]
    C2 & C3 -->|"Unlocked in memory"| D1
    C2 & C3 -->|"Unresolved"| HP["HITL: Pending Password Queue"]
    B -->|"Unencrypted & OCR needed"| D1["Stage 3: Gemini Vision OCR<br/>& Envelope Normalization"]
    B -->|"Unencrypted & full text"| D2["Raw Text Envelope"]
    D1 --> E["Stage 4: Multi-Event Detection<br/>& Segmentation"]
    D2 --> E
    E -->|"1..N isolated events"| F["Stage 5: Per-Event Jev Core Decision<br/>(Choice, Noul, Score 1-10)"]
    F --> G["Stage 6: Application Router<br/>& Flattened Urgency Queue"]
    G -->|"Actionable & High Conf"| H1["Gemini: Draft Client Notice"]
    G -->|"Info / Low Conf / Break"| H2["HITL: Exceptions Queue"]
```
            """
        )
        cp1, cp2, cp3 = st.columns(3)
        with cp1:
            st.caption("Stage 1 · Triage Fan-Out")
            st.code(
                """{
  "state": { "context": "[Redacted Subject + Body + Attachment Meta]" },
  "questions": {
    "requires_heavy_ocr": { "type": "noul" },
    "contains_multiple_events": { "type": "noul" },
    "event_count_bucket": { "type": "choice", "criteria": ["single", "two", "three_or_more"] },
    "is_password_delivery_email": { "type": "noul" },
    "mentions_external_password": { "type": "noul" }
  }
}""",
                language="json",
            )
        with cp2:
            st.caption("Stage 2a · Companion Password Match")
            st.code(
                """{
  "state": {
    "target": { "id": "...", "attachment_filename": "abc_corp_merger_proxy.pdf" },
    "candidates": [{ "id": "ca-abc-merger-pwd-2027", "body_preview": "...[REDACTED_SECRET]..." }]
  },
  "questions": {
    "match_password_email": { "type": "choice", "criteria": ["<id>", "no_match"] },
    "supplies_credential": { "type": "noul" }
  }
}""",
                language="json",
            )
        with cp3:
            st.caption("Stage 5 · Per-Event Core Decision")
            st.code(
                """{
  "state": { "context": "[Isolated Event Segment Text]" },
  "questions": {
    "event_type": { "type": "choice", "criteria": ["Cash_Dividend", "Stock_Dividend", "Merger_Acquisition", "Ticker_Change", "Spam_Or_Irrelevant"] },
    "is_actionable": { "type": "noul" },
    "urgency": { "type": "score", "criteria": ["1..10 rubric (10 = within 48h)"] }
  }
}""",
                language="json",
            )

    # Controls
    if st.session_state.emails:
        email_map_flow = {
            f"{'[ENC] ' if e.has_encrypted_attachments else ''}{e.subject[:62]}  ({e.sender.split('@')[-1]})": e
            for e in st.session_state.emails
        }
        sel_col, btn_col1, btn_col2 = st.columns([3.2, 1.1, 1.4])
        with sel_col:
            selected_flow_key = st.selectbox(
                "Message",
                list(email_map_flow.keys()),
                label_visibility="collapsed",
                key="flow_email_select",
            )
            flow_target_email = email_map_flow[selected_flow_key]
        with btn_col1:
            btn_run_single = st.button("Run selected", type="primary", icon=":material/play_arrow:", use_container_width=True)
        with btn_col2:
            btn_run_all = st.button("Run all & rank", icon=":material/bolt:", use_container_width=True)
    else:
        flow_target_email = None
        btn_run_single = False
        btn_run_all = False

    with st.expander("Test custom payload", expanded=False):
        c1, c2 = st.columns(2)
        with c1:
            c_from = st.text_input("Sender", "proxy-alerts@custodian.com", key="custom_from")
            c_subj = st.text_input("Subject", "Urgent: Action Required for ABC Corp Merger", key="custom_subj")
            c_att = st.text_input("Attachment Filename", "abc_corp_merger_proxy.pdf", key="custom_att")
        with c2:
            c_body = st.text_area(
                "Body",
                "Please review the attached password-protected corporate proxy document for restructuring options. The password will follow in a separate email from proxy-alerts@custodian.com.",
                height=112,
                key="custom_body",
            )
            c_enc = st.checkbox("Mark attachment as encrypted", value=True, key="custom_enc")
        if st.button("Run custom payload", icon=":material/science:"):
            att_obj = (
                EmailAttachment(
                    filename=c_att,
                    is_encrypted=c_enc,
                    encryption_type="PDF-AES256" if c_enc else None,
                    decryption_status="PENDING_PASSWORD" if c_enc else "NOT_REQUIRED",
                )
                if c_att
                else None
            )
            custom_msg = EmailMessage(
                id="custom-test-payload",
                sender=c_from,
                subject=c_subj,
                body=c_body,
                attachments=[att_obj] if att_obj else [],
            )
            flow_res = orchestrator.process_email(custom_msg, candidate_emails=st.session_state.emails)
            st.session_state.ca_flow_results[custom_msg.id] = flow_res
            flow_target_email = custom_msg
            st.success(f"Completed in {flow_res.total_latency_ms} ms")

    if btn_run_single and flow_target_email:
        flow_res = orchestrator.process_email(flow_target_email, candidate_emails=st.session_state.emails)
        st.session_state.ca_flow_results[flow_target_email.id] = flow_res
        st.toast(f"Processed in {flow_res.total_latency_ms} ms", icon=":material/check_circle:")

    if btn_run_all and st.session_state.emails:
        all_results = orchestrator.process_batch(st.session_state.emails)
        for r in all_results:
            st.session_state.ca_flow_results[r.email_id] = r
        st.toast(f"Processed {len(all_results)} messages", icon=":material/check_circle:")

    # Selected Email Detailed View
    if flow_target_email and flow_target_email.id in st.session_state.ca_flow_results:
        res: CorporateActionFlowResult = st.session_state.ca_flow_results[flow_target_email.id]
        st.divider()
        st.markdown(f"#### {res.subject}")
        st.caption(f"From `{res.sender}` · ID `{res.email_id}` · Total latency `{res.total_latency_ms} ms`")

        # High-level KPIs (concise values so nothing truncates)
        k1, k2, k3, k4 = st.columns(4)
        if res.password_resolutions:
            pr0 = res.password_resolutions[0]
            short_src = "Email" if pr0.source == "COMPANION_EMAIL" else ("Vault" if pr0.source == "VAULT" else "None")
            pwd_label = f"{'Unlocked' if pr0.status == 'UNLOCKED' else 'Pending'} · {short_src}"
        elif res.is_credential_only:
            pwd_label = "Credential Only"
        else:
            pwd_label = "Not Encrypted"

        route_short = {
            "GEMINI_CLIENT_NOTICE": "Client Notice",
            "HUMAN_IN_THE_LOOP": "HITL Queue",
            "PENDING_PASSWORD": "Pending Pwd",
            "CREDENTIAL_ONLY": "Indexed Secret",
        }.get(res.route, res.route)

        k1.metric("Security / Password", pwd_label)
        k2.metric("Events Isolated", f"{res.event_count}" if not res.is_credential_only else "0 (Indexed)")
        k3.metric("Peak Urgency", f"{res.core_decision.urgency_score} / 10")
        k4.metric("Primary Route", route_short)

        # 6-Stage Grid (2 rows × 3 columns)
        r1_c1, r1_c2, r1_c3 = st.columns(3)
        with r1_c1:
            with st.container(border=True):
                st.markdown('<div class="ag-stage-label">Stage 1 · Triage Gate</div>', unsafe_allow_html=True)
                st.markdown('<div class="ag-stage-title">Jev Speculative Fan-Out</div>', unsafe_allow_html=True)
                st.progress(float(res.ingestion_gate.ocr_probability))
                st.markdown(
                    f'<div class="ag-kv-line">OCR Prob: <span class="ag-mono">{res.ingestion_gate.ocr_probability:.0%}</span></div>'
                    f'<div class="ag-kv-line">Multi-Event: <span class="ag-mono">{res.ingestion_gate.multiple_events_probability:.0%}</span> ({res.ingestion_gate.event_count_bucket})</div>'
                    f'<div class="ag-kv-line">Pwd Delivery: <span class="ag-mono">{res.ingestion_gate.password_delivery_probability:.0%}</span></div>',
                    unsafe_allow_html=True,
                )
        with r1_c2:
            with st.container(border=True):
                st.markdown('<div class="ag-stage-label">Stage 2 · Security</div>', unsafe_allow_html=True)
                st.markdown('<div class="ag-stage-title">Password &amp; Decryption</div>', unsafe_allow_html=True)
                if res.password_resolutions:
                    for pr in res.password_resolutions:
                        tone = "ok" if pr.status == "UNLOCKED" else "warn"
                        st.markdown(_pill(f"{pr.status} · {pr.source}", tone), unsafe_allow_html=True)
                        st.markdown(
                            f'<div class="ag-kv-line" style="margin-top:6px;">File: <span class="ag-mono">{pr.attachment_filename}</span></div>'
                            f'<div class="ag-kv-line">Ref: <span class="ag-mono">{pr.source_ref or "none"}</span></div>'
                            f'<div class="ag-kv-line">Secret: <span class="ag-mono">{pr.masked_secret_preview or "missing"}</span></div>',
                            unsafe_allow_html=True,
                        )
                elif res.is_credential_only:
                    st.markdown(_pill("INDEXED · REDACTED", "accent"), unsafe_allow_html=True)
                    st.caption("Credential-only notice stored securely with secret masked.")
                else:
                    st.markdown(_pill("PLAIN ATTACHMENT / BODY", ""), unsafe_allow_html=True)
                    st.caption("No encryption detected.")
        with r1_c3:
            with st.container(border=True):
                st.markdown('<div class="ag-stage-label">Stage 3 · Normalization</div>', unsafe_allow_html=True)
                st.markdown('<div class="ag-stage-title">Gemini OCR &amp; Envelope</div>', unsafe_allow_html=True)
                if res.ocr_applied:
                    st.markdown(_pill("OCR EXECUTED", "ok"), unsafe_allow_html=True)
                    with st.expander("View flattened OCR text"):
                        st.text(redact_secrets(flow_target_email.ocr_extracted_text))
                else:
                    st.markdown(_pill("RAW ENVELOPE", ""), unsafe_allow_html=True)
                    st.caption("Used redacted body text directly without OCR.")

        r2_c1, r2_c2, r2_c3 = st.columns(3)
        with r2_c1:
            with st.container(border=True):
                st.markdown('<div class="ag-stage-label">Stage 4 · Segmentation</div>', unsafe_allow_html=True)
                st.markdown('<div class="ag-stage-title">Multi-Event Splitter</div>', unsafe_allow_html=True)
                if res.is_multi_event:
                    st.markdown(_pill(f"SPLIT · {res.event_count} EVENTS", "accent"), unsafe_allow_html=True)
                    for ev in res.events:
                        st.markdown(f'<div class="ag-kv-line">{ev.segment.event_index}. {ev.segment.title[:34]} (<span class="ag-mono">{ev.segment.security_id or "—"}</span>)</div>', unsafe_allow_html=True)
                else:
                    st.markdown(_pill("SINGLE EVENT", ""), unsafe_allow_html=True)
                    st.caption("No bulletin splitting required.")
        with r2_c2:
            with st.container(border=True):
                st.markdown('<div class="ag-stage-label">Stage 5 · Jev Core</div>', unsafe_allow_html=True)
                st.markdown('<div class="ag-stage-title">Structured Decision</div>', unsafe_allow_html=True)
                st.markdown(
                    f'<div class="ag-kv-line">Event: <span class="ag-mono">{res.core_decision.event_type}</span> ({res.core_decision.event_type_confidence:.0%})</div>'
                    f'<div class="ag-kv-line">Actionable: <span class="ag-mono">{res.core_decision.is_actionable}</span> ({res.core_decision.is_actionable_probability:.0%})</div>'
                    f'<div class="ag-kv-line">Urgency: <span class="ag-mono">{res.core_decision.urgency_score}/10</span></div>',
                    unsafe_allow_html=True,
                )
        with r2_c3:
            with st.container(border=True):
                st.markdown('<div class="ag-stage-label">Stage 6 · Router</div>', unsafe_allow_html=True)
                st.markdown('<div class="ag-stage-title">Execution Target</div>', unsafe_allow_html=True)
                tone = "ok" if res.route == "GEMINI_CLIENT_NOTICE" else ("warn" if res.route in ("PENDING_PASSWORD", "HUMAN_IN_THE_LOOP") else "accent")
                st.markdown(_pill(res.route, tone), unsafe_allow_html=True)
                st.caption(
                    "Drafted election notice ready for client distribution."
                    if res.route == "GEMINI_CLIENT_NOTICE"
                    else "Routed for manual desk review or pending password."
                )

        # Multi-Event Switcher (or single event detail)
        if not res.is_credential_only and res.events:
            st.divider()
            if res.is_multi_event:
                st.markdown(f"#### Isolated Events ({res.event_count})")
                ev_labels = [
                    f"Event {ev.segment.event_index}/{ev.segment.total_events} · {ev.segment.title[:30]} (U{ev.core_decision.urgency_score})"
                    for ev in res.events
                ]
                chosen_ev_label = st.segmented_control(
                    "Select Event",
                    options=ev_labels,
                    default=ev_labels[0],
                    key=f"ev_sel_{res.email_id}",
                )
                chosen_idx = ev_labels.index(chosen_ev_label) if chosen_ev_label in ev_labels else 0
                active_ev = res.events[chosen_idx]
            else:
                active_ev = res.events[0]

            if active_ev.route == "GEMINI_CLIENT_NOTICE" and active_ev.client_notice:
                with st.container(border=True):
                    st.markdown(f"**Client Notice Draft — {active_ev.segment.title}**")
                    st.caption(f"Subject: `{active_ev.client_notice.subject}` · Deadline: `{active_ev.client_notice.deadline}` · Event `{active_ev.core_decision.event_type}` · Urgency `{active_ev.core_decision.urgency_score}/10`")
                    for opt in active_ev.client_notice.election_options:
                        st.markdown(f"- {opt}")
                    with st.expander("Full email body"):
                        st.text_area("Body", active_ev.client_notice.full_email_body, height=220, label_visibility="collapsed", key=f"draft_{active_ev.segment.segment_id}")
            elif active_ev.hitl_item:
                with st.container(border=True):
                    tone = "danger" if active_ev.hitl_item.risk_level == "CRITICAL" else "warn"
                    st.markdown(_pill(f"{active_ev.hitl_item.risk_level} · {active_ev.hitl_item.queue_id}", tone), unsafe_allow_html=True)
                    st.markdown(f"**{active_ev.hitl_item.reason}**")
                    st.caption(f"Clarification: {active_ev.hitl_item.clarification_needed}")
                    st.caption(f"Recommended action: {active_ev.hitl_item.suggested_action}")

        # Chronological 6-Stage Audit Trail
        if res.audit_trail:
            with st.expander("6-stage execution audit trail", expanded=False):
                audit_rows = [
                    {
                        "Stage": s.stage,
                        "Step": s.name,
                        "Primitive": s.primitive,
                        "Selection": s.selected_option,
                        "Score": s.selected_score,
                        "Action": s.action_taken,
                        "ms": s.latency_ms,
                    }
                    for s in res.audit_trail
                ]
                st.dataframe(pd.DataFrame(audit_rows), hide_index=True, use_container_width=True)

    # Flattened Multi-Event Priority Queue (themed HTML table so both Light & Dark modes match seamlessly)
    if st.session_state.ca_flow_results:
        st.divider()
        st.markdown("#### Priority Event Queue")
        st.caption("Flattened across single and multi-event digests, sorted by urgency (10 to 1). Secrets remain redacted.")
        results_list = list(st.session_state.ca_flow_results.values())
        flat_rows = orchestrator.flatten_event_queue(results_list)
        route_map = {
            "GEMINI_CLIENT_NOTICE": ("Client Notice", "ok"),
            "HUMAN_IN_THE_LOOP": ("HITL", "warn"),
            "PENDING_PASSWORD": ("Pending Pwd", "warn"),
        }
        trs = []
        for rank, row in enumerate(flat_rows, 1):
            ev_badge = f"{row['event_index']}/{row['total_events']}" if int(row["total_events"]) > 1 else "1/1"
            short_src = "Email" if row["password_source"] == "COMPANION_EMAIL" else ("Vault" if row["password_source"] == "VAULT" else "—")
            pwd_col = f"{'Unlocked' if row['password_status'] == 'UNLOCKED' else 'Pending'} · {short_src}" if row["has_encrypted"] else "Plain"
            u = int(row["urgency_score"])
            u_tone = "danger" if u >= 8 else ("warn" if u >= 5 else "")
            r_label, r_tone = route_map.get(str(row["route"]), (str(row["route"]), ""))
            title_txt = str(row["title"])[:38] + ("..." if len(str(row["title"])) > 38 else "")
            trs.append(
                f"<tr>"
                f"<td class='ag-mono'>{rank}</td>"
                f"<td>{_pill(f'{u}/10', u_tone)}</td>"
                f"<td class='ag-mono'>{ev_badge}</td>"
                f"<td>{title_txt}</td>"
                f"<td class='ag-mono'>{row['security_id']}</td>"
                f"<td>{str(row['event_type']).replace('_', ' ')}</td>"
                f"<td>{pwd_col}</td>"
                f"<td>{'Yes' if row['ocr_applied'] else 'No'}</td>"
                f"<td>{_pill(r_label, r_tone)}</td>"
                f"</tr>"
            )
        st.markdown(
            f"""
            <div style="overflow-x:auto;">
              <table class="ag-table">
                <thead>
                  <tr>
                    <th>#</th><th>Urgency</th><th>Evt</th><th>Title</th><th>ISIN / ID</th><th>Type</th><th>Security</th><th>OCR</th><th>Route</th>
                  </tr>
                </thead>
                <tbody>{''.join(trs)}</tbody>
              </table>
            </div>
            """,
            unsafe_allow_html=True,
        )

        cred_items = [r for r in results_list if r.is_credential_only]
        if cred_items:
            with st.expander(f"Indexed companion credential emails ({len(cred_items)}) — redacted", expanded=False):
                cred_df = pd.DataFrame([
                    {"ID": c.email_id, "Sender": c.sender, "Subject": redact_secrets(c.subject), "Preview": c.normalized_text_preview}
                    for c in cred_items
                ])
                st.dataframe(cred_df, hide_index=True, use_container_width=True)


# ─────────────────────────────────────────────────────────────────────────────
# TAB 2: INBOX
# ─────────────────────────────────────────────────────────────────────────────
with tab_inbox:
    m1, m2, m3, m4 = st.columns(4)
    m1.metric("Total Messages", len(st.session_state.emails))
    m2.metric("Encrypted Attachments", sum(1 for e in st.session_state.emails if e.has_encrypted_attachments))
    m3.metric("Processed (Pipeline)", len(st.session_state.ca_flow_results))
    m4.metric("Formats", ".eml / .json / .txt")

    if not st.session_state.emails:
        st.warning(f"No messages in `{current_dir}`.")
    else:
        email_options = {
            f"{'[ENC] ' if e.has_encrypted_attachments else ''}{e.subject[:60]} ({e.sender.split('@')[-1]})": e
            for e in st.session_state.emails
        }
        sel_label = st.selectbox("Select message", list(email_options.keys()), key="inbox_select")
        current_email = email_options[sel_label]

        v1, v2 = st.columns([1, 1.2])
        with v1:
            with st.container(border=True):
                st.markdown("**Metadata**")
                st.markdown(f"- **ID:** `{current_email.id}`")
                st.markdown(f"- **From:** `{current_email.sender}`")
                st.markdown(f"- **To:** `{current_email.recipient}`")
                st.markdown(f"- **Date:** `{current_email.date or 'N/A'}`")
                if current_email.in_reply_to:
                    st.markdown(f"- **In-Reply-To:** `{current_email.in_reply_to}`")
                if current_email.attachments:
                    for a in current_email.attachments:
                        enc_note = f" · `{a.encryption_type}` ({a.decryption_status})" if a.is_encrypted else " · Plain"
                        st.markdown(f"- **Attachment:** `{a.filename}`{enc_note}")
                with st.expander("Raw headers"):
                    st.json(current_email.raw_headers)
        with v2:
            with st.container(border=True):
                st.markdown("**Content (secrets redacted)**")
                st.text_area("Body", redact_secrets(current_email.body), height=260, disabled=True, label_visibility="collapsed")

    with st.expander("Ingest custom message"):
        c_subj = st.text_input("Subject", "Urgent: Action Required for ABC Corp Merger", key="inb_subj")
        c_from = st.text_input("Sender", "proxy-alerts@custodian.com", key="inb_from")
        c_body = st.text_area("Body", "Please review the attached corporate proxy document.", height=90, key="inb_body")
        if st.button("Add to inbox", icon=":material/add:"):
            custom_email = parse_raw_text(f"Subject: {c_subj}\nFrom: {c_from}\nDate: Fri, 15 Jan 2027 12:00:00 +0000\n\n{c_body}")
            st.session_state.emails.insert(0, custom_email)
            st.rerun()


# ─────────────────────────────────────────────────────────────────────────────
# TAB 3: LEGACY DESK INSPECTOR
# ─────────────────────────────────────────────────────────────────────────────
with tab_inspector:
    st.caption(f"System One Desk Classifier · Domain: `{active_domain}`")
    b1, b2, _ = st.columns([1.2, 1.3, 2.5])
    with b1:
        classify_single = st.button("Classify selected", type="primary", use_container_width=True, key="insp_single")
    with b2:
        classify_all = st.button("Batch classify all", use_container_width=True, key="insp_all")

    if st.session_state.emails:
        if classify_single:
            decision = classifier.classify_email(current_email)
            st.session_state.processed_records[current_email.id] = engine.process(current_email, decision)
        if classify_all:
            bar = st.progress(0)
            for idx, em in enumerate(st.session_state.emails):
                decision = classifier.classify_email(em)
                st.session_state.processed_records[em.id] = engine.process(em, decision)
                bar.progress((idx + 1) / len(st.session_state.emails))

        if current_email.id in st.session_state.processed_records:
            rec = st.session_state.processed_records[current_email.id]
            dec = rec.classification
            st.divider()
            s1, s2, s3, s4 = st.columns(4)
            s1.metric("Category", dec.category)
            s2.metric("Urgency (Noul)", f"{dec.urgency_probability:.1%}")
            s3.metric("Severity", f"{dec.severity_score} / 5")
            s4.metric("Latency", f"{dec.latency_ms} ms")

            p1, p2, p3 = st.columns(3)
            with p1:
                with st.container(border=True):
                    st.markdown('<div class="ag-stage-label">Choice</div>', unsafe_allow_html=True)
                    st.markdown(f"**{dec.category}** ({dec.category_confidence:.1%})")
                    if dec.category_probabilities:
                        df_cat = pd.DataFrame(list(dec.category_probabilities.items()), columns=["Category", "Probability"]).sort_values("Probability", ascending=False)
                        st.bar_chart(df_cat.set_index("Category"))
            with p2:
                with st.container(border=True):
                    st.markdown('<div class="ag-stage-label">Noul</div>', unsafe_allow_html=True)
                    st.write(f"Urgency: `{dec.urgency_probability:.1%}`")
                    st.progress(float(dec.urgency_probability))
                    st.write(f"Escalation: `{dec.escalation_probability:.1%}`")
                    st.progress(float(dec.escalation_probability))
            with p3:
                with st.container(border=True):
                    st.markdown('<div class="ag-stage-label">Score</div>', unsafe_allow_html=True)
                    st.markdown(f"**Level {dec.severity_score} / 5** ({dec.severity_confidence:.1%})")
                    if dec.severity_probabilities:
                        df_sev = pd.DataFrame([{"Level": f"L{k+1}", "Probability": v} for k, v in dec.severity_probabilities.items()])
                        st.bar_chart(df_sev.set_index("Level"))
            with st.expander("Raw Jev response"):
                st.json(dec.raw_answers)
        else:
            st.info("Run **Classify selected** or **Batch classify all** to inspect desk predictions.")


# ─────────────────────────────────────────────────────────────────────────────
# TAB 4: OPERATIONAL DESKS
# ─────────────────────────────────────────────────────────────────────────────
with tab_workflow:
    if not st.session_state.processed_records:
        st.info("No desk classifications yet. Run the classifier in the **Inspector** tab.")
    else:
        records_list = list(st.session_state.processed_records.values())
        active_desks = CORPORATE_ACTIONS_QUEUE_MAP if active_domain == "corporate_actions" else GENERAL_QUEUE_MAP
        cols = st.columns(3)
        for idx, q_name in enumerate(active_desks.values()):
            q_records = [r for r in records_list if r.workflow.target_queue == q_name]
            with cols[idx % 3]:
                with st.container(border=True):
                    st.markdown(f"**{q_name}** (`{len(q_records)}`)")
                    if not q_records:
                        st.caption("Empty queue.")
                    for qr in q_records:
                        tone = "danger" if qr.workflow.alert_level == "CRITICAL" else ("warn" if qr.workflow.alert_level == "WARNING" else "")
                        st.markdown(f"{_pill(qr.workflow.alert_level, tone)} `{qr.email.subject[:34]}`", unsafe_allow_html=True)

        st.divider()
        log_df = pd.DataFrame([
            {
                "ID": r.email.id,
                "Subject": r.email.subject[:48],
                "Category": r.classification.category,
                "Urgency": f"{r.classification.urgency_probability:.0%}",
                "Severity": f"{r.classification.severity_score}/5",
                "Queue": r.workflow.target_queue,
                "Escalated": "Yes" if r.workflow.escalate_to_human else "No",
                "Alert": r.workflow.alert_level,
            }
            for r in records_list
        ])
        st.dataframe(log_df, hide_index=True, use_container_width=True)
