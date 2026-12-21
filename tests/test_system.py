from unittest.mock import Mock
import pytest
from agents import system_tools as tools, approvals
from agents.agent_loop import run_agent


def test_laptop_search(tmp_path,monkeypatch):
    folder = tmp_path/"nested"
    folder.mkdir()
    (folder/"Sai.txt").write_text("Contents must stay private")
    monkeypatch.setattr(tools,"local_drives",lambda:[tmp_path])
    model=Mock(native_router=True,chat_only=False)
    result=run_agent(model,"can u look for a file name sai in my laptop")
    assert "Sai.txt" in result["answer"] and "private" not in result["answer"]
    assert result["steps"][0]["result"]["scanned"] == 1
    model.chat.assert_not_called()


def test_capped_search(tmp_path,monkeypatch):
    monkeypatch.setattr(tools,"local_drives",lambda:[tmp_path])
    for i in range(60):
        (tmp_path/f"file{i}").touch()
    assert tools.find_files("file")["truncated"]
    with pytest.raises(ValueError):
        tools.find_files("../x")


def test_protected_system_setup(monkeypatch):
    model=Mock(native_router=True,chat_only=False)
    queue=Mock(return_value={"status":"awaiting_approval","message":"Review","kind":"system"})
    monkeypatch.setattr(approvals,"queue",queue)
    monkeypatch.setattr(approvals,"decide",Mock(side_effect=AssertionError()))
    result=run_agent(model,"Install Docker and open Docker application and set it in env path",mode="auto")
    assert result["steps"][0]["args"]["actions"] == "install,path,open"
    queue.assert_called_once()
    approvals.decide.assert_not_called()
    model.chat.assert_not_called()
    with pytest.raises(ValueError):
        tools.manage_app("bad","install")
    with pytest.raises(ValueError):
        tools.manage_app("docker","install,execute")


def test_install_flow(monkeypatch,tmp_path):
    monkeypatch.setenv("ProgramFiles",str(tmp_path))
    monkeypatch.setenv("LOCALAPPDATA",str(tmp_path))
    installer=tmp_path/"Microsoft/WindowsApps/winget.exe"
    installer.parent.mkdir(parents=True)
    installer.touch()
    def fake_install(cmd,**kwargs):
        assert "Docker.DockerDesktop" in cmd and not kwargs["shell"]
        for name in ("Docker/Docker/Docker Desktop.exe","Docker/Docker/resources/bin/docker.exe"):
            f=tmp_path/name
            f.parent.mkdir(parents=True,exist_ok=True)
            f.touch()
        return Mock(returncode=0)
    monkeypatch.setattr(tools.subprocess,"run",fake_install)
    monkeypatch.setattr(tools.subprocess,"Popen",Mock())
    monkeypatch.setattr(tools,"add_path",Mock(return_value="Path checked"))
    result=tools.apply_package("docker",{"install","path","open"})
    assert "Path checked" in result["message"]
    tools.subprocess.Popen.assert_called_once()
