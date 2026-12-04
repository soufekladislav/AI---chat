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
