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
