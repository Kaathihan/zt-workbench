"""Tests for SHA-256 hash-chained audit log integrity and tamper detection."""

from __future__ import annotations

import sqlite3

from zt_workbench.store import GENESIS_HASH, WorkbenchStore


def test_audit_chain_links_and_verifies(tmp_path) -> None:
    db_path = tmp_path / "audit.db"
    store = WorkbenchStore(db_path)
    run = store.create_run(
        playbook_id="incident_triage",
        target="host-01",
        initiated_by="soc@example.org",
    )
    store.execute_step(
        run_id=run["id"],
        step_id="verify_alert_scope",
        operator="soc@example.org",
        notes="Confirmed phishing payload",
    )
    store.execute_step(
        run_id=run["id"],
        step_id="isolate_endpoint_network",
        operator="soc@example.org",
    )

    entries = store.list_audit_logs(run_id=run["id"])
    assert len(entries) == 3
    assert entries[0]["prev_hash"] == GENESIS_HASH
    assert entries[1]["prev_hash"] == entries[0]["entry_hash"]
    assert entries[2]["prev_hash"] == entries[1]["entry_hash"]

    verification = store.verify_audit_chain()
    assert verification["valid"] is True
    assert verification["total_entries"] == 3
    assert verification["checked_entries"] == 3


def test_tamper_detection_catches_modified_record(tmp_path) -> None:
    db_path = tmp_path / "tamper.db"
    store = WorkbenchStore(db_path)
    run = store.create_run(
        playbook_id="incident_triage",
        target="host-02",
        initiated_by="soc@example.org",
    )
    store.execute_step(
        run_id=run["id"],
        step_id="verify_alert_scope",
        operator="soc@example.org",
    )

    # Directly tamper with SQLite row outside store API
    with sqlite3.connect(str(db_path)) as conn:
        conn.execute(
            "UPDATE audit_log SET actor = 'attacker@evil.example' WHERE seq = 2"
        )
        conn.commit()

    verification = store.verify_audit_chain()
    assert verification["valid"] is False
    assert verification["broken_at_seq"] == 2
    assert "mismatch" in verification["reason"].lower()


def test_tamper_detection_catches_deleted_entry(tmp_path) -> None:
    db_path = tmp_path / "delete_tamper.db"
    store = WorkbenchStore(db_path)
    run = store.create_run(
        playbook_id="incident_triage",
        target="host-03",
        initiated_by="soc@example.org",
    )
    store.execute_step(
        run_id=run["id"],
        step_id="verify_alert_scope",
        operator="soc@example.org",
    )

    with sqlite3.connect(str(db_path)) as conn:
        conn.execute("DELETE FROM audit_log WHERE seq = 1")
        conn.commit()

    verification = store.verify_audit_chain()
    assert verification["valid"] is False
    assert verification["broken_at_seq"] == 2
