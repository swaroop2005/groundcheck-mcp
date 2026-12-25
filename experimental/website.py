"""Opt-in, read-only preview of exact operator-configured public pages."""
import os
from datetime import datetime, timezone
from urllib.parse import urlsplit

SELECT = """() => {
 const root = document.querySelector('main, article, [role="main"]') || document.body;
 const nodes = root.querySelectorAll('h1,h2,h3,h4,h5,h6,p,li,dt,dd,tr');
 return Array.from(nodes).filter(n =>
   !n.closest('nav,footer,aside,[hidden],[aria-hidden=true]') &&
   !n.querySelector('p,li,tr') && n.getClientRects().length &&
   getComputedStyle(n).visibility === 'visible'
 ).map(n => (/^H[1-6]$/.test(n.tagName) ? '#'.repeat(Number(n.tagName[1])) + ' ' : '') +
   n.innerText.trim().replace(/\\s+/g,' ')).filter(Boolean).join('\\n');
}"""


def extract_policy_from_url(url: str) -> dict:
    """Preview a configured public rule page. Never registers or updates policies."""
    approved = os.environ.get("GROUNDCHECK_PAGES", "").split()
    parts = urlsplit(url)
    if (url not in approved or parts.scheme != "https" or not parts.hostname
            or parts.username or parts.password or parts.fragment or parts.port not in (None, 443)):
        raise ValueError("Use an exact organizer-approved public HTTPS URL.")
    try:
        from playwright.sync_api import sync_playwright, Error
    except ImportError as exc:
        raise ValueError("Website preview needs Playwright. Supply direct text or install it.") from exc
    try:
        with sync_playwright() as pw:
            # Fetch just the operator-approved HTML. Render in a fresh, offline page.
            response = pw.request.new_context().get(url, max_redirects=0, timeout=10000)
            mime = response.headers.get("content-type", "").split(";", 1)[0].strip().lower()
            if response.status != 200 or mime != "text/html":
                raise ValueError("Expected a public HTML document without redirects.")
            browser = pw.chromium.launch(channel=os.environ.get("GROUNDCHECK_BROWSER"))
            try:
                page = browser.new_page(service_workers="block", accept_downloads=False,
                                        java_script_enabled=False, offline=True)
                page.route("**/*", lambda route: route.abort())
                page.set_content(response.text(), wait_until="domcontentloaded", timeout=10000)
                text = page.evaluate(SELECT)
            finally:
                browser.close()
    except Error as exc:
        raise ValueError("Preview failed. Check browser setup or supply direct text.") from exc
    if not any(line.strip() and not line.startswith("#") for line in text.splitlines()):
        raise ValueError("No reliable text. Supply a direct reference.")
    return {"url": url, "captured": datetime.now(timezone.utc).isoformat(),
            "status": "UNREVIEWED", "text": text[:40000], "truncated": len(text) > 40000}
