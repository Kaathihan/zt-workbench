"""CLI entrypoint for zt-workbench."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Sequence

from zt_workbench.fixtures import seed_demo_data
from zt_workbench.report import generate_html_report, generate_markdown_report
from zt_workbench.server import create_server
from zt_workbench.store import RunNotFoundError, WorkbenchStore


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="zt-workbench",
        description="Zero-Trust Incident & Offboarding Workbench CLI",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    init_cmd = sub.add_parser("init-demo", help="Initialize database with realistic demo runs.")
    init_cmd.add_argument("--db", default="workbench.db", help="Path to SQLite database.")

    serve_cmd = sub.add_parser("serve", help="Start the local zt-workbench web server.")
    serve_cmd.add_argument("--host", default="127.0.0.1", help="Bind host (default: 127.0.0.1).")
    serve_cmd.add_argument("--port", type=int, default=8095, help="Bind port (default: 8095).")
    serve_cmd.add_argument("--db", default="workbench.db", help="Path to SQLite database.")

    verify_cmd = sub.add_parser(
        "verify-audit", help="Verify SHA-256 hash chain integrity of the audit log."
    )
    verify_cmd.add_argument("--db", default="workbench.db", help="Path to SQLite database.")

    export_cmd = sub.add_parser(
        "export-report", help="Export an executive sign-off report for a workflow run."
    )
    export_cmd.add_argument("--run-id", required=True, help="Workflow run ID.")
    export_cmd.add_argument(
        "--format", choices=("md", "html"), default="md", help="Report format (md or html)."
    )
    export_cmd.add_argument("--output", help="Optional output file path.")
    export_cmd.add_argument("--db", default="workbench.db", help="Path to SQLite database.")

    return parser


def main(argv: Sequence[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    if args.command == "init-demo":
        store = WorkbenchStore(args.db)
        summary = seed_demo_data(store)
        print(json.dumps(summary, indent=2))
        return 0

    if args.command == "verify-audit":
        store = WorkbenchStore(args.db)
        result = store.verify_audit_chain()
        print(json.dumps(result, indent=2))
        return 0 if result["valid"] else 1

    if args.command == "export-report":
        store = WorkbenchStore(args.db)
        try:
            run = store.get_run(args.run_id)
        except RunNotFoundError as exc:
            print(f"Error: {exc}", file=sys.stderr)
            return 1
        entries = store.list_audit_logs(run_id=args.run_id, limit=1000)
        verification = store.verify_audit_chain()
        content = (
            generate_html_report(run, entries, verification)
            if args.format == "html"
            else generate_markdown_report(run, entries, verification)
        )
        if args.output:
            Path(args.output).write_text(content, encoding="utf-8")
            print(f"Report written to {args.output}")
        else:
            print(content)
        return 0

    if args.command == "serve":
        server = create_server(args.host, args.port, args.db)
        actual_host, actual_port = server.server_address[:2]
        print(f"zt-workbench listening on http://{actual_host}:{actual_port} (db: {args.db})")
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            print("\nShutting down zt-workbench...")
        finally:
            server.server_close()
        return 0

    return 1


if __name__ == "__main__":
    raise SystemExit(main())
