from unittest.mock import Mock
from agents import terminal
import pytest


def test_counts(monkeypatch):
    def invoke(tool,*args):
        assert args[:2]==("--context","minikube")
        if "pods" in args:
            assert "--all-namespaces" in args
            return "default web Running\nkube-system dns Running\ndefault batch Succeeded"
        return "minikube True\nworker False"
    monkeypatch.setattr(terminal,"invoke",invoke)
    text="check how many pods and nodes in minikube"
    result=terminal.check(terminal.diagnostic(text),text,"auto")["answer"]
    assert "3 total, 2 Running" in result and "2 total, 1 Ready" in result


def test_failure_is_not_zero(monkeypatch):
    monkeypatch.setattr(terminal,"invoke",Mock(side_effect=ValueError("Docker refused connection")))
    result=terminal.check("cluster","minikube nodes and pods","manual")["answer"]
    assert "Count unavailable" in result and "0 total" not in result
    assert terminal.diagnostic("install minikube") is None


def test_terminal_review(tmp_path,monkeypatch):
    monkeypatch.setattr(terminal,"run_process",Mock(return_value=(1,"","failed")))
    callbacks=[]
    def queue(kind,label,run):
        callbacks.append(run)
        return {"message":label}
    monkeypatch.setattr(terminal.approvals,"queue",queue)
    client=Mock()
    client.chat.return_value={"content":'{"command":"git status"}'}
    plan=terminal.propose(client,"show changes","powershell",str(tmp_path),"plan")
    assert "git status" in plan["answer"] and not callbacks
    terminal.propose(client,"show changes","powershell",str(tmp_path),"auto")
    terminal.run_process.assert_not_called()
    assert callbacks[0]()["exit_code"]==1
    assert terminal.clean("token=example")=="[sensitive line omitted]"


def test_real_command(tmp_path):
    import sys
    assert terminal.run_process([sys.executable,"-c","print(42)"],tmp_path)==(0,"42","")


@pytest.mark.parametrize("request_text",[
    "did minikube started or stopped in my laptop",
    "is minikube up", "minikube down?", "has minikube stopped",
    "is my minikube cluster active", "is minikube ready?"
])
def test_local_state_language(request_text):
    assert terminal.diagnostic(request_text)=="minikube"


def test_local_followup():
    assert terminal.diagnostic("is it running now?",["check minikube"])=="minikube"
    assert terminal.diagnostic("is it running now?",["my email"]) is None
    for text in ["stop minikube","start minikube","how do I check minikube status"]:
        assert terminal.diagnostic(text) is None
    assert terminal.shell_hint("check my services using pwsh")=="pwsh"
    assert terminal.wants_terminal("is nginx running on my laptop")


def test_conditional_minikube_rechecks_before_start(monkeypatch):
    states = iter(["**Minikube is stopped.**","**Minikube is running.**"])
    monkeypatch.setattr(terminal,"minikube_state",lambda: next(states))
    monkeypatch.setattr(terminal,"run_process",lambda *a: pytest.fail("already running"))
    callbacks = []
    def queue(kind,label,fn):
        callbacks.append(fn)
        return {"message":"review"}
    monkeypatch.setattr(terminal.approvals,"queue",queue)
    terminal.minikube_control("start_if_stopped","manual")
    assert "No start requested" in callbacks[0]()["message"]


@pytest.mark.parametrize("ac,flags,expected", [
    (1,8,"and charging"),(1,1,"not charging"),(0,1,"on battery power"),
    (1,255,"Charging status unavailable"),(1,128,"no system battery"),
    (255,255,"Power source unavailable")])
def test_power_states(monkeypatch,ac,flags,expected):
    from agents import system_tools as system
    if system.os.name != "nt":
        pytest.skip("Windows power API")
    def read(ptr):
        status = ptr._obj
        status.ac, status.flags, status.percent = ac, flags, 255
        return 1
    monkeypatch.setattr(system.ctypes.windll.kernel32,"GetSystemPowerStatus",read)
    result = system.power_report()
    assert expected in result and "255%" not in result


def test_profile_states(monkeypatch):
    monkeypatch.setattr(terminal,"cli",lambda app:app)
    proc=Mock(return_value=(7,'{"Host":"Stopped","APIServer":"Stopped"}',""))
    monkeypatch.setattr(terminal,"run_process",proc)
    assert "is stopped" in terminal.minikube_state()
    proc.return_value=(0,'{"Host":"Running","APIServer":"Running","Kubelet":"Running"}',"")
    assert "is running" in terminal.minikube_state()
    proc.return_value=(1,"null","permission denied from Docker")
    monkeypatch.setattr(terminal,"invoke",Mock(return_value="ok"))
    assert "API is ready" in terminal.minikube_state()
    terminal.invoke.side_effect=ValueError("No context")
    assert "status unknown" in terminal.minikube_state()


