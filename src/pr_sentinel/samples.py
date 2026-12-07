"""Built-in realistic PR diffs for instant offline demos and testing."""

from __future__ import annotations

SAMPLE_PRS: dict[str, dict[str, str]] = {
    "auth_sqli_risk": {
        "title": "PR #42: Add user search & admin token helper",
        "description": "Contains SQL f-string interpolation, hardcoded fallback token, bare except, and missing tests.",
        "diff": """diff --git a/src/auth/users.py b/src/auth/users.py
index 11a2b3c..44d5e6f 100644
--- a/src/auth/users.py
+++ b/src/auth/users.py
@@ -10,6 +10,24 @@ def get_user_by_id(conn, user_id: int):
     return conn.execute("SELECT id, email FROM users WHERE id = ?", (user_id,)).fetchone()
 
+ADMIN_FALLBACK_TOKEN = "sk_live_demo_9988776655"
+
+def search_users(conn, keyword: str):
+    try:
+        rows = conn.execute(f"SELECT id, email FROM users WHERE email LIKE '%{keyword}%'").fetchall()
+        return rows
+    except:
+        return []
+
+def verify_webhook(url: str):
+    import requests
+    return requests.get(url, verify=False, timeout=5)
""",
    },
    "missing_tests_feature": {
        "title": "PR #87: Add tiered discount calculator",
        "description": "Adds 18+ lines of business logic with zero test file changes.",
        "diff": """diff --git a/src/billing/discounts.py b/src/billing/discounts.py
new file mode 100644
index 0000000..9b8a7c6
--- /dev/null
+++ b/src/billing/discounts.py
@@ -0,0 +1,20 @@
+def calculate_discount(subtotal: float, tier: str, coupon: str | None = None) -> float:
+    if subtotal < 0:
+        raise ValueError("subtotal must be non-negative")
+    rate = 0.0
+    if tier == "pro":
+        rate = 0.10
+    elif tier == "enterprise":
+        rate = 0.20
+    if coupon == "GHW2026":
+        rate += 0.05
+    discounted = subtotal * (1.0 - min(rate, 0.30))
+    return round(discounted, 2)
+
+def format_invoice_total(subtotal: float, tier: str) -> str:
+    total = calculate_discount(subtotal, tier)
+    return f"${total:.2f}"
""",
    },
    "clean_tested_refactor": {
        "title": "PR #103: Refactor rate limiter with unit tests",
        "description": "Clean parameterized logic accompanied by unit tests.",
        "diff": """diff --git a/src/middleware/ratelimit.py b/src/middleware/ratelimit.py
index 2233445..6677889 100644
--- a/src/middleware/ratelimit.py
+++ b/src/middleware/ratelimit.py
@@ -1,5 +1,9 @@
 def is_allowed(request_count: int, limit: int) -> bool:
+    if limit <= 0:
+        return False
     return request_count < limit
diff --git a/tests/test_ratelimit.py b/tests/test_ratelimit.py
index 1234567..89abcdef 100644
--- a/tests/test_ratelimit.py
+++ b/tests/test_ratelimit.py
@@ -1,3 +1,7 @@
+from src.middleware.ratelimit import is_allowed
+
 def test_is_allowed_zero_limit():
+    assert is_allowed(0, 0) is False
+    assert is_allowed(1, 5) is True
""",
    },
}
