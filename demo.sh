#!/usr/bin/env bash
set -euo pipefail

echo "=== 1. Running unit tests ==="
.venv/bin/pytest -v

echo ""
echo "=== 2. Analyzing sample PR (auth_sqli_risk) ==="
.venv/bin/pr-sentinel analyze --sample auth_sqli_risk

echo ""
echo "=== 3. Simulating LLM hallucinated-file failure -> deterministic fallback ==="
.venv/bin/pr-sentinel analyze --sample missing_tests_feature --simulate-failure hallucinated_file

echo ""
echo "Demo complete! To launch the web dashboard, run:"
echo "  .venv/bin/streamlit run src/pr_sentinel/app.py"
