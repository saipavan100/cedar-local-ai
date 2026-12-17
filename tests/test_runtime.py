from fastapi.testclient import TestClient
import pytest
from api import local_auth, runtime, server
from api.ollama_client import OllamaClient
from agents import approvals, skill_notes
from agents.agent_loop import extract_calls
from agents.tools import call_tool
from memory.manager import MemoryManager


class Runtime:
    def inventory(self):
        return [{"model": "remote", "remote_host": "cloud"}, {"model":"embed"},
                {"model":"custom"}, {"model":"plain"}]

    def inspect_model(self, name):
        return {"capabilities": {"custom":["completion","tools"], "embed":["embedding"],
                                 "plain":["completion"]}[name]}

    def chat(self, messages, tools=None):
        if self.chat_only:
            assert tools is None
            return {"content":"Chat only"}
        assert tools
        return {"content":"Hello from Cedar"}


@pytest.fixture
def api(tmp_path, monkeypatch):
    key = tmp_path / "key"
    key.write_text("test-key")
    monkeypatch.setattr(local_auth, "API_KEY_FILE", key)
    monkeypatch.setattr(approvals, "KEY_FILE", key)
    monkeypatch.setattr(local_auth, "SECRET_FILE", tmp_path / "secret")
    monkeypatch.setattr(runtime, "CHOICE", tmp_path / "choice")
    monkeypatch.setattr(server, "ollama_client", Runtime())
    monkeypatch.setattr(server, "memory_manager", MemoryManager(db_path=tmp_path/"db"))
    monkeypatch.setattr(skill_notes, "ROOT", tmp_path/"notes")
    client = TestClient(server.app)
    assert client.get("/settings/models").status_code == 401
    assert client.post("/auth/login", json={"api_key":"test-key"}).status_code == 200
    return client


def test_models(api):
    data = api.get("/settings/models").json()
    assert data["selected"] == "custom" and data["tools"]
    assert "remote" not in data["models"]
    for model in ["embed", "remote", "missing"]:
        assert api.post("/settings/models", json={"model":model}).status_code == 400
    assert not api.post("/settings/models", json={"model":"plain"}).json()["tools"]
    assert api.get("/settings/models").json()["selected"] == "plain"
    cid = api.post("/conversations", json={}).json()["id"]
    result = api.post(f"/conversations/{cid}/messages", json={"content":"Hello"})
    assert result.json()["response"] == "Chat only"


def test_skills(api):
    data = {"name":"review", "content":"Look for regressions."}
    assert api.post("/settings/skills", json=data).json()["skills"] == ["review"]
    assert api.post("/settings/skills", json=data).status_code == 409
    assert api.delete("/settings/skills/review").json()["skills"] == []
    for name in ["../x", "con", "a.py"]:
        assert api.post("/settings/skills", json={**data, "name":name}).status_code == 400


def test_scoped_recall(tmp_path):
    m = MemoryManager(db_path=tmp_path/"db")
    cid = m.create_conversation()["id"]
    other = m.create_conversation()["id"]
    m.add_message(cid, "user", "Orchid release is Friday.")
    m.add_message(other, "user", "Orchid is private.")
    for i in range(18):
        m.add_message(cid, "user", f"Recent {i}")
    context = m.recall(cid, 'Orchid OR "*', 1800)
    assert "private." not in context and "Recent 17" in context and len(context) <= 1800
    if m.searchable:
        assert "Friday" in context
    m.searchable = False
    assert "Recent 17" in m.recall(cid,"Orchid")


def test_tool_examples_and_arithmetic():
    assert not extract_calls({"content":'{"name":"launch_app","arguments":{"app":"Chrome"}}',
                              "_native_only": True})
    assert not extract_calls({"tool_calls":[{}]})
    assert "error" in call_tool("calculate", {"expression":"((9^99)^99)^99"})
    with pytest.raises(ValueError):
        OllamaClient(host="http://localhost.example.com")


def test_forget(api):
    fact = api.post("/memory/proposals", json={"content":"Use Python"}).json()
    api.post("/memory/proposals/" + str(fact["id"]) + "/decision", json={"approved":True})
    saved = api.get("/memory/facts").json()[0]
    assert api.delete("/memory/facts/" + str(saved["id"])).status_code == 200
    assert not api.get("/memory/facts").json()

