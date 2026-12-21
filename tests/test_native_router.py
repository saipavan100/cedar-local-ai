import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from agents import agent_loop as loop, skill_notes
from api import local_auth


class Model:
    native_router = True

    def __init__(self, reply):
        self.reply = reply
        self.calls = []

    def chat(self, messages, tools=None):
        self.calls.append((list(messages), tools))
        return self.reply


@pytest.mark.parametrize("browser,query", [("Brave", "train tickets"), ("Chrome", "python docs")])
def test_search(monkeypatch, browser, query):
    model = Model({"tool_calls": [{"function": {"name": "search_web", "arguments": {"query": query}}}]})
    monkeypatch.setattr(loop, "call_tool", lambda *a, **kw: {"status":"awaiting_approval", "message":"search", "action_id":"test"})
    result = loop.run_agent(model, f"opne {browser} and look up {query}")
    assert result["steps"][0]["args"]["browser"] == browser.lower()
    assert result["steps"][0]["args"]["query"] == query
    assert len(model.calls) == 1 and model.calls[0][1]


def test_notes(tmp_path, monkeypatch):
    monkeypatch.setattr(skill_notes, "ROOT", tmp_path / "local")
    source = tmp_path / "note.md"
    source.write_text("Use short sentences.")
    skill_notes.install("short", source)
    with pytest.raises(FileExistsError):
        skill_notes.install("short", source)
    with pytest.raises(ValueError):
        skill_notes.install("../escape", source)
    model = Model({"content":"Hello"})
    loop.run_agent(model, "/skill short Hi")
    messages = model.calls[0][0]
    assert messages[-1]["content"] == "Hi"
    assert "Use short sentences." in messages[-2]["content"]


@pytest.mark.parametrize("path", ["/memory/facts", "/conversations", "/generate"])
def test_login(monkeypatch, path):
    monkeypatch.setattr(local_auth, "_api_key", lambda: "test")
    app = FastAPI()
    local_auth.install_auth(app)
    app.get(path)(lambda: {})
    client = TestClient(app)
    assert client.get(path).status_code == 401
    assert client.get(path, headers={"Authorization":"Bearer test"}).status_code == 200


@pytest.mark.parametrize("url", ["https://ample.com", "https://[invalid", "https://user@example.com"])
def test_url(url):
    assert loop._guard_invented_url("open_website", {"url":url}, "open example.com")[0] == "search_web"


def test_auto_browser_search_once(monkeypatch):
    model = Model({"tool_calls": [{"function": {"name": "search_web", "arguments": {"query": "train tickets"}}}]})
    decisions = []
    monkeypatch.setattr(loop, "call_tool", lambda *a, **kw: {"status":"awaiting_approval", "action_id":"one", "kind":"desktop"})
    monkeypatch.setattr(loop.approvals, "decide", lambda key, ok: decisions.append((key, ok)) or {"status":"done"})
    result = loop.run_agent(model, "Look up train tickets using Brave", mode="auto")
    assert decisions == [("one", True)]
    assert result["steps"][0]["args"]["browser"] == "brave"


class Inspector(Model):
    def inspect_goal(self, goal, evidence, history):
        self.evidence = evidence
        return self.decision


@pytest.mark.parametrize("with_tool", [True, False])
def test_incomplete_local_answer_requires_evidence(monkeypatch, with_tool):
    reply = {"tool_calls":[{"function":{"name":"system_info","arguments":{}}}]}
    model = Inspector(reply if with_tool else {"content":"It booted yesterday."})
    model.decision = {"state":"inspect","command":"Get-CimInstance Win32_OperatingSystem | Select LastBootUpTime"}
    monkeypatch.setattr(loop, "call_tool", lambda *a, **kw: {"windows":"11"})
    monkeypatch.setattr(loop.approvals, "queue", lambda kind,label,fn: {
        "message":label, "status":"awaiting_approval", "action_id":"test"})
    result = loop.run_agent(model, "When did my laptop last boot?")
    assert bool(model.evidence) == with_tool
    assert result["steps"][-1]["result"]["status"] == "awaiting_approval"
    assert "LastBootUpTime" in result["answer"] and "yesterday" not in result["answer"]


@pytest.mark.parametrize("decision", [{"state":"covered"}, {}, {"state":"unclear"}])
def test_no_evidence_no_claim(decision):
    model = Inspector({"content":"Your laptop has 8 monitors"})
    model.decision = decision
    result = loop.run_agent(model, "How many monitors are on my laptop?")
    assert "couldn't verify" in result["answer"] and not result["steps"]


def test_resource_question_grounded():
    calls = [("run_terminal",{"command":"Get-Process"})]
    assert loop._request_is_grounded(calls, "- Which applications are consuming the most RAM?")
    assert not loop._request_is_grounded(calls, "What is RAM?")
