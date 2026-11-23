# Security Policy — zt-workbench

## What needs protecting

`zt-workbench` is a Zero-Trust incident triage, employee offboarding, and DNS cutover workbench with human-in-the-loop approval gates and a SHA-256 hash-chained SQLite audit log.

- **Assets at risk:** Integrity of the tamper-evident audit log (`prev_hash` -> `entry_hash`), destructive playbook approval gates (`revoke_all_sessions`, `rotate_privileged_secrets`, `wipe_device`, `flip_mx_records`), and executive sign-off reports.
- **Threat actors & vectors:** Bypassing approval gates via direct API calls; retroactive tampering with SQLite audit rows; XSS in the web UI or exported HTML sign-off reports; CSRF triggering playbook approvals if exposed beyond localhost.

## Security controls

| Control | How it works | Framework mapping |
|---|---|---|
| Human-in-the-loop approval gates (`workflows.py`) | Pauses destructive steps in `awaiting_approval` until explicit operator sign-off and justification are recorded. | OWASP A01 (Broken Access Control) |
| SHA-256 hash-chained audit log (`store.py`) | Links every workflow event via `prev_hash` -> `entry_hash` and provides `verify-audit` / `GET /api/audit/verify` to detect tampering. | OWASP A08, A09 (Audit Integrity) |
| Parameterized SQLite queries & escaped HTML reports (`store.py`, `report.py`) | Prevents SQL injection and escapes operator/playbook strings in exported HTML reports. | OWASP A03 (Injection / XSS) |
| Zero external runtime dependencies | Python 3.11+ standard library only. | OWASP A06, SLSA |
| CI/CD & supply-chain hardening | SHA-pinned GitHub Actions, `permissions: {}` default-deny, `persist-credentials: false`, CodeQL (`security-extended`), and Dependabot 7-day cooldown. | SLSA, OWASP A05 / A06 |

## Secrets & credentials handling

Do not store plaintext passwords, recovery keys, or API tokens in playbook justifications or audit notes. Bind the web UI to `127.0.0.1` or place it behind an authenticating reverse proxy.

## Known limits

- No built-in multi-user authentication; operator identity in local mode is self-asserted unless fronted by an authenticating proxy.
- The SHA-256 hash chain detects tampering of existing rows, but an attacker with full filesystem access could recompute the entire chain unless hashes are anchored externally.
- SQLite database is unencrypted at rest.

## Reporting a vulnerability

Please report security vulnerabilities privately via GitHub Security Advisories rather than opening a public issue:

- **Private advisory:** https://github.com/Kaathihan/zt-workbench/security/advisories/new
