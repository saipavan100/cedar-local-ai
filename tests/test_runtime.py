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
    for prompt in ("for atlas file","search for atlas file in my laptop","find a file named atlas"):
        reply=api.post(f"/conversations/{cid}/messages",json={"content":prompt})
        assert reply.json()["response"]=="Files\natlas"
    server.select.assert_not_called()


def test_stop_running_request(api,monkeypatch):
    from concurrent.futures import ThreadPoolExecutor
    from threading import Event
    from uuid import uuid4
    import time
    started=Event()
    def slow(term):
        server.jobs.check("Working")
        server.jobs.current.get().paths = ("atlas.txt",)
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
                           json={"content":"for atlas file","request_id":rid})
        assert started.wait(3)
        assert api.get(url).json()["progress"]=="Working"
        assert api.get(url).json()["paths"] == ["atlas.txt"]
        assert api.post(url+"/stop").json()["paths"] == ["atlas.txt"]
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

def test_one_chat_browser_and_docker(api,monkeypatch):
    from agents import browser_tasks as web, terminal
    monkeypatch.setattr(approvals,"get_mode",lambda:"auto")
    monkeypatch.setattr(server,"summarize",lambda *args:None)
    monkeypatch.setattr(terminal,"invoke",lambda *args:"29.5.3")
    monkeypatch.setattr(terminal,"engine_release",lambda:"29.5.4")
    calls=[]
    def execute(self,task):
        calls.append(task)
        return {"message":"test"}
    monkeypatch.setattr(web.BrowserAgent,"execute",execute)
    cid=api.post("/conversations",json={}).json()["id"]
    def ask(text,browser=False):
        r=api.post(f"/conversations/{cid}/messages",json={"content":text,"browser":browser})
        assert r.status_code==200
        return r.json()["response"]
    try:
        ask("try opening brave and play the video of mrwhosetheboss video on why internet is dead",True)
        assert calls[-1]["creator"]=="mrwhosetheboss"
        assert "Versions differ" in ask("check what version docker i have , and is it latest",True)
        assert "29.5.4" in ask("is it latest")
        for prompt in ["can u open bgmi live in brave", "I asked u to open in youtube",
                       "You opened youtube , search for bgmi live and open","play any of it",
                       "use playwright mcp to play yt"]:
            assert "test" in ask(prompt)
            assert calls[-1]["op"]=="play" and calls[-1]["query"]=="bgmi live"
        assert len(calls)==6
    finally:
        web.close(cid)


def test_minikube_without_model(api,monkeypatch):
    from agents import terminal
    monkeypatch.setattr(approvals,"get_mode",lambda:"manual")
    monkeypatch.setattr(server,"select",lambda *_:pytest.fail("Unexpected model call"))
    monkeypatch.setattr(terminal,"cli",lambda name:name)
    monkeypatch.setattr(terminal,"run_process",lambda argv,cwd:(7,'{"Host":"Stopped"}',""))
    cid=api.post("/conversations",json={}).json()["id"]
    for text in ["did minikube started or stopped in my laptop","is it running now?"]:
        result=api.post(f"/conversations/{cid}/messages",json={"content":text,"browser":True}).json()
        assert result["model"]=="Local CLI" and "is stopped" in result["response"]


def test_start_it_after_local_status(api,monkeypatch,tmp_path):
    from agents import terminal
    monkeypatch.setattr(approvals,"get_mode",lambda:"auto")
    monkeypatch.setattr(approvals,"AUDIT_FILE",tmp_path/"audit")
    monkeypatch.setattr(server,"select",lambda *_:pytest.fail("Do not ask Qwen for an established target"))
    monkeypatch.setattr(terminal,"cli",lambda name:name)
    calls=[]
    def run(argv,cwd,timeout=20):
        calls.append(argv)
        if argv[1]=="status":
            if len(calls)==1:
                return 7,'{"Host":"Stopped"}',""
            return 0,'{"Host":"Running","Kubelet":"Running","APIServer":"Running"}',""
        return 0,"Started",""
    monkeypatch.setattr(terminal,"run_process",run)
    cid=api.post("/conversations",json={}).json()["id"]
    def ask(message):
        return api.post(f"/conversations/{cid}/messages",json={"content":message,"browser":True}).json()
    assert "is stopped" in ask("can u check is minikube is started or stoped in my laptop")["response"]
    result=ask("start it")
    assert [c[1] for c in calls]==["status"]
    action=result["steps"][0]["result"]
    assert action["status"]=="awaiting_approval"
    verified=api.post("/approvals/"+action["action_id"]+"/approve").json()
    assert [c[1] for c in calls]==["status","start","status"]
    assert calls[1]==["minikube","start","-p","minikube"]
    assert "is running" in verified["message"]
    assert verified["status"]=="done"


