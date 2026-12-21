import json

import pytest

from agents import desktop_automation as desktop
from agents.agent_loop import ACTION_SIGNAL, CONTEXT_SIGNAL, run_agent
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


def planned(*calls):
    return {"role": "assistant", "content": json.dumps([
        {"name": name, "arguments": args} for name, args in calls
    ])}


def action_then(*replies):
    return FakeModel({"role": "assistant", "content": ACTION_SIGNAL}, *replies)


@pytest.fixture
def queued(monkeypatch):
    seen = []

    def fake_queue(app, url=None):
        seen.append((desktop.normalize_app(app), url))
        return {"status": "awaiting_approval", "message": f"Queued: open {app} {url or ''}".strip()}

    monkeypatch.setattr(desktop, "queue_action", fake_queue)
    return seen


def test_plain_answer_does_not_call_tools(queued):
    model = FakeModel({"role": "assistant", "content": "A list is mutable."})
    run = run_agent(model, "what is a python list?")
    assert run == {"answer": "A list is mutable.", "steps": []}
    assert model.calls[0]["tools"] is None
    assert queued == []


def test_greeting_with_old_plan_stays_tool_free(queued):
    context = ("RECENT CONVERSATION:\nUser: open calculator\n"
               "Assistant: Plan (nothing was run):\n1. open calculator")
    model = FakeModel({"role": "assistant", "content": "Hello! How can I help?"})
    run = run_agent(model, "hello", context=context)
    sent = model.calls[0]["messages"][1]["content"]
    assert run == {"answer": "Hello! How can I help?", "steps": []}
    assert model.calls[0]["tools"] is None
    assert sent == "hello"
    assert queued == []


def test_stale_context_cannot_authorize_window_read(queued):
    context = ("RECENT CONVERSATION:\nUser: open Calculator, Notepad, Settings, Spotify\n"
               "Assistant: Plan (nothing was run):\n1. open Calculator")
    model = FakeModel({"role": "assistant", "content": ACTION_SIGNAL},
                      native("list_windows"),
                      {"role": "assistant", "content": "No windows are open."})
    run = run_agent(model, "I said hello why are you running and planning?", context=context)
    assert run["steps"] == []
    assert "didn't run or queue anything" in run["answer"]
    assert model.calls[0]["tools"] is None
    assert model.calls[1]["tools"] is None
    sent = model.calls[1]["messages"][1]["content"]
    assert sent.index("CURRENT REQUEST") < sent.index("HISTORICAL CONTEXT")
    assert "previous plan omitted" in sent
    assert "1. open Calculator" not in sent
    assert queued == []


def test_app_mentioned_without_request_stays_tool_free(queued):
    model = FakeModel(
        {"role": "assistant", "content": "You mentioned Calculator, but didn't ask me to open it."},
    )
    run = run_agent(model, "I mentioned Calculator; I didn't ask you to open it.")
    assert run["steps"] == []
    assert "didn't ask me to open it" in run["answer"]
    assert model.calls[0]["tools"] is None
    assert queued == []


def test_native_tool_call_queues_and_stops(queued):
    model = action_then(native("search_web", query="lofi beats", site="youtube", browser="brave"))
    run = run_agent(model, "play some lofi in brave")
    assert queued == [("brave", "https://www.youtube.com/results?search_query=lofi+beats")]
    assert run["answer"].startswith("Queued")
    assert len(model.calls) == 2  # intent gate, then tool selection


def test_direct_open_request_survives_intent_gate_false_negative(queued):
    model = FakeModel(
        {"role": "assistant", "content": "I can help with that."},
        native("launch_app", app="Calculator"),
    )
    run = run_agent(model, "open calculator", mode="manual")

    assert queued == [("calculator", None)]
    assert run["steps"][0]["tool"] == "launch_app"
    assert len(model.calls) == 2


@pytest.mark.parametrize("browser", ["brave", "edge"])
def test_informal_search_request_uses_explicit_browser(queued, browser):
    model = FakeModel(
        {"role": "assistant", "content": "I can help with that."},
        native("search_web", query="manga", site="wikipedia", browser="chrome"),
    )
    run = run_agent(model, f"can u open {browser} search for mange", mode="manual")

    assert queued == [(browser, "https://www.google.com/search?q=manga")]
    assert run["steps"][0]["args"]["browser"] == browser
    assert run["steps"][0]["args"]["site"] == "google"


def test_explicit_action_replans_tool_call_from_intent_gate(queued):
    proposed = native("search_web", query="mange", browser="chrome")
    model = FakeModel(proposed, proposed)
    run = run_agent(model, "can u open brave search for mange", mode="manual")

    assert queued == [("brave", "https://www.google.com/search?q=mange")]
    assert run["steps"][0]["tool"] == "search_web"


def test_compound_request_queues_app_and_youtube(queued):
    model = action_then(planned(
        ("launch_app", {"app": "Calculator"}),
        ("open_website", {"url": "https://www.youtube.com"}),
    ))
    run = run_agent(model, "open calculator and youtube", mode="manual")

    assert queued == [
        ("calculator", None),
        ("chrome", "https://www.youtube.com"),
    ]
    assert [step["tool"] for step in run["steps"]] == ["launch_app", "open_website"]
    assert all(step["result"]["status"] == "awaiting_approval" for step in run["steps"])


