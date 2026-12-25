"""Optional smoke test. Real browser, synthetic HTML, no external network."""
import unittest
from unittest.mock import Mock, patch
from experimental.website import extract_policy_from_url


class PreviewTests(unittest.TestCase):
    def test_preview(self):
        url = "https://rules.example.org/event"
        html = """<nav>Ignore navigation</nav><main><h1>Students only</h1><h2>Eligibility</h2>
          <p>Minimum age is 18.</p><p hidden>Stale text</p>
          <script>document.body.innerHTML = 'run script'</script>
          <footer><p>Ignore footer</p></footer></main>"""
        fixture = Mock(status=200, headers={"content-type": "text/html"})
        fixture.text.return_value = html
        with patch.dict("os.environ", {"GROUNDCHECK_PAGES": url}), \
                patch("playwright.sync_api.APIRequestContext.get", return_value=fixture) as get:
            data = extract_policy_from_url(url)
            get.assert_called_once_with(url, max_redirects=0, timeout=10000)
            self.assertEqual(data["text"], "# Students only\n## Eligibility\nMinimum age is 18.")
            self.assertEqual(data["status"], "UNREVIEWED")
            with self.assertRaises(ValueError):
                extract_policy_from_url(url + "/another-page")

    def test_redirect_and_non_html(self):
        url = "https://rules.example.org/event"
        with patch.dict("os.environ", {"GROUNDCHECK_PAGES": url}), \
                patch("playwright.sync_api.APIRequestContext.get") as get:
            for status, mime in [(301, "text/html"), (200, "application/pdf"), (200, "text/htmlx")]:
                get.return_value = Mock(status=status, headers={"content-type": mime})
                with self.subTest(status=status, mime=mime), self.assertRaisesRegex(ValueError, "HTML"):
                    extract_policy_from_url(url)