def test_checklist_api(api,monkeypatch,tmp_path):
    from agents import workflow
    from unittest.mock import Mock
    monkeypatch.setattr(approvals,"AUDIT_FILE",tmp_path/"audit")
    monkeypatch.setattr(approvals,"get_mode",lambda:"manual")
    start=Mock()
    monkeypatch.setattr(workflow.desktop,"launch_action",start)
    cid=api.post("/conversations",json={}).json()["id"]
    def send(text):
        response=api.post(f"/conversations/{cid}/messages",json={"content":text})
        assert response.status_code==200,response.text
        return response.json()
    reply=send("Open Chrome\nOpen Brave\nOpen Calculator\nOpen Notepad\n/run Write-Output ready")
    assert not start.called and "Pending" in reply["response"]
    action=reply["steps"][0]["result"]
    reply=api.post("/approvals/"+action["action_id"]+"/approve").json()
    assert start.call_count==4
    assert "Write-Output ready" in reply["next_action"]["label"]
    api.post("/approvals/"+reply["next_action"]["action_id"]+"/reject").raise_for_status()
    assert "Rejected" in send("task status")["response"]
    assert start.call_count==4


def test_cpu_ram_usage(api, monkeypatch):
    from agents import system_tools, terminal
    monkeypatch.setattr(approvals, "get_mode", lambda: "manual")
    monkeypatch.setattr(server, "select", lambda *_: pytest.fail("Unexpected model call"))
    monkeypatch.setattr(system_tools, "resource_report", lambda: "CPU usage 25%\nRAM usage 50%")
    monkeypatch.setattr(system_tools, "memory_report", lambda: "RAM usage 50%")
    cid = api.post("/conversations", json={}).json()["id"]
    for prompt in ["- Check my CPU and RAM usage.", "show me memory usage", "CPU load"]:
        data = api.post(f"/conversations/{cid}/messages", json={"content": prompt}).json()
        assert data["response"] == ("RAM usage 50%" if "memory" in prompt else "CPU usage 25%\nRAM usage 50%")
    assert terminal.diagnostic("Explain RAM usage") is None
    assert terminal.diagnostic("check CPU usage and open Chrome") is None


@pytest.mark.parametrize("port", [8080, 3214])
def test_listener_resolution(api, monkeypatch, port):
    from agents import terminal
    monkeypatch.setattr(approvals, "get_mode", lambda: "auto")
    monkeypatch.setattr(approvals, "queue", lambda *a: pytest.fail("Unexpected approval"))
    monkeypatch.setattr(server, "select", lambda *_: pytest.fail("Unexpected model call"))
    def run(argv, cwd, timeout):
        if argv[0].endswith("netstat.exe"):
            return 0, (f"TCP 127.0.0.1:{port} 0.0.0.0:0 LISTENING 9360\n"
                       f"TCP [::]:{port} [::]:0 LISTENING 9360\n"
                       f"TCP 127.0.0.1:7777 127.0.0.1:{port} ESTABLISHED 22"), ""
        assert argv[0].endswith("tasklist.exe")
        return 0, '"example.exe","9360","Console"\n"wrong.exe","22","Console"', ""
    monkeypatch.setattr(terminal, "run_process", run)
    cid = api.post("/conversations", json={}).json()["id"]
    q = f"- Find out which application is occupying port {port}."
    result = api.post(f"/conversations/{cid}/messages", json={"content":q}).json()
    assert result["response"] == f"example.exe is listening on TCP port {port} (PID 9360)."
    assert terminal.listener_port("kill the process using port 8080") is None
    assert terminal.listener_port("who owns port 8080 and 9000?") is None
    assert terminal.safe_pipeline("Get-Process -Id 9360 | Select-Object ProcessName")
    assert not terminal.safe_pipeline("Get-Process -Id 9360 | Stop-Process")
    assert terminal.safe_pipeline("Get-NetTCPConnection -LocalPort 8080 | Select-Object OwningProcess")
    assert not terminal.safe_pipeline("Get-NetTCPConnection -LocalPort 8080; whoami")
    monkeypatch.setattr(terminal, "run_process", lambda *a, **kw: (0, "", ""))
    assert "can't verify" in terminal.check("listener", q, "auto")["answer"]


