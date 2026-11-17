"""Tests for workflow playbooks, state machine transitions, and approval gates."""

from __future__ import annotations

import pytest

from zt_workbench.store import ValidationError, WorkbenchStore
from zt_workbench.workflows import (
    ApprovalRequiredError,
    InvalidStateTransitionError,
    RUN_STATUS_ABORTED,
    RUN_STATUS_AWAITING_APPROVAL,
    RUN_STATUS_COMPLETED,
    RUN_STATUS_IN_PROGRESS,
    STEP_STATUS_AWAITING_APPROVAL,
    STEP_STATUS_COMPLETED,
    STEP_STATUS_FAILED,
    UnknownPlaybookError,
    list_playbooks,
)


def test_list_playbooks_contains_required_workflows() -> None:
    playbooks = list_playbooks()
    ids = {pb["playbook_id"] for pb in playbooks}
    assert ids == {"incident_triage", "zero_trust_offboarding", "dns_cutover"}


def test_unknown_playbook_raises(tmp_path) -> None:
    store = WorkbenchStore(tmp_path / "test.db")
    with pytest.raises(UnknownPlaybookError):
        store.create_run(
            playbook_id="nonexistent",
            target="user@example.com",
            initiated_by="admin@example.com",
        )


def test_sequential_execution_and_approval_gate_flow(tmp_path) -> None:
    store = WorkbenchStore(tmp_path / "test.db")
    run = store.create_run(
        playbook_id="dns_cutover",
        target="mail.example.org",
        initiated_by="netops@example.org",
        ticket_ref="CAB-101",
    )
    assert run["status"] == RUN_STATUS_IN_PROGRESS

    # Cannot skip ahead to step 2 before step 1
    with pytest.raises(InvalidStateTransitionError):
        store.execute_step(
            run_id=run["id"],
            step_id="lower_ttl_precheck",
            operator="netops@example.org",
        )

    # Complete pre-checks in order
    for step_id in ("snapshot_current_zone", "lower_ttl_precheck", "validate_spf_dkim_dmarc"):
        run = store.execute_step(
            run_id=run["id"],
            step_id=step_id,
            operator="netops@example.org",
            notes=f"Completed {step_id}",
        )
        assert run["status"] == RUN_STATUS_IN_PROGRESS

    # Destructive step pauses at approval gate
    run = store.execute_step(
        run_id=run["id"],
        step_id="flip_mx_records",
        operator="netops@example.org",
        notes="Ready to flip MX",
    )
    assert run["status"] == RUN_STATUS_AWAITING_APPROVAL
    mx_step = next(s for s in run["steps"] if s["step_id"] == "flip_mx_records")
    assert mx_step["status"] == STEP_STATUS_AWAITING_APPROVAL

    # Cannot bypass approval gate via execute_step
    with pytest.raises(ApprovalRequiredError):
        store.execute_step(
            run_id=run["id"],
            step_id="flip_mx_records",
            operator="netops@example.org",
        )

    # Approval requires reason
    with pytest.raises(ValidationError):
        store.approve_step(
            run_id=run["id"],
            step_id="flip_mx_records",
            operator="lead@example.org",
            reason="   ",
        )

    # Explicit sign-off completes the gated step
    run = store.approve_step(
        run_id=run["id"],
        step_id="flip_mx_records",
        operator="lead@example.org",
        reason="CAB-101 change window active; pre-checks green.",
    )
    assert run["status"] == RUN_STATUS_IN_PROGRESS
    mx_step = next(s for s in run["steps"] if s["step_id"] == "flip_mx_records")
    assert mx_step["status"] == STEP_STATUS_COMPLETED
    assert mx_step["approved_by"] == "lead@example.org"

    # Finish remaining steps
    run = store.execute_step(
        run_id=run["id"],
        step_id="verify_propagation_tls",
        operator="netops@example.org",
    )
    run = store.execute_step(
        run_id=run["id"],
        step_id="restore_standard_ttl",
        operator="netops@example.org",
    )
    assert run["status"] == RUN_STATUS_COMPLETED
    assert run["completed_at"] is not None

    # Terminal state blocks further mutations
    with pytest.raises(InvalidStateTransitionError):
        store.execute_step(
            run_id=run["id"],
            step_id="restore_standard_ttl",
            operator="netops@example.org",
        )


def test_reject_approval_gate_aborts_run(tmp_path) -> None:
    store = WorkbenchStore(tmp_path / "test.db")
    run = store.create_run(
        playbook_id="zero_trust_offboarding",
        target="departing@example.org",
        initiated_by="it@example.org",
    )
    store.execute_step(
        run_id=run["id"],
        step_id="freeze_identity_account",
        operator="it@example.org",
    )
    store.execute_step(
        run_id=run["id"],
        step_id="revoke_all_sessions",
        operator="it@example.org",
    )
    aborted = store.reject_step(
        run_id=run["id"],
        step_id="revoke_all_sessions",
        operator="secops@example.org",
        reason="Wrong user target specified in ticket.",
    )
    assert aborted["status"] == RUN_STATUS_ABORTED
    step = next(s for s in aborted["steps"] if s["step_id"] == "revoke_all_sessions")
    assert step["status"] == STEP_STATUS_FAILED
    assert step["approval_reason"] == "Wrong user target specified in ticket."
