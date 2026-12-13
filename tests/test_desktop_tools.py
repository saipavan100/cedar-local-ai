import pytest

from agents import approvals
from agents import desktop_automation as d
from agents.tools import call_tool

APPS = {
    "Outlook": "Microsoft.OutlookForWindows_8wekyb3d8bbwe!Microsoft.OutlookforWindows",
    "Settings": "windows.immersivecontrolpanel_cw5n1h2txyewy!microsoft.windows.immersivecontrolpanel",
    "Steam": r"D:\Programs\steam\Steam.exe",
    "Word": "Microsoft.Office.WINWORD.EXE.15",
    "WordPad": "Microsoft.Windows.WordPad",
}
WINDOWS = [(1, "Untitled - Notepad"), (2, "Inbox - Outlook"), (3, "notepad tips - YouTube - Brave")]


@pytest.fixture(autouse=True)
def fake_system(monkeypatch):
    monkeypatch.setattr(d, "start_apps", lambda: APPS)
    monkeypatch.setattr(d, "visible_windows", lambda: WINDOWS)
    approvals.PENDING.clear()
    monkeypatch.setattr(approvals, "audit", lambda *a: None)
    yield
    approvals.PENDING.clear()


@pytest.mark.parametrize("name,app", [
    ("outlook", "Outlook"),
    ("outlok", "Outlook"),        # typo
    ("SETTINGS", "Settings"),
    ("vs code", "vscode"),        # allow-listed exe wins
    ("word", "Word"),             # exact beats WordPad
])
def test_resolve_app(name, app):
    assert d.resolve_app(name)["app"] == app


@pytest.mark.parametrize("name,error", [
    ("teams", "No installed app"),   # must not fuzzy-match Steam
    ("wor", "Several apps match"),
    ("", "empty"),
])
def test_resolve_app_rejects(name, error):
    with pytest.raises(ValueError, match=error):
        d.resolve_app(name)


def test_find_window_prefers_exact_then_substring():
    assert d.find_window("untitled - notepad") == WINDOWS[0]
    assert d.find_window("outlook") == WINDOWS[1]
    with pytest.raises(ValueError, match="Open windows"):
        d.find_window("excel")


def test_launch_and_type_are_queued_not_run():
    launch = call_tool("launch_app", {"app": "outlook"})
    typing = call_tool("type_text", {"window": "Notepad", "text": "hi"})
    assert launch["status"] == typing["status"] == "awaiting_approval"
    labels = sorted(item["label"] for item in approvals.pending_items())
    assert labels == ['open Outlook', 'type "hi" into Untitled - Notepad']


def test_type_text_validation():
    assert "1-2000" in call_tool("type_text", {"window": "Notepad", "text": "x" * 2001})["error"]
    assert "No open window" in call_tool("type_text", {"window": "Excel", "text": "x"})["error"]


def test_rejected_action_never_runs(monkeypatch):
    monkeypatch.setattr(d, "type_action", lambda item: pytest.fail("ran without approval"))
    action_id = d.queue_typing("Notepad", "secret")["action_id"]
    assert approvals.decide(action_id, False)["status"] == "rejected"
    with pytest.raises(KeyError):
        approvals.decide(action_id, True)  # one-shot: cannot approve after rejecting


def test_approved_action_runs_once(monkeypatch):
    ran = []
    monkeypatch.setattr(d, "type_action", lambda item: ran.append(item) or {"typed": True})
    action_id = d.queue_typing("Notepad", "hello")["action_id"]
    assert approvals.decide(action_id, True)["status"] == "done"
    assert ran == [{"window": "Untitled - Notepad", "text": "hello"}]
    with pytest.raises(KeyError):
        approvals.decide(action_id, True)
