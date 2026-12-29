# Jev AI Email Flow Automation & Corporate Actions Solution

An intelligent email parsing, encrypted attachment handling, document OCR, multi-event splitting, and workflow automation system powered by **Jev AI** (`typesafe-sdk`), TypeSafe AI's **System One** decision engine, and **Gemini LLM / Vision**.

Unlike traditional LLMs that generate prose, **Jev AI** acts as an ultra-fast, structured decision layer returning typed, calibrated decisions (`Choice`, `Score`, `Noul`) in milliseconds.

---

## End-to-End 6-Stage Corporate Actions Architecture

```mermaid
flowchart TD
    A["Incoming Emails Batch / Stream"] --> B["Stage 1: Parse, Detect Encryption & Jev Triage Gate<br/>(Code MIME/header check + single Jev fan-out call)"]

    B -->|"Password-only email"| P0["Credential Index<br/>(Secrets redacted before AI/logs)"]
    P0 -.->|"Match & unlock"| C2

    B -->|"Encrypted attachment"| C1["Stage 2: Password Resolution & Decrypt<br/>(Ordered lookup, attempt cap)"]
    C1 --> C2["2a. Cross-Email Correlation<br/>(Code filter + Jev Choice matcher)"]
    C1 --> C3["2b. Configured Secret Vault<br/>(Azure Key Vault / HashiCorp Vault)"]
    C2 & C3 -->|"Unlocked in memory"| D1
    C2 & C3 -->|"Unresolved"| HP["HITL: Pending Password Queue"]

    B -->|"Unencrypted & OCR needed"| D1["Stage 3: Gemini Vision OCR<br/>& Envelope Normalization"]
    B -->|"Unencrypted & full text"| D2["Raw Text Envelope"]

    D1 --> E["Stage 4: Multi-Event Detection<br/>& Segmentation"]
    D2 --> E

    E -->|"1..N isolated events"| F["Stage 5: Per-Event Jev Core Decision<br/>(Choice, Noul, Score 1-10)"]
    F --> G["Stage 6: Application Router<br/>& Flattened Urgency Queue"]

    G -->|"Actionable & High Conf"| H1["Gemini: Draft Client Notice<br/>(per event, linked to parent email)"]
    G -->|"Info / Low Conf / Break"| H2["HITL: Exceptions Queue"]
```

---

## Jev AI Payload Contracts

### 1. Stage 1: Ingestion & Triage Fan-Out
A single parallel `system_one()` call evaluates OCR needs, multi-event digests, and password cues simultaneously:
```json
{
  "state": { "context": "From: proxy-alerts@custodian.com\nSubject: Urgent: Action Required for ABC Corp Merger\nBody: Please review the attached password-protected corporate proxy document..." },
  "questions": {
    "requires_heavy_ocr": { "type": "noul" },
    "contains_multiple_events": { "type": "noul" },
    "event_count_bucket": { "type": "choice", "criteria": ["single", "two", "three_or_more"] },
    "is_password_delivery_email": { "type": "noul" },
    "mentions_external_password": { "type": "noul" }
  }
}
```

### 2. Stage 2a: Redacted Companion Password Matcher
Raw secrets are always masked as `[REDACTED_SECRET]` before calling Jev AI or Gemini:
```json
{
  "state": {
    "target": { "id": "ca-abc-merger-2027", "attachment_filename": "abc_corp_merger_proxy.pdf" },
    "candidates": [{ "id": "ca-abc-merger-pwd-2027", "body_preview": "Passcode: [REDACTED_SECRET]" }]
  },
  "questions": {
    "match_password_email": { "type": "choice", "criteria": ["ca-abc-merger-pwd-2027", "no_match"] },
    "supplies_credential": { "type": "noul" }
  }
}
```

### 3. Stage 5: Per-Event Core Decision (Evaluated Once per Isolated Event)
```json
{
  "state": { "context": "[Isolated Corporate Action Event Segment]" },
  "questions": {
    "event_type": {
      "type": "choice",
      "criteria": ["Cash_Dividend", "Stock_Dividend", "Merger_Acquisition", "Ticker_Change", "Spam_Or_Irrelevant"]
    },
    "is_actionable": { "type": "noul" },
    "urgency": { "type": "score", "criteria": ["1..10 rubric (10 = deadline within 48h)"] }
  }
}
```

---

## Security & Secret Vault Flow (Simulated Pre-Configured Vaults)

