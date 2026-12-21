"""One installed Playwright MCP process per isolated Cedar browser.

Only navigation and a fixed YouTube player control are exported. Never dispatch arbitrary model-provided RPC.
"""
import json
import os
from pathlib import Path
import queue
import shutil
import subprocess
import threading
import time
from agents import jobs


def installed():
    home = Path.home()
    base = home / "AppData/Local/npm-cache/_npx"
    options = [home / "AppData/Roaming/npm/node_modules/@playwright/mcp/cli.js",
               *sorted(base.glob("*/node_modules/@playwright/mcp/cli.js"),
                       key=lambda p:p.stat().st_mtime, reverse=True)]
    override = os.environ.get("CEDAR_PLAYWRIGHT_MCP")
    if override:
        options = [Path(override)]
    if shutil.which("node"):
        return next((p for p in options if p.is_absolute() and p.is_file()), None)


class Bridge:
    def __init__(self, cli, profile, page):
        port, endpoint = (Path(profile)/"DevToolsActivePort").read_text().splitlines()[:2]
        self.page = page
        self.replies = queue.Queue()
        self.sequence = 0
        self.process = subprocess.Popen(
            [shutil.which("node"), str(cli), "--cdp-endpoint", f"ws://127.0.0.1:{int(port)}{endpoint}",
             "--output-dir", profile, "--snapshot-mode", "none", "--no-webmcp"],
            stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
            cwd=profile, creationflags=getattr(subprocess,"CREATE_NO_WINDOW",0))
        threading.Thread(target=self._read, daemon=True).start()
        try:
            self.call("initialize", {"protocolVersion":"2025-06-18","capabilities":{},
                                      "clientInfo":{"name":"Cedar","version":"0.8"}})
            self.send({"method":"notifications/initialized"})
            tools = self.call("tools/list",{})["tools"]
            if not any(t["name"]=="browser_navigate" for t in tools):
                raise RuntimeError("Playwright MCP has no browser_navigate tool.")
        except BaseException:
            self.close()
            raise

    def _read(self):
        try:
            for line in self.process.stdout:
                try:
                    self.replies.put(json.loads(line))
                except ValueError:
                    continue
        finally:
            self.replies.put(None)

    def send(self, data):
        self.process.stdin.write((json.dumps({"jsonrpc":"2.0",**data})+"\n").encode())
        self.process.stdin.flush()

    def call(self, method, params):
        self.sequence += 1
        self.send({"id":self.sequence,"method":method,"params":params})
        deadline = time.monotonic() + (35 if method=="tools/call" else 10)
        while time.monotonic() < deadline:
            jobs.check()
            self.page.wait_for_timeout(35)  # Keep Cedar's route guards running.
            try:
                reply = self.replies.get_nowait()
            except queue.Empty:
                continue
            if reply is None:
                raise RuntimeError("Playwright MCP exited. Check the installed CLI.")
            if reply.get("id") != self.sequence:
                continue
            if "error" in reply:
                raise RuntimeError(str(reply["error"].get("message"))[:200])
            return reply["result"]
        raise TimeoutError("Playwright MCP timed out during "+method)

    def navigate(self, url):
        result = self.call("tools/call", {"name":"browser_navigate","arguments":{"url":url}})
        if result.get("isError"):
            raise RuntimeError("Playwright MCP navigation failed. "+result["content"][0]["text"][:200])

    def play_button(self):
        result = self.call("tools/call", {"name":"browser_click","arguments":{
            "target":"#movie_player .ytp-play-button","element":"YouTube play button"}})
        if result.get("isError"):
            raise RuntimeError("Playwright MCP could not click the YouTube player. "+result["content"][0]["text"][:160])

    def close(self):
        self.process.stdin.close()
        try:
            self.process.wait(timeout=1)
        except subprocess.TimeoutExpired:
            self.process.kill()
            self.process.wait()
