import pytest
from pathlib import Path

from agents.secure_file_tools import (
    SecureFileTools,
    FileConflictError
)


@pytest.fixture
def tools(tmp_path):
    (tmp_path / "workspace").mkdir()
    (tmp_path / "data").mkdir()
    return SecureFileTools(tmp_path)


def test_list_workspace(tools):
    (tools.workspace / "hello.txt").write_text("hello", encoding="utf-8")
    assert any(x["name"] == "hello.txt" for x in tools.list_files("."))


def test_read_text_file(tools):
    (tools.workspace / "hello.txt").write_text("Cedar", encoding="utf-8")
    assert tools.read_file("hello.txt")["content"] == "Cedar"


def test_reject_parent_traversal(tools):
    with pytest.raises(ValueError):
        tools.read_file("../outside.txt")


def test_reject_absolute_path(tools):
    with pytest.raises(ValueError):
        tools.read_file(str(Path("C:/Windows/win.ini")))


def test_reject_alternate_data_stream_path(tools):
    with pytest.raises(ValueError):
        tools.prepare_write("notes.txt:secret", "blocked")


def test_reject_unsupported_extension(tools):
    (tools.workspace / "secret.exe").write_text("x", encoding="utf-8")
    with pytest.raises(ValueError):
        tools.read_file("secret.exe")


def test_prepare_does_not_write(tools):
    result = tools.prepare_write("new.txt", "hello")
    assert not (tools.workspace / "new.txt").exists()
    assert result["approval_token"]


def test_approved_write_creates_file(tools):
    proposal = tools.prepare_write("new.txt", "approved content")
    result = tools.approve_write(proposal["approval_token"])
    assert result["status"] == "written"
    assert (tools.workspace / "new.txt").read_text(encoding="utf-8") == "approved content"


def test_approval_token_is_single_use(tools):
    proposal = tools.prepare_write("new.txt", "hello")
    tools.approve_write(proposal["approval_token"])
    with pytest.raises(KeyError):
        tools.approve_write(proposal["approval_token"])


def test_write_requires_approval(tools):
    tools.prepare_write("new.txt", "hello")
    assert not (tools.workspace / "new.txt").exists()


def test_reject_empty_path(tools):
    with pytest.raises(ValueError):
        tools.list_files("")


def test_reject_missing_file(tools):
    with pytest.raises(FileNotFoundError):
        tools.read_file("missing.txt")


def test_audit_records_write(tools):
    proposal = tools.prepare_write("audit.txt", "audit")
    tools.approve_write(proposal["approval_token"])
    audit = tools.audit_path.read_text(encoding="utf-8")
    assert "approved_write_completed" in audit
    assert "audit.txt" in audit


def test_expired_approval(tools):
    proposal = tools.prepare_write("expired.txt", "no")
    tools.pending[proposal["approval_token"]]["expires"] = 0
    with pytest.raises(ValueError):
        tools.approve_write(proposal["approval_token"])
    assert not (tools.workspace / "expired.txt").exists()


def test_reject_write_if_existing_file_changed(tools):
    target = tools.workspace / "existing.txt"
    target.write_text("original", encoding="utf-8")

    proposal = tools.prepare_write("existing.txt", "replacement")
    target.write_text("changed by another process", encoding="utf-8")

    with pytest.raises(FileConflictError):
        tools.approve_write(proposal["approval_token"])

    assert target.read_text(encoding="utf-8") == "changed by another process"


def test_reject_write_if_new_target_appears(tools):
    proposal = tools.prepare_write("new.txt", "Cedar")
    target = tools.workspace / "new.txt"
    target.write_text("created by another process", encoding="utf-8")

    with pytest.raises(FileConflictError):
        tools.approve_write(proposal["approval_token"])

    assert target.read_text(encoding="utf-8") == "created by another process"


def test_symlink_is_rejected_or_skipped(tools, tmp_path):
    outside = tmp_path / "outside.txt"
    outside.write_text("outside", encoding="utf-8")
    link = tools.workspace / "linked.txt"

    try:
        link.symlink_to(outside)
    except (OSError, NotImplementedError):
        pytest.skip("Symlink creation is not permitted on this Windows configuration")

    with pytest.raises(ValueError):
        tools.read_file("linked.txt")

    assert all(item["name"] != "linked.txt" for item in tools.list_files("."))
