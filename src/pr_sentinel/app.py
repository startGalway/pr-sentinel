"""Streamlit web dashboard for PR-Sentinel."""

from __future__ import annotations

import os
import streamlit as st

from pr_sentinel.diff_parser import parse_unified_diff
from pr_sentinel.github_fetcher import fetch_github_pr_diff
from pr_sentinel.llm_reviewer import SimulationMode, review_diff
from pr_sentinel.samples import SAMPLE_PRS
from pr_sentinel.static_analyzer import analyze_static

st.set_page_config(page_title="PR-Sentinel", page_icon="🛡️", layout="wide")

st.title("🛡️ PR-Sentinel")
st.caption(
    "Open-source PR risk & test-gap analyzer with Pydantic schema validation, "
    "diff-grounding check, and deterministic fallback."
)

with st.sidebar:
    st.header("Model & Reliability Settings")
    base_url = st.text_input(
        "OpenAI-Compatible Base URL",
        value=os.getenv("PR_SENTINEL_BASE_URL", "http://127.0.0.1:8788/v1"),
    )
    model_name = st.text_input(
        "Model Name",
        value=os.getenv("PR_SENTINEL_MODEL", "glm-4"),
    )
    api_key = st.text_input(
        "API Key",
        value=os.getenv("PR_SENTINEL_API_KEY", "local"),
        type="password",
    )
    simulate_mode: SimulationMode = st.selectbox(  # type: ignore[assignment]
        "Simulate Failure Mode (Demo)",
        options=["none", "timeout", "invalid_json", "hallucinated_file"],
        help="Test how PR-Sentinel catches LLM timeouts, bad JSON, or hallucinated file paths.",
    )

source_tab = st.radio(
    "Input Source",
    options=["Built-in Sample PR", "Paste Unified Diff", "Public GitHub PR URL"],
    horizontal=True,
)

raw_diff = ""
if source_tab == "Built-in Sample PR":
    sample_key = st.selectbox(
        "Choose Sample PR",
        options=list(SAMPLE_PRS.keys()),
        format_func=lambda k: SAMPLE_PRS[k]["title"],
    )
    st.info(SAMPLE_PRS[sample_key]["description"])
    raw_diff = SAMPLE_PRS[sample_key]["diff"]
    with st.expander("View Sample Diff", expanded=False):
        st.code(raw_diff, language="diff")
elif source_tab == "Paste Unified Diff":
    raw_diff = st.text_area("Paste unified git diff", height=240, placeholder="diff --git a/... b/...")
else:
    pr_url = st.text_input("GitHub PR URL", placeholder="https://github.com/owner/repo/pull/123")
    if pr_url and st.button("Fetch PR Diff"):
        try:
            raw_diff = fetch_github_pr_diff(pr_url)
            st.session_state["fetched_diff"] = raw_diff
        except Exception as exc:  # noqa: BLE001
            st.error(f"Failed to fetch PR diff: {exc}")
    raw_diff = st.session_state.get("fetched_diff", raw_diff)

if st.button("🔍 Analyze PR", type="primary", disabled=not raw_diff.strip()):
    parsed = parse_unified_diff(raw_diff)
    static_issues = analyze_static(parsed)
    result = review_diff(
        parsed,
        static_issues,
        base_url=base_url,
        api_key=api_key,
        model=model_name,
        simulate_failure=simulate_mode,
    )

    col1, col2, col3, col4 = st.columns(4)
    col1.metric("Risk Level", result.review.risk_level.value.upper())
    col2.metric("Provenance", result.source.upper())
    col3.metric("Confidence", f"{result.review.confidence:.0%}")
    col4.metric("Changed Files", result.diff_summary["files"])

    if result.source == "fallback":
        st.warning(f"Fallback activated ({result.attempts} attempt(s)): {result.fallback_reason}")
    else:
        st.success(f"LLM review validated in {result.attempts} attempt(s) ({result.latency_ms} ms).")

    st.subheader("Summary")
    st.write(result.review.summary)

    st.subheader(f"Findings ({len(result.review.findings)})")
    if not result.review.findings:
        st.write("No risky patterns detected.")
    for f in result.review.findings:
        loc = f"{f.file_path}:{f.line}" if f.line else f.file_path
        with st.expander(f"[{f.severity.value.upper()}] {loc} — {f.title}", expanded=True):
            st.write(f"**Explanation:** {f.explanation}")
            st.write(f"**Suggested Fix:** {f.suggested_fix}")

    st.subheader(f"Suggested Missing Tests ({len(result.review.missing_tests)})")
    if not result.review.missing_tests:
        st.write("No obvious test gaps detected.")
    for t in result.review.missing_tests:
        st.markdown(f"**{t.target_file}** — {t.scenario}")
        st.code(t.pytest_skeleton, language="python")

    with st.expander("Telemetry & Raw JSON"):
        st.json(result.model_dump())