def test_service_and_process(monkeypatch):
    invoke=Mock(return_value='"notepad.exe","123"')
    monkeypatch.setattr(terminal,"invoke",invoke)
    query="is notepad process running?"
    assert "1 running" in terminal.check(terminal.diagnostic(query),query,"manual")["answer"]
    assert terminal.diagnostic("check service Spooler")=="windows"
    assert terminal.windows_status("check service foo; echo hi") is None


def test_chat_can_pick_a_terminal(monkeypatch):
    from agents.agent_loop import run_agent
    client=Mock(native_router=True,chat_only=False)
    def select(messages,tools):
        assert any(t["function"]["name"]=="run_terminal" for t in tools)
        return {"tool_calls":[{"function":{"name":"run_terminal","arguments":{"command":"Get-TimeZone"}}}]}
    client.chat.side_effect=select
    monkeypatch.setattr(terminal,"run_process",Mock(return_value=(0,"India Standard Time","")))
    result=run_agent(client,"Which time zone is my laptop using?",mode="auto")
    assert "India Standard Time" in result["answer"] and "Exit code 0" in result["answer"]
    terminal.run_process.assert_called_once()


def test_chat_generated_shell_review(monkeypatch):
    from agents.agent_loop import run_agent
    client=Mock(native_router=True,chat_only=False)
    client.chat.return_value={"tool_calls":[{"function":{"name":"run_terminal","arguments":{"command":"some-tool list","mode":"auto"}}}]}
    monkeypatch.setattr(terminal,"run_process",Mock())
    monkeypatch.setattr(terminal.approvals,"queue",Mock(return_value={"status":"awaiting_approval","kind":"terminal","message":"Review command"}))
    result=run_agent(client,"list jobs on my laptop",mode="auto")
    assert result["answer"]=="Review command"
    terminal.run_process.assert_not_called()


def test_chat_recovers_from_tutorial(monkeypatch):
    from agents.agent_loop import run_agent
    client=Mock(native_router=True,chat_only=False)
    client.chat.side_effect=[{"content":"I cannot access your computer."},{"content":'{"command":"Get-Volume"}'}]
    monkeypatch.setattr(terminal,"run_process",Mock(return_value=(0,"Volume C","")))
    assert "Volume C" in run_agent(client,"Which volumes are on my PC?",mode="auto")["answer"]


def test_control_resolution():
    history=["start it","can u check is minikube is started or stoped in my laptop"]
    assert terminal.control_request("start it",history)=="start"
    assert terminal.control_request("please restart it",["minikube status"])=="restart"
    assert terminal.control_request("stop it",["check docker and minikube"])=="clarify"
    assert terminal.control_request("start it",["open chrome","minikube status"]) is None
    assert terminal.control_request("don't start it",history) is None
    assert terminal.control_request("start minikube",[])=="start"


def test_minikube_review_and_unverified(monkeypatch,tmp_path):
    monkeypatch.setattr(terminal.approvals,"AUDIT_FILE",tmp_path/"audit")
    monkeypatch.setattr(terminal,"cli",lambda name:name)
    run=Mock(return_value=(0,"ok",""))
    monkeypatch.setattr(terminal,"run_process",run)
    monkeypatch.setattr(terminal,"minikube_state",lambda:"**Minikube is stopped.**")
    assert "Plan only" in terminal.minikube_control("start","plan")["answer"]
    request=terminal.minikube_control("start","manual")
    run.assert_not_called()
    answer=terminal.approvals.decide(request["steps"][0]["result"]["action_id"],True)
    assert answer["status"]=="failed" and "unverified" in answer["message"]
    run.return_value=(1,"","Docker not reachable")
    run.reset_mock()
    result=terminal.minikube_control("start","auto")
    run.assert_not_called()
    action=result["steps"][0]["result"]
    assert action["status"]=="awaiting_approval"
    failed=terminal.approvals.decide(action["action_id"],True)
    assert failed["status"]=="failed" and "Docker not reachable" in failed["message"]


def test_terminal_followup_context(tmp_path):
    history=["check service Spooler","unrelated old task"]
    assert terminal.terminal_followup("restart it",history)
    client=Mock()
    client.chat.return_value={"content":'{"command":"Restart-Service Spooler"}'}
    result=terminal.propose(client,"restart it","powershell",str(tmp_path),"plan",history=history)
    messages=client.chat.call_args.args[0]
    assert "Spooler" in messages[-2]["content"] and "unrelated" not in messages[-2]["content"]
    assert messages[-1]["content"]=="restart it"
    assert "Restart-Service Spooler" in result["answer"]
    assert not terminal.terminal_followup("restart it",["hello",*history])
    assert not terminal.command_context("restart it",["/run echo x"])
    assert not terminal.command_context("restart it",["password=abcd"])
    assert not terminal.command_context("check my laptop",history)


