from .database import database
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
) -> None:
    with database(write=True) as db:
        result = db.execute(
            """INSERT INTO conversations (user_id, id, brief_json, questions_asked, revision) VALUES (?, ?, ?, ?, 1)
            ON CONFLICT (user_id, id) DO UPDATE SET brief_json = excluded.brief_json,
                questions_asked = excluded.questions_asked, revision = conversations.revision + 1
            WHERE conversations.revision = ?""",
            (user_id, session, brief.model_dump_json(), questions, expected_revision),
        )
        if result.rowcount != 1:
            raise ApiError(
                409,
                "CONVERSATION_CHANGED",
                "The conversation changed. Send your message again.",
                retryable=True,
            )
        db.execute(
            "INSERT INTO conversation_messages VALUES (?, ?, ?, ?, ?, ?)",
            (user_id, session, expected_revision + 1, message, reply, now()),
        )


def history(user_id: str, session: str) -> list[dict]:
    with database() as db:
        rows = db.execute(
            """SELECT revision, user_message, reply, created_at FROM conversation_messages
            WHERE owner_id = ? AND conversation_id = ? ORDER BY revision DESC LIMIT 50""",
            (user_id, session),
        ).fetchall()
    return [dict(row) for row in reversed(rows)]
