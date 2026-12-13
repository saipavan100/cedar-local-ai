import pytest

from agents import desktop_automation as desktop
from agents.agent_loop import run_agent
from agents.tools import call_tool


class FakeModel:
    """Replays scripted assistant messages and records what it was sent."""

    def __init__(self, *replies):
        self.replies = list(replies)
        self.calls = []

    def chat(self, messages, tools=None):
        self.calls.append({"messages": list(messages), "tools": tools})
        return self.replies.pop(0)


def native(name, **args):
    return {"role": "assistant", "content": "", "tool_calls": [{"function": {"name": name, "arguments": args}}]}


@pytest.fixture
def queued(monkeypatch):
    seen = []

    def fake_queue(app, url=None):
        seen.append((desktop.normalize_app(app), url))
        return {"status": "awaiting_approval", "message": f"Queued: open {app} {url or ''}".strip()}

    monkeypatch.setattr(desktop, "queue_action", fake_queue)
    return seen


def test_plain_answer_uses_no_tools(queued):
    model = FakeModel({"role": "assistant", "content": "A list is mutable."})
    run = run_agent(model, "what is a python list?")
    assert run == {"answer": "A list is mutable.", "steps": []}
    assert model.calls[0]["tools"]  # tools were offered
    assert queued == []


def test_native_tool_call_queues_and_stops(queued):
    model = FakeModel(native("search_web", query="lofi beats", site="youtube", browser="brave"))
    run = run_agent(model, "play some lofi in brave")
    assert queued == [("brave", "https://www.youtube.com/results?search_query=lofi+beats")]
    assert run["answer"].startswith("Queued")
    assert len(model.calls) == 1  # no extra model call after queuing


def test_tool_call_written_as_text_with_wrapped_args(queued):
    # Real output seen from qwen2.5-coder:3b
    text = '{"name": "launch_app", "arguments": {"app": {"type": "string", "value": "VS Code"}}}'
    run = run_agent(FakeModel({"role": "assistant", "content": text}), "open vs code")
    assert queued == [("vscode", None)]
    assert run["steps"][0]["tool"] == "launch_app"


def test_text_tool_call_followed_by_more_text(queued):
    text = ('```json\n{"name": "launch_app", "arguments": {"app": "notepad"}}\n```\n'
            'Then:\n```python\ndef f(): return {"a": 1}\n```')
    run_agent(FakeModel({"role": "assistant", "content": text}), "open notepad")
    assert queued == [("notepad", None)]


def test_description_wrapped_args_are_unwrapped(queued):
    # Also seen from qwen2.5-coder:3b
    result = call_tool("launch_app", {"app": {"type": "string", "description": "notepad"}})
    assert result["status"] == "awaiting_approval"
    assert queued == [("notepad", None)]


def test_error_goes_back_to_model_which_recovers(queued):
    model = FakeModel(native("launch_app", app="photoshop"), {"role": "assistant", "content": "Photoshop isn't available."})
    run = run_agent(model, "open photoshop")
    assert "error" in run["steps"][0]["result"]
    assert run["answer"] == "Photoshop isn't available."
    assert model.calls[1]["messages"][-1]["role"] == "tool"


def test_invented_tool_gets_error_then_model_answers(queued):
    invented = '{"name": "convert_units", "arguments": {"value": 5}}'
    model = FakeModel({"role": "assistant", "content": invented}, {"role": "assistant", "content": "36"})
    run = run_agent(model, "what's 15 percent of 240?")
    assert "unknown tool" in run["steps"][0]["result"]["error"]
    assert run["answer"] == "36"


def test_fake_queued_text_is_retried_as_real_call(queued):
    fake = {"role": "assistant", "content": "Queued: open notepad. Approve it in the panel."}
    model = FakeModel(fake, native("launch_app", app="notepad"))
    run = run_agent(model, "open notepad")
    assert queued == [("notepad", None)] and run["steps"][0]["tool"] == "launch_app"


def test_queued_replies_hidden_from_history(queued):
    model = FakeModel({"role": "assistant", "content": "ok"})
    ctx = ("RECENT CONVERSATION:\nUser: open notepad\nAssistant: Queued: open notepad. Approve it.\n"
           "```\ncode\n```\nUser: thanks\nAssistant: welcome")
    run_agent(model, "hi", context=ctx)
    sent = model.calls[0]["messages"][1]["content"]
    assert "Queued" not in sent and "code" not in sent
    assert "Assistant: (used a tool)\nUser: thanks" in sent


def test_fake_queued_never_reaches_user(queued):
    fake = {"role": "assistant", "content": "Queued: open chrome"}
    run = run_agent(FakeModel(*[fake] * 5), "what's 15 percent of 240?")
    assert not run["answer"].startswith("Queued") and run["steps"] == []


def test_system_prompt_is_stable_across_turns(queued):
    a, b = FakeModel({"role": "assistant", "content": "x"}), FakeModel({"role": "assistant", "content": "y"})
    run_agent(a, "hi", context="RECENT: one")
    run_agent(b, "hello", context="RECENT: one\ntwo")
    assert a.calls[0]["messages"][0] == b.calls[0]["messages"][0]  # cacheable prefix


def test_json_answer_that_is_not_a_tool_call_is_kept_as_text(queued):
    text = '{"name": "Alice", "age": 3}'
    run = run_agent(FakeModel({"role": "assistant", "content": text}), "give me sample json")
    assert run["answer"] == text and queued == []


@pytest.mark.parametrize("name,args,error", [
    ("nope", {}, "unknown tool"),
    ("search_web", {}, "missing required"),
    ("search_web", {"query": "x", "site": "bing"}, "site must be"),
    ("search_web", {"query": "x", "browser": "notepad"}, "browser must be"),
    ("launch_app", "vscode", "must be an object"),
])
def test_call_tool_rejects_bad_calls(queued, name, args, error):
    assert error in call_tool(name, args)["error"]
    assert queued == []


@pytest.mark.parametrize("expr,result", [("15% * 240", 36), ("(3+4)*2", 14), ("2^10", 1024), ("-5 + 1.5", -3.5)])
def test_calculate(expr, result):
    assert call_tool("calculate", {"expression": expr})["result"] == result


@pytest.mark.parametrize("expr", ["__import__('os')", "open('x')", "2**999999", "1/0", "a+1"])
def test_calculate_rejects_code(expr):
    assert "error" in call_tool("calculate", {"expression": expr})


def test_echoed_transcript_is_trimmed(queued):
    echoed = "(used a tool)\nUser: how much is 1250 split between 4 people?\nAssistant: Each person gets 312.50."
    assert run_agent(FakeModel({"role": "assistant", "content": echoed}), "split 1250 by 4")["answer"] == "Each person gets 312.50."


def test_invented_url_becomes_search(queued):
    run_agent(FakeModel(native("open_website", url="https://www.lofi.fm")), "play some lofi music")
    assert queued == [("chrome", "https://www.google.com/search?q=play+some+lofi+music")]


def test_mentioned_url_is_opened(queued):
    run_agent(FakeModel(native("open_website", url="https://github.com", browser="brave")), "take me to github.com")
    assert queued == [("brave", "https://github.com")]


def test_named_dotcom_site_is_opened(queued):
    run_agent(FakeModel(native("open_website", url="https://www.youtube.com")), "open youtube")
    assert queued == [("chrome", "https://www.youtube.com")]
