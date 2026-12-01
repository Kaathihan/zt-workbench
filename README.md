# zt-workbench

[![CI](https://github.com/Kaathihan/zt-workbench/actions/workflows/ci.yml/badge.svg)](https://github.com/Kaathihan/zt-workbench/actions/workflows/ci.yml)
[![CodeQL](https://github.com/Kaathihan/zt-workbench/actions/workflows/codeql.yml/badge.svg)](https://github.com/Kaathihan/zt-workbench/actions/workflows/codeql.yml)

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="assets/hero-dark.svg">
  <img alt="zt-workbench preview" src="assets/hero-light.svg" width="100%">
</picture>

**Zero-Trust Incident & Offboarding Workbench** — a guided, auditable, zero-dependency web application for IT administrators and MSP engineers to execute incident triage, employee offboarding, and DNS cutover playbooks with human-in-the-loop approval gates and tamper-evident SQLite audit logs.

## Why It Exists

High-stakes operational workflows—such as revoking compromised sessions during an active incident, offboarding privileged employees, or flipping production MX records—fail most often due to skipped steps, unapproved destructive actions, or missing audit trails. **zt-workbench** enforces deterministic playbook execution with explicit human-in-the-loop approval gates and a cryptographically chained SHA-256 audit log that can be independently verified and exported for compliance sign-off.

## Key Capabilities

- **Guided Playbooks**: Step-by-step checklists for **Incident Triage & Containment**, **Zero-Trust Employee Offboarding**, and **Domain & DNS Cutover Pre-Checks**.
- **Human-in-the-Loop Approval Gates**: Destructive actions (`revoke_all_sessions`, `rotate_privileged_secrets`, `wipe_device`, `flip_mx_records`) pause execution (`awaiting_approval`) until an operator provides explicit sign-off and justification.
- **Tamper-Evident Audit Log**: Every workflow creation, step execution, approval, and rejection is appended to SQLite with a SHA-256 hash chain (`prev_hash` -> `entry_hash`), verifiable via `zt-workbench verify-audit` or `GET /api/audit/verify`.
- **Executive Summary Export**: One-click downloadable **Markdown** and **HTML** sign-off reports including approval records, checklist status, and audit hashes.
- **Zero External Runtime Dependencies**: Built entirely on the Python 3.11+ standard library (`http.server.ThreadingHTTPServer`, `sqlite3`, `hashlib`, `json`, `argparse`) with an offline-capable dark-mode UI.

## Field Use Cases

1. **Active Account Compromise Containment**
   - **Problem**: During a live phishing or token-theft incident, responders must revoke sessions and rotate credentials quickly without accidentally wiping executive devices or skipping containment steps.
   - **Command**: Start `.venv/bin/zt-workbench serve --host 127.0.0.1 --port 8095 --db workbench.db`, run the **Incident Triage & Containment** playbook (`INC-2026-089`), and verify the chain with `.venv/bin/zt-workbench verify-audit --db workbench.db`.
   - **Outcome**: High-impact steps (`revoke_all_sessions`, `wipe_device`) pause at `awaiting_approval` until a second operator records explicit justification, producing a tamper-evident SHA-256 audit trail.

2. **Privileged Employee Offboarding with Compliance Sign-Off**
   - **Problem**: Auditors ask for proof that every step of an admin offboarding—key rotation, session revocation, and device action—was completed in order and approved.
   - **Command**: Execute the **Zero-Trust Employee Offboarding** playbook and export the sign-off package with `.venv/bin/zt-workbench export-report --run-id OFF-2026-014 --format html --output offboarding-signoff.html --db workbench.db`.
   - **Outcome**: Generates a self-contained HTML/Markdown executive report containing checklist status, operator approvals, and verifiable SHA-256 hash-chain entries.

3. **Guarded Production MX / DNS Cutover**
   - **Problem**: Flipping production MX records before TTLs and SPF/DKIM pre-checks are verified causes silent mail delivery outages.
   - **Command**: Run the **Domain & DNS Cutover Pre-Checks** playbook in `zt-workbench` and gate `flip_mx_records` behind the built-in human-in-the-loop approval step.
   - **Outcome**: `flip_mx_records` cannot execute until pre-checks pass and an operator signs off, with every state transition logged to `workbench.db`.

## Architecture

```mermaid
flowchart LR
    UI["Dark-Mode Web UI<br/>(HTML / CSS / Vanilla JS)"] -->|REST JSON API| HTTP["ThreadingHTTPServer<br/>(server.py)"]
    CLI["CLI<br/>(zt-workbench)"] --> Store
    HTTP --> WF["Playbook State Machine<br/>(workflows.py)"]
    HTTP --> Rep["Executive Report Export<br/>(report.py)"]
    HTTP --> Store["SQLite Store & Hash Chain<br/>(store.py)"]
    WF --> Store
    Store -->|prev_hash -> entry_hash| DB[("workbench.db<br/>runs, run_steps, audit_log")]
```

## Installation

Requires Python 3.11 or newer.

### Linux / macOS

```bash
git clone https://github.com/Kaathihan/zt-workbench.git && cd zt-workbench
python3 -m venv .venv
.venv/bin/pip install -e .
```

### Windows (PowerShell)

```powershell
git clone https://github.com/Kaathihan/zt-workbench.git; cd zt-workbench
python -m venv .venv
.venv\Scripts\pip install -e .
```

## Quickstart & Usage

```bash
# 1. Initialize demo incident, offboarding, and DNS cutover runs
.venv/bin/zt-workbench init-demo --db workbench.db

# 2. Verify SHA-256 audit log integrity
.venv/bin/zt-workbench verify-audit --db workbench.db

# 3. Start the local web workbench
.venv/bin/zt-workbench serve --host 127.0.0.1 --port 8095 --db workbench.db
```

Open `http://127.0.0.1:8095` in your browser.

### Sample CLI Output

```text
$ .venv/bin/zt-workbench init-demo --db workbench.db
{
  "created_runs": [
    "OFF-2026-014",
    "INC-2026-089",
    "CHG-2026-041"
  ],
  "total_runs": 3,
  "audit_verification": {
    "valid": true,
    "total_entries": 16,
    "checked_entries": 16,
    "broken_at_seq": null,
    "reason": "All audit entries verified."
  }
}

$ .venv/bin/zt-workbench verify-audit --db workbench.db
{
  "valid": true,
  "total_entries": 16,
  "checked_entries": 16,
  "broken_at_seq": null,
  "reason": "All audit entries verified."
}
```

### CLI Reference

- `zt-workbench init-demo [--db workbench.db]` — Seed realistic demo runs (idempotent).
- `zt-workbench serve [--host 127.0.0.1] [--port 8095] [--db workbench.db]` — Run the local HTTP server.
- `zt-workbench verify-audit [--db workbench.db]` — Verify the full SHA-256 audit hash chain (exits non-zero on tamper detection).
- `zt-workbench export-report --run-id <id> [--format md|html] [--output <path>] [--db workbench.db]` — Export an executive sign-off report.

## Live UI Screenshot

![zt-workbench UI](assets/ui-preview.png)

## Runnable Examples

- [examples/demo.sh](examples/demo.sh) — Executable bash script to seed demo playbook runs, verify the SHA-256 audit chain, and export a Markdown sign-off report.
- [examples/demo.ps1](examples/demo.ps1) — Windows PowerShell equivalent.
- [examples/sample-report.md](examples/sample-report.md) — Sample executive sign-off report exported from `OFF-2026-014`.

## Testing

Install development dependencies and run the test suite:

```bash
.venv/bin/pip install -e ".[dev]"
.venv/bin/pytest -v
```

## Security

See [SECURITY.md](SECURITY.md) for the threat model, security controls, known limits, and private vulnerability reporting.
