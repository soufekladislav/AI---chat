-- Fresh Chat 0.4.2. Run after upgrade-0.4.1.sql. MariaDB, additive, repeatable.
ALTER TABLE chat_conversations ADD COLUMN IF NOT EXISTS archived_at DATETIME NULL;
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
