"""Tool registry: everything the model is allowed to do on the laptop.

Each tool has a short description and parameter schema (sent to the model),
a risk level and the Python function that runs it.
  risk "read": runs immediately, result goes back to the model.
  risk "act":  only queues the action; the user approves it in the dashboard.
"""

import ast
import json
import operator
from dataclasses import dataclass, field
from typing import Any, Callable, Dict, Tuple
from urllib.parse import quote_plus

from agents import approvals, system_tools, terminal
from agents import desktop_automation as desktop
from agents.secure_file_tools import get_file_tools

MAX_RESULT_CHARS = 4000


@dataclass
class Tool:
    name: str
    description: str
    fn: Callable[..., Any]
    risk: str  # "read" or "act"
    params: Dict[str, Tuple[str, str]] = field(default_factory=dict)  # name -> (type, description)
    required: Tuple[str, ...] = ()

    def schema(self) -> Dict[str, Any]:
        return {
            "type": "function",
            "function": {
                "name": self.name,
                "description": self.description,
                "parameters": {
                    "type": "object",
                    "properties": {
                        k: {"type": t, "description": d} for k, (t, d) in self.params.items()
                    },
                    "required": list(self.required),
                },
            },
        }


SEARCH_SITES = {
    "google": "https://www.google.com/search?q=",
    "youtube": "https://www.youtube.com/results?search_query=",
    "github": "https://github.com/search?q=",
    "wikipedia": "https://en.wikipedia.org/w/index.php?search=",
}
SITE_HOME_PAGES = {
    "google": "https://www.google.com",
    "youtube": "https://www.youtube.com",
    "github": "https://github.com",
    "wikipedia": "https://www.wikipedia.org",
}
BROWSERS = ("chrome", "edge", "brave")


def _browser(name):
    app = desktop.normalize_app((name or "").strip() or "chrome")
    if app not in BROWSERS:
        raise ValueError("browser must be one of: " + ", ".join(BROWSERS))
    return app


def search_web(query, site="google", browser="chrome"):
    base = SEARCH_SITES.get((site or "google").strip().lower())
    if not base:
        raise ValueError("site must be one of: " + ", ".join(SEARCH_SITES))
    if not query.strip():
        raise ValueError("query is empty")
    return desktop.queue_action(_browser(browser), base + quote_plus(query.strip()))


def open_website(url, browser="chrome"):
    url = url.strip()
    if "://" not in url:
        url = "https://" + url
    return desktop.queue_action(_browser(browser), url)


def launch_app(app):
    return desktop.queue_action(app)


def list_windows():
    return {"windows": sorted({title for _, title in desktop.visible_windows()})[:40]}


def read_window(window):
    return desktop.read_window_text(window)


def type_text(window, text):
    return desktop.queue_typing(window, text)


_OPS = {ast.Add: operator.add, ast.Sub: operator.sub, ast.Mult: operator.mul,
        ast.Div: operator.truediv, ast.Mod: operator.mod, ast.Pow: operator.pow,
        ast.USub: operator.neg, ast.UAdd: operator.pos}


def calculate(expression):
    """Arithmetic only (no names, calls or attributes), so it is safe to evaluate."""
    expr = expression.replace("%", "/100").replace("x", "*").replace("^", "**")

    def ev(node):
        if isinstance(node, ast.Constant) and type(node.value) in (int, float):
            return node.value
        if isinstance(node, ast.BinOp) and type(node.op) in _OPS:
            left, right = ev(node.left), ev(node.right)
            if isinstance(node.op, ast.Pow) and (abs(right) > 100 or
                    (isinstance(left, int) and left.bit_length() * right > 4096)):
                raise ValueError("exponent too large")
            result = _OPS[type(node.op)](left, right)
            if isinstance(result, complex) or (isinstance(result, int) and result.bit_length() > 4096):
                raise ValueError("result outside supported range")
            return result
        if isinstance(node, ast.UnaryOp) and type(node.op) in _OPS:
            return _OPS[type(node.op)](ev(node.operand))
        raise ValueError("only numbers and + - * / % ^ ( ) are allowed")

    if len(expr) > 200:
        raise ValueError("expression too long")
    try:
        value = ev(ast.parse(expr, mode="eval").body)
    except (SyntaxError, ZeroDivisionError) as exc:
        raise ValueError("cannot calculate: " + str(exc)) from exc
    return {"expression": expression, "result": round(value, 10)}


def list_files(folder="."):
    return {"files": get_file_tools().list_files(folder or ".")}


def read_file(path):
    result = get_file_tools().read_file(path)
    result["content"] = result["content"][:MAX_RESULT_CHARS]
    return result


def write_file(path, content):
    tools = get_file_tools()
    prepared = tools.prepare_write(path, content)
    token = prepared["approval_token"]  # stays server-side; never shown to the model
    result = approvals.queue("file", "write " + prepared["path"], lambda: tools.approve_write(token))
    # Show the content too: small models often "save" code that was only meant to be shown.
    result["preview"] = content[:3000]
    return result


