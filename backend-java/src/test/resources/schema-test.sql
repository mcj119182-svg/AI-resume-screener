DROP TABLE IF EXISTS candidates;
DROP TABLE IF EXISTS rejected_logs;
DROP TABLE IF EXISTS job_descriptions;
DROP TABLE IF EXISTS job_description_versions;
DROP TABLE IF EXISTS analysis_tasks;

CREATE TABLE job_descriptions (
    id BIGINT AUTO_INCREMENT PRIMARY KEY,
    title VARCHAR(100) NOT NULL,
    content TEXT NOT NULL,
    version INT NOT NULL DEFAULT 1,
    is_active TINYINT(1) NOT NULL DEFAULT 1,
    jd_hash VARCHAR(64),
    created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
    updated_at DATETIME DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE job_description_versions (
    id BIGINT AUTO_INCREMENT PRIMARY KEY,
    job_id BIGINT NOT NULL,
    version INT NOT NULL,
    title VARCHAR(100) NOT NULL,
    content TEXT NOT NULL,
    jd_hash VARCHAR(64) NOT NULL,
    created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    UNIQUE (job_id, version)
);
CREATE TABLE candidates (
    id BIGINT AUTO_INCREMENT PRIMARY KEY,
    task_id VARCHAR(36),
    name VARCHAR(50) NOT NULL,
    skills VARCHAR(1000),
    match_score INT NOT NULL,
    ai_review VARCHAR(2000),
    match_reasons TEXT,
    risk_items TEXT,
    resume_file_path VARCHAR(200),
    resume_hash VARCHAR(64),
    job_id BIGINT,
    job_version INT,
    jd_version_id BIGINT,
    job_title_snapshot VARCHAR(100),
    jd_hash VARCHAR(64),
    status VARCHAR(20) NOT NULL DEFAULT 'SUCCESS',
    archived TINYINT(1) NOT NULL DEFAULT 0,
    create_time DATETIME DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE rejected_logs (
    id BIGINT AUTO_INCREMENT PRIMARY KEY,
    task_id VARCHAR(36),
    name VARCHAR(50),
    reason VARCHAR(255) NOT NULL,
    resume_hash VARCHAR(64),
    raw_score INT,
    job_id BIGINT,
    job_version INT,
    jd_hash VARCHAR(64),
    similarity DECIMAL(5,4),
    matched_hash VARCHAR(64),
    create_time DATETIME DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE analysis_tasks (
    id BIGINT AUTO_INCREMENT PRIMARY KEY,
    task_id VARCHAR(36) NOT NULL UNIQUE,
    candidate_name VARCHAR(50),
    resume_hash VARCHAR(64) NOT NULL,
    job_id BIGINT NOT NULL,
    job_version INT NOT NULL,
    job_title_snapshot VARCHAR(100) NOT NULL,
    jd_hash VARCHAR(64) NOT NULL,
    status VARCHAR(20) NOT NULL DEFAULT 'PENDING',
    candidate_id BIGINT,
    error_message VARCHAR(500),
    cache_hit TINYINT(1) NOT NULL DEFAULT 0,
    duplicate TINYINT(1) NOT NULL DEFAULT 0,
    created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    started_at DATETIME,
    completed_at DATETIME
);
