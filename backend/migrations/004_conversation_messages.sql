CREATE TABLE conversation_messages (
    owner_id TEXT NOT NULL,
    conversation_id TEXT NOT NULL,
    revision INTEGER NOT NULL,
    user_message TEXT NOT NULL,
    reply TEXT NOT NULL,
    created_at TEXT NOT NULL,
    PRIMARY KEY (owner_id, conversation_id, revision),
    FOREIGN KEY (owner_id, conversation_id) REFERENCES conversations(user_id, id) ON DELETE CASCADE
);
