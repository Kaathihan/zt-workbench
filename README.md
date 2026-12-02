# zt-workbench

[![CI](https://github.com/Kaathihan/zt-workbench/actions/workflows/ci.yml/badge.svg)](https://github.com/Kaathihan/zt-workbench/actions/workflows/ci.yml)
[![CodeQL](https://github.com/Kaathihan/zt-workbench/actions/workflows/codeql.yml/badge.svg)](https://github.com/Kaathihan/zt-workbench/actions/workflows/codeql.yml)

Local web workbench and CLI for running incident triage, employee offboarding, and DNS cutover playbooks with human-in-the-loop approval gates. Every workflow action, approval, and rejection is written to a SHA-256 hash-chained SQLite audit log, with zero third-party runtime dependencies on Python 3.11+.

![zt-workbench UI](assets/ui-preview.png)

## What it covers

- Guided checklists for Incident Triage & Containment, Zero-Trust Employee Offboarding, and Domain & DNS Cutover Pre-Checks.
- Approval gates that pause destructive actions (`revoke_all_sessions`, `rotate_privileged_secrets`, `wipe_device`, `flip_mx_records`) at `awaiting_approval` until an operator records sign-off and justification.
- Append-only SQLite audit log chained with SHA-256 (`prev_hash` -> `entry_hash`), verifiable via `zt-workbench verify-audit` or `GET /api/audit/verify`.
- Downloadable Markdown and HTML sign-off reports with checklist status, approvals, and audit hashes.

## Setup

Requires Python 3.11 or newer.

```bash
# macOS / Linux
git clone https://github.com/Kaathihan/zt-workbench.git && cd zt-workbench
python3 -m venv .venv
.venv/bin/pip install -e .
```

```powershell
# Windows (PowerShell)
git clone https://github.com/Kaathihan/zt-workbench.git; cd zt-workbench
python -m venv .venv
.venv\Scripts\pip install -e .
```

## Usage

Initialize demo runs, verify the audit chain, and start the server on `http://127.0.0.1:8095`:

```bash
.venv/bin/zt-workbench init-demo --db workbench.db
.venv/bin/zt-workbench verify-audit --db workbench.db
.venv/bin/zt-workbench serve --host 127.0.0.1 --port 8095 --db workbench.db
```

CLI subcommands:

- `zt-workbench init-demo [--db workbench.db]` (seed demo runs, idempotent)
- `zt-workbench serve [--host 127.0.0.1] [--port 8095] [--db workbench.db]`
- `zt-workbench verify-audit [--db workbench.db]` (exits non-zero if tampering is detected)
- `zt-workbench export-report --run-id <id> [--format md|html] [--output <path>] [--db workbench.db]`

Runnable examples: [examples/demo.sh](examples/demo.sh), [examples/demo.ps1](examples/demo.ps1), and [examples/sample-report.md](examples/sample-report.md).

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

## Tests

```bash
.venv/bin/pip install -e ".[dev]"
.venv/bin/pytest -v
```

Currently 10 tests pass (`pytest -q`).

## Security

See [SECURITY.md](SECURITY.md) for the threat model, security controls, known limits, and vulnerability reporting.
