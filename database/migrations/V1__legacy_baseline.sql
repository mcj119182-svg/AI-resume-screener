CREATE TABLE IF NOT EXISTS candidates (
    id BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
    name VARCHAR(50) NOT NULL,
    skills VARCHAR(200) DEFAULT NULL,
    match_score INT NOT NULL,
    ai_review VARCHAR(500) DEFAULT NULL,
    resume_file_path VARCHAR(200) DEFAULT NULL,
    resume_hash CHAR(64) DEFAULT NULL,
    create_time DATETIME DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (id),
    KEY idx_score (match_score),
    KEY idx_name_time (name, create_time),
    KEY idx_name_hash (name, resume_hash)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci COMMENT='AI 简历筛选结果';

CREATE TABLE IF NOT EXISTS rejected_logs (
    id BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
    name VARCHAR(50) DEFAULT NULL,
    reason VARCHAR(255) NOT NULL,
    resume_hash CHAR(64) DEFAULT NULL,
    raw_score INT DEFAULT NULL,
    create_time DATETIME DEFAULT CURRENT_TIMESTAMP,
    similarity DECIMAL(5,4) DEFAULT NULL,
    matched_hash CHAR(64) DEFAULT NULL,
    PRIMARY KEY (id),
    KEY idx_name_time (name, create_time),
    KEY idx_hash (resume_hash),
    KEY idx_matched_hash (matched_hash)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci COMMENT='被拒绝或跳过的请求';

CREATE TABLE IF NOT EXISTS job_descriptions (
    id BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
    title VARCHAR(100) NOT NULL,
    content TEXT NOT NULL,
    version INT NOT NULL DEFAULT 1,
    is_active TINYINT(1) NOT NULL DEFAULT 1,
    updated_at DATETIME DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    PRIMARY KEY (id),
    KEY idx_active (is_active)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci COMMENT='岗位 JD';

INSERT INTO job_descriptions (id, title, content, version, is_active)
SELECT 1, '默认岗位', '熟悉 Python、MySQL，有 AI 项目经验优先。', 1, 1
WHERE NOT EXISTS (SELECT 1 FROM job_descriptions WHERE id = 1);