def test_compound_request_handles_app_typo_and_youtube_play(queued):
    model = action_then(planned(
        ("launch_app", {"app": "Calculator"}),
        ("launch_app", {"app": "Chrome"}),
        ("search_web", {"query": "telugu songs", "site": "youtube", "browser": "chrome"}),
    ))
    request = (
        "open calculaor and also open chrome and in chrome open youtube "
        "and play telugu songs"
    )
    run = run_agent(model, request, mode="manual")

    assert queued == [
        ("calculator", None),
        ("chrome", "https://www.youtube.com/results?search_query=telugu+songs"),
    ]
    assert [step["tool"] for step in run["steps"]] == ["launch_app", "search_web"]


def test_model_plans_all_requested_actions_and_dedupes_browser_launch(queued):
    request = "open calculator and chrome, then search YouTube for Telugu songs"
    model = action_then(planned(
        ("launch_app", {"app": "Calculator"}),
        ("launch_app", {"app": "Chrome"}),
        ("search_web", {"query": "Telugu songs", "site": "youtube", "browser": "chrome"}),
    ))
    run = run_agent(model, request, mode="manual")

    assert queued == [
        ("calculator", None),
        ("chrome", "https://www.youtube.com/results?search_query=Telugu+songs"),
    ]
    assert [step["tool"] for step in run["steps"]] == ["launch_app", "search_web"]
    assert "search_web" in model.calls[1]["messages"][0]["content"]


def test_tool_call_written_as_text_with_wrapped_args(queued):
    # Real output seen from qwen2.5-coder:3b
    text = '{"name": "launch_app", "arguments": {"app": {"type": "string", "value": "VS Code"}}}'
    run = run_agent(action_then({"role": "assistant", "content": text}), "open vs code")
    assert queued == [("vscode", None)]
    assert run["steps"][0]["tool"] == "launch_app"


def test_text_tool_call_followed_by_more_text(queued):
    text = ('```json\n{"name": "launch_app", "arguments": {"app": "notepad"}}\n```\n'
            'Then:\n```python\ndef f(): return {"a": 1}\n```')
    run_agent(action_then({"role": "assistant", "content": text}), "open notepad")
    assert queued == [("notepad", None)]


def test_description_wrapped_args_are_unwrapped(queued):
    # Also seen from qwen2.5-coder:3b
    result = call_tool("launch_app", {"app": {"type": "string", "description": "notepad"}})
    assert result["status"] == "awaiting_approval"
    assert queued == [("notepad", None)]


def test_error_goes_back_to_model_which_recovers(queued):
    model = action_then(native("launch_app", app="photoshop"),
                        {"role": "assistant", "content": "Photoshop isn't available."})
    run = run_agent(model, "open photoshop")
    assert "error" in run["steps"][0]["result"]
    assert run["answer"] == "Photoshop isn't available."
    assert model.calls[2]["messages"][-1]["role"] == "tool"


def test_invented_tool_gets_error_then_model_answers(queued):
    invented = '{"name": "convert_units", "arguments": {"value": 5}}'
    model = action_then({"role": "assistant", "content": invented},
                        {"role": "assistant", "content": "36"})
    run = run_agent(model, "what's 15 percent of 240?")
    assert "unknown tool" in run["steps"][0]["result"]["error"]
    assert run["answer"] == "36"


def test_fake_queued_text_is_retried_as_real_call(queued):
    fake = {"role": "assistant", "content": "Queued: open notepad. Approve it in the panel."}
    model = action_then(fake, native("launch_app", app="notepad"))
    run = run_agent(model, "open notepad")
    assert queued == [("notepad", None)] and run["steps"][0]["tool"] == "launch_app"


def test_queued_replies_hidden_from_history(queued):
    model = FakeModel({"role": "assistant", "content": CONTEXT_SIGNAL},
                      {"role": "assistant", "content": "ok"})
    ctx = ("RECENT CONVERSATION:\nUser: open notepad\nAssistant: Queued: open notepad. Approve it.\n"
           "```\ncode\n```\nUser: thanks\nAssistant: welcome")
    run_agent(model, "hi", context=ctx)
    sent = model.calls[1]["messages"][1]["content"]
    assert "Queued" not in sent and "code" not in sent
    assert "Assistant: (used a tool)\nUser: thanks" in sent


def test_context_dependent_chat_has_no_tools(queued):
    model = FakeModel({"role": "assistant", "content": CONTEXT_SIGNAL},
                      {"role": "assistant", "content": "You asked me to explain Docker."})
    run = run_agent(model, "what did I ask earlier?", context="User: explain Docker")
    assert run == {"answer": "You asked me to explain Docker.", "steps": []}
    assert model.calls[1]["tools"] is None
    assert queued == []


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
    run_agent(action_then(native("open_website", url="https://www.lofi.fm")), "play some lofi music")
    assert queued == [("chrome", "https://www.google.com/search?q=play+some+lofi+music")]


def test_mentioned_url_is_opened(queued):
    run_agent(action_then(native("open_website", url="https://github.com", browser="brave")), "take me to github.com")
    assert queued == [("brave", "https://github.com")]


def test_named_dotcom_site_is_opened(queued):
    run_agent(action_then(native("open_website", url="https://www.youtube.com")), "open youtube")
    assert queued == [("chrome", "https://www.youtube.com")]
