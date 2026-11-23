"""Tests for HTTP API, static UI serving, CLI, and executive report exports."""

from __future__ import annotations

import json
import threading
import urllib.error
import urllib.request
from typing import Any

import pytest

from zt_workbench.cli import main as cli_main
from zt_workbench.fixtures import seed_demo_data
from zt_workbench.server import create_server
from zt_workbench.store import WorkbenchStore


def _http_json(
    url: str,
    *,
    method: str = "GET",
    body: dict[str, Any] | None = None,
) -> tuple[int, dict[str, Any]]:
    data = json.dumps(body).encode("utf-8") if body is not None else None
    headers = {"Content-Type": "application/json"} if body is not None else {}
    req = urllib.request.Request(url, data=data, headers=headers, method=method)
    try:
        with urllib.request.urlopen(req, timeout=5) as resp:
            return resp.status, json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as err:
        return err.code, json.loads(err.read().decode("utf-8"))


def _http_text(url: str) -> tuple[int, str, dict[str, str]]:
    with urllib.request.urlopen(url, timeout=5) as resp:
        return resp.status, resp.read().decode("utf-8"), dict(resp.headers.items())


@pytest.fixture()
def live_server(tmp_path):
    db_path = tmp_path / "api.db"
    server = create_server("127.0.0.1", 0, db_path)
    host, port = server.server_address[:2]
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield f"http://{host}:{port}", db_path
    finally:
        server.shutdown()
        server.server_close()


def test_http_api_workflow_and_exports(live_server) -> None:
    base_url, _ = live_server

    # Static assets
    status, html_body, _ = _http_text(f"{base_url}/")
    assert status == 200
    assert "zt-workbench" in html_body

    status, css_body, _ = _http_text(f"{base_url}/styles.css")
    assert status == 200
    assert "--bg:" in css_body

    # Health & playbooks
    status, health = _http_json(f"{base_url}/api/health")
    assert status == 200
    assert health["status"] == "ok"
    assert health["audit_valid"] is True

    status, pb_resp = _http_json(f"{base_url}/api/playbooks")
    assert status == 200
    assert len(pb_resp["playbooks"]) == 3

    # Create run
    status, created = _http_json(
        f"{base_url}/api/runs",
        method="POST",
        body={
            "playbook_id": "zero_trust_offboarding",
            "target": "contractor@example.org",
            "initiated_by": "it-ops@example.org",
            "ticket_ref": "HR-9001",
        },
    )
    assert status == 201
    run_id = created["run"]["id"]

    # Step 1: standard
    status, resp = _http_json(
        f"{base_url}/api/runs/{run_id}/steps/freeze_identity_account/execute",
        method="POST",
        body={"operator": "it-ops@example.org", "notes": "Disabled IdP user"},
    )
    assert status == 200
    assert resp["run"]["status"] == "in_progress"

    # Step 2: destructive -> pauses at approval gate
    status, resp = _http_json(
        f"{base_url}/api/runs/{run_id}/steps/revoke_all_sessions/execute",
        method="POST",
        body={"operator": "it-ops@example.org"},
    )
    assert status == 200
    assert resp["run"]["status"] == "awaiting_approval"

    # Re-executing without approval returns 409
    status, err = _http_json(
        f"{base_url}/api/runs/{run_id}/steps/revoke_all_sessions/execute",
        method="POST",
        body={"operator": "it-ops@example.org"},
    )
    assert status == 409
    assert err["code"] == "approval_required"

    # Approve with reason
    status, resp = _http_json(
        f"{base_url}/api/runs/{run_id}/steps/revoke_all_sessions/approve",
        method="POST",
        body={
            "operator": "secops-lead@example.org",
            "reason": "HR-9001 verified",
        },
    )
    assert status == 200
    assert resp["run"]["status"] == "in_progress"

    # Verify audit chain via API
    status, verify = _http_json(f"{base_url}/api/audit/verify")
    assert status == 200
    assert verify["valid"] is True
    assert verify["total_entries"] == 4

    # Export Markdown & HTML
    status, md, md_headers = _http_text(f"{base_url}/api/runs/{run_id}/export?format=md")
    assert status == 200
    assert f"# Executive Sign-Off Report: {run_id}" in md
    assert "HR-9001 verified" in md
    assert "attachment" in md_headers.get("Content-Disposition", "")

    status, report_html, html_headers = _http_text(
        f"{base_url}/api/runs/{run_id}/export?format=html"
    )
    assert status == 200
    assert "Zero-Trust Executive Sign-Off Report" in report_html
    assert "secops-lead@example.org" in report_html
    assert "attachment" in html_headers.get("Content-Disposition", "")


def test_demo_seeding_idempotent_and_cli(tmp_path, capsys) -> None:
    db_path = tmp_path / "cli.db"
    assert cli_main(["init-demo", "--db", str(db_path)]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["total_runs"] == 3
    assert out["audit_verification"]["valid"] is True

    # Re-seeding is idempotent
    store = WorkbenchStore(db_path)
    second = seed_demo_data(store)
    assert second["created_runs"] == []
    assert second["total_runs"] == 3

    assert cli_main(["verify-audit", "--db", str(db_path)]) == 0
    verify_out = json.loads(capsys.readouterr().out)
    assert verify_out["valid"] is True

    report_file = tmp_path / "offboarding.md"
    assert (
        cli_main(
            [
                "export-report",
                "--run-id",
                "OFF-2026-014",
                "--format",
                "md",
                "--output",
                str(report_file),
                "--db",
                str(db_path),
            ]
        )
        == 0
    )
    assert "jordan.vance@acme-corp.example" in report_file.read_text(encoding="utf-8")


def test_security_headers(live_server) -> None:
    base_url, _ = live_server
    expected_csp = (
        "default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; "
        "img-src 'self' data:; object-src 'none'; base-uri 'self'; frame-ancestors 'none'"
    )

    for path in ["/", "/api/health"]:
        with urllib.request.urlopen(f"{base_url}{path}", timeout=5) as resp:
            headers = {k.lower(): v for k, v in resp.headers.items()}
            assert headers.get("content-security-policy") == expected_csp
            assert headers.get("x-content-type-options") == "nosniff"
            assert headers.get("x-frame-options") == "DENY"
            assert headers.get("referrer-policy") == "no-referrer"
