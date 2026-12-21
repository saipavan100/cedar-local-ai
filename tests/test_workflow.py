import threading
from unittest.mock import Mock
import pytest
from agents import approvals, workflow, terminal, jobs
from memory.manager import MemoryManager

FOUR=["chrome","brave","calculator","notepad"]


@pytest.mark.parametrize("text", [
    '"open chrome"\n"open brave"\n"launch calc"\n"open notepad"',
    '1. Open Chrome\n2. Open Brave\n3. Open Calculator\n4. Launch Notepad',
    'open chrome, brave, calc and notepad simultaneously',
    'open "chrome" "brave" "calculator" "notepad"',
    'Open Chrome\nBrave\nCalc\nNotepad',
    'Open these apps:\nChrome\nBrave\nCalc\nNotepad',
    '"open chrome" "open brave" "open calc" "open notepad"'])
def test_four(text):
    assert workflow.parse(text)==[FOUR]


def test_single():
    for text in ["open chrome and search for cats","open brave and play a video",
                 "don't open chrome and brave","/run echo open brave and chrome",
                 "Explain this\nopen brave\nopen chrome","search for a paper in brave and chrome"]:
        assert not workflow.parse(text)
    assert workflow.parse("open chrome then open brave")==[["chrome"],["brave"]]
    with pytest.raises(ValueError):
        workflow.parse("open brave\n"*17)


def test_parallel(monkeypatch):
    barrier=threading.Barrier(4,timeout=5)
    seen=[]
    def start(item):
        seen.append(item["app"])
        barrier.wait()
        if item["app"]=="chrome":
            raise OSError("missing")
    monkeypatch.setattr(workflow.desktop,"launch_action",start)
    result=workflow.run([FOUR,"check git status"],"auto",Mock(side_effect=AssertionError),Mock())
    assert sorted(seen)==sorted(FOUR)
    assert "missing" in result["answer"] and "Pending" in result["answer"]


def test_approval_chain(monkeypatch,tmp_path):
    monkeypatch.setattr(approvals,"AUDIT_FILE",tmp_path/"audit")
    launch=Mock()
    monkeypatch.setattr(workflow.desktop,"launch_action",launch)
    save=Mock()
    result=workflow.run([["chrome"],["brave"],["calculator"]],"manual",None,save)
    assert not launch.called
    first=approvals.decide(result["next_action"]["action_id"],True)
    assert launch.call_count==1
    approvals.decide(first["next_action"]["action_id"],False)
    assert launch.call_count==1 and "Rejected" in save.call_args.args[1]


def test_plan(monkeypatch):
    launch=Mock()
    monkeypatch.setattr(workflow.desktop,"launch_action",launch)
    result=workflow.run([FOUR],"plan",None,Mock())
    assert not launch.called and all(name in result["answer"] for name in FOUR)


def test_progress(tmp_path):
    m=MemoryManager(db_path=tmp_path/"db")
    a,b=[m.create_conversation()["id"] for _ in range(2)]
    m.save_progress(a,"one","old",True)
    m.save_progress(a,"two","new",True)
    with pytest.raises(ValueError):
        m.save_progress(a,"one","stale")
    assert "new" in MemoryManager(db_path=m.db_path).progress(a)
    assert not m.progress(b)
    m.delete_conversation(a)
    assert not m.progress(a)


def test_shell_repair():
    model=Mock()
    model.chat.return_value={"content":'{"command":"git branch"}'}
    reply=terminal.propose(model,"check git","powershell","","plan",first="git branch && git status")
    assert reply["answer"].endswith("git branch")
    model.chat.return_value={"content":'{"command":"other"}'}
    assert "Nothing ran" in terminal.propose(model,"check git","powershell","","plan",
                                             first="git branch && git status")["answer"]


def test_stop(monkeypatch):
    key="stop-batch"
    token=jobs.start(key)
    try:
        jobs.cancel(key)
        with pytest.raises(jobs.Stopped):
            workflow.run([FOUR],"auto",None,Mock())
    finally:
        jobs.finish(key,token)
