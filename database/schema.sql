-- 全量结构参考（与 Flyway V1 + V2 最终结果一致）。
-- 推荐直接启动 Java 后端，由 Flyway 执行 database/migrations 下迁移；不要和 Flyway 混用初始化。
CREATE DATABASE IF NOT EXISTS recruit_db DEFAULT CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
USE recruit_db;

CREATE TABLE IF NOT EXISTS job_descriptions (
    id BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
    title VARCHAR(100) NOT NULL,
    content TEXT NOT NULL,
    version INT NOT NULL DEFAULT 1,
    is_active TINYINT(1) NOT NULL DEFAULT 1,
    jd_hash CHAR(64) DEFAULT NULL,
    created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
    updated_at DATETIME DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    PRIMARY KEY (id),
    KEY idx_active (is_active),
    KEY idx_job_hash (jd_hash)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci COMMENT='岗位 JD 当前版本';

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

CREATE TABLE IF NOT EXISTS candidates (
    id BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
    task_id CHAR(36) DEFAULT NULL,
    name VARCHAR(50) NOT NULL,
    skills VARCHAR(1000) DEFAULT NULL,
    match_score INT NOT NULL,
    ai_review VARCHAR(2000) DEFAULT NULL,
    match_reasons TEXT DEFAULT NULL,
    risk_items TEXT DEFAULT NULL,
    resume_file_path VARCHAR(200) DEFAULT NULL,
    resume_hash CHAR(64) DEFAULT NULL,
    job_id BIGINT UNSIGNED DEFAULT NULL,
    job_version INT DEFAULT NULL,
    jd_version_id BIGINT UNSIGNED DEFAULT NULL,
    job_title_snapshot VARCHAR(100) DEFAULT NULL,
    jd_hash CHAR(64) DEFAULT NULL,
    status VARCHAR(20) NOT NULL DEFAULT 'SUCCESS',
    archived TINYINT(1) NOT NULL DEFAULT 0,
    create_time DATETIME DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (id),
    KEY idx_score (match_score),
    KEY idx_name_time (name, create_time),
    KEY idx_name_hash (name, resume_hash),
    KEY idx_candidate_job_hash (job_id, jd_hash, resume_hash, create_time),
    KEY idx_candidate_task (task_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci COMMENT='AI 简历筛选结果';

CREATE TABLE IF NOT EXISTS rejected_logs (
    id BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
    task_id CHAR(36) DEFAULT NULL,
    name VARCHAR(50) DEFAULT NULL,
    reason VARCHAR(255) NOT NULL,
    resume_hash CHAR(64) DEFAULT NULL,
    raw_score INT DEFAULT NULL,
    job_id BIGINT UNSIGNED DEFAULT NULL,
    job_version INT DEFAULT NULL,
    jd_hash CHAR(64) DEFAULT NULL,
    create_time DATETIME DEFAULT CURRENT_TIMESTAMP,
    similarity DECIMAL(5,4) DEFAULT NULL,
    matched_hash CHAR(64) DEFAULT NULL,
    PRIMARY KEY (id),
    KEY idx_name_time (name, create_time),
    KEY idx_hash (resume_hash),
    KEY idx_matched_hash (matched_hash),
    KEY idx_rejected_task (task_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci COMMENT='拒绝、跳过和失败记录';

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
    candidate_id BIGINT UNSIGNED DEFAULT NULL,
    error_message VARCHAR(500) DEFAULT NULL,
    cache_hit TINYINT(1) NOT NULL DEFAULT 0,
    duplicate TINYINT(1) NOT NULL DEFAULT 0,
    created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    started_at DATETIME DEFAULT NULL,
    completed_at DATETIME DEFAULT NULL,
    PRIMARY KEY (id),
    UNIQUE KEY uk_task_id (task_id),
    KEY idx_task_job_time (job_id, created_at),
    KEY idx_task_status_time (status, created_at),
    KEY idx_task_name_job_time (candidate_name, job_id, created_at)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci COMMENT='简历分析任务生命周期';

INSERT INTO job_descriptions (id, title, content, version, is_active, jd_hash)
SELECT 1, '默认岗位', '熟悉 Python、MySQL，有 AI 项目经验优先。', 1, 1, SHA2('熟悉 Python、MySQL，有 AI 项目经验优先。', 256)
WHERE NOT EXISTS (SELECT 1 FROM job_descriptions WHERE id = 1);

INSERT INTO job_description_versions (job_id, version, title, content, jd_hash)
SELECT id, version, title, content, jd_hash FROM job_descriptions
WHERE NOT EXISTS (SELECT 1 FROM job_description_versions v WHERE v.job_id = job_descriptions.id AND v.version = job_descriptions.version);
