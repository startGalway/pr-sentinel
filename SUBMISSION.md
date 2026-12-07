# Submission Guide — PR-Sentinel 🛡️

Everything below is ready to copy-paste for **AI OpenBuild (Devpost)** and **MLH Global Hack Week (Open Source)**.

---

## 1. Ready-to-Use Media Assets

- **Screenshot 1 (Risk & Security Findings):** `assets/screenshot_1_risk_findings.png`
- **Screenshot 2 (Hallucination Rejection & Missing Tests):** `assets/screenshot_2_hallucination_fallback.png`
- **Demo Video (60s, 1280x720 MP4):** `assets/pr_sentinel_demo.mp4`
  > Note for MLH GHW: Upload `assets/pr_sentinel_demo.mp4` as an unlisted/public YouTube (or Loom/Vimeo) video, and optionally add a 5-second spoken intro ("Hi, this is PR-Sentinel for MLH Global Hack Week...") if your specific GHW track requires spoken intro.

---

## 2. Project Metadata (Copy & Paste)

- **Project Name:** `PR-Sentinel`
- **Tagline:** `AI-powered open-source PR risk & test-gap analyzer with schema validation, diff grounding, and deterministic fallback.`
- **Built With:** `python`, `pydantic`, `httpx`, `streamlit`, `pytest`, `openai-compatible-llm`, `glm-4`
- **License:** `MIT`

---

## 3. Project Story (Devpost / GHW)

### Inspiration
Open-source maintainers spend hours reviewing Pull Requests for subtle security regressions and missing unit tests. Pure regex linters miss business-logic context, while naive LLM code reviewers frequently hallucinate non-existent file paths, return broken JSON, or crash when an inference server times out.

### What it does
**PR-Sentinel** is a hybrid Pull Request risk and test-gap analyzer:
1. **Parses unified git diffs** (from local repos, `.diff` files, built-in samples, or public GitHub PR URLs) into structured file/line records.
2. **Runs a deterministic static analyzer** (`SEC-001..004`, `REL-001..002`, `TST-001`, `MNT-001`) to catch hardcoded secrets, SQL f-string interpolation, `eval`/`exec`, `shell=True`, bare `except:`, disabled TLS verification, and source edits without test updates.
3. **Calls an OpenAI-compatible LLM** (e.g., local GLM-4 or cloud endpoint) to synthesize contextual security findings and concrete `pytest` test skeletons.
4. **Enforces Pydantic + Diff-Grounding validation**: verifies every cited `file_path` and `target_file` actually exists in the diff. If validation fails, it retries once with the exact error; if the model is offline, times out, or stays ungrounded, it **falls back deterministically** and explicitly labels the provenance (`llm` vs `fallback`).

### How we built it
- **Backend (`src/pr_sentinel/`)**: Python 3.12, `pydantic` v2 for strict output schemas, `httpx` for async/sync OpenAI-compatible API calls and GitHub `.diff` fetching.
- **UI & CLI**: `streamlit` interactive dashboard + `pr-sentinel` CLI (`--sample`, `--diff-file`, `--pr-url`, `--git-repo`, `--simulate-failure`).
- **Testing**: `pytest` suite (12/12 passing) covering diff parsing, static rules, test-fixture false-positive suppression, hallucinated-file rejection, retry recovery, and timeout/error fallback.

---

## 4. AI Disclosure (Required by AI OpenBuild)

- **Models / APIs Used:** Any OpenAI-compatible chat completions endpoint (configured for local `glm-4` via `http://127.0.0.1:8788/v1`, with deterministic rule-based fallback when offline).
- **Role of AI:** Contextual risk synthesis, human-readable remediation advice, and generating concrete `pytest` test skeletons (`LLMReviewPayload`).
- **Representative Input & Output:**
  - *Input:* Diff adding `ADMIN_FALLBACK_TOKEN = "sk_live_..."`, `conn.execute(f"SELECT ... '%{keyword}%'")`, bare `except:`, and `requests.get(url, verify=False)`.
  - *Output:* Structured JSON with `risk_level: "critical"`, line-level findings (`SEC-001`, `SEC-003`, `REL-001`, `REL-002`), and a `pytest` stub for `src/auth/users.py`.
- **Tested Failure Cases & Limitations:**
  1. *Hallucinated File Paths:* LLMs can invent plausible paths not in the diff (e.g., `src/nonexistent_hallucinated_module.py`). **Fix:** `validate_grounded_payload()` rejects ungrounded paths, triggers 1 corrective retry, and falls back deterministically (`--simulate-failure hallucinated_file`).
  2. *Test-Fixture False Positives:* Dummy secrets in `tests/` initially triggered `CRITICAL` alerts. **Fix:** `static_analyzer.py` skips `SEC-001` on test files (`is_test=True`).
  3. *Limitation:* Diffs are truncated at 6,000 characters for LLM context; large PRs (>400 lines) emit a `MNT-001` split recommendation.
- **Individual Contribution:** Solo project — designed architecture, implemented parser/analyzer/LLM grounding/CLI/Streamlit UI, wrote 12 pytest unit tests, and produced demo assets.

---

## 5. Final 2-Step Checklist Before Clicking Submit

1. **Push to a public GitHub repository** (commands below):
   ```bash
   cd /Users/mac/.gemini/antigravity/scratch/pr-sentinel
   git init
   git add .
   git commit -m "feat: initial PR-Sentinel release for GHW Open Source & AI OpenBuild"
   gh repo create pr-sentinel --public --source=. --push
   ```
2. **Upload `assets/pr_sentinel_demo.mp4`** to YouTube (Unlisted/Public) or Loom, and upload `assets/screenshot_1_risk_findings.png` + `assets/screenshot_2_hallucination_fallback.png` to Devpost.