def test_delete_chat_and_keep_approved_memory(api):
    cid = api.post("/conversations", json={}).json()["id"]
    api.post(f"/conversations/{cid}/messages",json={"content":"Can you check docker installation?"})
    assert api.get("/conversations").json()[0]["title"] == "Check docker installation?"
    item = api.post("/memory/proposals",json={"content":"Uses Git", "source_conversation_id":cid}).json()
    api.post(f"/memory/proposals/{item['id']}/decision",json={"approved":True})
    server.memory_manager.save_summary(cid,"Test",1)
    assert api.delete("/conversations/"+cid).status_code == 200
    assert api.get("/conversations/"+cid).status_code == 404
    assert api.get("/memory/facts").json()[0]["content"] == "Uses Git"
    with server.memory_manager.connect() as db:
        for table in ("messages","summaries","memory_proposals"):
            assert db.execute("SELECT count(*) FROM "+table).fetchone()[0] == 0
        if server.memory_manager.searchable:
            assert not db.execute("SELECT rowid FROM message_search WHERE message_search MATCH 'docker'").fetchall()


def test_legacy_title(tmp_path):
    db = tmp_path/"test.db"
    manager=MemoryManager(db_path=db)
    cid=manager.create_conversation()["id"]
    manager.add_message(cid,"user","please find a file named sai")
    with manager.connect() as conn:
        conn.execute("UPDATE conversations SET title='New conversation'")
    assert MemoryManager(db_path=db).list_conversations()[0]["title"] == "Find a file named sai"


def test_browser_approval_saved_in_chat(api, monkeypatch,tmp_path):
    from agents import browser_tasks as web
    monkeypatch.setattr(approvals,"AUDIT_FILE",tmp_path/"log")
    monkeypatch.setattr(approvals,"get_mode",lambda:"manual")
    monkeypatch.setattr(web.BrowserAgent,"execute",lambda self,task:{"message":"Read a test page"})
    cid=api.post("/conversations",json={}).json()["id"]
    try:
        run=api.post(f"/conversations/{cid}/messages",json={"content":"open https://1.1.1.1/","browser":True}).json()
        action=run["steps"][0]["result"]["action_id"]
        assert api.post(f"/approvals/{action}/approve").json()["message"]=="Read a test page"
        assert api.get("/conversations/"+cid).json()["messages"][-1]["content"]=="Read a test page"
    finally:
        web.close(cid)


def test_short_filename_query_without_model(api,monkeypatch):
    from unittest.mock import Mock
    monkeypatch.setattr(server,"select",Mock(side_effect=AssertionError))
    monkeypatch.setattr(server.system_tools,"find_files",lambda term: {"summary":"Files","paths":[term]})
    cid=api.post("/conversations",json={}).json()["id"]
    for prompt in ("for pavan file","search for pavan file in my laptop","find a file named pavan"):
        reply=api.post(f"/conversations/{cid}/messages",json={"content":prompt})
        assert reply.json()["response"]=="Files\npavan"
    server.select.assert_not_called()


def test_stop_running_request(api,monkeypatch):
    from concurrent.futures import ThreadPoolExecutor
    from threading import Event
    from uuid import uuid4
    import time
    started=Event()
    def slow(term):
        server.jobs.check("Working")
        server.jobs.current.get().paths = ("pavan.txt",)
        started.set()
        for _ in range(200):
            server.jobs.check()
            time.sleep(.01)
        raise AssertionError("Did not cancel")
    monkeypatch.setattr(server.system_tools,"find_files",slow)
    cid=api.post("/conversations",json={}).json()["id"]
    rid=str(uuid4())
    url=f"/conversations/{cid}/requests/{rid}"
    with ThreadPoolExecutor(1) as pool:
        future=pool.submit(api.post,f"/conversations/{cid}/messages",
                           json={"content":"for pavan file","request_id":rid})
        assert started.wait(3)
        assert api.get(url).json()["progress"]=="Working"
        assert api.get(url).json()["paths"] == ["pavan.txt"]
        assert api.post(url+"/stop").json()["paths"] == ["pavan.txt"]
        assert future.result(timeout=3).json()["stopped"]
        assert not api.get(url).json()["progress"]


def test_interruptible_network_wait():
    import asyncio
    from agents import jobs
    async def example():
        token=jobs.start("test")
        try:
            asyncio.get_running_loop().call_later(.05,jobs.cancel,"test")
            with pytest.raises(jobs.Stopped):
                await asyncio.wait_for(jobs.interruptible(asyncio.sleep(20)),1)
        finally:
            jobs.finish("test",token)
    asyncio.run(example())


def test_direct_command_approval(api,monkeypatch,tmp_path):
    monkeypatch.setattr(approvals,"AUDIT_FILE",tmp_path/"audit")
    monkeypatch.setattr(approvals,"get_mode",lambda:"auto")
    monkeypatch.setattr(server,"select",lambda base: pytest.fail("No model required"))
    cid=api.post("/conversations",json={}).json()["id"]
    data=api.post(f"/conversations/{cid}/messages",json={"content":"/run Write-Output cedar-test"}).json()
    pending=data["steps"][0]["result"]
    assert pending["status"]=="awaiting_approval"
    reply=api.post("/approvals/"+pending["action_id"]+"/approve").json()
    assert reply["exit_code"]==0 and "cedar-test" in reply["message"]