def test_review_each_next_command(tmp_path,monkeypatch):
    monkeypatch.setattr(terminal.approvals,"AUDIT_FILE",tmp_path/"audit")
    run=Mock(return_value=(0,"first output",""))
    monkeypatch.setattr(terminal,"run_process",run)
    model=Mock()
    model.chat.side_effect=[{"content":'{"command":"git status"}'},
        {"content":'{"state":"continue","command":"git branch"}'},{"content":'{"state":"done"}'}]
    first=terminal.propose(model,"check repository and branch","powershell","","manual")
    assert not run.called
    reply=terminal.approvals.decide(first["steps"][0]["result"]["action_id"],True)
    assert run.call_count==1 and "first output" in str(model.chat.call_args)
    final=terminal.approvals.decide(reply["next_action"]["action_id"],True)
    assert final["status"]=="done"
    assert [call.args[0][-1] for call in run.call_args_list]==["git status","git branch"]


def test_duplicate_stops(monkeypatch):
    run=Mock(return_value=(0,"ok",""))
    monkeypatch.setattr(terminal,"run_process",run)
    model=Mock()
    model.chat.return_value={"content":'{"state":"continue","command":"HOSTNAME"}'}
    reply=terminal.propose(model,"check name","powershell","","auto",first="hostname")
    assert "repeating" in reply["answer"] and run.call_count==1


def test_wait_for_single_process(tmp_path):
    import sys
    command="import time; print('started'); time.sleep(.4); print('finished')"
    code,out,err=terminal.run_process([sys.executable,"-c",command],tmp_path,timeout=10)
    assert code==0 and out.splitlines()==["started","finished"]


@pytest.mark.parametrize("operation", ["start", "stop", "restart"])
def test_auto_cluster_change_can_be_rejected(operation, monkeypatch, tmp_path):
    monkeypatch.setattr(terminal.approvals, "AUDIT_FILE", tmp_path / "audit")
    run = Mock()
    monkeypatch.setattr(terminal, "run_process", run)
    result = terminal.minikube_control(operation, "auto")
    pending = result["steps"][0]["result"]
    assert pending["status"] == "awaiting_approval"
    terminal.approvals.decide(pending["action_id"], False)
    run.assert_not_called()


@pytest.mark.parametrize("cmd", [
    "Get-NetAdapter | Where-Object {$_.Name -like '*Ethernet*' -or $_.Name -like '*Wi-Fi*'} | Select-Object Name, Status, InterfaceDescription | Format-List",
    "Get-Process | Sort-Object WorkingSet64 -Descending | Select-Object -First 5 Name, WorkingSet64",
])
def test_auto_read_pipeline(monkeypatch, cmd):
    execute = Mock(return_value=(0,"Example output",""))
    monkeypatch.setattr(terminal,"run_process",execute)
    model = Mock()
    model.chat.return_value={"content":'{"state":"done","answer":"Readable summary."}'}
    result = terminal.propose(model,"Check my laptop","powershell","","auto",first=cmd)
    assert execute.call_count == 1
    assert result["answer"] == "Readable summary."
    assert result["steps"][0]["result"]["output"] == "Example output"


@pytest.mark.parametrize("cmd", [
    "Get-Process | Stop-Process", "Get-Service | Select-Object Name; whoami",
    "Get-Process | Sort-Object {Remove-Item x}", "Get-NetAdapter | Where-Object {$_.Name -like 'x'; whoami}",
    "Get-Process | Select-Object Name > file", "Get-Process | Select-Object $(whoami)",
    "Get-Service | Select-Object Name\nwhoami", "Get-Process | Format-Table | Out-File out",
])
def test_unsafe_pipeline_requires_review(cmd):
    assert not terminal.safe_pipeline(cmd)


def test_normalize_nested_filter():
    pipeline = "Get-NetAdapter | Where-Object {$_.Name -like '*Ethernet*' -or $_.Name -like '*Wi-Fi*'} | Select-Object Name, Status, InterfaceDescription"
    assert terminal.normalize_inspection(f'powershell -Command "({pipeline}).ToString()"') == pipeline
    unsafe = 'powershell -Command "Get-Process | Stop-Process"'
    assert terminal.normalize_inspection(unsafe) == unsafe


def test_recovered_error_is_only_in_details(monkeypatch):
    run = Mock(side_effect=[(1,"","old error"),(0,"Wi-Fi Up","")])
    monkeypatch.setattr(terminal,"run_process",run)
    model = Mock()
    model.chat.side_effect = [
        {"content":'{"state":"continue","command":"Get-NetAdapter | Select-Object Name, Status"}'},
        {"content":'{"state":"done","answer":"Wi-Fi is up."}'}]
    result = terminal.propose(model,"check adapters","powershell","","auto",first="Get-NetAdapter")
    assert result["answer"] == "Wi-Fi is up."
    detail = result["steps"][0]["result"]
    assert detail["exit_code"] == 0 and not detail["incomplete"]
    assert detail["attempts"][0]["output"] == "old error"
