-- User-submitted feedback; no conversation contents are copied.
CREATE TABLE IF NOT EXISTS chat_feedback (
 id BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
 user_id BIGINT UNSIGNED NOT NULL,
 category VARCHAR(24) NOT NULL,
 message TEXT NOT NULL,
 status VARCHAR(16) NOT NULL DEFAULT 'new',
 created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
 PRIMARY KEY (id),
 KEY ix_chat_feedback_status (status,created_at),
 CONSTRAINT fk_chat_feedback_user FOREIGN KEY (user_id) REFERENCES chat_users(id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
