"""Instructor-authored guidance and observable participation, separate from DOK evidence."""
from contextlib import contextmanager
import sqlite3
import time
import uuid

from fastapi import HTTPException

from app.config import DATA_DIR

DB_PATH = DATA_DIR / "guided.sqlite3"

SCHEMA = """
CREATE TABLE IF NOT EXISTS guided_questions (
 id TEXT PRIMARY KEY, subject_ref TEXT NOT NULL, question TEXT NOT NULL,
 material TEXT NOT NULL, follow_up TEXT NOT NULL, created_at REAL NOT NULL,
 active INTEGER NOT NULL DEFAULT 1
);
CREATE TABLE IF NOT EXISTS guided_attempts (
 id TEXT PRIMARY KEY, user_id TEXT NOT NULL, subject_ref TEXT NOT NULL,
 raw_subject TEXT NOT NULL, offered INTEGER NOT NULL, created_at REAL NOT NULL,
 question_id TEXT REFERENCES guided_questions(id), chat_id TEXT,
 state TEXT NOT NULL DEFAULT 'open'
);
CREATE TABLE IF NOT EXISTS guided_events (
 attempt_id TEXT NOT NULL REFERENCES guided_attempts(id), event TEXT NOT NULL,
 created_at REAL NOT NULL, response TEXT,
 PRIMARY KEY(attempt_id, event)
);
CREATE INDEX IF NOT EXISTS guided_attempt_scope ON guided_attempts(subject_ref, created_at);
"""

@contextmanager
def db():
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(DB_PATH, timeout=15)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys=ON")
    try:
        conn.executescript(SCHEMA)
        conn.execute("BEGIN IMMEDIATE")
        yield conn
        conn.commit()
    except BaseException:
        conn.rollback()
        raise
    finally:
        conn.close()


def questions(ref):
    with db() as conn:
        return [dict(row) for row in conn.execute(
            "SELECT id, question, material, follow_up FROM guided_questions WHERE subject_ref=? AND active=1 ORDER BY created_at,id", (ref,))]


def add_question(ref, question, material, follow_up):
    key = str(uuid.uuid4())
    with db() as conn:
        conn.execute("INSERT INTO guided_questions VALUES (?,?,?,?,?,?,1)",
                     (key, ref, question, material, follow_up, time.time()))
    return key


def retire_question(ref, key):
    with db() as conn:
        if not conn.execute("UPDATE guided_questions SET active=0 WHERE id=? AND subject_ref=?", (key, ref)).rowcount:
            raise HTTPException(404, "Pergunta não encontrada.")


def start(uid, ref, raw):
    key = str(uuid.uuid4())
    catalog = questions(ref)
    with db() as conn:
        conn.execute("INSERT INTO guided_attempts(id,user_id,subject_ref,raw_subject,offered,created_at) VALUES (?,?,?,?,?,?)",
                     (key, uid, ref, raw, bool(catalog), time.time()))
    return {"attempt_id": key, "questions": catalog}


def _owned(conn, uid, key):
    row = conn.execute("SELECT * FROM guided_attempts WHERE id=? AND user_id=?", (key, uid)).fetchone()
    if not row:
        raise HTTPException(404, "Sessão não encontrada.")
    return row


def _event(conn, key, event, response=None):
    conn.execute("INSERT OR IGNORE INTO guided_events VALUES (?,?,?,?)", (key, event, time.time(), response))


def claim(uid, key, question_id):
    with db() as conn:
        attempt = _owned(conn, uid, key)
        if attempt["state"] != "open" or not attempt["offered"]:
            raise HTTPException(409, "Sessão já iniciada ou sem perguntas.")
        question = conn.execute("SELECT * FROM guided_questions WHERE id=? AND subject_ref=? AND active=1",
                                (question_id, attempt["subject_ref"])).fetchone()
        if not question:
            raise HTTPException(404, "Pergunta não disponível.")
        if attempt["question_id"] and attempt["question_id"] != question_id:
            raise HTTPException(409, "Repita a pergunta selecionada ou abra outra sessão.")
        chat_id = str(uuid.uuid4())
        conn.execute("UPDATE guided_attempts SET question_id=?, chat_id=?, state='pending' WHERE id=?",
                     (question_id, chat_id, key))
        _event(conn, key, "selected")
        return dict(attempt), dict(question), chat_id


