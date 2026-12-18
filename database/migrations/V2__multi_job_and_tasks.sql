-- 对旧库执行增量升级；所有新关联允许历史数据为 NULL，绝不猜测回填。
DROP PROCEDURE IF EXISTS migrate_add_column;
DELIMITER $$
CREATE PROCEDURE migrate_add_column(
    IN p_table VARCHAR(64), IN p_column VARCHAR(64), IN p_definition TEXT
)
BEGIN
    IF NOT EXISTS (
        SELECT 1 FROM information_schema.COLUMNS
        WHERE TABLE_SCHEMA = DATABASE() AND TABLE_NAME = p_table AND COLUMN_NAME = p_column
    ) THEN
        SET @ddl = CONCAT('ALTER TABLE `', p_table, '` ADD COLUMN `', p_column, '` ', p_definition);
        PREPARE stmt FROM @ddl;
        EXECUTE stmt;
        DEALLOCATE PREPARE stmt;
    END IF;
END$$
DELIMITER ;

CALL migrate_add_column('job_descriptions', 'created_at', 'DATETIME DEFAULT CURRENT_TIMESTAMP');
CALL migrate_add_column('job_descriptions', 'jd_hash', 'CHAR(64) NULL');
CALL migrate_add_column('candidates', 'task_id', 'CHAR(36) NULL');
CALL migrate_add_column('candidates', 'job_id', 'BIGINT UNSIGNED NULL');
CALL migrate_add_column('candidates', 'job_version', 'INT NULL');
CALL migrate_add_column('candidates', 'jd_version_id', 'BIGINT UNSIGNED NULL');
CALL migrate_add_column('candidates', 'job_title_snapshot', 'VARCHAR(100) NULL');
CALL migrate_add_column('candidates', 'jd_hash', 'CHAR(64) NULL');
CALL migrate_add_column('candidates', 'match_reasons', 'TEXT NULL');
CALL migrate_add_column('candidates', 'risk_items', 'TEXT NULL');
CALL migrate_add_column('candidates', 'status', "VARCHAR(20) NOT NULL DEFAULT 'SUCCESS'");
CALL migrate_add_column('candidates', 'archived', 'TINYINT(1) NOT NULL DEFAULT 0');
CALL migrate_add_column('candidates', 'create_time', 'DATETIME DEFAULT CURRENT_TIMESTAMP');
CALL migrate_add_column('candidates', 'resume_hash', 'CHAR(64) NULL');
CALL migrate_add_column('rejected_logs', 'task_id', 'CHAR(36) NULL');
CALL migrate_add_column('rejected_logs', 'job_id', 'BIGINT UNSIGNED NULL');
CALL migrate_add_column('rejected_logs', 'job_version', 'INT NULL');
CALL migrate_add_column('rejected_logs', 'jd_hash', 'CHAR(64) NULL');
CALL migrate_add_column('rejected_logs', 'similarity', 'DECIMAL(5,4) NULL');
CALL migrate_add_column('rejected_logs', 'matched_hash', 'CHAR(64) NULL');
CALL migrate_add_column('rejected_logs', 'create_time', 'DATETIME DEFAULT CURRENT_TIMESTAMP');
DROP PROCEDURE IF EXISTS migrate_add_column;

ALTER TABLE candidates MODIFY COLUMN skills VARCHAR(1000) NULL;
ALTER TABLE candidates MODIFY COLUMN ai_review VARCHAR(2000) NULL;

CREATE TABLE IF NOT EXISTS job_description_versions (
    id BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
    job_id BIGINT UNSIGNED NOT NULL,
    version INT NOT NULL,
    title VARCHAR(100) NOT NULL,
    content TEXT NOT NULL,
    jd_hash CHAR(64) NOT NULL,
    created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (id),
    UNIQUE KEY uk_job_version (job_id, version),
    KEY idx_job_created (job_id, created_at)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci COMMENT='不可变的岗位 JD 历史版本';

CREATE TABLE IF NOT EXISTS analysis_tasks (
    id BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
    task_id CHAR(36) NOT NULL,
    candidate_name VARCHAR(50) DEFAULT NULL,
    resume_hash CHAR(64) NOT NULL,
    job_id BIGINT UNSIGNED NOT NULL,
    job_version INT NOT NULL,
    job_title_snapshot VARCHAR(100) NOT NULL,
    jd_hash CHAR(64) NOT NULL,
    status VARCHAR(20) NOT NULL DEFAULT 'PENDING',
    candidate_id BIGINT UNSIGNED NULL,
    error_message VARCHAR(500) DEFAULT NULL,
    cache_hit TINYINT(1) NOT NULL DEFAULT 0,
    duplicate TINYINT(1) NOT NULL DEFAULT 0,
    created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    started_at DATETIME NULL,
    completed_at DATETIME NULL,
    PRIMARY KEY (id),
    UNIQUE KEY uk_task_id (task_id),
    KEY idx_task_job_time (job_id, created_at),
    KEY idx_task_status_time (status, created_at),
    KEY idx_task_name_job_time (candidate_name, job_id, created_at)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci COMMENT='简历分析任务生命周期';

UPDATE job_descriptions SET jd_hash = SHA2(content, 256) WHERE jd_hash IS NULL OR jd_hash = '';
INSERT INTO job_description_versions (job_id, version, title, content, jd_hash)
SELECT id, version, title, content, SHA2(content, 256) FROM job_descriptions
WHERE NOT EXISTS (
    SELECT 1 FROM job_description_versions v WHERE v.job_id = job_descriptions.id AND v.version = job_descriptions.version
);

CREATE INDEX idx_candidate_job_hash ON candidates (job_id, jd_hash, resume_hash, create_time);
CREATE INDEX idx_candidate_task ON candidates (task_id);
CREATE INDEX idx_rejected_task ON rejected_logs (task_id);
CREATE INDEX idx_job_hash ON job_descriptions (jd_hash);
