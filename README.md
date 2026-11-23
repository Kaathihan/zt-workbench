# zt-workbench

**Zero-Trust Incident & Offboarding Workbench** — a guided, auditable, zero-dependency web application for IT administrators and MSP engineers to execute incident triage, employee offboarding, and DNS cutover playbooks with human-in-the-loop approval gates and tamper-evident SQLite audit logs.

## Key Capabilities

- **Guided Playbooks**: Step-by-step checklists for **Incident Triage & Containment**, **Zero-Trust Employee Offboarding**, and **Domain & DNS Cutover Pre-Checks**.
- **Human-in-the-Loop Approval Gates**: Destructive actions (`revoke_all_sessions`, `rotate_privileged_secrets`, `wipe_device`, `flip_mx_records`) pause execution (`awaiting_approval`) until an operator provides explicit sign-off and justification.
- **Tamper-Evident Audit Log**: Every workflow creation, step execution, approval, and rejection is appended to SQLite with a SHA-256 hash chain (`prev_hash` -> `entry_hash`), verifiable via `zt-workbench verify-audit` or `GET /api/audit/verify`.
- **Executive Summary Export**: One-click downloadable **Markdown** and **HTML** sign-off reports including approval records, checklist status, and audit hashes.
- **Zero External Runtime Dependencies**: Built entirely on the Python 3.11+ standard library (`http.server.ThreadingHTTPServer`, `sqlite3`, `hashlib`, `json`, `argparse`) with an offline-capable dark-mode UI.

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

## Quickstart

```bash
python3 -m venv .venv
.venv/bin/pip install -e ".[dev]"

# Initialize demo incident, offboarding, and DNS cutover runs
.venv/bin/zt-workbench init-demo --db workbench.db

# Verify SHA-256 audit log integrity
.venv/bin/zt-workbench verify-audit --db workbench.db

# Start the local web workbench
.venv/bin/zt-workbench serve --host 127.0.0.1 --port 8095 --db workbench.db
```

Open `http://127.0.0.1:8095` in your browser.

## CLI Reference

- `zt-workbench init-demo [--db workbench.db]` — Seed realistic demo runs (idempotent).
- `zt-workbench serve [--host 127.0.0.1] [--port 8095] [--db workbench.db]` — Run the local HTTP server.
- `zt-workbench verify-audit [--db workbench.db]` — Verify the full SHA-256 audit hash chain (exits non-zero on tamper detection).
- `zt-workbench export-report --run-id <id> [--format md|html] [--output <path>] [--db workbench.db]` — Export an executive sign-off report.

## Development & Testing

```bash
.venv/bin/pytest -v
```

## Security

See [SECURITY.md](SECURITY.md) for the threat model, security controls, known limits, and private vulnerability reporting.
