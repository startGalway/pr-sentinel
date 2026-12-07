"""Tests for unified diff parsing."""

from pr_sentinel.diff_parser import parse_unified_diff
from pr_sentinel.samples import SAMPLE_PRS


def test_parse_sample_auth_diff():
    parsed = parse_unified_diff(SAMPLE_PRS["auth_sqli_risk"]["diff"])
    assert len(parsed.files) == 1
    f = parsed.files[0]
    assert f.path == "src/auth/users.py"
    assert f.is_test is False
    assert f.additions > 0
    assert any("ADMIN_FALLBACK_TOKEN" in line for _, line in f.added_lines)


def test_parse_multi_file_with_test_detection():
    parsed = parse_unified_diff(SAMPLE_PRS["clean_tested_refactor"]["diff"])
    assert len(parsed.files) == 2
    by_path = {f.path: f for f in parsed.files}
    assert by_path["src/middleware/ratelimit.py"].is_test is False
    assert by_path["tests/test_ratelimit.py"].is_test is True
