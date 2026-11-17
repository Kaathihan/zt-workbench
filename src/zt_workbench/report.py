"""Executive summary report generation in Markdown and HTML formats."""

from __future__ import annotations

import html
from typing import Any


def generate_markdown_report(
    run: dict[str, Any],
    audit_entries: list[dict[str, Any]],
    verification: dict[str, Any],
) -> str:
    """Render an executive summary and audit sign-off report in Markdown."""
    integrity_label = "VERIFIED" if verification.get("valid") else "TAMPERED / INVALID"
    lines: list[str] = [
        f"# Executive Sign-Off Report: {run['id']}",
        "",
        f"- **Playbook:** {run['playbook_title']} (`{run['playbook_id']}`)",
        f"- **Target:** `{run['target']}`",
        f"- **Ticket Reference:** {run['ticket_ref'] or 'N/A'}",
        f"- **Initiated By:** {run['initiated_by']}",
        f"- **Run Status:** `{run['status']}`",
        f"- **Created At:** {run['created_at']}",
        f"- **Completed At:** {run['completed_at'] or 'In Progress'}",
        f"- **Audit Chain Integrity:** **{integrity_label}** ({verification.get('checked_entries', 0)}/{verification.get('total_entries', 0)} entries verified)",
        "",
        "## Human-in-the-Loop Approval Sign-Offs",
        "",
        "| Step | Approver | Reason | Approved At |",
        "| --- | --- | --- | --- |",
    ]

    gated_steps = [s for s in run.get("steps", []) if s.get("requires_approval")]
    if gated_steps:
        for step in gated_steps:
            approver = step.get("approved_by") or "Pending"
            reason = (step.get("approval_reason") or "Awaiting sign-off").replace("|", "\\|")
            approved_at = step.get("approved_at") or "—"
            lines.append(f"| {step['title']} | {approver} | {reason} | {approved_at} |")
    else:
        lines.append("| None | — | No approval gates in playbook | — |")

    lines.extend(
        [
            "",
            "## Step-by-Step Execution Checklist",
            "",
            "| # | Step | Status | Operator | Notes | Completed At |",
            "| --- | --- | --- | --- | --- | --- |",
        ]
    )

    for step in run.get("steps", []):
        notes = (step.get("notes") or "—").replace("|", "\\|")
        operator = step.get("operator") or "—"
        completed_at = step.get("completed_at") or "—"
        gate_tag = " [GATE]" if step.get("requires_approval") else ""
        lines.append(
            f"| {step['step_index'] + 1} | {step['title']}{gate_tag} | `{step['status']}` | {operator} | {notes} | {completed_at} |"
        )

    lines.extend(
        [
            "",
            "## Immutable Audit Trail",
            "",
            "| Seq | Timestamp | Actor | Action | Step | Entry Hash (SHA-256) |",
            "| --- | --- | --- | --- | --- | --- |",
        ]
    )
    for entry in audit_entries:
        step_id = entry.get("step_id") or "—"
        lines.append(
            f"| {entry['seq']} | {entry['timestamp']} | {entry['actor']} | `{entry['action']}` | {step_id} | `{entry['entry_hash'][:16]}...` |"
        )

    lines.append("")
    return "\n".join(lines)


