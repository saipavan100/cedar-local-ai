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