def finish(uid, key, success, follow_up=""):
    with db() as conn:
        _owned(conn, uid, key)
        conn.execute("UPDATE guided_attempts SET state=? WHERE id=?", ("answered" if success else "open", key))
        if success:
            _event(conn, key, "answered")
            if follow_up:
                _event(conn, key, "assessment_offered")


def record(uid, key, event, response=None):
    with db() as conn:
        attempt = _owned(conn, uid, key)
        events = {r["event"] for r in conn.execute("SELECT event FROM guided_events WHERE attempt_id=?", (key,))}
        if event in events:
            return
        if event == "fallback":
            if attempt["state"] == "pending":
                raise HTTPException(409, "Aguarde a resposta.")
            if attempt["state"] == "open":
                conn.execute("UPDATE guided_attempts SET state='fallback' WHERE id=?", (key,))
        elif event in {"resolved", "unresolved"}:
            if "answered" not in events or events & {"resolved", "unresolved"}:
                raise HTTPException(409, "Feedback indisponível.")
        elif event in {"assessment_skipped", "assessment_completed"}:
            if "assessment_offered" not in events or events & {"assessment_skipped", "assessment_completed"}:
                raise HTTPException(409, "Atividade indisponível.")
            if event == "assessment_completed" and not (response or "").strip():
                raise HTTPException(422, "Escreva uma resposta.")
        else:
            raise HTTPException(400, "Evento desconhecido.")
        _event(conn, key, event, response if event == "assessment_completed" else None)


def aggregate(ref, days):
    # Cohort of attempts opened during the selected window; events belong to that cohort.
    start_at = time.time() - days * 86400
    with db() as conn:
        counts = conn.execute(
            """SELECT COUNT(*) AS attempts, COALESCE(SUM(offered),0) AS offered,
               COUNT(DISTINCT user_id) AS participants FROM guided_attempts
               WHERE subject_ref=? AND created_at>=?""", (ref, start_at)).fetchone()
        events = dict(conn.execute(
            """SELECT e.event, COUNT(*) FROM guided_events e JOIN guided_attempts a ON a.id=e.attempt_id
               WHERE a.subject_ref=? AND a.created_at>=? GROUP BY e.event""", (ref, start_at)))
        returning = conn.execute(
            """SELECT COUNT(*) FROM (SELECT user_id FROM guided_attempts
               WHERE subject_ref=? AND created_at>=? GROUP BY user_id HAVING COUNT(*)>1)""",
            (ref, start_at)).fetchone()[0]
    result = dict(counts)
    result["returning_participants"] = returning
    for event in ("selected", "answered", "resolved", "unresolved", "fallback",
                  "assessment_offered", "assessment_skipped", "assessment_completed"):
        result[event] = events.get(event, 0)
    result["selection_rate"] = result["selected"] / result["offered"] if result["offered"] else None
    result["assessment_completion_rate"] = result["assessment_completed"] / result["assessment_offered"] if result["assessment_offered"] else None
    result["assessment_no_response"] = result["assessment_offered"] - result["assessment_skipped"] - result["assessment_completed"]
    result["assessment_insufficient_evidence"] = result["assessment_skipped"] + result["assessment_no_response"]
    return result


def resume(uid, chat_id):
    with db() as conn:
        row = conn.execute(
            """SELECT a.id, q.follow_up FROM guided_attempts a JOIN guided_questions q ON q.id=a.question_id
               WHERE a.user_id=? AND a.chat_id=? AND a.state='answered'""", (uid, chat_id)).fetchone()
        if not row:
            return None
        events = {r["event"] for r in conn.execute("SELECT event FROM guided_events WHERE attempt_id=?", (row["id"],))}
        return {"attempt_id": row["id"], "follow_up": row["follow_up"], "open_mode": "fallback" in events,
                "feedback": "resolved" if "resolved" in events else "unresolved" if "unresolved" in events else "",
                "assessment": "completed" if "assessment_completed" in events else "skipped" if "assessment_skipped" in events else ""}
