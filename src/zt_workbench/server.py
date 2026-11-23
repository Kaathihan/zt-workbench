"""Zero-dependency HTTP server and REST API for zt-workbench."""

from __future__ import annotations

import json
import mimetypes
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, unquote, urlparse

from zt_workbench.report import generate_html_report, generate_markdown_report
from zt_workbench.store import RunNotFoundError, ValidationError, WorkbenchStore
from zt_workbench.workflows import (
    ApprovalRequiredError,
    InvalidStateTransitionError,
    UnknownPlaybookError,
    list_playbooks,
)

STATIC_DIR = Path(__file__).resolve().parent / "static"


class WorkbenchHTTPServer(ThreadingHTTPServer):
    """ThreadingHTTPServer carrying a shared WorkbenchStore instance."""

    def __init__(
        self,
        server_address: tuple[str, int],
        store: WorkbenchStore,
    ) -> None:
        self.store = store
        super().__init__(server_address, WorkbenchRequestHandler)


class WorkbenchRequestHandler(BaseHTTPRequestHandler):
    """HTTP request handler for static UI and JSON API endpoints."""

    server: WorkbenchHTTPServer

    def log_message(self, format: str, *args: Any) -> None:
        """Suppress noisy stderr logs during test runs; override if needed."""
        return

    def _send_security_headers(self) -> None:
        self.send_header(
            "Content-Security-Policy",
            "default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; "
            "img-src 'self' data:; object-src 'none'; base-uri 'self'; frame-ancestors 'none'",
        )
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("X-Frame-Options", "DENY")
        self.send_header("Referrer-Policy", "no-referrer")

    def _send_json(self, status: int, payload: Any) -> None:
        body = json.dumps(payload, indent=2).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self._send_security_headers()
        self.end_headers()
        self.wfile.write(body)

    def _send_text(
        self,
        status: int,
        content: str,
        content_type: str,
        download_filename: str | None = None,
    ) -> None:
        body = content.encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", f"{content_type}; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        if download_filename:
            self.send_header(
                "Content-Disposition", f'attachment; filename="{download_filename}"'
            )
        self._send_security_headers()
        self.end_headers()
        self.wfile.write(body)

    def _read_json_body(self) -> dict[str, Any]:
        length_str = self.headers.get("Content-Length", "0")
        try:
            length = int(length_str)
        except ValueError as exc:
            raise ValidationError("Invalid Content-Length header.") from exc
        if length <= 0:
            return {}
        raw = self.rfile.read(length)
        try:
            data = json.loads(raw.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise ValidationError("Invalid JSON request body.") from exc
        if not isinstance(data, dict):
            raise ValidationError("JSON body must be an object.")
        return data

    def _serve_static(self, rel_path: str) -> None:
        clean = rel_path.lstrip("/") or "index.html"
        if clean.startswith("static/"):
            clean = clean[len("static/") :]
        target = (STATIC_DIR / clean).resolve()
        if not str(target).startswith(str(STATIC_DIR.resolve())) or not target.is_file():
            self._send_json(HTTPStatus.NOT_FOUND, {"error": "Static asset not found."})
            return
        mime_type, _ = mimetypes.guess_type(str(target))
        content = target.read_bytes()
        self.send_response(HTTPStatus.OK)
        self.send_header("Content-Type", f"{mime_type or 'application/octet-stream'}; charset=utf-8")
        self.send_header("Content-Length", str(len(content)))
        self._send_security_headers()
        self.end_headers()
        self.wfile.write(content)

    def _handle_error(self, exc: Exception) -> None:
        if isinstance(exc, RunNotFoundError):
            self._send_json(HTTPStatus.NOT_FOUND, {"error": str(exc)})
        elif isinstance(exc, (ValidationError, UnknownPlaybookError)):
            self._send_json(HTTPStatus.BAD_REQUEST, {"error": str(exc)})
        elif isinstance(exc, ApprovalRequiredError):
            self._send_json(
                HTTPStatus.CONFLICT,
                {"error": str(exc), "code": "approval_required"},
            )
        elif isinstance(exc, InvalidStateTransitionError):
            self._send_json(HTTPStatus.CONFLICT, {"error": str(exc)})
        else:
            self._send_json(HTTPStatus.INTERNAL_SERVER_ERROR, {"error": "Internal server error."})

    def do_GET(self) -> None:
        parsed = urlparse(self.path)
        path = unquote(parsed.path)
        query = parse_qs(parsed.query)
        store = self.server.store

        try:
            if path == "/api/health":
                verification = store.verify_audit_chain()
                self._send_json(
                    HTTPStatus.OK,
                    {"status": "ok", "audit_valid": verification["valid"]},
                )
                return

            if path == "/api/playbooks":
                self._send_json(HTTPStatus.OK, {"playbooks": list_playbooks()})
                return

            if path == "/api/runs":
                status_filter = query.get("status", [None])[0]
                self._send_json(HTTPStatus.OK, {"runs": store.list_runs(status=status_filter)})
                return

            if path == "/api/audit":
                run_id = query.get("run_id", [None])[0]
                limit_raw = query.get("limit", ["200"])[0]
                try:
                    limit = max(1, min(1000, int(limit_raw)))
                except ValueError:
                    limit = 200
                self._send_json(
                    HTTPStatus.OK,
                    {"entries": store.list_audit_logs(run_id=run_id, limit=limit)},
                )
                return

            if path == "/api/audit/verify":
                self._send_json(HTTPStatus.OK, store.verify_audit_chain())
                return

            parts = [p for p in path.split("/") if p]
            if len(parts) == 3 and parts[0] == "api" and parts[1] == "runs":
                run = store.get_run(parts[2])
                self._send_json(HTTPStatus.OK, {"run": run})
                return

            if (
                len(parts) == 4
                and parts[0] == "api"
                and parts[1] == "runs"
                and parts[3] == "export"
            ):
                run_id = parts[2]
                fmt = (query.get("format", ["md"])[0] or "md").lower()
                run = store.get_run(run_id)
                entries = store.list_audit_logs(run_id=run_id, limit=1000)
                verification = store.verify_audit_chain()
                if fmt in ("md", "markdown"):
                    report = generate_markdown_report(run, entries, verification)
                    self._send_text(
                        HTTPStatus.OK,
                        report,
                        "text/markdown",
                        download_filename=f"{run_id}-signoff-report.md",
                    )
                    return
                if fmt == "html":
                    report = generate_html_report(run, entries, verification)
                    self._send_text(
                        HTTPStatus.OK,
                        report,
                        "text/html",
                        download_filename=f"{run_id}-signoff-report.html",
                    )
                    return
                raise ValidationError(f"Unsupported export format: {fmt}")

            if path.startswith("/api/"):
                self._send_json(HTTPStatus.NOT_FOUND, {"error": "API endpoint not found."})
                return

            self._serve_static(path)
        except Exception as exc:
            self._handle_error(exc)

    def do_POST(self) -> None:
        parsed = urlparse(self.path)
        path = unquote(parsed.path)
        store = self.server.store

        try:
            body = self._read_json_body()

            if path == "/api/runs":
                run = store.create_run(
                    playbook_id=str(body.get("playbook_id", "")),
                    target=str(body.get("target", "")),
                    initiated_by=str(body.get("initiated_by", "")),
                    ticket_ref=str(body.get("ticket_ref", "")),
                )
                self._send_json(HTTPStatus.CREATED, {"run": run})
                return

            parts = [p for p in path.split("/") if p]
            # /api/runs/<run_id>/steps/<step_id>/<action>
            if (
                len(parts) == 6
                and parts[0] == "api"
                and parts[1] == "runs"
                and parts[3] == "steps"
            ):
                run_id = parts[2]
                step_id = parts[4]
                action = parts[5]

                if action == "execute":
                    run = store.execute_step(
                        run_id=run_id,
                        step_id=step_id,
                        operator=str(body.get("operator", "")),
                        notes=str(body.get("notes", "")),
                    )
                    self._send_json(HTTPStatus.OK, {"run": run})
                    return

                if action == "approve":
                    run = store.approve_step(
                        run_id=run_id,
                        step_id=step_id,
                        operator=str(body.get("operator", "")),
                        reason=str(body.get("reason", "")),
                        notes=str(body.get("notes", "")),
                    )
                    self._send_json(HTTPStatus.OK, {"run": run})
                    return

                if action == "reject":
                    run = store.reject_step(
                        run_id=run_id,
                        step_id=step_id,
                        operator=str(body.get("operator", "")),
                        reason=str(body.get("reason", "")),
                    )
                    self._send_json(HTTPStatus.OK, {"run": run})
                    return

            self._send_json(HTTPStatus.NOT_FOUND, {"error": "API endpoint not found."})
        except Exception as exc:
            self._handle_error(exc)


def create_server(host: str, port: int, db_path: str | Path) -> WorkbenchHTTPServer:
    """Create a configured WorkbenchHTTPServer."""
    store = WorkbenchStore(db_path)
    return WorkbenchHTTPServer((host, port), store)
