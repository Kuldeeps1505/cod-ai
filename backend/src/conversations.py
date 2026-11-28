import json
from contextlib import nullcontext

from .database import Connection, database
from .errors import ApiError
from .identity import now
from .schemas import DesignBrief


def load(user_id: str, session: str) -> tuple[DesignBrief, int, int]:
    with database() as db:
        row = db.execute(
            "SELECT * FROM conversations WHERE user_id = ? AND id = ?", (user_id, session)
        ).fetchone()
    if row:
        return DesignBrief.model_validate_json(row["brief_json"]), row["questions_asked"], row["revision"]
    return DesignBrief(), 0, 0


def save(
    user_id: str,
    session: str,
    brief: DesignBrief,
    questions: int,
    expected_revision: int,
    message: str,
    reply: str,
    *,
    transaction: Connection | None = None,
    job_id: str | None = None,
    output: dict | None = None,
    project_id: str | None = None,
) -> None:
    with nullcontext(transaction) if transaction is not None else database(write=True) as db:
        result = db.execute(
            """INSERT INTO conversations (user_id, id, brief_json, questions_asked, revision, project_id) VALUES (?, ?, ?, ?, 1, ?)
            ON CONFLICT (user_id, id) DO UPDATE SET brief_json = excluded.brief_json,
                questions_asked = excluded.questions_asked, revision = conversations.revision + 1,
                project_id = COALESCE(conversations.project_id, excluded.project_id)
            WHERE conversations.revision = ? AND
              (conversations.project_id IS NULL OR conversations.project_id = excluded.project_id)""",
            (user_id, session, brief.model_dump_json(), questions, project_id, expected_revision),
        )
        if result.rowcount != 1:
            raise ApiError(
                409,
                "CONVERSATION_CHANGED",
                "The conversation changed. Send your message again.",
                retryable=True,
            )
        db.execute(
            """INSERT INTO conversation_messages
            (owner_id, conversation_id, revision, user_message, reply, created_at, job_id, result_json)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
            (
                user_id,
                session,
                expected_revision + 1,
                message,
                reply,
                now(),
                job_id,
                json.dumps(output) if output else None,
            ),
        )


def history(user_id: str, session: str) -> list[dict]:
    with database() as db:
        rows = db.execute(
            """SELECT revision, user_message, reply, created_at, job_id, result_json FROM conversation_messages
            WHERE owner_id = ? AND conversation_id = ? ORDER BY revision DESC LIMIT 50""",
            (user_id, session),
        ).fetchall()
    return [
        {
            **{key: row[key] for key in ("revision", "user_message", "reply", "created_at", "job_id")},
            "output": json.loads(row["result_json"]) if row["result_json"] else None,
        }
        for row in reversed(rows)
    ]


def recent(user_id: str) -> list[dict]:
    with database() as db:
        rows = db.execute(
            """SELECT c.id, c.project_id,
                (SELECT m.user_message FROM conversation_messages m WHERE m.owner_id = c.user_id
                 AND m.conversation_id = c.id ORDER BY m.revision ASC LIMIT 1) AS title,
                (SELECT m.created_at FROM conversation_messages m WHERE m.owner_id = c.user_id
                 AND m.conversation_id = c.id ORDER BY m.revision DESC LIMIT 1) AS updated_at
                FROM conversations c WHERE c.user_id = ? ORDER BY updated_at DESC, c.id DESC LIMIT 25""",
            (user_id,),
        ).fetchall()
    return [dict(row) for row in rows]
