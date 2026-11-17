"""Playbook definitions and workflow state machine for zt-workbench."""

from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import Any


class WorkflowError(Exception):
    """Base error for workflow state machine violations."""


class UnknownPlaybookError(WorkflowError):
    """Raised when an unknown playbook ID is requested."""


class InvalidStateTransitionError(WorkflowError):
    """Raised when a workflow or step transition is not permitted."""


class ApprovalRequiredError(WorkflowError):
    """Raised when a destructive step requires explicit operator sign-off."""


RUN_STATUS_IN_PROGRESS = "in_progress"
RUN_STATUS_AWAITING_APPROVAL = "awaiting_approval"
RUN_STATUS_COMPLETED = "completed"
RUN_STATUS_ABORTED = "aborted"

STEP_STATUS_PENDING = "pending"
STEP_STATUS_AWAITING_APPROVAL = "awaiting_approval"
STEP_STATUS_COMPLETED = "completed"
STEP_STATUS_FAILED = "failed"

TERMINAL_RUN_STATUSES = {RUN_STATUS_COMPLETED, RUN_STATUS_ABORTED}


@dataclass(frozen=True, slots=True)
class StepDefinition:
    """Immutable template for a single playbook step."""

    step_id: str
    title: str
    description: str
    requires_approval: bool = False
    destructive: bool = False
    category: str = "verification"

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True, slots=True)
class PlaybookDefinition:
    """Immutable template for a guided IT/SecOps playbook."""

    playbook_id: str
    title: str
    summary: str
    category: str
    steps: tuple[StepDefinition, ...]

    def to_dict(self) -> dict[str, Any]:
        return {
            "playbook_id": self.playbook_id,
            "title": self.title,
            "summary": self.summary,
            "category": self.category,
            "steps": [step.to_dict() for step in self.steps],
        }


