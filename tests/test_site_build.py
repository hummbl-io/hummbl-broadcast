"""Test site build and static output for hummbl-broadcast.

These tests are claim-honesty gates, not copy checks. The published site is a
static artifact on a public CDN describing a pipeline that has never completed a
verified real generation run. So the invariants here assert what the build must
*not* say as firmly as what it must say:

  - no fabricated runtime state ("ON AIR", "24/7 ACTIVE", health "healthy")
  - no mock data presented as real audit receipts
  - no claim of cryptographic verification while receipts.py is a plain appender
  - no published price that disagrees with models.PRICE_PER_SECOND
  - strict CSP / Cloudflare Pages _headers / WCAG 2.1 AA / DOM-safe rendering

An earlier revision of this file asserted `assertIn("ON AIR", html)` and
`health["status"] == "healthy"`, which made the false claims load-bearing: being
honest broke the suite. Those assertions are inverted deliberately -- if a
future change reintroduces the strings, these tests must fail.

The build is also redirected into a temp directory. The previous version called
build() against the real repo `public/` in setUp, so running the suite mutated
tracked files (and in a clean checkout rewrote receipts.json to empty).
"""

import hashlib
import json
import re
import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT))

import tools.build_site as bs  # noqa: E402
from hummbl_broadcast.config import CostGovernorConfig  # noqa: E402
from hummbl_broadcast.models import PRICE_PER_SECOND, ModelTier  # noqa: E402

# Strings that assert operational state a static artifact cannot observe.
FORBIDDEN_STATE_STRINGS = [
    "ON AIR",
    "24/7 ACTIVE",
    "Edge Node anvil",
    "APPROVED (Within $10 Cap)",
    # The claim, not the word: "not cryptographically verifiable" must stay legal.
    "verifiable cryptographic audit receipts",
    "cryptographic audit receipts",
]

# JS fallbacks that substituted invented values for absent receipt fields.
FORBIDDEN_FALLBACKS = [
    "r.cost_usd || 0.20",
    "r.model || 'MiniMax-H3'",
    "r.duration_seconds || 4",
    "rec_default",
    "2026-08-31T20:00:00Z",
    ">COMPLETED<",
]


class SiteBuildTestCase(unittest.TestCase):
    """Builds into a temp dir so the suite never mutates tracked public/."""

    def setUp(self):
        self._tmp = TemporaryDirectory()
        tmp_public = Path(self._tmp.name) / "public"
        self._orig = (bs.PUBLIC_DIR, bs.API_DIR)
        bs.PUBLIC_DIR = tmp_public
        bs.API_DIR = tmp_public / "api"
        bs.build()
        self.public = tmp_public
        self.api = tmp_public / "api"

    def tearDown(self):
        bs.PUBLIC_DIR, bs.API_DIR = self._orig
        self._tmp.cleanup()

    def _html(self):
        return (self.public / "index.html").read_text(encoding="utf-8")

    def _js(self):
        return (self.public / "app.js").read_text(encoding="utf-8")

    def _css(self):
        return (self.public / "styles.css").read_text(encoding="utf-8")

    def _headers(self):
        return (self.public / "_headers").read_text(encoding="utf-8")

    def _json(self, name):
        return json.loads((self.api / name).read_text(encoding="utf-8"))


class TestArtifacts(SiteBuildTestCase):
    def test_public_artifacts_exist(self):
        for name in ("index.html", "styles.css", "app.js", "_headers", "404.html"):
            self.assertTrue((self.public / name).exists(), name)
        for name in ("schedule.json", "receipts.json", "summary.json", "health.json"):
            self.assertTrue((self.api / name).exists(), name)

    def test_no_external_scripts(self):
        html = self._html()
        self.assertNotIn("https://cdn.", html)
        self.assertNotIn('<script src="http', html)

    def test_preview_points_to_the_published_design(self):
        page = self._html()
        origin = "https://hummbl-broadcast.pages.dev/"
        self.assertEqual(page.count('rel="canonical"'), 1)
        self.assertIn(f'rel="canonical" href="{origin}"', page)
        self.assertIn(f'property="og:url" content="{origin}"', page)
        for name, prefix in (("property", "og"), ("name", "twitter")):
            self.assertIn(f'{name}="{prefix}:image" content="{origin}broadcast.png"', page)
            title = re.search(fr'{name}="{prefix}:title" content="([^"]+)"', page)[1]
            self.assertIn("not broadcasting", title.lower())
            desc = re.search(fr'{name}="{prefix}:description" content="([^"]+)"', page)[1]
            self.assertIn("mock adapter", desc)
        static = REPO_ROOT / "public"
        self.assertTrue((static / "favicon.svg").is_file())
        png = (static / "broadcast.png").read_bytes()
        self.assertEqual(png[:8], b"\x89PNG\r\n\x1a\n")
        self.assertEqual(int.from_bytes(png[16:20], "big"), 1200)
        self.assertEqual(int.from_bytes(png[20:24], "big"), 630)
        missing = (self.public / "404.html").read_text("utf-8")
        self.assertEqual(missing, (static / "404.html").read_text("utf-8"))
        self.assertNotIn("broadcast.hummbl.dev", missing)
        for markup in (page, missing):
            self.assertEqual(markup.count('rel="icon" type="image/svg+xml" href="/favicon.svg"'), 1)
        self.assertIn('href="/">Return to HUMMBL Broadcast</a>', missing)
        self.assertIn('content="noindex, follow"', missing)
        for file in ("schedule", "receipts", "summary", "health"):
            self.assertRegex(
                page,
                fr'href="/api/{file}\.json"[^>]+aria-label="View {file} JSON [^"]+">',
            )

    def test_identifying_copy_present(self):
        html = self._html()
        self.assertIn("HUMMBL Broadcast", html)
        self.assertIn("Morning Fleet SITREP", html)


