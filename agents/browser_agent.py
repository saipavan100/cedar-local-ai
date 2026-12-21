"""Cedar visible Playwright browser interaction engine."""

import ipaddress
import re
import socket
from pathlib import Path
from urllib.parse import urlsplit

from config import config
from agents import media, playwright_mcp
import tempfile

BLOCKED_HINTS = (
    "login", "signin", "sign-in", "bank",
    "password", "credential", "checkout",
)


class BrowserAgent:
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

    def __init__(self, headless=False, shared_driver=None):
        self.shared_driver = shared_driver
        self.companions = {}
        self.workspace = Path(config.get("workspace.root"))
        self.headless = headless
        self.mcp = self.profile = None
        self.cli = playwright_mcp.installed()
        self.driver = self.browser = self.page = None
        self.engine = None
        self.links = []

    def close(self):
        try:
            for other in self.companions.values():
                other.close()
            self.companions.clear()
            if self.mcp:
                self.mcp.close()
                self.mcp = None
            if self.browser:
                self.browser.close()
        finally:
            if self.driver and not self.shared_driver:
                self.driver.stop()
            self.driver = self.browser = self.page = None
            if self.profile:
                self.profile.cleanup()
                self.profile = None
            self.engine = None
            self.links = []

    def _guard(self, route):
        try:
            request = route.request
            self._check_url(request.url)
            if request.resource_type in ("websocket", "eventsource"):
                return route.abort()
            if request.is_navigation_request():
                if request.method != "GET":
                    return route.abort()
                response = route.fetch(max_redirects=0, timeout=15000)
                destination = response.headers.get("location")
                if destination and 300 <= response.status < 400:
                    from urllib.parse import urljoin
                    self._check_url(urljoin(request.url, destination))
                return route.fulfill(response=response)
            if (request.method == "POST" and media.player_request(request.url)
                    and urlsplit(request.frame.url).netloc in media.HOSTS):
                return route.fulfill(response=route.fetch(max_redirects=0, timeout=15000))
            if request.method not in ("GET","HEAD","OPTIONS"):
                return route.abort()
            route.continue_()
        except Exception:
            try:
                route.abort()
            except Exception:
                pass

    def _start(self, engine):
        from playwright.sync_api import sync_playwright
        from agents.desktop_automation import resolve_executable
        if self.page and not self.page.is_closed() and self.engine == engine:
            return
        self.close()
        executable = resolve_executable(engine)
        self.driver = self.shared_driver or sync_playwright().start()
        if self.cli:
            self.profile = tempfile.TemporaryDirectory(prefix="cedar-web-",ignore_cleanup_errors=True)
            self.browser = context = self.driver.chromium.launch_persistent_context(
                self.profile.name, executable_path=executable, headless=self.headless,
                args=["--remote-debugging-port=0","--remote-debugging-address=127.0.0.1"],
                accept_downloads=False, service_workers="block")
        else:
            self.browser = self.driver.chromium.launch(executable_path=executable, headless=self.headless)
            context = self.browser.new_context(accept_downloads=False, service_workers="block")
        context.route("**/*", self._guard)
        context.route_web_socket("**/*", lambda ws: ws.close())
        self.page = context.pages[0] if context.pages else context.new_page()
        self.page.set_default_timeout(5000)
        self.page.set_default_navigation_timeout(24000)
        self.page.on("popup", lambda popup: popup.close())
        if self.cli:
            try:
                self.mcp = playwright_mcp.Bridge(self.cli, self.profile.name, self.page)
            except Exception:
                self.close()
                raise
        self.engine = engine

    def _inspect(self):
        page = self.page
        self._check_url(page.url)
        if page.locator('input[type=password]:visible, iframe[src*="recaptcha"]:visible, input[autocomplete="one-time-code"]:visible').count():
            raise PermissionError("Sign-in or human verification is required. Continue in the browser yourself.")
        text = page.locator("body").inner_text(timeout=5000)
        if any(x in text.lower() for x in ("verify you are human", "unusual traffic from", "checking your browser")):
            raise PermissionError("Human verification required. Continue in the browser yourself.")
        self.links = page.evaluate("""() => {
          const links = [], seen = new Set();
          const results = [...document.querySelectorAll('a:has(h3), a[data-testid="result-title"], a#video-title, li.b_algo h2 a, .result__a')];
          const nodes = results.length ? results : [...document.querySelectorAll('main a[href],article a[href],body a[href]')];
          for (const a of nodes) {
            const title = (a.querySelector("h3")?.innerText || a.innerText || a.getAttribute("aria-label") || "").trim();
            if (!title || !a.getClientRects().length || !/^https?:/.test(a.href) || a.hasAttribute("download") || seen.has(a.href)) continue;
            seen.add(a.href);
            links.push({title:title.slice(0,140),url:a.href});
            if (links.length >= 20) break;
          }
          return links;
        }""")
        return {"title":page.title()[:160],"url":page.url,"links":self.links[:10],
                "text":text[:6000], "browser":self.engine}

    def _navigate(self, url):
        self.links = []
        url = self._check_url(url)
        response = None
        if self.mcp:
            responses = []
            def capture(r):
                if r.request.is_navigation_request() and r.frame == self.page.main_frame:
                    responses.append(r)
            self.page.on("response",capture)
            try:
                self.mcp.navigate(url)
            finally:
                self.page.remove_listener("response",capture)
            if responses:
                response = responses[-1]
            elif self.page.url != url:
                raise RuntimeError("Playwright MCP did not confirm the requested navigation.")
        else:
            response = self.page.goto(url, wait_until="domcontentloaded")
        if "/sorry/" in self.page.url and urlsplit(self.page.url).hostname in {"google.com","www.google.com"}:
            raise PermissionError("Google asked for human verification. Complete it in the browser and ask Cedar to read this page.")
        if response and response.status in (404,410):
            return {"url":self.page.url,"title":"Page not found","text":"","links":[],
                    "exit_code":1,"http_status":response.status,"message":"The destination was unavailable."}
        if response and response.status >= 400:
            raise RuntimeError(f"Site returned HTTP {response.status}. No results confirmed.")
        try:
            self.page.wait_for_load_state("load", timeout=2500)
        except Exception:
            pass
        return self._inspect()

    def open_targets(self, result, task):
        from agents import jobs
        from agents.browser_context import paper_url
        target = result["url"]
        statuses = [self.engine.title()+" opened"]
        for engine in task.get("browsers",[]):
            if engine == self.engine:
                continue
            jobs.check()
            if engine not in self.companions:
                self.companions[engine] = BrowserAgent(self.headless,self.driver)
            other = self.companions[engine]
            try:
                other._start(engine)
                page = other._navigate(target)
                if task["op"]=="paper":
                    verified = paper_url(page["url"])==target
                else:
                    verified = page["url"].rstrip("/")==target.rstrip("/")
                if not verified:
                    raise ValueError("Unexpected destination")
                statuses.append(engine.title()+" opened")
            except jobs.Stopped:
                raise
            except Exception as error:
                result["exit_code"] = 1
                statuses.append(engine.title()+" unverified. "+str(error).splitlines()[0][:120])
        result["statuses"] = statuses
        return result

    def execute(self, task):
        import uuid
        page = self.page
        op = task["op"]
        if op == "close":
            self.close()
            return {"message":"Closed this chat's browser session."}
        if op == "play":
            self._start(task.get("browser") or self.engine or "chrome")
            return media.play(self, task)
        if task.get("expected_url") and (not page or page.is_closed() or task["expected_url"] != page.url):
            raise ValueError("The page changed. Ask to read the current page before continuing.")
        if op in ("open","search"):
            self._check_url(task["url"])
            self._start(task.get("browser") or self.engine or "chrome")
            result = self._navigate(task["url"])
            if task.get("browsers"):
                return self.open_targets(result,task)
            if op=="search":
                result["search"] = True
            return result
        if not page or page.is_closed():
            raise ValueError("No Cedar browser is open in this chat. Open a public URL or search first.")
        if task.get("browser") and task["browser"] != self.engine:
            raise ValueError("This chat uses " + self.engine + ". Start a new search to change browsers.")
        self._check_url(page.url)
        if op in ("pause","resume"):
            if not media.watch_url(page.url):
                raise ValueError("Open a YouTube video in this chat first.")
            player = page.locator("#movie_player video.html5-main-video").first
            player.wait_for(state="visible", timeout=4000)
            if op == "pause":
                player.evaluate("v => v.pause()")
                verified = player.evaluate("v => v.paused")
            else:
                player.evaluate("v => { v.play().catch(() => {}); }")
                page.wait_for_timeout(500)
                verified = player.evaluate("v => !v.paused && !v.ended && v.readyState >= 2")
            if not verified:
                raise ValueError("Playback state could not be verified.")
            return {"message":"Video paused." if op=="pause" else "Playback resumed."}
        if op == "play_result":
            return media.play(self, task)
        if op == "paper":
            from agents.browser_context import select_paper, paper_url, normalize_terms
            target = select_paper(self.links,task["topic"])
            if not target:
                return {"message":"No unique title match. Choose a numbered result.", "exit_code":1}
            result = self._navigate(target)
            if paper_url(result["url"]) != target:
                raise ValueError("Could not verify the EasyChair destination.")
            title = result["title"].strip()
            if not normalize_terms(task["topic"]) <= normalize_terms(title):
                title = next((s for s in result["text"].splitlines()
                              if normalize_terms(task["topic"]) <= normalize_terms(s)), "")
            if not title:
                raise ValueError("The page did not confirm the paper title.")
            author = task.get("author","")
            compact = lambda s: re.sub(r"\W","",s.casefold())
            if author and compact(author) not in compact(result["text"][:1800]):
                return {"message":"Title found but the author was not verified. Check "+target,"exit_code":1}
            result.update(url=target,title=title[:165],paper=True,author=author)
            return self.open_targets(result,task)
        if op == "follow":
            index = task["index"] - 1
            if not 0 <= index < len(self.links):
                raise ValueError("That numbered link is unavailable. Ask to list links first.")
            return self._navigate(self.links[index]["url"])
        if op == "back":
            if page.go_back(wait_until="domcontentloaded") is None:
                raise ValueError("There is no previous page.")
        elif op == "scroll":
            page.mouse.wheel(0, -700 if task.get("direction") == "up" else 700)
        elif op in ("click","fill"):
            self._inspect()
            label = task["label"]
            if re.search(r"password|card number|checkout|sign in|log in|buy now|place order|pay now|delete|transfer|submit|send|publish|upload|download|one.time|verification",label,re.I):
                raise PermissionError("Please complete that sensitive action yourself.")
            if op == "click":
                link = page.get_by_role("link",name=label,exact=True)
                button = page.get_by_role("button",name=label,exact=True)
                if link.count()+button.count()!=1:
                    raise ValueError("No unique visible link or button with that exact name.")
                if link.count():
                    from urllib.parse import urljoin
                    href = link.get_attribute("href")
                    if not href or link.get_attribute("download") is not None:
                        raise ValueError("This link cannot be followed.")
                    return self._navigate(urljoin(page.url,href))
                if button.evaluate("e => !!e.form || !!e.closest('form')"):
                    raise PermissionError("Form submission is manual.")
                button.click()
            else:
                field = page.get_by_label(label,exact=True)
                if field.count()!=1 or not field.evaluate("""e => e.matches('textarea,input[type=text],input:not([type]),input[type=search]') &&
                    !/password|passcode|otp|credit|card|token|secret|cc-|one-time|pin/i.test([e.name,e.id,e.autocomplete,e.placeholder].join(' '))"""):
                    raise ValueError("Use one uniquely labelled ordinary text or search field.")
                field.fill(task["value"])
                if field.input_value() != task["value"]:
                    raise ValueError("Field value could not be verified.")
        elif op == "screenshot":
            self._inspect()
            target = self.workspace / ("browser-" + uuid.uuid4().hex + ".png")
            if self.workspace.is_symlink() or self.workspace.is_junction():
                raise PermissionError("Invalid workspace.")
            page.screenshot(path=str(target))
            return {"message":"Saved viewport screenshot to " + str(target)}
        elif op != "read":
            raise ValueError("Unknown browser operation.")
        return self._inspect()
