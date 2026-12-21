import pytest
from memory.manager import MemoryManager


def manager(tmp_path, ollama=None):
    return MemoryManager(
        ollama_client=ollama,
        db_path=tmp_path / "memory.db"
    )


def test_database_and_conversation_persistence(tmp_path):
    m = manager(tmp_path)
    conv = m.create_conversation("Test chat")
    cid = conv["id"]
    m.add_message(cid, "user", "Hello")
    m.add_message(cid, "assistant", "Hi")
    loaded = m.get_conversation(cid)
    assert len(loaded["messages"]) == 2
    assert loaded["messages"][0]["content"] == "Hello"


def test_context_contains_history(tmp_path):
    m = manager(tmp_path)
    cid = m.create_conversation()["id"]
    m.add_message(cid, "user", "Explain Docker")
    context = m.build_context(cid)
    assert "Explain Docker" in context


def test_context_never_exceeds_requested_limit(tmp_path):
    m = manager(tmp_path)
    cid = m.create_conversation()["id"]
    for i in range(30):
        m.add_message(cid, "user", f"Message {i} " + ("x" * 1000))
    context = m.build_context(cid, max_chars=1500, recent_messages=30)
    assert len(context) <= 1500
    assert "Message 29" in context


def test_context_rejects_too_small_budget(tmp_path):
    m = manager(tmp_path)
    cid = m.create_conversation()["id"]
    with pytest.raises(ValueError):
        m.build_context(cid, max_chars=100)


def test_memory_requires_explicit_approval(tmp_path):
    m = manager(tmp_path)
    cid = m.create_conversation()["id"]
    pid = m.propose_memory(
        "Project uses FastAPI", source_conversation_id=cid
    )
    assert m.list_facts() == []
    assert m.list_proposals()[0]["status"] == "pending"
    m.decide_proposal(pid, True)
    assert m.list_facts()[0]["content"] == "Project uses FastAPI"


def test_rejected_memory_is_not_saved(tmp_path):
    m = manager(tmp_path)
    pid = m.propose_memory("Temporary information")
    m.decide_proposal(pid, False)
    assert m.list_facts() == []


def test_invalid_conversation_and_role(tmp_path):
    m = manager(tmp_path)
    with pytest.raises(KeyError):
        m.add_message("missing", "user", "Hello")
    cid = m.create_conversation()["id"]
    with pytest.raises(ValueError):
        m.add_message(cid, "system", "Not allowed")


def test_original_messages_survive_summary(tmp_path):
    m = manager(tmp_path)
    cid = m.create_conversation()["id"]
    mid = m.add_message(cid, "user", "Original message")
    m.save_summary(cid, "A short summary", mid)
    loaded = m.get_conversation(cid)
    assert loaded["messages"][0]["content"] == "Original message"
    assert loaded["summary"]["content"] == "A short summary"


def test_foreign_keys_reject_invalid_source(tmp_path):
    m = manager(tmp_path)
    with pytest.raises(KeyError):
        m.propose_memory("Fact", source_conversation_id="not-a-conversation")


class FakeOllama:
    def __init__(self):
        self.prompts = []

    def generate(self, prompt):
        self.prompts.append(prompt)
        return {"response": f"Summary version {len(self.prompts)}"}


def test_second_summary_includes_previous_summary(tmp_path):
    fake = FakeOllama()
    m = manager(tmp_path, fake)
    cid = m.create_conversation()["id"]

    for i in range(20):
        m.add_message(cid, "user" if i % 2 == 0 else "assistant", f"First batch {i}")

    assert m.summarize_if_needed(cid) is True
    first_summary = m.get_conversation(cid)["summary"]["content"]
    assert first_summary == "Summary version 1"

    for i in range(20):
        m.add_message(cid, "user" if i % 2 == 0 else "assistant", f"Second batch {i}")

    assert m.summarize_if_needed(cid) is True
    second_prompt = fake.prompts[1]

    assert "PREVIOUS SUMMARY:" in second_prompt
    assert first_summary in second_prompt
    assert "Second batch" in second_prompt


def test_summary_does_not_delete_original_messages(tmp_path):
    fake = FakeOllama()
    m = manager(tmp_path, fake)
    cid = m.create_conversation()["id"]

    for i in range(20):
        m.add_message(cid, "user" if i % 2 == 0 else "assistant", f"Message {i}")

    assert m.summarize_if_needed(cid) is True
    assert len(m.get_conversation(cid)["messages"]) == 20


def test_summary_failure_does_not_write_empty_summary(tmp_path):
    class BrokenOllama:
        def generate(self, prompt):
            raise RuntimeError("Model unavailable")

    m = manager(tmp_path, BrokenOllama())
    cid = m.create_conversation()["id"]

    for i in range(20):
        m.add_message(cid, "user" if i % 2 == 0 else "assistant", f"Message {i}")

    with pytest.raises(RuntimeError):
        m.summarize_if_needed(cid)

    assert m.get_conversation(cid)["summary"] is None


def test_approval_requires_boolean(tmp_path):
    m = manager(tmp_path)
    pid = m.propose_memory("A possible fact")
    with pytest.raises(ValueError):
        m.decide_proposal(pid, "yes")
    assert m.list_facts() == []

def test_long_output_preserves_prior_target(tmp_path):
    m=manager(tmp_path)
    cid=m.create_conversation()["id"]
    m.add_message(cid,"user","Check service Spooler")
    m.add_message(cid,"assistant","Spooler stopped\n"+"x"*12000+"\nEnd of output")
    context=m.recall(cid,"start it",1800)
    assert len(context)<=1800
    assert "User: Check service Spooler" in context
    assert "Spooler stopped" in context and "End of output" in context
