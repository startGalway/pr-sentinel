"""Tests for deterministic static & test-gap analyzer."""

from pr_sentinel.diff_parser import parse_unified_diff
from pr_sentinel.models import RiskLevel
from pr_sentinel.samples import SAMPLE_PRS
from pr_sentinel.static_analyzer import analyze_static


def test_detects_security_and_reliability_issues():
    parsed = parse_unified_diff(SAMPLE_PRS["auth_sqli_risk"]["diff"])
    issues = analyze_static(parsed)
    rule_ids = {i.rule_id for i in issues}
    assert "SEC-001" in rule_ids  # hardcoded token
    assert "SEC-003" in rule_ids  # SQL f-string
    assert "REL-001" in rule_ids  # bare except
    assert "REL-002" in rule_ids  # verify=False
    assert any(i.severity == RiskLevel.CRITICAL for i in issues)


def test_detects_missing_tests_when_only_source_changed():
    parsed = parse_unified_diff(SAMPLE_PRS["missing_tests_feature"]["diff"])
    issues = analyze_static(parsed)
    assert any(i.rule_id == "TST-001" for i in issues)


def test_clean_tested_pr_has_no_issues():
    parsed = parse_unified_diff(SAMPLE_PRS["clean_tested_refactor"]["diff"])
    issues = analyze_static(parsed)
    assert issues == []


def test_ignores_dummy_secrets_in_test_files():
    raw = """diff --git a/tests/test_auth.py b/tests/test_auth.py
index 1111111..2222222 100644
--- a/tests/test_auth.py
+++ b/tests/test_auth.py
@@ -1,2 +1,3 @@
+api_key = "dummy_test_key_12345"
"""
    parsed = parse_unified_diff(raw)
    issues = analyze_static(parsed)
    assert not any(i.rule_id == "SEC-001" for i in issues)