PLAYBOOKS: dict[str, PlaybookDefinition] = {
    "incident_triage": PlaybookDefinition(
        playbook_id="incident_triage",
        title="Incident Triage & Containment",
        summary="Contain compromised endpoints and identities with forensic preservation and gated credential revocation.",
        category="Security Incident",
        steps=(
            StepDefinition(
                step_id="verify_alert_scope",
                title="Verify Alert Scope & Blast Radius",
                description="Confirm affected identity, host telemetry, alert source, and initial indicators of compromise.",
                category="triage",
            ),
            StepDefinition(
                step_id="isolate_endpoint_network",
                title="Isolate Endpoint Network",
                description="Apply EDR host containment policy while preserving management channel for forensics.",
                category="containment",
            ),
            StepDefinition(
                step_id="revoke_all_sessions",
                title="Revoke All Active Sessions & Tokens",
                description="Invalidate OAuth refresh tokens, SSO sessions, and active VPN leases across identity providers.",
                requires_approval=True,
                destructive=True,
                category="identity",
            ),
            StepDefinition(
                step_id="collect_forensic_artifacts",
                title="Collect Volatile Forensic Artifacts",
                description="Capture sign-in logs, process tree snapshots, and browser/extension persistence artifacts.",
                category="forensics",
            ),
            StepDefinition(
                step_id="rotate_privileged_secrets",
                title="Rotate Privileged Keys & Credentials",
                description="Force-rotate API tokens, service principals, and local administrator credentials.",
                requires_approval=True,
                destructive=True,
                category="remediation",
            ),
            StepDefinition(
                step_id="confirm_remediation_signoff",
                title="Confirm Clean Telemetry & Close Triage",
                description="Verify 15 minutes of clean EDR/IdP telemetry and finalize incident handoff notes.",
                category="verification",
            ),
        ),
    ),
    "zero_trust_offboarding": PlaybookDefinition(
        playbook_id="zero_trust_offboarding",
        title="Zero-Trust Employee Offboarding",
        summary="Deprovision departing personnel with gated session revocation, asset transfer, and MDM remote wipe.",
        category="Identity & Access",
        steps=(
            StepDefinition(
                step_id="freeze_identity_account",
                title="Freeze Primary IdP Account",
                description="Disable directory sign-in and block new SAML/OIDC assertions.",
                category="identity",
            ),
            StepDefinition(
                step_id="revoke_all_sessions",
                title="Revoke All Active Sessions & Tokens",
                description="Terminate active browser sessions, mobile push tokens, and WireGuard/VPN certificates.",
                requires_approval=True,
                destructive=True,
                category="identity",
            ),
            StepDefinition(
                step_id="transfer_owned_assets",
                title="Transfer Owned Drives, Mailboxes & Repos",
                description="Reassign ownership of shared drives, delegated mailboxes, and code repositories to manager.",
                category="data",
            ),
            StepDefinition(
                step_id="wipe_device",
                title="Execute Remote MDM Device Wipe",
                description="Issue enterprise wipe / BitLocker key escrow lock on assigned corporate workstation.",
                requires_approval=True,
                destructive=True,
                category="endpoint",
            ),
            StepDefinition(
                step_id="deprovision_licenses_groups",
                title="Deprovision SaaS Licenses & Security Groups",
                description="Remove SSO app assignments, hardware MFA bindings, and privileged security groups.",
                category="cleanup",
            ),
            StepDefinition(
                step_id="finalize_offboarding_audit",
                title="Verify Zero Active Tokens & Archive Dossier",
                description="Confirm zero remaining active tokens and seal offboarding sign-off record.",
                category="verification",
            ),
        ),
    ),
    "dns_cutover": PlaybookDefinition(
        playbook_id="dns_cutover",
        title="Domain & DNS Cutover Pre-Check",
        summary="Validate TTLs, SPF/DKIM/DMARC alignment, and execute gated MX/edge DNS cutover.",
        category="Infrastructure",
        steps=(
            StepDefinition(
                step_id="snapshot_current_zone",
                title="Snapshot Authoritative DNS Zone",
                description="Export current zone file and record baseline A, AAAA, MX, and TXT records for rollback.",
                category="backup",
            ),
            StepDefinition(
                step_id="lower_ttl_precheck",
                title="Verify Low-TTL Pre-Check (<= 300s)",
                description="Confirm target records have propagated with TTL <= 300s prior to cutover window.",
                category="precheck",
            ),
            StepDefinition(
                step_id="validate_spf_dkim_dmarc",
                title="Validate SPF, DKIM & DMARC Alignment",
                description="Verify SPF lookup count (<= 10), DKIM selector keys, and DMARC policy syntax.",
                category="precheck",
            ),
            StepDefinition(
                step_id="flip_mx_records",
                title="Flip Production MX & Edge Records",
                description="Update authoritative MX and SPF records to point traffic to the new mail/edge provider.",
                requires_approval=True,
                destructive=True,
                category="cutover",
            ),
            StepDefinition(
                step_id="verify_propagation_tls",
                title="Verify Global Propagation & TLS/MTA-STS",
                description="Query public resolvers and validate SMTP STARTTLS / HTTPS certificate chain.",
                category="verification",
            ),
            StepDefinition(
                step_id="restore_standard_ttl",
                title="Restore Standard Production TTLs (3600s)",
                description="Raise TTLs back to standard operational values after stability verification.",
                category="cleanup",
            ),
        ),
    ),
}


def get_playbook(playbook_id: str) -> PlaybookDefinition:
    """Return a playbook definition by ID or raise UnknownPlaybookError."""
    playbook = PLAYBOOKS.get(playbook_id)
    if playbook is None:
        raise UnknownPlaybookError(f"Unknown playbook: {playbook_id}")
    return playbook


def list_playbooks() -> list[dict[str, Any]]:
    """Return all playbook definitions as JSON-serializable dicts."""
    return [pb.to_dict() for pb in PLAYBOOKS.values()]


def validate_step_for_execution(
    run_status: str,
    steps: list[dict[str, Any]],
    step_id: str,
) -> dict[str, Any]:
    """Validate that a step is eligible to be executed/requested next.

    Enforces sequential progression and prevents bypassing terminal states or
    already-completed steps.
    """
    if run_status in TERMINAL_RUN_STATUSES:
        raise InvalidStateTransitionError(
            f"Run is already in terminal state '{run_status}'."
        )

    target_step: dict[str, Any] | None = None
    for step in steps:
        if step["step_id"] == step_id:
            target_step = step
            break

    if target_step is None:
        raise InvalidStateTransitionError(f"Step '{step_id}' not found in run.")

    if target_step["status"] == STEP_STATUS_COMPLETED:
        raise InvalidStateTransitionError(f"Step '{step_id}' is already completed.")

    if target_step["status"] == STEP_STATUS_FAILED:
        raise InvalidStateTransitionError(f"Step '{step_id}' has failed.")

    for prior in steps:
        if prior["step_index"] < target_step["step_index"]:
            if prior["status"] != STEP_STATUS_COMPLETED:
                raise InvalidStateTransitionError(
                    f"Cannot advance to '{step_id}' before prior step '{prior['step_id']}' is completed."
                )

    return target_step