class TestSecurityHeadersAndAccessibility(SiteBuildTestCase):
    def test_strict_csp_no_inline_code_or_styles(self):
        html = self._html()
        js = self._js()
        self.assertNotIn("<style", html)
        self.assertIsNone(re.search(r'\sstyle="', html))
        self.assertIsNone(re.search(r"\son(?:click|change|input|keydown|load)=", html))
        # Only inert application/json bootstrap + external /app.js allowed.
        inline_scripts = re.findall(r"<script([^>]*)>(.*?)</script>", html, re.S)
        for attrs, body in inline_scripts:
            if body.strip():
                self.assertIn('type="application/json"', attrs)
        self.assertNotIn(".innerHTML", js)
        target_blanks = re.findall(r'<a\s[^>]*target="_blank"[^>]*>', html)
        self.assertGreater(len(target_blanks), 0)
        for target_blank in target_blanks:
            self.assertIn('rel="noopener noreferrer"', target_blank)

    def test_cloudflare_pages_headers_and_committed_sync(self):
        headers = self._headers()
        self.assertIn("Content-Security-Policy: default-src 'none'; script-src 'self'; style-src 'self';", headers)
        self.assertNotIn("unsafe-inline", headers)
        self.assertIn("Strict-Transport-Security:", headers)
        self.assertIn("X-Frame-Options: DENY", headers)
        self.assertIn("no-transform", headers)
        self.assertIn("! Cache-Control", headers)
        self.assertIn("! Cross-Origin-Resource-Policy", headers)
        self.assertNotIn("/404.html", headers)

        # Verify committed public/ assets match build_site.py constants and ?v= hashes.
        committed = REPO_ROOT / "public"
        self.assertEqual((committed / "styles.css").read_text(encoding="utf-8"), bs.STYLES_CSS)
        self.assertEqual((committed / "app.js").read_text(encoding="utf-8"), bs.APP_JS)
        self.assertEqual((committed / "_headers").read_text(encoding="utf-8"), bs.PAGES_HEADERS)

        css_hash = hashlib.sha256(bs.STYLES_CSS.encode("utf-8")).hexdigest()[:12]
        js_hash = hashlib.sha256(bs.APP_JS.encode("utf-8")).hexdigest()[:12]
        committed_html = (committed / "index.html").read_text(encoding="utf-8")
        committed_404 = (committed / "404.html").read_text(encoding="utf-8")
        self.assertIn(f'/styles.css?v={css_hash}', committed_html)
        self.assertIn(f'/app.js?v={js_hash}', committed_html)
        self.assertIn(f'/styles.css?v={css_hash}', committed_404)
        self.assertIn('content="noindex, follow"', committed_404)

    def test_accessibility_semantics_and_wrangler(self):
        html = self._html()
        css = self._css()
        self.assertIn('href="#main-content"', html)
        self.assertIn('role="tablist"', html)
        self.assertIn('role="tabpanel"', html)
        for field_id in ("promptInput", "adapterSelect", "durationSelect", "resSelect"):
            self.assertIn(f'for="{field_id}"', html)
        self.assertIn(":focus-visible", css)
        self.assertIn("prefers-reduced-motion", css)

        wrangler = (REPO_ROOT / "wrangler.toml").read_text(encoding="utf-8")
        self.assertIn('compatibility_date = "2026-09-05"', wrangler)


