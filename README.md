# PR-Sentinel 🛡️

**AI-powered open-source Pull Request risk & test-gap analyzer** with Pydantic schema validation, diff-grounding verification, automatic retry, and deterministic fallback.

Built for **MLH Global Hack Week (Open Source)** and **AI OpenBuild**.

---

## Why PR-Sentinel?

Reviewing pull requests quickly without missing security regressions or untested code paths is hard—especially for open-source maintainers. Pure regex linters miss business-logic context, while raw LLM code reviews frequently hallucinate file paths, emit malformed JSON, or fail silently when an API times out.

**PR-Sentinel** combines both:
1. **Unified Diff Parser** extracts exact changed files, added/removed line numbers, and test-file coverage.
2. **Deterministic Static Analyzer** catches high-signal issues (`SEC-001` hardcoded secrets, `SEC-003` SQL f-string interpolation, `REL-001` bare `except:`, `TST-001` source changes without test updates).
3. **LLM Reviewer (OpenAI-compatible)** synthesizes contextual findings and concrete `pytest` skeletons using local GLM, Ollama, or any OpenAI-compatible endpoint.
4. **Schema + Diff-Grounding Validator** enforces `LLMReviewPayload` via Pydantic and verifies every cited `file_path` actually exists in the diff—retrying once on error and falling back deterministically if the model fails or times out.

```mermaid
flowchart LR
    A["Unified Diff / GitHub PR URL"] --> B["Diff Parser"]
    B --> C["Static & Test-Gap Analyzer"]
    C --> D["OpenAI-Compatible LLM"]
    D --> E{"Pydantic + Diff Grounding"}
    E -- "Valid" --> F["LLM Review Output"]
    E -- "Invalid (1x Retry)" --> D
    E -- "Retry Failed / Timeout" --> G["Deterministic Fallback"]
    F --> H["CLI / Streamlit Dashboard"]
    G --> H
```

---

## Quickstart

```bash
# 1. Create virtual environment & install
uv venv .venv
uv pip install --python .venv/bin/python -e ".[dev]"

# 2. Run one-command offline demo (pytest + CLI + failure-fallback demo)
chmod +x demo.sh
./demo.sh

# 3. Launch Streamlit Web Dashboard
.venv/bin/streamlit run src/pr_sentinel/app.py
```

### Connecting Your Local GLM / OpenAI-Compatible Model

By default, PR-Sentinel points to `http://127.0.0.1:8788/v1` (`glm-4`). Override via environment variables or CLI flags:

```bash
export PR_SENTINEL_BASE_URL="http://127.0.0.1:8788/v1"
export PR_SENTINEL_MODEL="glm-4"
export PR_SENTINEL_API_KEY="local"

.venv/bin/pr-sentinel analyze --pr-url https://github.com/owner/repo/pull/123
```

If the LLM server is offline or unreachable, PR-Sentinel automatically activates its **deterministic fallback** so the pipeline never crashes.

---

## Sample Input & Output

**Input:** Built-in `auth_sqli_risk` diff (`src/auth/users.py` adding `ADMIN_FALLBACK_TOKEN = "..."`, SQL f-string `SELECT ... LIKE '%{keyword}%'`, bare `except:`, and `requests.get(..., verify=False)`).

**Output (CLI / JSON):**
```text
=== PR-Sentinel Review (FALLBACK) ===
Risk: CRITICAL | Confidence: 0.65 | Latency: 2ms | Attempts: 1
Summary: Deterministic fallback review: detected 5 static/test-gap issue(s) across 1 file(s); highest severity is critical.

Findings (5):
  - [CRITICAL] src/auth/users.py:13 — [SEC-001] Potential hardcoded secret or credential in added code.
  - [HIGH] src/auth/users.py:17 — [SEC-003] Possible SQL injection via f-string interpolation in database query.
  - [MEDIUM] src/auth/users.py:19 — [REL-001] Bare 'except:' catches SystemExit/KeyboardInterrupt and hides bugs.
  - [MEDIUM] src/auth/users.py:24 — [REL-002] TLS certificate verification disabled.
  - [MEDIUM] src/auth/users.py — [TST-001] 1 source file(s) modified (+18 lines) with no test file changes.
```

---

## Tested Failure Case & Limitation

- **Failure Case 1 — Hallucinated File Paths:** During testing, LLMs occasionally invented plausible file paths not present in the PR diff (e.g., `src/nonexistent_hallucinated_module.py`). **Mitigation:** `validate_grounded_payload()` checks every `finding.file_path` and `missing_test.target_file` against `parsed.file_paths`, triggers one corrective retry, and falls back to the deterministic analyzer if still ungrounded (`--simulate-failure hallucinated_file`).
- **Failure Case 2 — False Positives in Test Fixtures:** Early runs flagged dummy `api_key = "dummy_test_key_12345"` inside `tests/` as `CRITICAL`. **Mitigation:** `static_analyzer.py` skips `SEC-001` on test files (`is_test=True`).
- **Known Limitation:** Diff truncation at 6,000 characters means very large PRs should be split before LLM review (`MNT-001` warns when >400 lines change).

---

## License

MIT — see [LICENSE](LICENSE).
