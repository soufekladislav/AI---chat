-- Local tester accounts; preserve all existing central identities and IDs.
ALTER TABLE chat_users MODIFY COLUMN fresh_user_id BIGINT UNSIGNED NULL;

CREATE TABLE IF NOT EXISTS chat_local_credentials (
 user_id BIGINT UNSIGNED NOT NULL,
 email VARCHAR(254) NOT NULL,
 password_hash VARCHAR(255) NOT NULL,
 PRIMARY KEY (user_id),
 UNIQUE KEY uq_chat_local_email (email),
 CONSTRAINT fk_chat_local_user FOREIGN KEY (user_id) REFERENCES chat_users(id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS chat_auth_limits (
 key_hash CHAR(64) CHARACTER SET ascii COLLATE ascii_bin NOT NULL,
 window_start BIGINT UNSIGNED NOT NULL,
 attempts INT UNSIGNED NOT NULL DEFAULT 0,
 PRIMARY KEY (key_hash),
 KEY ix_chat_auth_window (window_start)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