class TestNoFabricatedRuntimeState(SiteBuildTestCase):
    def test_html_does_not_claim_to_be_live(self):
        html = self._html()
        js = self._js()
        for bad in FORBIDDEN_STATE_STRINGS:
            self.assertNotIn(bad, html, f"page asserts unobservable state: {bad!r}")
            self.assertNotIn(bad, js, f"script asserts unobservable state: {bad!r}")

    def test_html_declares_not_broadcasting(self):
        html = self._html()
        self.assertIn("NOT BROADCASTING", html)
        self.assertIn("PRE-ALPHA", html)
        self.assertIn("No playback clock", html)
        self.assertNotIn("24/7 AI-Generated", html)

    def test_html_disclaims_receipt_verifiability(self):
        """Positive counterpart: the page must say what the receipts are not."""
        html = self._html()
        self.assertIn("not cryptographically verifiable", html)
        self.assertIn("specified but not implemented", html)

    def test_endpoint_descriptions_do_not_contradict_artifacts(self):
        html = self._html()
        self.assertNotIn("Completed broadcast clip generation audit receipts", html)
        self.assertNotIn("Edge service health check and runtime state", html)

    def test_health_endpoint_does_not_claim_healthy(self):
        health = self._json("health.json")
        self.assertNotEqual(health.get("status"), "healthy")
        self.assertEqual(health.get("status"), "not_measured")
        self.assertIs(health.get("is_liveness_probe"), False)
        self.assertIn("disclosure", health)

    def test_summary_reports_real_state(self):
        summary = self._json("summary.json")
        self.assertEqual(summary.get("repo"), "hummbl-broadcast")
        self.assertEqual(summary.get("domain"), "broadcast.hummbl.dev")
        self.assertNotEqual(summary.get("status"), "24/7 ACTIVE")
        self.assertIs(summary.get("is_live"), False)
        self.assertEqual(summary.get("broadcast_state"), "not-broadcasting")
        self.assertEqual(summary.get("verified_real_generation_runs"), 0)
        self.assertEqual(summary.get("benchmarks_status"), "not-run")
        self.assertEqual(summary.get("schedule_blocks_planned"), 4)

    def test_schedule_blocks_are_marked_planned(self):
        schedule = self._json("schedule.json")
        self.assertEqual(len(schedule), 4)
        for block in schedule:
            self.assertEqual(block.get("state"), "planned", block.get("id"))


class TestReceiptHonesty(SiteBuildTestCase):
    def test_receipts_carry_mock_disclosure(self):
        doc = self._json("receipts.json")
        self.assertIsInstance(doc, dict, "bare array lets a consumer read mock as real")
        self.assertEqual(doc.get("data_source"), "mock-adapter")
        self.assertIs(doc.get("is_real_generation"), False)
        self.assertIn("disclosure", doc)
        self.assertIsInstance(doc.get("receipts"), list)

    def test_renderer_does_not_fabricate_absent_fields(self):
        html = self._html()
        js = self._js()
        for bad in FORBIDDEN_FALLBACKS:
            self.assertNotIn(bad, html, f"renderer fabricates receipt data: {bad!r}")
            self.assertNotIn(bad, js, f"script fabricates receipt data: {bad!r}")

    def test_receipt_hashing_not_claimed(self):
        """receipts.py is a plain JSONL appender: no hash, no signature."""
        summary = self._json("summary.json")
        self.assertIs(summary.get("receipt_hashing_implemented"), False)
        src = (REPO_ROOT / "src" / "hummbl_broadcast" / "receipts.py").read_text(
            encoding="utf-8"
        )
        for primitive in ("hashlib", "sha256", "hmac"):
            self.assertNotIn(
                primitive,
                src,
                "receipts.py now implements hashing -- update the published "
                "claims and this gate together",
            )


class TestPublishedPricingMatchesCode(SiteBuildTestCase):
    def test_no_price_disagrees_with_models_table(self):
        """The page once advertised H3 at $0.03/sec against a verified $0.08."""
        html = self._html()
        self.assertNotIn("$0.03/sec", html)
        for tier in (ModelTier.H3, ModelTier.H3_MAX_480P, ModelTier.H3_MAX_768P):
            rendered = f"${PRICE_PER_SECOND[tier]:.2f}/sec"
            self.assertIn(rendered, html, f"{tier} rate missing or stale")

    def test_daily_cap_matches_governor_default(self):
        """Issue #10: the page must not invent a cap the governor does not use."""
        cap = CostGovernorConfig().max_cost_per_day_usd
        rendered = f"${cap:.2f}"
        html = self._html()
        self.assertIn(f"{rendered} / day", html)
        self.assertNotIn("$10.00 / day", html)
        summary = self._json("summary.json")
        self.assertEqual(summary["configured_daily_cost_cap_usd"], cap)
        self.assertEqual(
            summary["cost_cap_source"],
            "hummbl_broadcast.config.CostGovernorConfig.max_cost_per_day_usd",
        )

    def test_latency_is_not_asserted(self):
        html = self._html()
        self.assertNotIn("12-18 seconds", html)
        self.assertIn("not measured", html)


if __name__ == "__main__":
    unittest.main()
