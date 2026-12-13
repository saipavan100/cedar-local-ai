"""Cedar visible Playwright browser interaction engine."""

import ipaddress
import re
import socket
from pathlib import Path
from urllib.parse import urlsplit

from config import config

BLOCKED_HINTS = (
    "login", "signin", "sign-in", "bank",
    "password", "credential", "checkout",
)


class BrowserAgent:
    def __init__(self):
        self.workspace = Path(config.get("workspace.root")).resolve()

    def _check_url(self, url):
        if not isinstance(url, str) or len(url) > 2048:
            raise PermissionError("Invalid URL.")

        parsed = urlsplit(url.strip())

        if parsed.scheme.lower() not in ("http", "https"):
            raise PermissionError("Only HTTP and HTTPS URLs are allowed.")

        if not parsed.hostname or parsed.username or parsed.password:
            raise PermissionError("Invalid URL or embedded credentials.")

        try:
            port = parsed.port
        except ValueError as exc:
            raise PermissionError("Invalid URL port.") from exc

        if port not in (None, 80, 443):
            raise PermissionError("Only standard HTTP/HTTPS ports are allowed.")

        host = parsed.hostname.rstrip(".").lower()

        if host == "localhost" or host.endswith(
            (".localhost", ".local", ".internal", ".test")
        ):
            raise PermissionError("Local and internal hosts are blocked.")

        sensitive = (parsed.path + "?" + parsed.query).lower()
        if any(term in sensitive for term in BLOCKED_HINTS):
            raise PermissionError("Sensitive login, banking and checkout pages are blocked.")

        try:
            addresses = [ipaddress.ip_address(host)]
        except ValueError:
            if not re.fullmatch(r"[a-z0-9.-]+", host):
                raise PermissionError("Invalid hostname.")
            if ".." in host or host.startswith(".") or host.endswith("."):
                raise PermissionError("Invalid hostname.")
            try:
                resolved = socket.getaddrinfo(
                    host,
                    port or (443 if parsed.scheme == "https" else 80),
                    type=socket.SOCK_STREAM,
                )
                addresses = [
                    ipaddress.ip_address(item[4][0]) for item in resolved
                ]
            except (OSError, ValueError) as exc:
                raise PermissionError("Could not safely resolve public hostname.") from exc

        if not addresses or any(not item.is_global for item in addresses):
            raise PermissionError("Private, loopback and reserved IPs are blocked.")

        return url.strip()

    def smoke_test(self):
        from playwright.sync_api import sync_playwright
        with sync_playwright() as p:
            browser = p.chromium.launch(headless=False)
            page = browser.new_page()
            page.goto("about:blank")
            assert page.title() == ""
            browser.close()
        return True

    def run_task(self, task):
        if not isinstance(task, dict):
            raise ValueError("Invalid browser task.")

        url = self._check_url(task.get("url"))
        operation = task.get("operation", "open")
        query = task.get("query", "")
        interaction = task.get("interaction", "")

        if operation not in ("open", "search", "read", "screenshot"):
            raise ValueError("Unsupported browser operation.")

        from playwright.sync_api import sync_playwright

        self.workspace.mkdir(parents=True, exist_ok=True)

        with sync_playwright() as p:
            browser = p.chromium.launch(
                headless=False,
                args=["--disable-dev-shm-usage"],
            )
            context = browser.new_context(
                accept_downloads=False,
                service_workers="block",
                ignore_https_errors=False,
            )

            try:
                page = context.new_page()
                page.set_default_navigation_timeout(30000)
                page.set_default_timeout(10000)

                def guard(route):
                    try:
                        request_url = route.request.url
                        scheme = urlsplit(request_url).scheme.lower()
                        if scheme in ("data", "blob", "about"):
                            route.continue_()
                            return
                        self._check_url(request_url)
                        route.continue_()
                    except Exception:
                        route.abort()

                page.route("**/*", guard)
                page.goto(url, wait_until="domcontentloaded", timeout=30000)

                if operation == "search" and query:
                    # Search is performed by navigating to a search URL
                    # prepared by Cedar, not by submitting arbitrary forms.
                    pass

                if interaction == "scroll":
                    page.mouse.wheel(0, 700)
                elif interaction.startswith("click:"):
                    text = interaction[6:][:120]
                    page.get_by_text(text, exact=False).first.click(timeout=8000)

                result = {
                    "status": "browser_open",
                    "url": page.url,
                    "title": page.title()[:300],
                    "message": "Chromium is open. Close its window when finished.",
                }

                if operation == "read":
                    result["text"] = page.locator("body").inner_text()[:8000]

                if operation == "screenshot":
                    filename = "browser-" + __import__("uuid").uuid4().hex + ".png"
                    output = (self.workspace / filename).resolve()
                    if output.parent != self.workspace:
                        raise PermissionError("Screenshot path escaped workspace.")
                    page.screenshot(path=str(output), full_page=True)
                    result["path"] = str(output)

                # Keep the visible window alive. The worker thread, not the
                # FastAPI request thread, waits for the user to close it.
                page.wait_for_event("close", timeout=0)
                return result

            finally:
                try:
                    context.close()
                except Exception:
                    pass
                try:
                    browser.close()
                except Exception:
                    pass
