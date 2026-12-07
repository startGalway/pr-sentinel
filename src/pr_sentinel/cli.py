"""Command-line interface for PR-Sentinel."""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path

from pr_sentinel.diff_parser import parse_unified_diff
from pr_sentinel.github_fetcher import fetch_github_pr_diff
from pr_sentinel.llm_reviewer import SimulationMode, review_diff
from pr_sentinel.samples import SAMPLE_PRS
from pr_sentinel.static_analyzer import analyze_static


def _load_diff_from_args(args: argparse.Namespace) -> str:
    if args.sample:
        if args.sample not in SAMPLE_PRS:
            raise SystemExit(
                f"Unknown sample '{args.sample}'. Available: {', '.join(SAMPLE_PRS)}"
            )
        return SAMPLE_PRS[args.sample]["diff"]
    if args.diff_file:
        return Path(args.diff_file).read_text(encoding="utf-8")
    if args.pr_url:
        return fetch_github_pr_diff(args.pr_url)
    if args.git_repo:
        proc = subprocess.run(
            ["git", "-C", args.git_repo, "diff", args.git_ref],
            check=True,
            capture_output=True,
            text=True,
        )
        return proc.stdout
    raise SystemExit("Provide one of --sample, --diff-file, --pr-url, or --git-repo.")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="pr-sentinel",
        description="Analyze a PR diff for security risks, test gaps, and LLM-grounded review.",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    analyze = sub.add_parser("analyze", help="Analyze a diff or PR.")
    analyze.add_argument("--sample", choices=list(SAMPLE_PRS.keys()), help="Use a built-in sample PR.")
    analyze.add_argument("--diff-file", help="Path to a unified .diff/.patch file.")
    analyze.add_argument("--pr-url", help="Public GitHub Pull Request URL.")
    analyze.add_argument("--git-repo", help="Local git repository path.")
    analyze.add_argument("--git-ref", default="HEAD~1", help="Git ref to diff against (default: HEAD~1).")
    analyze.add_argument("--base-url", help="OpenAI-compatible API base URL.")
    analyze.add_argument("--model", help="Model name.")
    analyze.add_argument(
        "--simulate-failure",
        choices=["none", "timeout", "invalid_json", "hallucinated_file"],
        default="none",
        help="Simulate an LLM failure mode to verify fallback behavior.",
    )
    analyze.add_argument("--json", action="store_true", help="Output raw JSON.")

    args = parser.parse_args(argv)

    if args.command == "analyze":
        raw_diff = _load_diff_from_args(args)
        parsed = parse_unified_diff(raw_diff)
        static_issues = analyze_static(parsed)
        sim: SimulationMode = args.simulate_failure
        result = review_diff(
            parsed,
            static_issues,
            base_url=args.base_url,
            model=args.model,
            simulate_failure=sim,
        )
        if args.json:
            print(result.model_dump_json(indent=2))
        else:
            print(f"=== PR-Sentinel Review ({result.source.upper()}) ===")
            print(
                f"Risk: {result.review.risk_level.value.upper()} | "
                f"Confidence: {result.review.confidence:.2f} | "
                f"Latency: {result.latency_ms}ms | Attempts: {result.attempts}"
            )
            if result.fallback_reason:
                print(f"Fallback Reason: {result.fallback_reason}")
            print(f"Summary: {result.review.summary}\n")
            print(f"Findings ({len(result.review.findings)}):")
            for f in result.review.findings:
                loc = f"{f.file_path}:{f.line}" if f.line else f.file_path
                print(f"  - [{f.severity.value.upper()}] {loc} — {f.title}")
            print(f"\nMissing Tests ({len(result.review.missing_tests)}):")
            for t in result.review.missing_tests:
                print(f"  - {t.target_file}: {t.scenario}")
        return 0

    return 1


if __name__ == "__main__":
    sys.exit(main())
