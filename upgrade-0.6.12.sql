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
