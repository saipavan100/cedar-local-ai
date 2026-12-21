import time

import pytest

from agents import approvals
from agents import desktop_automation as d
from agents.agent_loop import ACTION_SIGNAL, run_agent


class FakeModel:
    def __init__(self, *replies):
        self.replies = list(replies)
        self.calls = []

    def chat(self, messages, tools=None):
        self.calls.append({"messages": list(messages), "tools": tools})
        return self.replies.pop(0)


def call(name, **args):
    return {"role": "assistant", "content": "", "tool_calls": [{"function": {"name": name, "arguments": args}}]}


def action_then(*replies):
    return FakeModel({"role": "assistant", "content": ACTION_SIGNAL}, *replies)


DONE = {"role": "assistant", "content": "Done: Notepad is open."}


@pytest.fixture(autouse=True)
def sandbox(monkeypatch, tmp_path):
    monkeypatch.setattr(approvals, "SETTINGS_FILE", tmp_path / "settings.json")
    monkeypatch.setattr(approvals, "audit", lambda *a: None)
    monkeypatch.setattr(d, "start_apps", lambda: {})
    launched = []
    monkeypatch.setattr(d, "launch_action", lambda item: launched.append(item["app"]) or {"status": "launched"})
    approvals.PENDING.clear()
    yield launched
    approvals.PENDING.clear()


def test_manual_queues_and_waits(sandbox):
    run = run_agent(action_then(call("launch_app", app="notepad")), "open notepad", mode="manual")
    assert sandbox == []
    assert [i["label"] for i in approvals.pending_items()] == ["open notepad"]
    assert run["answer"].startswith("Waiting for your approval: open notepad")
    assert run["steps"][0]["result"]["action_id"]


def test_auto_runs_and_continues(sandbox):
    run = run_agent(action_then(call("launch_app", app="notepad"), DONE), "open notepad", mode="auto")
    assert sandbox == ["notepad"]
    assert approvals.pending_items() == []
    assert run["steps"][0]["result"]["status"] == "done"
    assert run["answer"] == "Done: Notepad is open."


def test_plan_never_queues_or_runs(sandbox):
    plan = {"role": "assistant", "content": "Step 1: open Notepad."}
    run = run_agent(action_then(call("launch_app", app="notepad"), plan), "open notepad", mode="plan")
    assert sandbox == [] and approvals.pending_items() == []
    assert run["steps"][0]["result"]["status"] == "planned"
    assert run["answer"] == "Plan (nothing was run):\n1. open notepad"


def test_plan_mode_does_not_force_tools_for_greeting(sandbox):
    model = FakeModel({"role": "assistant", "content": "Hello! How can I help?"})
    run = run_agent(model, "hello", mode="plan")
    assert run == {"answer": "Hello! How can I help?", "steps": []}
    assert model.calls[0]["tools"] is None
    assert sandbox == [] and approvals.pending_items() == []


def test_plan_still_runs_read_tools(sandbox):
    answer = {"role": "assistant", "content": "36"}
    run = run_agent(action_then(call("calculate", expression="15% * 240"), answer), "15% of 240?", mode="plan")
    assert run["steps"][0]["result"]["result"] == 36


def test_mode_defaults_to_manual_and_persists():
    assert approvals.get_mode() == "manual"
    approvals.set_mode("auto")
    assert approvals.get_mode() == "auto"
    with pytest.raises(ValueError):
        approvals.set_mode("god")
    approvals.SETTINGS_FILE.write_text("not json")
    assert approvals.get_mode() == "manual"  # corrupt settings fail safe


def test_expired_approval_does_not_run(sandbox, monkeypatch):
    action_id = d.queue_action("notepad")["action_id"]
    approvals.PENDING[action_id]["expires"] = time.monotonic() - 1
    with pytest.raises(ValueError, match="expired"):
        approvals.decide(action_id, True)
    assert sandbox == []


def test_auto_never_repeats_an_action(sandbox):
    typing = call("launch_app", app="notepad")
    run = run_agent(action_then(typing, typing, typing), "open notepad", mode="auto")
    assert sandbox == ["notepad"]  # ran once, not three times
    assert run["answer"] == "Done:\n- open notepad"


def test_auto_empty_reply_reports_done(sandbox):
    run = run_agent(action_then(call("launch_app", app="notepad"), {"role": "assistant", "content": ""}),
                    "open notepad", mode="auto")
    assert run["answer"] == "Done:\n- open notepad"


def test_plan_answer_is_written_from_steps(sandbox):
    both = {"role": "assistant", "content": "", "tool_calls": [
        {"function": {"name": "launch_app", "arguments": {"app": "notepad"}}},
        {"function": {"name": "type_text", "arguments": {"window": "Notepad", "text": "hello"}}}]}
    run = run_agent(action_then(both, both), "open notepad and type hello", mode="plan")
    assert run["answer"] == 'Plan (nothing was run):\n1. open notepad\n2. type "hello" into Notepad'
    assert sandbox == [] and approvals.pending_items() == []


def test_plan_collects_steps_across_rounds(sandbox):
    model = action_then(call("launch_app", app="notepad"), call("type_text", window="Notepad", text="hi"),
                        call("type_text", window="Notepad", text="hi"))
    run = run_agent(model, "open notepad and type hi", mode="plan")
    assert run["answer"] == 'Plan (nothing was run):\n1. open notepad\n2. type "hi" into Notepad'
    assert sandbox == [] and approvals.pending_items() == []


def test_auto_typing_requires_review(monkeypatch):
    typed = []
    monkeypatch.setattr(d, "find_window", lambda name: (10, "Notepad"))
    monkeypatch.setattr(d, "type_action", lambda item: typed.append(item["text"]))
    run = run_agent(action_then(call("type_text", window="Notepad", text="hello")),
                    "type hello into Notepad", mode="auto")
    pending = run["steps"][0]["result"]
    assert pending["status"] == "awaiting_approval"
    assert not typed
    approvals.decide(pending["action_id"], True)
    assert typed == ["hello"]


def test_auto_file_write_requires_review(tmp_path, monkeypatch):
    from agents import tools
    from agents.secure_file_tools import SecureFileTools
    (tmp_path / "workspace").mkdir()
    (tmp_path / "data").mkdir()
    files = SecureFileTools(tmp_path)
    monkeypatch.setattr(tools, "get_file_tools", lambda: files)
    run = run_agent(action_then(call("write_file", path="notes.txt", content="hello")),
                    "write hello to notes.txt", mode="auto")
    pending = run["steps"][0]["result"]
    assert pending["status"] == "awaiting_approval"
    assert not (files.workspace / "notes.txt").exists()
    approvals.decide(pending["action_id"], True)
    assert (files.workspace / "notes.txt").read_text() == "hello"


@pytest.mark.parametrize("kind", [None, "unknown", "file", "terminal"])
def test_auto_launch_requires_known_desktop_queue(kind, monkeypatch):
    from agents import agent_loop
    called = []
    def queue(*args, **kwargs):
        return approvals.queue(kind, "test action", lambda: called.append(True))
    monkeypatch.setattr(agent_loop, "call_tool", queue)
    result = run_agent(action_then(call("launch_app", app="notepad")), "open notepad", mode="auto")
    assert result["steps"][0]["result"]["status"] == "awaiting_approval"
    assert not called
