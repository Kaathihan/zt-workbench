"""Demo fixture seeding for zt-workbench."""

from __future__ import annotations

from typing import Any

from zt_workbench.store import WorkbenchStore


def seed_demo_data(store: WorkbenchStore) -> dict[str, Any]:
    """Seed realistic Incident Triage, Offboarding, and DNS Cutover runs.

    Idempotent: if demo runs already exist, returns summary without duplicating.
    """
    existing = {run["id"] for run in store.list_runs()}
    created: list[str] = []

    if "OFF-2026-014" not in existing:
        store.create_run(
            run_id="OFF-2026-014",
            playbook_id="zero_trust_offboarding",
            target="jordan.vance@acme-corp.example",
            initiated_by="alex.mercer@acme-corp.example",
            ticket_ref="HR-4821",
        )
        store.execute_step(
            run_id="OFF-2026-014",
            step_id="freeze_identity_account",
            operator="alex.mercer@acme-corp.example",
            notes="Okta account suspended and AD sign-in blocked.",
        )
        store.execute_step(
            run_id="OFF-2026-014",
            step_id="revoke_all_sessions",
            operator="alex.mercer@acme-corp.example",
            notes="Requesting session revocation sign-off.",
        )
        store.approve_step(
            run_id="OFF-2026-014",
            step_id="revoke_all_sessions",
            operator="secops-lead@acme-corp.example",
            reason="Verified HR termination ticket HR-4821; approved immediate token revocation.",
        )
        store.execute_step(
            run_id="OFF-2026-014",
            step_id="transfer_owned_assets",
            operator="alex.mercer@acme-corp.example",
            notes="Drive and GitHub org ownership transferred to engineering manager.",
        )
        store.execute_step(
            run_id="OFF-2026-014",
            step_id="wipe_device",
            operator="alex.mercer@acme-corp.example",
            notes="Requesting MDM wipe for MBP-ENG-118.",
        )
        store.approve_step(
            run_id="OFF-2026-014",
            step_id="wipe_device",
            operator="secops-lead@acme-corp.example",
            reason="Device serial MBP-ENG-118 confirmed unreturned; remote wipe authorized.",
        )
        store.execute_step(
            run_id="OFF-2026-014",
            step_id="deprovision_licenses_groups",
            operator="alex.mercer@acme-corp.example",
            notes="Removed 14 SaaS seats and YubiKey serial 29184021.",
        )
        store.execute_step(
            run_id="OFF-2026-014",
            step_id="finalize_offboarding_audit",
            operator="alex.mercer@acme-corp.example",
            notes="Zero active sessions confirmed across IdP and VPN.",
        )
        created.append("OFF-2026-014")

    if "INC-2026-089" not in existing:
        store.create_run(
            run_id="INC-2026-089",
            playbook_id="incident_triage",
            target="wkst-fin-019 (m.chen@acme-corp.example)",
            initiated_by="soc-oncall@acme-corp.example",
            ticket_ref="SEC-1904",
        )
        store.execute_step(
            run_id="INC-2026-089",
            step_id="verify_alert_scope",
            operator="soc-oncall@acme-corp.example",
            notes="Impossible-travel OAuth grant detected from ASN 20473.",
        )
        store.execute_step(
            run_id="INC-2026-089",
            step_id="isolate_endpoint_network",
            operator="soc-oncall@acme-corp.example",
            notes="EDR network containment applied to wkst-fin-019.",
        )
        store.execute_step(
            run_id="INC-2026-089",
            step_id="revoke_all_sessions",
            operator="soc-oncall@acme-corp.example",
            notes="Awaiting SecOps lead sign-off before terminating active finance ERP tokens.",
        )
        created.append("INC-2026-089")

    if "CHG-2026-041" not in existing:
        store.create_run(
            run_id="CHG-2026-041",
            playbook_id="dns_cutover",
            target="mail.acme-corp.example",
            initiated_by="netops@acme-corp.example",
            ticket_ref="CAB-772",
        )
        store.execute_step(
            run_id="CHG-2026-041",
            step_id="snapshot_current_zone",
            operator="netops@acme-corp.example",
            notes="Zone snapshot saved to gitops-dns/snapshots/2026-12-01.zone.",
        )
        created.append("CHG-2026-041")

    return {
        "created_runs": created,
        "total_runs": len(store.list_runs()),
        "audit_verification": store.verify_audit_chain(),
    }
