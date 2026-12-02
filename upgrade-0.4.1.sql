-- Fresh Chat 0.4.1. MariaDB. Apply before deploying the new backend. Idempotent.
CREATE TABLE IF NOT EXISTS chat_requests (
  user_id BIGINT UNSIGNED NOT NULL,
  request_id CHAR(36) CHARACTER SET ascii COLLATE ascii_bin NOT NULL,
  conversation_id CHAR(36) CHARACTER SET ascii COLLATE ascii_general_ci NOT NULL,
  input_hash CHAR(64) CHARACTER SET ascii COLLATE ascii_bin NOT NULL,
  user_message_id BIGINT UNSIGNED NOT NULL,
  state VARCHAR(16) NOT NULL,
  response_json LONGTEXT NULL,
  created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  PRIMARY KEY (user_id,request_id),
  KEY ix_chat_request_thread (conversation_id,state,created_at),
  CONSTRAINT fk_chat_requests_user FOREIGN KEY(user_id) REFERENCES chat_users(id) ON DELETE CASCADE,
  CONSTRAINT fk_chat_requests_thread FOREIGN KEY(conversation_id) REFERENCES chat_conversations(id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

ALTER TABLE chat_conversations ADD COLUMN IF NOT EXISTS scope_key CHAR(64) CHARACTER SET ascii COLLATE ascii_bin NOT NULL DEFAULT '';
CREATE TABLE IF NOT EXISTS chat_embed_identities (
  app_code VARCHAR(32) CHARACTER SET ascii COLLATE ascii_bin NOT NULL,
  external_user_id VARCHAR(190) COLLATE utf8mb4_bin NOT NULL,
  chat_user_id BIGINT UNSIGNED NOT NULL,
  PRIMARY KEY(app_code,external_user_id),
  CONSTRAINT fk_embed_identity_user FOREIGN KEY(chat_user_id) REFERENCES chat_users(id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;
CREATE TABLE IF NOT EXISTS chat_embed_sessions (
  token_hash CHAR(64) CHARACTER SET ascii COLLATE ascii_bin NOT NULL,
  chat_user_id BIGINT UNSIGNED NOT NULL,
  app_code VARCHAR(32) CHARACTER SET ascii COLLATE ascii_bin NOT NULL,
  context_json TEXT NOT NULL,
  phase VARCHAR(12) NOT NULL,
  expires_at DATETIME NOT NULL,
  PRIMARY KEY(token_hash),
  KEY ix_embed_expiry (expires_at),
  CONSTRAINT fk_embed_session_user FOREIGN KEY(chat_user_id) REFERENCES chat_users(id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;