TOOLS = {t.name: t for t in [
    Tool("run_terminal", "Use a Windows terminal for local questions, installed tools, build tasks or diagnostics not covered by another tool. Propose a real command for review. Never guess local state.",
         terminal.command_tool, "act", {"command": ("string","One noninteractive command without secrets"),
         "shell": ("string","powershell (default), pwsh, cmd, wsl, git-bash")}, ("command",)),
    Tool("find_files", "Recursively find local filenames on the laptop. Supply the literal filename fragment, no wildcards. Default all fixed drives.",
         system_tools.find_files, "read", {"name": ("string","Filename fragment"), "drive": ("string","Optional drive letter")}, ("name",)),
    Tool("system_info", "Inspect this computer's OS, processor, disk space, drive letters and installed command paths.",
         system_tools.system_info, "read"),
    Tool("manage_app", "Install, set user PATH or launch Docker Desktop, Git or VS Code. Combine requested steps in one call.",
         system_tools.manage_app, "act", {"app": ("string","docker, git or vscode"),
         "actions": ("string","Comma separated subset of install,path,open. Include only requested actions.")}, ("app","actions")),
    Tool("launch_app", "Open any installed application on the laptop by name, "
         "e.g. Outlook, VS Code, Notepad, Calculator, Settings, Spotify.",
         launch_app, "act", {"app": ("string", "App name as the user said it")}, ("app",)),
    Tool("list_windows", "List the titles of the windows open on the screen.",
         list_windows, "read"),
    Tool("read_window", "Read the visible text of an open window, e.g. the Outlook "
         "inbox, a document or a settings page. Open the app first if needed.",
         read_window, "read", {"window": ("string", "Part of the window title, e.g. Outlook")},
         ("window",)),
    Tool("type_text", "Type text into an open window, e.g. into Notepad. "
         "Use list_windows first if unsure of the window name.",
         type_text, "act",
         {"window": ("string", "Part of the window title, e.g. Notepad"),
          "text": ("string", "Exact text to type")}, ("window", "text")),
    Tool("search_web", "Search the web in a browser. Use for online searches, music, video or "
         "'look up' request. site: google, youtube, github or wikipedia.",
         search_web, "act",
         {"query": ("string", "What to search for"),
          "site": ("string", "google, youtube, github or wikipedia"),
          "browser": ("string", "chrome, edge or brave")}, ("query",)),
    Tool("open_website", "Open a website address named in the user's message, or a well-known "
         "site requested by name (e.g. YouTube -> https://www.youtube.com). "
         "For searches, music or video topics use search_web instead.",
         open_website, "act",
         {"url": ("string", "Website address"), "browser": ("string", "chrome, edge or brave")},
         ("url",)),
    Tool("calculate", "Calculate a math expression, e.g. 15% * 240 or (3+4)*2. "
         "Use for any arithmetic instead of guessing.",
         calculate, "read", {"expression": ("string", "Math expression")}, ("expression",)),
    Tool("list_files", "List files in the Cedar workspace folder. Only when the user asks "
         "what files they have.",
         list_files, "read", {"folder": ("string", "Subfolder, default '.'")}),
    Tool("read_file", "Read or show a text file from the Cedar workspace folder, "
         "e.g. notes.txt or bench.py, when the user names the file.",
         read_file, "read", {"path": ("string", "File path inside the workspace")}, ("path",)),
    Tool("write_file", "Save a text file in the Cedar workspace folder. Only when the user "
         "explicitly asks to save or create a file; to show code, answer in chat.",
         write_file, "act",
         {"path": ("string", "File path inside the workspace"),
          "content": ("string", "Full file content")}, ("path", "content")),
]}

SCHEMAS = [t.schema() for t in TOOLS.values()]


def _clean_args(tool: Tool, args: Any) -> Dict[str, str]:
    if not isinstance(args, dict):
        raise ValueError("arguments must be an object")
    clean = {}
    for key, value in args.items():
        if key not in tool.params:
            continue  # small models add stray keys; ignore them
        if isinstance(value, dict):
            # e.g. {"type": "string", "value": "x"} or {"description": "x"}
            value = next((value[k] for k in ("value", "description", "default") if k in value), value)
        if value is None:
            continue
        clean[key] = value if isinstance(value, str) else str(value)
    missing = [k for k in tool.required if not clean.get(k, "").strip()]
    if missing:
        raise ValueError("missing required argument(s): " + ", ".join(missing))
    return clean


def describe(name: str, a: Dict[str, str]) -> str:
    """Plain-language description of an action, for Plan mode."""
    return {
        "launch_app": lambda: "open " + a.get("app", ""),
        "type_text": lambda: 'type "' + a.get("text", "")[:80] + '" into ' + a.get("window", ""),
        "search_web": lambda: "search " + a.get("site", "google") + ' for "' + a.get("query", "") + '"'
                              + " in " + a.get("browser", "chrome"),
        "open_website": lambda: "open " + a.get("url", "") + " in " + a.get("browser", "chrome"),
        "write_file": lambda: "write " + a.get("path", "") + " in the workspace",
    }.get(name, lambda: name + " " + json.dumps(a, ensure_ascii=False)[:200])()


def call_tool(name: str, args: Any, plan_only: bool = False, *, auto_terminal=False) -> Dict[str, Any]:
    """Validate and run one tool call. Errors come back as data for the model.
    plan_only: action tools are validated but not run or queued (Plan mode)."""
    tool = TOOLS.get(name)
    if tool is None:
        return {"error": "unknown tool " + str(name)[:60] + "; available: " + ", ".join(TOOLS)}
    try:
        clean = _clean_args(tool, args)
        if plan_only and tool.risk == "act":
            return {"status": "planned", "label": describe(name, clean),
                    "message": "Plan mode: would " + describe(name, clean) + " (not run)"}
        if name=="run_terminal" and auto_terminal:
            return terminal.command_tool(**clean,mode="auto")
        result = tool.fn(**clean)
    except (ValueError, OSError, KeyError, ArithmeticError, RuntimeError, TypeError) as exc:
        return {"error": str(exc)[:300]}
    return result if isinstance(result, dict) else {"result": result}
