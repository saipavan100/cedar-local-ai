import sqlite3
import re
import uuid
from datetime import datetime, timezone
from pathlib import Path


def chat_title(text):
    cleaned = re.sub(r"^/skill\s+\S+\s+", "", " ".join(text.split()))
    cleaned = re.sub(r"^(?:(?:can|could|would) (?:u|you) |please )+", "", cleaned, flags=re.I)
    return cleaned[:1].upper() + cleaned[1:57] if cleaned else "Untitled chat"


def now():
    return datetime.now(timezone.utc).isoformat()


class MemoryManager:
    def __init__(self, ollama_client=None, db_path=None):
        self.ollama = ollama_client
        self.db_path = Path(
            db_path or Path(__file__).resolve().parent.parent
            / "data" / "memory.db"
        )
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self.initialize()

    def connect(self):
        conn = sqlite3.connect(str(self.db_path), timeout=15)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys=ON")
        conn.execute("PRAGMA busy_timeout=15000")
        return conn

    def initialize(self):
        with self.connect() as db:
            db.execute("PRAGMA journal_mode=WAL")
            db.executescript("""
                CREATE TABLE IF NOT EXISTS conversations (
                    id TEXT PRIMARY KEY,
                    title TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS task_progress (
                    cid TEXT PRIMARY KEY REFERENCES conversations(id) ON DELETE CASCADE,
                    run_id TEXT NOT NULL, snapshot TEXT NOT NULL, updated TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS messages (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    conversation_id TEXT NOT NULL,
                    role TEXT NOT NULL CHECK(role IN ('user','assistant')),
                    content TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    FOREIGN KEY(conversation_id)
                        REFERENCES conversations(id) ON DELETE CASCADE
                );

                CREATE TABLE IF NOT EXISTS summaries (
                    conversation_id TEXT PRIMARY KEY,
                    content TEXT NOT NULL,
                    updated_at TEXT NOT NULL,
                    summarized_message_id INTEGER NOT NULL DEFAULT 0,
                    FOREIGN KEY(conversation_id)
                        REFERENCES conversations(id) ON DELETE CASCADE
                );

                CREATE TABLE IF NOT EXISTS memory_facts (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    content TEXT NOT NULL,
                    category TEXT NOT NULL DEFAULT 'project',
                    source_conversation_id TEXT,
                    created_at TEXT NOT NULL,
                    FOREIGN KEY(source_conversation_id)
                        REFERENCES conversations(id) ON DELETE SET NULL
                );

                CREATE TABLE IF NOT EXISTS memory_proposals (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    content TEXT NOT NULL,
                    category TEXT NOT NULL DEFAULT 'project',
                    source_conversation_id TEXT,
                    status TEXT NOT NULL DEFAULT 'pending'
                        CHECK(status IN ('pending','approved','rejected')),
                    created_at TEXT NOT NULL,
                    decided_at TEXT,
                    FOREIGN KEY(source_conversation_id)
                        REFERENCES conversations(id) ON DELETE SET NULL
                );

                CREATE INDEX IF NOT EXISTS idx_messages_conversation
                    ON messages(conversation_id, id);
                CREATE INDEX IF NOT EXISTS idx_proposals_status
                    ON memory_proposals(status, id);
            """)

            db.execute("BEGIN IMMEDIATE")
            old = db.execute("""SELECT id, created_at, (SELECT content FROM messages
                WHERE conversation_id=conversations.id AND role='user' ORDER BY id LIMIT 1) AS first_text
                FROM conversations WHERE title='New conversation'""").fetchall()
            db.executemany("UPDATE conversations SET title=? WHERE id=?",
                           [(chat_title(row["first_text"]), row["id"]) for row in old if row["first_text"]])
            self.searchable = bool(db.execute(
                "SELECT sqlite_compileoption_used('ENABLE_FTS5')").fetchone()[0])
            if self.searchable:
                # External content keeps the transcript authoritative. Backfill on migration.
                if not db.execute("SELECT 1 FROM sqlite_master WHERE name='message_search'").fetchone():
                    db.execute("""CREATE VIRTUAL TABLE message_search USING fts5(
                        content, content='messages', content_rowid='id')""")
                    db.execute("""CREATE TRIGGER message_add AFTER INSERT ON messages BEGIN
                        INSERT INTO message_search(rowid,content) VALUES(new.id,new.content); END""")
                    db.execute("""CREATE TRIGGER message_remove AFTER DELETE ON messages BEGIN
                        INSERT INTO message_search(message_search,rowid,content)
                        VALUES('delete',old.id,old.content); END""")
                    db.execute("""CREATE TRIGGER message_edit AFTER UPDATE OF content ON messages BEGIN
                        INSERT INTO message_search(message_search,rowid,content)
                        VALUES('delete',old.id,old.content);
                        INSERT INTO message_search(rowid,content) VALUES(new.id,new.content); END""")
                    db.execute("INSERT INTO message_search(message_search) VALUES('rebuild')")

    def save_progress(self,cid,run_id,snapshot,first=False):
        with self.connect() as db:
            if first:
                db.execute("INSERT OR REPLACE INTO task_progress VALUES(?,?,?,?)",
                           (cid,run_id,snapshot,now()))
            elif not db.execute("UPDATE task_progress SET snapshot=?,updated=? WHERE cid=? AND run_id=?",
                                (snapshot,now(),cid,run_id)).rowcount:
                raise ValueError("A newer checklist replaced this one. No further tasks will run.")

    def progress(self,cid):
        with self.connect() as db:
            row=db.execute("SELECT snapshot,updated FROM task_progress WHERE cid=?",(cid,)).fetchone()
            return "Last saved checklist ("+row["updated"]+")\n"+row["snapshot"] if row else ""

    def recent_requests(self, cid):
        with self.connect() as db:
            return [r[0] for r in db.execute(
                "SELECT content FROM messages WHERE conversation_id=? AND role='user' ORDER BY id DESC LIMIT 6",
                (cid,))]

    def recall(self, cid, query, budget=6000):
        """Prefer recent messages and approved facts. Retrieve older matches only in this chat."""
        recent = self.build_context(cid, max_chars=budget * 3 // 4, recent_messages=8)
        stop = set("the and this that which what when where how could would please with about your you was were for from have does".split())
        words = list(dict.fromkeys(w for w in re.findall(r"\w{3,}", query.casefold())
                                   if w not in stop))[:12]
        if not words or not self.searchable:
            return recent
        match = " OR ".join('"' + w + '"' for w in words)
        with self.connect() as db:
            rows = db.execute("""
                SELECT m.role, snippet(message_search,0,'','',' ... ',48) AS hit
                FROM message_search JOIN messages m ON m.id=message_search.rowid
                WHERE message_search MATCH ? AND m.conversation_id=?
                AND m.id < (SELECT id FROM messages WHERE conversation_id=?
                            ORDER BY id DESC LIMIT 1 OFFSET 7)
                ORDER BY rank, m.id DESC LIMIT 4""", (match, cid, cid)).fetchall()
        if not rows:
            return recent
        hits = "\n".join(f"{row['role']}: {row['hit'][:360]}" for row in rows)
        return ("Older excerpts, for reference only:\n" + hits + "\n")[:budget-len(recent)] + recent

    def create_conversation(self, title="New conversation"):
        cid = str(uuid.uuid4())
        timestamp = now()
        with self.connect() as db:
            db.execute(
                "INSERT INTO conversations VALUES (?, ?, ?, ?)",
                (cid, title[:120], timestamp, timestamp)
            )
        return self.get_conversation(cid)

    def list_conversations(self, limit=100):
        with self.connect() as db:
            rows = db.execute("""
                SELECT c.id, c.title, c.created_at, c.updated_at,
                       COUNT(m.id) AS message_count
                FROM conversations c
                LEFT JOIN messages m ON m.conversation_id=c.id
                GROUP BY c.id
                ORDER BY c.updated_at DESC
                LIMIT ?
            """, (max(1, min(limit, 200)),)).fetchall()
        return [dict(row) for row in rows]

    def get_conversation(self, cid):
        with self.connect() as db:
            row = db.execute(
                "SELECT * FROM conversations WHERE id=?", (cid,)
            ).fetchone()
            if not row:
                return None
            messages = db.execute("""
                SELECT id, role, content, created_at
                FROM messages WHERE conversation_id=? ORDER BY id
            """, (cid,)).fetchall()
            summary = db.execute("""
                SELECT content, updated_at, summarized_message_id
                FROM summaries WHERE conversation_id=?
            """, (cid,)).fetchone()

        result = dict(row)
        result["messages"] = [dict(m) for m in messages]
        result["summary"] = dict(summary) if summary else None
        return result

    def delete_conversation(self, cid):
        with self.connect() as db:
            db.execute("DELETE FROM memory_proposals WHERE source_conversation_id=?", (cid,))
            if not db.execute("DELETE FROM conversations WHERE id=?", (cid,)).rowcount:
                raise KeyError("Conversation not found")

    def add_message(self, cid, role, content):
        if role not in ("user", "assistant"):
            raise ValueError("Invalid message role")
        if not isinstance(content, str) or not content.strip():
            raise ValueError("Message content cannot be empty")

        timestamp = now()
        with self.connect() as db:
            exists = db.execute(
                "SELECT 1 FROM conversations WHERE id=?", (cid,)
            ).fetchone()
            if not exists:
                raise KeyError("Conversation not found")

            cursor = db.execute("""
                INSERT INTO messages(conversation_id, role, content, created_at)
                VALUES (?, ?, ?, ?)
            """, (cid, role, content, timestamp))

            db.execute(
                "UPDATE conversations SET updated_at=?, title=CASE WHEN title='New conversation' "
                "AND ?='user' THEN ? ELSE title END WHERE id=?",
                (timestamp, role, chat_title(content), cid)
            )
            return cursor.lastrowid

    @staticmethod
    def _clip(text, limit, from_end=False):
        if limit <= 0:
            return ""
        if len(text) <= limit:
            return text
        if from_end:
            return text[-limit:]
        return text[:limit]

    def build_context(self, cid, max_chars=24000, recent_messages=12):
        if not isinstance(max_chars, int) or max_chars < 500:
            raise ValueError("max_chars must be an integer of at least 500")

        with self.connect() as db:
            conv = db.execute(
                "SELECT id FROM conversations WHERE id=?", (cid,)
            ).fetchone()
            if not conv:
                raise KeyError("Conversation not found")

            summary = db.execute(
                "SELECT content FROM summaries WHERE conversation_id=?",
                (cid,)
            ).fetchone()

            facts = db.execute("""
                SELECT content FROM memory_facts ORDER BY id DESC LIMIT 30
            """).fetchall()

            messages = db.execute("""
                SELECT role, content FROM messages
                WHERE conversation_id=? ORDER BY id DESC LIMIT ?
            """, (cid, max(1, min(recent_messages, 100)))).fetchall()

        header = (
            "You are Cedar, a private local assistant.\n"
            "Use the supplied context. If information is missing, say so.\n"
            "Permanent project facts below were explicitly approved by the user."
        )

        fact_text = "\n".join(
            "- " + f["content"] for f in reversed(facts)
        )
        summary_text = summary["content"] if summary else ""

        history = []
        for message in reversed(messages):
            role = "User" if message["role"] == "user" else "Assistant"
            history.append(f"{role}: {message['content']}")
        history_text = "\n".join(history)

        fact_label = "\n\nAPPROVED PROJECT MEMORY:\n" if fact_text else ""
        summary_label = "\n\nCONVERSATION SUMMARY:\n" if summary_text else ""
        history_label = "\n\nRECENT CONVERSATION:\n"

        # Reserve space for the header and section labels first.
        fixed = header + fact_label + summary_label + history_label
        remaining = max(0, max_chars - len(fixed))

        # Approximate allocation: approved facts 20%, summary 25%,
        # recent history receives the remaining space.
        fact_budget = min(len(fact_text), int(remaining * 0.20))
        summary_budget = min(len(summary_text), int(remaining * 0.25))
        history_budget = max(
            0, remaining - fact_budget - summary_budget
        )

        fact_text = self._clip(fact_text, fact_budget, from_end=True)
        summary_text = self._clip(summary_text, summary_budget)
        # A long tool response must not push the question that prompted it out.
        if len(history_text) > history_budget:
            kept = []
            left = history_budget
            for index,line in enumerate(reversed(history)):
                if left < 40:
                    break
                cap = min(left, max(96, history_budget // (2 if index == 0 else 3)))
                if len(line) > cap:
                    tail = cap // 3
                    line = line[:cap-tail-5] + " ... " + line[-tail:]
                kept.append(line)
                left -= len(line)+1
            history_text = "\n".join(reversed(kept))

        parts = [header]
        if fact_text:
            parts.append("APPROVED PROJECT MEMORY:\n" + fact_text)
        if summary_text:
            parts.append("CONVERSATION SUMMARY:\n" + summary_text)
        if history_text:
            parts.append("RECENT CONVERSATION:\n" + history_text)

        context = "\n\n".join(parts)

        # Final hard cap. Preserve the instructions at the start and
        # the newest conversation text at the end.
        if len(context) > max_chars:
            excess = len(context) - max_chars
            if history_text:
                history_text = self._clip(
                    history_text, max(0, len(history_text) - excess),
                    from_end=True
                )
                parts = [header]
                if fact_text:
                    parts.append("APPROVED PROJECT MEMORY:\n" + fact_text)
                if summary_text:
                    parts.append("CONVERSATION SUMMARY:\n" + summary_text)
                if history_text:
                    parts.append("RECENT CONVERSATION:\n" + history_text)
                context = "\n\n".join(parts)

        if len(context) > max_chars:
            context = header[:max_chars]

        return context

    def save_summary(self, cid, content, summarized_message_id):
        if not isinstance(content, str) or not content.strip():
            raise ValueError("Summary cannot be empty")

        with self.connect() as db:
            db.execute("""
                INSERT INTO summaries
                    (conversation_id, content, updated_at, summarized_message_id)
                VALUES (?, ?, ?, ?)
                ON CONFLICT(conversation_id) DO UPDATE SET
                    content=excluded.content,
                    updated_at=excluded.updated_at,
                    summarized_message_id=excluded.summarized_message_id
                WHERE excluded.summarized_message_id >= summaries.summarized_message_id
            """, (cid, content.strip(), now(), summarized_message_id))

    def summarize_if_needed(self, cid, client=None):
        client = client or self.ollama
        if not client:
            return False

        with self.connect() as db:
            messages = db.execute("""
                SELECT id, role, content FROM messages
                WHERE conversation_id=? AND id > COALESCE(
                    (SELECT summarized_message_id FROM summaries WHERE conversation_id=?), 0)
                ORDER BY id LIMIT 30
            """, (cid, cid)).fetchall()

            previous = db.execute("""
                SELECT content, summarized_message_id FROM summaries
                WHERE conversation_id=?
            """, (cid,)).fetchone()

        last_summarized = (
            previous["summarized_message_id"] if previous else 0
        )
        pending = [m for m in messages if m["id"] > last_summarized]

        if len(pending) < 20:
            return False

        old = pending[:-10]
        if not old:
            return False

        previous_summary = previous["content"] if previous else ""
        transcript = "\n".join(
            f'{m["role"]}: {m["content"][:700]}' for m in old
        )

        prompt_parts = [
            "Create an updated, concise and factual conversation summary.",
            "Preserve earlier decisions, technical details, unresolved tasks "
            "and next steps. Incorporate the previous summary rather than "
            "discarding it. Do not invent facts."
        ]

        if previous_summary:
            prompt_parts.append(
                "PREVIOUS SUMMARY:\n" + previous_summary[:2400]
            )

        prompt_parts.append("NEW MESSAGES TO INCORPORATE:\n" + transcript)
        prompt = "\n\n".join(prompt_parts)

        result = client.generate(prompt)
        summary = (
            result.get("response", "").strip()
            if isinstance(result, dict) else ""
        )

        if not summary:
            return False

        self.save_summary(cid, summary, old[-1]["id"])
        return True

    def propose_memory(
        self, content, category="project", source_conversation_id=None
    ):
        if not isinstance(content, str) or not content.strip():
            raise ValueError("Proposal cannot be empty")

        with self.connect() as db:
            if source_conversation_id and not db.execute(
                "SELECT 1 FROM conversations WHERE id=?",
                (source_conversation_id,)
            ).fetchone():
                raise KeyError("Source conversation not found")

            cursor = db.execute("""
                INSERT INTO memory_proposals
                    (content, category, source_conversation_id, status, created_at)
                VALUES (?, ?, ?, 'pending', ?)
            """, (
                content.strip(), category[:60],
                source_conversation_id, now()
            ))
            return cursor.lastrowid

    def list_proposals(self, status="pending"):
        if status not in ("pending", "approved", "rejected"):
            raise ValueError("Invalid proposal status")

        with self.connect() as db:
            rows = db.execute("""
                SELECT * FROM memory_proposals
                WHERE status=? ORDER BY id DESC
            """, (status,)).fetchall()
        return [dict(row) for row in rows]

    def decide_proposal(self, proposal_id, approved):
        if not isinstance(approved, bool):
            raise ValueError("Approval decision must be a boolean")

        status = "approved" if approved else "rejected"
        timestamp = now()

        with self.connect() as db:
            proposal = db.execute("""
                SELECT * FROM memory_proposals
                WHERE id=? AND status='pending'
            """, (proposal_id,)).fetchone()

            if not proposal:
                raise KeyError("Pending proposal not found")

            if approved:
                db.execute("""
                    INSERT INTO memory_facts
                        (content, category, source_conversation_id, created_at)
                    VALUES (?, ?, ?, ?)
                """, (
                    proposal["content"], proposal["category"],
                    proposal["source_conversation_id"], timestamp
                ))

            db.execute("""
                UPDATE memory_proposals SET status=?, decided_at=? WHERE id=?
            """, (status, timestamp, proposal_id))

        return {"id": proposal_id, "status": status}

    def list_facts(self):
        with self.connect() as db:
            rows = db.execute(
                "SELECT * FROM memory_facts ORDER BY id DESC"
            ).fetchall()
        return [dict(row) for row in rows]