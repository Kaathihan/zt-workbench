#!/usr/bin/env bash
set -euo pipefail

DB_PATH="${1:-/tmp/zt-workbench-demo.db}"
OUT_PATH="${2:-/tmp/offboarding-report.md}"

rm -f "$DB_PATH"
.venv/bin/zt-workbench init-demo --db "$DB_PATH"

echo "=== Verify SHA-256 Audit Chain ==="
.venv/bin/zt-workbench verify-audit --db "$DB_PATH"

echo "=== Export Markdown Sign-Off Report (OFF-2026-014) ==="
.venv/bin/zt-workbench export-report --run-id OFF-2026-014 --format md --output "$OUT_PATH" --db "$DB_PATH"
cat "$OUT_PATH"