def test_prompt_routing_matrix(api, monkeypatch):
    """Run all prompts through the API. Boundaries are spies, never execute actions."""
    from pathlib import Path
    from agents import terminal, workflow
    calls = []

    def mark(name):
        def call(*args, **kwargs):
            calls.append(name if name != "probe" else args[0])
            return {"answer":"fixture", "steps":[], "verified":True}
        return call

    def files(*args, **kwargs):
        calls.append("files")
        return {"summary":"fixture","paths":[]}

    monkeypatch.setattr(approvals, "get_mode", lambda:"auto")
    monkeypatch.setattr(server, "summarize", lambda *a:None)
    monkeypatch.setattr(server, "run_agent", mark("model"))
    monkeypatch.setattr(server.system_tools, "find_files", files)
    monkeypatch.setattr(server.browser_tasks, "run_browser", mark("browser"))
    monkeypatch.setattr(terminal, "check", mark("probe"))
    monkeypatch.setattr(terminal, "propose", mark("terminal"))
    monkeypatch.setattr(terminal, "minikube_control", mark("control"))
    monkeypatch.setattr(workflow, "_resolve", lambda names:[])
    monkeypatch.setattr(workflow, "launch", mark("apps"))
    results = {}
    for line in Path(__file__).with_name("cedar_prompts.txt").read_text(encoding="utf8").splitlines():
        if line.startswith("# "):
            group = line[2:]
            cid = api.post("/conversations",json={}).json()["id"]
            index = 0
            continue
        index += 1
        calls.clear()
        reply = api.post(f"/conversations/{cid}/messages", json={"content":line,"browser":group=="Browser"})
        assert reply.status_code == 200, (line,reply.text)
        key = f"{group}.{index}"
        results[key] = "+".join(calls)
        print(key, results[key])
    assert len(results)==106
    expected = {
        "System": "model model model snapshot snapshot snapshot model",
        "Network": "model model listener model model model model",
        "Apps": "model apps model docker terminal terminal model",
        "Files": "model model model model model model model",
        "Terminal": "terminal terminal terminal model model model model",
        "Containers": "docker containers images model minikube cluster model model",
        "Browser": "browser browser browser browser browser browser browser",
        "Coding": "model model model model terminal model model",
        "Informal": "model docker model model listener model model",
        "Memory A": "minikube control minikube minikube_counts",
        "Memory B": "model model model model",
        "Memory C": "browser browser browser browser",
        "Multi": "model containers model terminal model",
        "Reasoning": "model model model model terminal model",
        "Productivity": "model model model model model model model",
        "Honesty": "model model listener model model model",
        "Voice": "snapshot model docker model model",
        "Stress": "terminal",
    }
    assert results == {f"{name}.{i}":route for name, routes in expected.items()
                       for i,route in enumerate(routes.split(),1)}


def test_numbered_windows_questions(api, monkeypatch):
    from agents import system_tools
    monkeypatch.setattr(server, "select", lambda *_:pytest.fail("unexpected model fallback"))
    monkeypatch.setattr(approvals, "get_mode", lambda:"auto")
    monkeypatch.setattr(system_tools,"power_report",lambda:"Plugged in but not charging")
    monkeypatch.setattr(system_tools,"memory_report",lambda:"Available RAM   6.2 GiB")
    monkeypatch.setattr(system_tools,"local_drives",lambda:["D:", "C:"])
    from types import SimpleNamespace
    original = system_tools.shutil.disk_usage
    monkeypatch.setattr(system_tools.shutil,"disk_usage",lambda p: SimpleNamespace(free={"D:":900,"C:":100}[p]*2**30)
                        if p in ("C:","D:") else original(p))
    cid = api.post("/conversations",json={}).json()["id"]
    def ask(text):
        return api.post(f"/conversations/{cid}/messages",json={"content":text}).json()["response"]
    assert "not charging" in ask("Is my laptop running on battery or charging?")
    assert "6.2 GiB" in ask("5. How much available memory do I have right now?")
    report=ask("6. Which drive has the least available storage?")
    assert report.index("C:") < report.index("D:")
