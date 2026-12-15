-- Fresh AI Chat 0.2.1 | MariaDB / MySQL (UTF8MB4, InnoDB)
-- Create an empty database and a dedicated DB user in cPanel first, then run this file once.
-- Existing AI Engine and WordPress tables are not modified.
CREATE TABLE IF NOT EXISTS chat_users (
  id BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
  fresh_user_id BIGINT UNSIGNED NULL,
  email VARCHAR(254) NOT NULL,
  display_name VARCHAR(160) NOT NULL DEFAULT '',
  role VARCHAR(16) NOT NULL DEFAULT 'user',
  is_active TINYINT(1) NOT NULL DEFAULT 1,
  privacy_ack_at DATETIME NOT NULL,
  created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  PRIMARY KEY (id),
  UNIQUE KEY uq_chat_users_fresh_user_id (fresh_user_id),
  KEY ix_chat_users_email (email)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS chat_conversations (
  id CHAR(36) CHARACTER SET ascii COLLATE ascii_general_ci NOT NULL,
  user_id BIGINT UNSIGNED NOT NULL,
  title VARCHAR(180) NOT NULL DEFAULT 'Nový chat',
  scope_key CHAR(64) CHARACTER SET ascii COLLATE ascii_bin NOT NULL DEFAULT '',
  archived_at DATETIME NULL,
  persona_snapshot_json TEXT NULL,
  created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  PRIMARY KEY (id),
  KEY ix_chat_conversations_user_updated (user_id, updated_at),
  CONSTRAINT fk_chat_conversations_user FOREIGN KEY (user_id) REFERENCES chat_users(id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS chat_messages (
  id BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
  conversation_id CHAR(36) CHARACTER SET ascii COLLATE ascii_general_ci NOT NULL,
  role VARCHAR(12) NOT NULL,
  content LONGTEXT NOT NULL,
  metadata_json TEXT NULL,
  created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY (id),
  KEY ix_chat_messages_conversation_id (conversation_id, id),
  CONSTRAINT fk_chat_messages_conversation FOREIGN KEY (conversation_id) REFERENCES chat_conversations(id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- After first account registration, grant admin manually using the Fresh Crackers user ID:
-- UPDATE chat_users SET role='admin' WHERE fresh_user_id=123 AND is_active=1;
-- To find your own Chat ID: SELECT id, fresh_user_id, email, role FROM chat_users;

CREATE TABLE IF NOT EXISTS chat_personas (
 user_id BIGINT UNSIGNED NOT NULL,
 preset VARCHAR(24) NOT NULL,
 assistant_name VARCHAR(36) NOT NULL,
 avatar_key VARCHAR(24) NOT NULL,
 tone VARCHAR(800) NOT NULL,
 greeting VARCHAR(160) NOT NULL,
 mobile_quick_button TINYINT(1) NOT NULL DEFAULT 0,
 created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
 updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
 PRIMARY KEY(user_id),
 CONSTRAINT fk_chat_personas_user FOREIGN KEY(user_id) REFERENCES chat_users(id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS chat_persona_generation_limits (
 user_id BIGINT UNSIGNED NOT NULL,
 last_generated_at DATETIME NOT NULL,
 usage_day DATE NOT NULL,
 daily_count TINYINT UNSIGNED NOT NULL DEFAULT 0,
 PRIMARY KEY (user_id),
 CONSTRAINT fk_chat_persona_generation_user FOREIGN KEY(user_id) REFERENCES chat_users(id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- Fresh AI Chat 0.3.0, run on the EXISTING Chat database. No DELETE/TRUNCATE.
-- chat_users, chat_conversations, chat_messages and existing personas remain unchanged.
CREATE TABLE IF NOT EXISTS chat_memory (
  id BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
  user_id BIGINT UNSIGNED NOT NULL,
  conversation_id CHAR(36) CHARACTER SET ascii COLLATE ascii_general_ci NOT NULL,
  note_hash CHAR(64) CHARACTER SET ascii COLLATE ascii_general_ci NOT NULL,
  content TEXT NOT NULL,
  created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY(id),
  UNIQUE KEY uq_chat_memory_user_hash (user_id,note_hash),
  KEY ix_chat_memory_user_created (user_id,created_at),
  CONSTRAINT fk_chat_memory_owner FOREIGN KEY(user_id) REFERENCES chat_users(id) ON DELETE CASCADE,
  CONSTRAINT fk_chat_memory_conversation FOREIGN KEY(conversation_id) REFERENCES chat_conversations(id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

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

CREATE TABLE IF NOT EXISTS chat_attachments (
 id CHAR(36) CHARACTER SET ascii COLLATE ascii_bin NOT NULL,
 message_id BIGINT UNSIGNED NOT NULL,
 original_name VARCHAR(255) NOT NULL,
 mime_type VARCHAR(100) NOT NULL,
 size_bytes INT UNSIGNED NOT NULL,
 sha256 CHAR(64) CHARACTER SET ascii COLLATE ascii_bin NOT NULL,
 status VARCHAR(32) NOT NULL,
 extracted_text TEXT NULL,
 content MEDIUMBLOB NOT NULL,
 PRIMARY KEY(id),
 KEY ix_chat_attachments_message(message_id),
 CONSTRAINT fk_chat_attachment_message FOREIGN KEY(message_id) REFERENCES chat_messages(id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

-- Fresh Advisor: web operating accounts, metadata-only run ledger.
CREATE TABLE IF NOT EXISTS chat_advisor_sites (
    id CHAR(36) NOT NULL PRIMARY KEY,
    origin VARCHAR(190) NOT NULL UNIQUE,
    name VARCHAR(120) NOT NULL,
    installation_id CHAR(36) NULL UNIQUE,
    pair_hash CHAR(64) NULL,
    pair_expires DATETIME NULL,
    secret_hash CHAR(64) NULL,
    engine_hash CHAR(64) NULL,
    enabled TINYINT NOT NULL DEFAULT 0,
    guest_limit INT NOT NULL DEFAULT 5,
    member_limit INT NOT NULL DEFAULT 30,
    daily_limit INT NOT NULL DEFAULT 50,
    monthly_limit INT NOT NULL DEFAULT 500,
    max_cost_microusd INT NOT NULL DEFAULT 20000,
    created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    connected_at DATETIME NULL,
    last_seen DATETIME NULL
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE IF NOT EXISTS chat_advisor_runs (
    site_id CHAR(36) NOT NULL,
    request_id CHAR(36) NOT NULL,
    actor_hash CHAR(64) NOT NULL,
    actor_kind VARCHAR(10) NOT NULL,
    input_hash CHAR(64) NOT NULL,
    state VARCHAR(16) NOT NULL,
    run_id VARCHAR(80) NULL,
    reserved_microusd INT NOT NULL,
    cost_microusd INT NULL,
    input_tokens INT NULL,
    output_tokens INT NULL,
    charged_microcredits BIGINT NULL,
    created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    finished_at DATETIME NULL,
    PRIMARY KEY (site_id,request_id),
    KEY advisor_usage (site_id,created_at),
    KEY advisor_actor (site_id,actor_hash,created_at),
    CONSTRAINT advisor_site_fk FOREIGN KEY (site_id) REFERENCES chat_advisor_sites(id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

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

CREATE TABLE IF NOT EXISTS chat_search_config (
 id BIGINT UNSIGNED NOT NULL PRIMARY KEY,
 config_json LONGTEXT NOT NULL
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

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

CREATE TABLE IF NOT EXISTS chat_embed_hosts (
 app_code VARCHAR(32) CHARACTER SET ascii COLLATE ascii_bin NOT NULL PRIMARY KEY,
 origin VARCHAR(190) NOT NULL,
 name VARCHAR(36) NOT NULL,
 enabled TINYINT NOT NULL DEFAULT 0,
 pair_hash CHAR(64) NULL,
 pair_expires DATETIME NULL,
 secret_cipher TEXT NULL,
 engine_key_cipher TEXT NULL,
 connected_at DATETIME NULL
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE IF NOT EXISTS chat_diagnostic_events (
  source VARCHAR(24) NOT NULL,
  site_id VARCHAR(36) NOT NULL DEFAULT '',
  request_id CHAR(36) NOT NULL,
  job_id VARCHAR(36) NULL,
  payload_json TEXT NOT NULL,
  created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY (source,site_id,request_id),
  KEY ix_diagnostic_created (created_at),
  KEY ix_diagnostic_job (job_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE IF NOT EXISTS chat_tool_settings (
  scope_code VARCHAR(80) CHARACTER SET ascii COLLATE ascii_bin NOT NULL,
  tool_code VARCHAR(100) CHARACTER SET ascii COLLATE ascii_bin NOT NULL,
  enabled TINYINT(1) NOT NULL DEFAULT 1,
  updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  PRIMARY KEY(scope_code,tool_code)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE IF NOT EXISTS chat_news_sources (
  id BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
  name VARCHAR(160) NOT NULL,
  website VARCHAR(1800) NOT NULL,
  feed_url VARCHAR(1800) NOT NULL,
  feed_hash CHAR(64) NOT NULL,
  language VARCHAR(8) NOT NULL DEFAULT 'cs',
  country VARCHAR(80) NOT NULL DEFAULT 'CZ',
  region VARCHAR(160) NOT NULL DEFAULT '',
  category VARCHAR(80) NOT NULL DEFAULT 'Zpravodajství',
  contact_name VARCHAR(160) NOT NULL DEFAULT '',
  contact_email VARCHAR(254) NOT NULL DEFAULT '',
  status VARCHAR(16) NOT NULL DEFAULT 'pending',
  translate_titles TINYINT(1) NOT NULL DEFAULT 0,
  article_allowed TINYINT(1) NOT NULL DEFAULT 0,
  rights_note VARCHAR(1000) NOT NULL DEFAULT '',
  created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY (id),
  UNIQUE KEY uq_news_feed (feed_hash),
  KEY ix_news_status (status)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE IF NOT EXISTS chat_news_preferences (
  user_id BIGINT UNSIGNED NOT NULL,
  preferences_json TEXT NOT NULL,
  PRIMARY KEY (user_id),
  CONSTRAINT fk_news_preferences_user FOREIGN KEY (user_id) REFERENCES chat_users(id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE IF NOT EXISTS chat_news_favorites (
  user_id BIGINT UNSIGNED NOT NULL,
  media_key VARCHAR(253) CHARACTER SET ascii COLLATE ascii_bin NOT NULL,
  PRIMARY KEY (user_id, media_key),
  CONSTRAINT fk_news_favorites_user FOREIGN KEY (user_id) REFERENCES chat_users(id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE IF NOT EXISTS chat_news_bookmarks (
  user_id BIGINT UNSIGNED NOT NULL,
  url_hash CHAR(64) NOT NULL,
  url VARCHAR(1800) NOT NULL,
  source_name VARCHAR(160) NOT NULL DEFAULT '',
  created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY (user_id, url_hash),
  CONSTRAINT fk_news_bookmarks_user FOREIGN KEY (user_id) REFERENCES chat_users(id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE IF NOT EXISTS chat_news_clicks (
  source_id BIGINT UNSIGNED NOT NULL,
  day DATE NOT NULL,
  clicks BIGINT UNSIGNED NOT NULL DEFAULT 0,
  PRIMARY KEY (source_id, day),
  CONSTRAINT fk_news_click_source FOREIGN KEY (source_id) REFERENCES chat_news_sources(id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;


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

CREATE TABLE IF NOT EXISTS chat_session_policy (
  id TINYINT UNSIGNED NOT NULL PRIMARY KEY,
  lifetime_days INT UNSIGNED NOT NULL DEFAULT 30,
  updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;
