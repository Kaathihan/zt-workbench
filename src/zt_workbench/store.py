"""SQLite persistence and tamper-evident SHA-256 hash-chained audit log."""

from __future__ import annotations

import hashlib
import json
import sqlite3
import threading
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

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
    STEP_STATUS_PENDING,
    get_playbook,
    validate_step_for_execution,
)

GENESIS_HASH = "0" * 64


class RunNotFoundError(Exception):
    """Raised when a requested workflow run does not exist."""


class ValidationError(Exception):
    """Raised when caller input fails validation."""


def utc_now_iso() -> str:
    """Return current UTC timestamp in ISO-8601 format with Z suffix."""
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%fZ")


def compute_entry_hash(
    seq: int,
    timestamp: str,
    run_id: str | None,
    actor: str,
    action: str,
    step_id: str | None,
    details_json: str,
    prev_hash: str,
) -> str:
    """Compute deterministic SHA-256 digest for an audit log entry."""
    payload = json.dumps(
        {
            "seq": seq,
            "timestamp": timestamp,
            "run_id": run_id,
            "actor": actor,
            "action": action,
            "step_id": step_id,
            "details_json": details_json,
            "prev_hash": prev_hash,
        },
        sort_keys=True,
        separators=(",", ":"),
    )
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


class WorkbenchStore:
    """Thread-safe SQLite store for workflow runs and hash-chained audit logs."""

    def __init__(self, db_path: str | Path) -> None:
        self.db_path = Path(db_path)
        if str(self.db_path) != ":memory:":
            self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.RLock()
        self.init_schema()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(str(self.db_path), timeout=30.0, check_same_thread=False)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON;")
        if str(self.db_path) != ":memory:":
            conn.execute("PRAGMA journal_mode = WAL;")
        return conn

    def init_schema(self) -> None:
        """Create tables and indexes if they do not already exist."""
        with self._lock:
            with self._connect() as conn:
                conn.executescript(
                    """
                    CREATE TABLE IF NOT EXISTS runs (
                        id TEXT PRIMARY KEY,
                        playbook_id TEXT NOT NULL,
                        playbook_title TEXT NOT NULL,
                        target TEXT NOT NULL,
                        ticket_ref TEXT NOT NULL DEFAULT '',
                        initiated_by TEXT NOT NULL,
                        status TEXT NOT NULL,
                        current_step_index INTEGER NOT NULL DEFAULT 0,
                        created_at TEXT NOT NULL,
                        updated_at TEXT NOT NULL,
                        completed_at TEXT,
                        metadata_json TEXT NOT NULL DEFAULT '{}'
                    );

                    CREATE TABLE IF NOT EXISTS run_steps (
                        id INTEGER PRIMARY KEY AUTOINCREMENT,
                        run_id TEXT NOT NULL REFERENCES runs(id) ON DELETE CASCADE,
                        step_index INTEGER NOT NULL,
                        step_id TEXT NOT NULL,
                        title TEXT NOT NULL,
                        description TEXT NOT NULL,
                        category TEXT NOT NULL DEFAULT 'verification',
                        requires_approval INTEGER NOT NULL DEFAULT 0,
                        destructive INTEGER NOT NULL DEFAULT 0,
                        status TEXT NOT NULL,
                        operator TEXT,
                        notes TEXT NOT NULL DEFAULT '',
                        approved_by TEXT,
                        approval_reason TEXT,
                        approved_at TEXT,
                        completed_at TEXT,
                        UNIQUE(run_id, step_id)
                    );

                    CREATE TABLE IF NOT EXISTS audit_log (
                        seq INTEGER PRIMARY KEY,
                        timestamp TEXT NOT NULL,
                        run_id TEXT,
                        actor TEXT NOT NULL,
                        action TEXT NOT NULL,
                        step_id TEXT,
                        details_json TEXT NOT NULL,
                        prev_hash TEXT NOT NULL,
                        entry_hash TEXT NOT NULL
                    );

                    CREATE INDEX IF NOT EXISTS idx_run_steps_run_id ON run_steps(run_id, step_index);
                    CREATE INDEX IF NOT EXISTS idx_audit_log_run_id ON audit_log(run_id, seq);
                    """
                )

    def _append_audit(
        self,
        conn: sqlite3.Connection,
        *,
        run_id: str | None,
        actor: str,
        action: str,
        step_id: str | None = None,
        details: dict[str, Any] | None = None,
        timestamp: str | None = None,
    ) -> dict[str, Any]:
        ts = timestamp or utc_now_iso()
        details_json = json.dumps(details or {}, sort_keys=True, separators=(",", ":"))
        last_row = conn.execute(
            "SELECT seq, entry_hash FROM audit_log ORDER BY seq DESC LIMIT 1"
        ).fetchone()
        if last_row is None:
            seq = 1
            prev_hash = GENESIS_HASH
        else:
            seq = int(last_row["seq"]) + 1
            prev_hash = str(last_row["entry_hash"])

        entry_hash = compute_entry_hash(
            seq=seq,
            timestamp=ts,
            run_id=run_id,
            actor=actor,
            action=action,
            step_id=step_id,
            details_json=details_json,
            prev_hash=prev_hash,
        )
        conn.execute(
            """
            INSERT INTO audit_log (
                seq, timestamp, run_id, actor, action, step_id, details_json, prev_hash, entry_hash
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (seq, ts, run_id, actor, action, step_id, details_json, prev_hash, entry_hash),
        )
        return {
            "seq": seq,
            "timestamp": ts,
            "run_id": run_id,
            "actor": actor,
            "action": action,
            "step_id": step_id,
            "details": details or {},
            "prev_hash": prev_hash,
            "entry_hash": entry_hash,
        }

    def _row_to_step(self, row: sqlite3.Row) -> dict[str, Any]:
        return {
            "id": row["id"],
            "run_id": row["run_id"],
            "step_index": row["step_index"],
            "step_id": row["step_id"],
            "title": row["title"],
            "description": row["description"],
            "category": row["category"],
            "requires_approval": bool(row["requires_approval"]),
            "destructive": bool(row["destructive"]),
            "status": row["status"],
            "operator": row["operator"],
            "notes": row["notes"],
            "approved_by": row["approved_by"],
            "approval_reason": row["approval_reason"],
            "approved_at": row["approved_at"],
            "completed_at": row["completed_at"],
        }

    def _row_to_run(self, row: sqlite3.Row, steps: list[dict[str, Any]] | None = None) -> dict[str, Any]:
        data: dict[str, Any] = {
            "id": row["id"],
            "playbook_id": row["playbook_id"],
            "playbook_title": row["playbook_title"],
            "target": row["target"],
            "ticket_ref": row["ticket_ref"],
            "initiated_by": row["initiated_by"],
            "status": row["status"],
            "current_step_index": row["current_step_index"],
            "created_at": row["created_at"],
            "updated_at": row["updated_at"],
            "completed_at": row["completed_at"],
            "metadata": json.loads(row["metadata_json"] or "{}"),
        }
        if steps is not None:
            data["steps"] = steps
        return data

    def _fetch_run_and_steps(self, conn: sqlite3.Connection, run_id: str) -> dict[str, Any]:
        run_row = conn.execute("SELECT * FROM runs WHERE id = ?", (run_id,)).fetchone()
        if run_row is None:
            raise RunNotFoundError(f"Run '{run_id}' not found.")
        step_rows = conn.execute(
            "SELECT * FROM run_steps WHERE run_id = ? ORDER BY step_index ASC", (run_id,)
        ).fetchall()
        steps = [self._row_to_step(r) for r in step_rows]
        return self._row_to_run(run_row, steps=steps)

    def create_run(
        self,
        *,
        playbook_id: str,
        target: str,
        initiated_by: str,
        ticket_ref: str = "",
        run_id: str | None = None,
        metadata: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        """Create a new workflow run from a playbook template."""
        target_clean = target.strip()
        actor_clean = initiated_by.strip()
        if not target_clean:
            raise ValidationError("Target is required.")
        if not actor_clean:
            raise ValidationError("Initiated by operator is required.")

        playbook = get_playbook(playbook_id)
        now = utc_now_iso()
        assigned_id = run_id or f"RUN-{uuid.uuid4().hex[:8].upper()}"
        meta_json = json.dumps(metadata or {}, sort_keys=True)

        with self._lock:
            with self._connect() as conn:
                conn.execute(
                    """
                    INSERT INTO runs (
                        id, playbook_id, playbook_title, target, ticket_ref, initiated_by,
                        status, current_step_index, created_at, updated_at, completed_at, metadata_json
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        assigned_id,
                        playbook.playbook_id,
                        playbook.title,
                        target_clean,
                        ticket_ref.strip(),
                        actor_clean,
                        RUN_STATUS_IN_PROGRESS,
                        0,
                        now,
                        now,
                        None,
                        meta_json,
                    ),
                )
                for idx, step in enumerate(playbook.steps):
                    conn.execute(
                        """
                        INSERT INTO run_steps (
                            run_id, step_index, step_id, title, description, category,
                            requires_approval, destructive, status
                        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                        """,
                        (
                            assigned_id,
                            idx,
                            step.step_id,
                            step.title,
                            step.description,
                            step.category,
                            int(step.requires_approval),
                            int(step.destructive),
                            STEP_STATUS_PENDING,
                        ),
                    )
                self._append_audit(
                    conn,
                    run_id=assigned_id,
                    actor=actor_clean,
                    action="run_created",
                    details={
                        "playbook_id": playbook.playbook_id,
                        "target": target_clean,
                        "ticket_ref": ticket_ref.strip(),
                    },
                    timestamp=now,
                )
                return self._fetch_run_and_steps(conn, assigned_id)

    def list_runs(self, status: str | None = None) -> list[dict[str, Any]]:
        """List workflow runs ordered by most recently updated."""
        with self._lock:
            with self._connect() as conn:
                if status:
                    rows = conn.execute(
                        "SELECT * FROM runs WHERE status = ? ORDER BY updated_at DESC, created_at DESC",
                        (status,),
                    ).fetchall()
                else:
                    rows = conn.execute(
                        "SELECT * FROM runs ORDER BY updated_at DESC, created_at DESC"
                    ).fetchall()
                results: list[dict[str, Any]] = []
                for row in rows:
                    step_rows = conn.execute(
                        "SELECT * FROM run_steps WHERE run_id = ? ORDER BY step_index ASC",
                        (row["id"],),
                    ).fetchall()
                    steps = [self._row_to_step(s) for s in step_rows]
                    results.append(self._row_to_run(row, steps=steps))
                return results

    def get_run(self, run_id: str) -> dict[str, Any]:
        """Fetch a single workflow run with its ordered steps."""
        with self._lock:
            with self._connect() as conn:
                return self._fetch_run_and_steps(conn, run_id)

    def execute_step(
        self,
        *,
        run_id: str,
        step_id: str,
        operator: str,
        notes: str = "",
    ) -> dict[str, Any]:
        """Execute a standard step or pause at an approval gate."""
        actor = operator.strip()
        if not actor:
            raise ValidationError("Operator name is required.")

        with self._lock:
            with self._connect() as conn:
                run = self._fetch_run_and_steps(conn, run_id)
                step = validate_step_for_execution(run["status"], run["steps"], step_id)
                now = utc_now_iso()

                if step["requires_approval"]:
                    if step["status"] == STEP_STATUS_AWAITING_APPROVAL:
                        raise ApprovalRequiredError(
                            f"Step '{step_id}' is awaiting explicit operator approval."
                        )
                    conn.execute(
                        "UPDATE run_steps SET status = ?, operator = ?, notes = ? WHERE run_id = ? AND step_id = ?",
                        (STEP_STATUS_AWAITING_APPROVAL, actor, notes.strip(), run_id, step_id),
                    )
                    conn.execute(
                        "UPDATE runs SET status = ?, current_step_index = ?, updated_at = ? WHERE id = ?",
                        (RUN_STATUS_AWAITING_APPROVAL, step["step_index"], now, run_id),
                    )
                    self._append_audit(
                        conn,
                        run_id=run_id,
                        actor=actor,
                        action="approval_requested",
                        step_id=step_id,
                        details={"notes": notes.strip(), "destructive": step["destructive"]},
                        timestamp=now,
                    )
                    return self._fetch_run_and_steps(conn, run_id)

                conn.execute(
                    """
                    UPDATE run_steps
                    SET status = ?, operator = ?, notes = ?, completed_at = ?
                    WHERE run_id = ? AND step_id = ?
                    """,
                    (STEP_STATUS_COMPLETED, actor, notes.strip(), now, run_id, step_id),
                )
                is_last = step["step_index"] >= len(run["steps"]) - 1
                new_status = RUN_STATUS_COMPLETED if is_last else RUN_STATUS_IN_PROGRESS
                next_idx = step["step_index"] if is_last else step["step_index"] + 1
                completed_at = now if is_last else None
                conn.execute(
                    """
                    UPDATE runs
                    SET status = ?, current_step_index = ?, updated_at = ?, completed_at = ?
                    WHERE id = ?
                    """,
                    (new_status, next_idx, now, completed_at, run_id),
                )
                self._append_audit(
                    conn,
                    run_id=run_id,
                    actor=actor,
                    action="step_completed",
                    step_id=step_id,
                    details={"notes": notes.strip()},
                    timestamp=now,
                )
                if is_last:
                    self._append_audit(
                        conn,
                        run_id=run_id,
                        actor=actor,
                        action="run_completed",
                        details={"playbook_id": run["playbook_id"], "target": run["target"]},
                        timestamp=now,
                    )
                return self._fetch_run_and_steps(conn, run_id)

    def approve_step(
        self,
        *,
        run_id: str,
        step_id: str,
        operator: str,
        reason: str,
        notes: str = "",
    ) -> dict[str, Any]:
        """Record explicit human-in-the-loop sign-off and complete a gated step."""
        actor = operator.strip()
        reason_clean = reason.strip()
        if not actor:
            raise ValidationError("Approving operator name is required.")
        if not reason_clean:
            raise ValidationError("Approval justification reason is required.")

        with self._lock:
            with self._connect() as conn:
                run = self._fetch_run_and_steps(conn, run_id)
                step = validate_step_for_execution(run["status"], run["steps"], step_id)
                if not step["requires_approval"]:
                    raise InvalidStateTransitionError(
                        f"Step '{step_id}' does not require approval."
                    )

                now = utc_now_iso()
                combined_notes = notes.strip() or step["notes"] or ""
                conn.execute(
                    """
                    UPDATE run_steps
                    SET status = ?, operator = ?, notes = ?, approved_by = ?,
                        approval_reason = ?, approved_at = ?, completed_at = ?
                    WHERE run_id = ? AND step_id = ?
                    """,
                    (
                        STEP_STATUS_COMPLETED,
                        actor,
                        combined_notes,
                        actor,
                        reason_clean,
                        now,
                        now,
                        run_id,
                        step_id,
                    ),
                )
                is_last = step["step_index"] >= len(run["steps"]) - 1
                new_status = RUN_STATUS_COMPLETED if is_last else RUN_STATUS_IN_PROGRESS
                next_idx = step["step_index"] if is_last else step["step_index"] + 1
                completed_at = now if is_last else None
                conn.execute(
                    """
                    UPDATE runs
                    SET status = ?, current_step_index = ?, updated_at = ?, completed_at = ?
                    WHERE id = ?
                    """,
                    (new_status, next_idx, now, completed_at, run_id),
                )
                self._append_audit(
                    conn,
                    run_id=run_id,
                    actor=actor,
                    action="step_approved",
                    step_id=step_id,
                    details={"reason": reason_clean, "notes": combined_notes},
                    timestamp=now,
                )
                if is_last:
                    self._append_audit(
                        conn,
                        run_id=run_id,
                        actor=actor,
                        action="run_completed",
                        details={"playbook_id": run["playbook_id"], "target": run["target"]},
                        timestamp=now,
                    )
                return self._fetch_run_and_steps(conn, run_id)

    def reject_step(
        self,
        *,
        run_id: str,
        step_id: str,
        operator: str,
        reason: str,
    ) -> dict[str, Any]:
        """Reject a gated step and abort the workflow run."""
        actor = operator.strip()
        reason_clean = reason.strip()
        if not actor:
            raise ValidationError("Operator name is required.")
        if not reason_clean:
            raise ValidationError("Rejection reason is required.")

        with self._lock:
            with self._connect() as conn:
                run = self._fetch_run_and_steps(conn, run_id)
                step = validate_step_for_execution(run["status"], run["steps"], step_id)
                now = utc_now_iso()
                conn.execute(
                    """
                    UPDATE run_steps
                    SET status = ?, operator = ?, approval_reason = ?, approved_by = ?, approved_at = ?
                    WHERE run_id = ? AND step_id = ?
                    """,
                    (STEP_STATUS_FAILED, actor, reason_clean, actor, now, run_id, step_id),
                )
                conn.execute(
                    "UPDATE runs SET status = ?, updated_at = ?, completed_at = ? WHERE id = ?",
                    (RUN_STATUS_ABORTED, now, now, run_id),
                )
                self._append_audit(
                    conn,
                    run_id=run_id,
                    actor=actor,
                    action="step_rejected",
                    step_id=step_id,
                    details={"reason": reason_clean},
                    timestamp=now,
                )
                return self._fetch_run_and_steps(conn, run_id)

    def list_audit_logs(
        self,
        *,
        run_id: str | None = None,
        limit: int = 200,
    ) -> list[dict[str, Any]]:
        """Return audit log entries ordered newest-first (or chronological if filtered)."""
        with self._lock:
            with self._connect() as conn:
                if run_id:
                    rows = conn.execute(
                        "SELECT * FROM audit_log WHERE run_id = ? ORDER BY seq ASC LIMIT ?",
                        (run_id, limit),
                    ).fetchall()
                else:
                    rows = conn.execute(
                        "SELECT * FROM audit_log ORDER BY seq DESC LIMIT ?",
                        (limit,),
                    ).fetchall()
                return [
                    {
                        "seq": row["seq"],
                        "timestamp": row["timestamp"],
                        "run_id": row["run_id"],
                        "actor": row["actor"],
                        "action": row["action"],
                        "step_id": row["step_id"],
                        "details": json.loads(row["details_json"] or "{}"),
                        "prev_hash": row["prev_hash"],
                        "entry_hash": row["entry_hash"],
                    }
                    for row in rows
                ]

    def verify_audit_chain(self) -> dict[str, Any]:
        """Verify the entire SHA-256 hash chain in audit_log."""
        with self._lock:
            with self._connect() as conn:
                rows = conn.execute(
                    "SELECT * FROM audit_log ORDER BY seq ASC"
                ).fetchall()

                total = len(rows)
                expected_prev = GENESIS_HASH
                for idx, row in enumerate(rows, start=1):
                    seq = int(row["seq"])
                    if seq != idx:
                        return {
                            "valid": False,
                            "total_entries": total,
                            "checked_entries": idx - 1,
                            "broken_at_seq": seq,
                            "reason": f"Non-contiguous sequence number: expected {idx}, got {seq}.",
                        }
                    if row["prev_hash"] != expected_prev:
                        return {
                            "valid": False,
                            "total_entries": total,
                            "checked_entries": idx - 1,
                            "broken_at_seq": seq,
                            "reason": "prev_hash does not match prior entry_hash.",
                        }
                    recomputed = compute_entry_hash(
                        seq=seq,
                        timestamp=row["timestamp"],
                        run_id=row["run_id"],
                        actor=row["actor"],
                        action=row["action"],
                        step_id=row["step_id"],
                        details_json=row["details_json"],
                        prev_hash=row["prev_hash"],
                    )
                    if row["entry_hash"] != recomputed:
                        return {
                            "valid": False,
                            "total_entries": total,
                            "checked_entries": idx - 1,
                            "broken_at_seq": seq,
                            "reason": "entry_hash mismatch (record contents modified).",
                        }
                    expected_prev = row["entry_hash"]

                return {
                    "valid": True,
                    "total_entries": total,
                    "checked_entries": total,
                    "broken_at_seq": None,
                    "reason": "All audit entries verified." if total else "Audit log is empty (valid genesis state).",
                }
