-- Explicit, expiring read-only share snapshots. No attachment bytes or metadata.
CREATE TABLE IF NOT EXISTS chat_conversation_shares (
 conversation_id CHAR(36) CHARACTER SET ascii COLLATE ascii_general_ci NOT NULL,
 token_hash CHAR(64) CHARACTER SET ascii COLLATE ascii_bin NOT NULL,
 snapshot_json LONGTEXT NOT NULL,
 expires_at DATETIME NOT NULL,
 created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
 PRIMARY KEY(conversation_id),
 UNIQUE KEY uq_share_token_hash(token_hash),
 KEY ix_share_expiration(expires_at),
 CONSTRAINT fk_chat_share_conversation FOREIGN KEY(conversation_id) REFERENCES chat_conversations(id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
