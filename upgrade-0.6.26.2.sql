CREATE TABLE IF NOT EXISTS chat_browser_sessions (
 token_hash CHAR(64) CHARACTER SET ascii COLLATE ascii_bin NOT NULL,
 user_id BIGINT UNSIGNED NOT NULL,
 expires_at DATETIME NOT NULL,
 PRIMARY KEY(token_hash),
 KEY ix_browser_expiry(expires_at),
 CONSTRAINT fk_browser_session_user FOREIGN KEY(user_id) REFERENCES chat_users(id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE IF NOT EXISTS chat_notices (
 id BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
 user_id BIGINT UNSIGNED NOT NULL,
 kind VARCHAR(24) NOT NULL,
 title VARCHAR(160) NOT NULL,
 body VARCHAR(1000) NOT NULL,
 target VARCHAR(500) NOT NULL DEFAULT '/',
 event_key CHAR(64) CHARACTER SET ascii COLLATE ascii_bin NOT NULL,
 created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
 read_at DATETIME NULL,
 PRIMARY KEY(id),
 UNIQUE KEY uq_notice_event(user_id,event_key),
 KEY ix_notice_user(user_id,read_at,id),
 CONSTRAINT fk_notice_user FOREIGN KEY(user_id) REFERENCES chat_users(id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE IF NOT EXISTS chat_push_subscriptions (
 id BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
 user_id BIGINT UNSIGNED NOT NULL,
 session_hash CHAR(64) CHARACTER SET ascii COLLATE ascii_bin NOT NULL,
 endpoint_hash CHAR(64) CHARACTER SET ascii COLLATE ascii_bin NOT NULL,
 subscription_json TEXT NOT NULL,
 created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
 PRIMARY KEY(id),
 UNIQUE KEY uq_push_endpoint(endpoint_hash),
 KEY ix_push_user(user_id),
 CONSTRAINT fk_push_user FOREIGN KEY(user_id) REFERENCES chat_users(id) ON DELETE CASCADE,
 CONSTRAINT fk_push_session FOREIGN KEY(session_hash) REFERENCES chat_browser_sessions(token_hash) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE IF NOT EXISTS chat_notice_preferences (
 user_id BIGINT UNSIGNED NOT NULL,
 news_enabled TINYINT NOT NULL DEFAULT 0,
 last_news_date DATE NULL,
 PRIMARY KEY(user_id),
 CONSTRAINT fk_notice_pref_user FOREIGN KEY(user_id) REFERENCES chat_users(id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE IF NOT EXISTS chat_push_queue (
 id BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
 notice_id BIGINT UNSIGNED NOT NULL,
 subscription_id BIGINT UNSIGNED NOT NULL,
 state VARCHAR(16) NOT NULL DEFAULT 'queued',
 created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
 PRIMARY KEY(id),
 UNIQUE KEY uq_push_delivery(notice_id,subscription_id),
 KEY ix_push_state(state,id),
 CONSTRAINT fk_queue_notice FOREIGN KEY(notice_id) REFERENCES chat_notices(id) ON DELETE CASCADE,
 CONSTRAINT fk_queue_sub FOREIGN KEY(subscription_id) REFERENCES chat_push_subscriptions(id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;
