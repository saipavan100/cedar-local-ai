"""Natural-language checklist routing. All external interactions are simulated."""
from unittest.mock import Mock

import pytest

from agents import workflow


@pytest.mark.parametrize(("request_text", "expected"), [
    ("Could you open both Chrome and Brave at once?", [["chrome", "brave"]]),
    ("Open calculator and also launch Notepad", [["calculator", "notepad"]]),
    ("First, open Chrome, then open File Explorer. Finally, launch VS Code.",
     [["chrome"], ["explorer"], ["vscode"]]),
    ("Please check Docker version and also show my git status",
     ["check Docker version", "show my git status"]),
    ("Open Notepad\nNext, open Brave\nAfter that, check Docker",
     [["notepad"], ["brave"], "check Docker"]),
    ("Please open Chrome and Brave, then check Python and also list my containers",
     [["chrome", "brave"], "check Python", "list my containers"]),
])
def test_language(request_text, expected):
    assert workflow.parse(request_text) == expected


@pytest.mark.parametrize("text", [
    "Open Brave and search for maps",
    "Open Chrome and play jazz",
    "Don't open Chrome and Notepad",
    "Don\u2019t open Chrome and Notepad",
    "Open Chrome but not Brave and Calculator",
    "Open Chrome and Brave unless I say stop",
    'Check "open Chrome and then open Brave" in this document',
    "Open Brave and find how to build and check widgets",
    "/run echo Open Chrome and then launch Notepad",
    " /run echo check Docker and show my Git status",
])
def test_single_turn_preserves_user_intent(text):
    assert workflow.parse(text) == []


@pytest.mark.parametrize("mode", ["manual", "auto", "plan"])
@pytest.mark.parametrize("ordered", [True, False])
def test_preflight_blocks_partial_execution(mode, ordered, monkeypatch):
    launch, queue, route = Mock(), Mock(), Mock()
    monkeypatch.setattr(workflow.desktop, "launch_action", launch)
    monkeypatch.setattr(workflow.approvals, "queue", queue)
    monkeypatch.setattr(workflow.desktop, "resolve_app", lambda name: {
        "app": "My Calendar" if name == "Calendar" else name,
        "appid": "store-id" if name == "Calendar" else None,
    })
    groups = ([["chrome"], "check my disk", ["Calendar"]] if ordered
              else [["chrome", "Calendar"]])
    result = workflow.run(groups, mode, route, Mock())
    assert "No apps launched" in result["answer"]
    assert "Calendar" in result["answer"]
    assert not result["next_action"]
    route.assert_not_called()
    launch.assert_not_called()
    queue.assert_not_called()


@pytest.mark.parametrize("failure", [{"status": "unverified"}, {"verified": False}, {"status": "denied"}])
def test_unverified_step_stops_dependent_tasks(failure):
    route = Mock(return_value={"answer": "Cannot confirm", "steps": [{"result":failure}]})
    result = workflow.run(["check docker", "list containers"], "auto", route, Mock())
    assert route.call_count == 1
    assert "1. Incomplete" in result["answer"] and "2. Pending" in result["answer"]