def generate_html_report(
    run: dict[str, Any],
    audit_entries: list[dict[str, Any]],
    verification: dict[str, Any],
) -> str:
    """Render a self-contained HTML executive summary report."""
    esc = html.escape
    is_valid = bool(verification.get("valid"))
    integrity_badge = (
        '<span class="badge badge-ok">VERIFIED</span>'
        if is_valid
        else '<span class="badge badge-danger">TAMPERED / INVALID</span>'
    )

    approval_rows = []
    for step in run.get("steps", []):
        if step.get("requires_approval"):
            approval_rows.append(
                f"<tr><td>{esc(step['title'])}</td>"
                f"<td>{esc(step.get('approved_by') or 'Pending')}</td>"
                f"<td>{esc(step.get('approval_reason') or 'Awaiting sign-off')}</td>"
                f"<td>{esc(step.get('approved_at') or '—')}</td></tr>"
            )
    if not approval_rows:
        approval_rows.append('<tr><td colspan="4">No approval gates in playbook.</td></tr>')

    step_rows = []
    for step in run.get("steps", []):
        gate = ' <span class="tag">GATE</span>' if step.get("requires_approval") else ""
        step_rows.append(
            f"<tr><td>{step['step_index'] + 1}</td>"
            f"<td>{esc(step['title'])}{gate}</td>"
            f"<td><code>{esc(step['status'])}</code></td>"
            f"<td>{esc(step.get('operator') or '—')}</td>"
            f"<td>{esc(step.get('notes') or '—')}</td>"
            f"<td>{esc(step.get('completed_at') or '—')}</td></tr>"
        )

    audit_rows = []
    for entry in audit_entries:
        audit_rows.append(
            f"<tr><td>{entry['seq']}</td>"
            f"<td>{esc(entry['timestamp'])}</td>"
            f"<td>{esc(entry['actor'])}</td>"
            f"<td><code>{esc(entry['action'])}</code></td>"
            f"<td>{esc(entry.get('step_id') or '—')}</td>"
            f"<td><code>{esc(entry['entry_hash'][:20])}...</code></td></tr>"
        )

    return f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="utf-8" />
  <title>Executive Sign-Off Report - {esc(run['id'])}</title>
  <style>
    body {{ font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif; background: #0b111a; color: #e2e8f0; margin: 2rem auto; max-width: 980px; padding: 0 1.25rem; line-height: 1.5; }}
    h1, h2 {{ color: #f8fafc; border-bottom: 1px solid #1e293b; padding-bottom: 0.4rem; }}
    .meta {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(220px, 1fr)); gap: 0.75rem; background: #111827; border: 1px solid #1e293b; border-radius: 8px; padding: 1rem; margin-bottom: 1.5rem; }}
    .meta div strong {{ display: block; font-size: 0.75rem; text-transform: uppercase; color: #94a3b8; }}
    table {{ width: 100%; border-collapse: collapse; margin-bottom: 1.75rem; background: #111827; border: 1px solid #1e293b; }}
    th, td {{ text-align: left; padding: 0.6rem 0.75rem; border-bottom: 1px solid #1e293b; font-size: 0.9rem; }}
    th {{ background: #0f172a; color: #94a3b8; font-size: 0.78rem; text-transform: uppercase; }}
    code {{ background: #1e293b; padding: 0.12rem 0.35rem; border-radius: 4px; font-size: 0.85em; }}
    .badge {{ padding: 0.2rem 0.55rem; border-radius: 999px; font-weight: 600; font-size: 0.8rem; }}
    .badge-ok {{ background: #064e3b; color: #6ee7b7; }}
    .badge-danger {{ background: #7f1d1d; color: #fca5a5; }}
    .tag {{ background: #78350f; color: #fcd34d; font-size: 0.7rem; padding: 0.1rem 0.35rem; border-radius: 4px; margin-left: 0.35rem; }}
  </style>
</head>
<body>
  <h1>Zero-Trust Executive Sign-Off Report: {esc(run['id'])}</h1>
  <div class="meta">
    <div><strong>Playbook</strong>{esc(run['playbook_title'])}</div>
    <div><strong>Target</strong><code>{esc(run['target'])}</code></div>
    <div><strong>Ticket Reference</strong>{esc(run['ticket_ref'] or 'N/A')}</div>
    <div><strong>Initiated By</strong>{esc(run['initiated_by'])}</div>
    <div><strong>Run Status</strong><code>{esc(run['status'])}</code></div>
    <div><strong>Audit Integrity</strong>{integrity_badge}</div>
    <div><strong>Created At</strong>{esc(run['created_at'])}</div>
    <div><strong>Completed At</strong>{esc(run['completed_at'] or 'In Progress')}</div>
  </div>

  <h2>Human-in-the-Loop Approval Sign-Offs</h2>
  <table>
    <thead><tr><th>Step</th><th>Approver</th><th>Reason</th><th>Approved At</th></tr></thead>
    <tbody>{''.join(approval_rows)}</tbody>
  </table>

  <h2>Step-by-Step Execution Checklist</h2>
  <table>
    <thead><tr><th>#</th><th>Step</th><th>Status</th><th>Operator</th><th>Notes</th><th>Completed At</th></tr></thead>
    <tbody>{''.join(step_rows)}</tbody>
  </table>

  <h2>Immutable Audit Trail</h2>
  <table>
    <thead><tr><th>Seq</th><th>Timestamp</th><th>Actor</th><th>Action</th><th>Step</th><th>Entry Hash</th></tr></thead>
    <tbody>{''.join(audit_rows)}</tbody>
  </table>
</body>
</html>
"""