This demo models enterprise vault integration **assuming secret vaults are already configured**:
- `vault:bny-mellon-master` (Azure Key Vault)
- `vault:euroclear-master` (Azure Key Vault)
- `vault:jpmorgan-master` (HashiCorp Vault)
- `vault:dtcc-master` (HashiCorp Vault)

**Guardrails enforced in code:**
- Plaintext passwords are never passed to Jev AI prompts, Gemini OCR/drafting, logs, or audit trails.
- `GeminiService.perform_ocr()` refuses to run on encrypted attachments until unlocked in Stage 2.
- Companion credential-only emails are indexed under `CREDENTIAL_ONLY` instead of triggering false alerts.
- Encrypted files with no matching email and no configured vault key route safely to `PENDING_PASSWORD` HITL review.
- Decryption attempts are capped (`MAX_DECRYPT_ATTEMPTS=5`).

---

## Corporate Actions Dataset (Reference Date: Fri, 15 Jan 2027)

| Filename | Format | Scenario / Event Type | Security / Events |
| :--- | :--- | :--- | :--- |
| `00_urgent_merger_attached_proxy.eml` | `.eml` + `.pdf` | M&A Merger Restructuring (ABC Corp) | Encrypted PDF · Unlocked via companion email |
| `00b_merger_proxy_password_email.eml` | `.eml` | Companion Passcode Email | `CREDENTIAL_ONLY` · Secret redacted |
| `01_voluntary_tender_offer_deadline.eml` | `.eml` | Voluntary Tender Offer (Quantum Dynamics, 16-Jan-2027) | Plain · 1 Event |
| `02_cash_dividend_declaration.eml` | `.eml` | Mandatory Cash Dividend (Novo Nordisk) | Plain · 1 Event |
| `03_rights_issue_subscription.json` | `.json` | Voluntary Rights Issue (Apex Renewables, 17-Jan-2027) | Plain · 1 Event |
| `04_forward_stock_split_3_for_1.eml` | `.eml` | 3-for-1 Forward Stock Split (Titan Tech) | Plain · 1 Event |
| `05_proxy_voting_agm_resolutions.json` | `.json` | Proxy Voting AGM (Atlas Global) | Plain · 1 Event |
| `06_spinoff_distribution_new_isin.eml` | `.eml` | Mandatory Spin-Off (Enterprise / CloudOps) | Plain · 1 Event |
| `07_custodian_reconciliation_break.eml` | `.eml` | Critical $60,000 Reconciliation Break | Plain · HITL Escalation |
| `08_optional_dividend_scrip_cash.json` | `.json` | Optional Cash vs Scrip Dividend (TotalEnergies) | Plain · 1 Event |
| `09_capital_reduction_notice.eml` | `.eml` | Mandatory Capital Reduction (Pacific Mining) | Plain · 1 Event |
| `10_unsolicited_financial_newsletter_spam.txt` | `.txt` | Financial Spam | Plain · Non-CA |
| `11_vault_protected_bond_redemption.eml` | `.eml` + `.pdf` | Early Bond Redemption (Meridian Industrial) | Encrypted PDF · Unlocked via `vault:bny-mellon-master` |
| `12_multi_event_custodian_digest.eml` | `.eml` | Daily Digest (Tender + Cash Div + Optional Scrip) | Multi-Event · Split into 3 independent events |
| `13_locked_attachment_missing_password.eml` | `.eml` + `.zip` | Restructuring Schedule Archive | Encrypted ZIP · `PENDING_PASSWORD` HITL hold |

---

## Quickstart

### 1. Install Dependencies
```bash
pip install -r requirements.txt
```

### 2. Generate Datasets & Sync Mobile App Dataset
```bash
python -m src.dataset_generator --dataset all
python -m src.export_mobile_dataset
```

### 3. Launch the Streamlit Dashboard (Light Minimalist Default)
```bash
python -m streamlit run app.py
```
*(Or double-click [run_app.bat](file:///c:/Repo/jev-ai-emails-flow/run_app.bat))*

Open `http://localhost:8501`.

### 4. Build Mobile Web & Android Binaries
```bash
build_android.bat
```
Outputs `releases/jev-ai-flow-v1.0.6-debug.apk` and `releases/jev-ai-flow-v1.0.6-release.aab`.

---

## Running Automated Tests

```bash
python -m pytest tests/ -v
```
*(Or double-click [run_tests.bat](file:///c:/Repo/jev-ai-emails-flow/run_tests.bat))*
