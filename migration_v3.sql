-- ============================================================
-- v3 增量迁移：语义查重审计字段 + 岗位 JD 表
-- 适用：已经执行过 schema.sql / migration_v2.sql 的旧库
--
-- 用法：
--   mysql -u root -p recruit_db < migration_v3.sql
--
-- 脚本本身幂等：列/索引存在时跳过。
-- 也可以直接运行 python ai_screener.py --migrate（应用内同样幂等）。
-- ============================================================

USE recruit_db;

DROP PROCEDURE IF EXISTS add_column_if_not_exists;
DELIMITER //
CREATE PROCEDURE add_column_if_not_exists(
    IN p_table VARCHAR(64),
    IN p_column VARCHAR(64),
    IN p_definition VARCHAR(500)
)
BEGIN
    IF NOT EXISTS (
        SELECT 1 FROM information_schema.columns
        WHERE table_schema = DATABASE()
          AND table_name = p_table
          AND column_name = p_column
    ) THEN
        SET @ddl = CONCAT('ALTER TABLE `', p_table, '` ADD COLUMN `', p_column, '` ', p_definition);
        PREPARE stmt FROM @ddl;
        EXECUTE stmt;
        DEALLOCATE PREPARE stmt;
    END IF;
END //
DELIMITER ;

CALL add_column_if_not_exists('rejected_logs', 'similarity',
    'DECIMAL(5,4) DEFAULT NULL COMMENT ''语义相似度 0-1''');
CALL add_column_if_not_exists('rejected_logs', 'matched_hash',
    'CHAR(64) DEFAULT NULL COMMENT ''命中的历史简历指纹''');

DROP PROCEDURE IF EXISTS add_index_if_not_exists;
DELIMITER //
CREATE PROCEDURE add_index_if_not_exists(
    IN p_table VARCHAR(64),
    IN p_index VARCHAR(64),
    IN p_columns VARCHAR(255)
)
BEGIN
    IF NOT EXISTS (
        SELECT 1 FROM information_schema.statistics
        WHERE table_schema = DATABASE()
          AND table_name = p_table
          AND index_name = p_index
    ) THEN
        SET @ddl = CONCAT('CREATE INDEX `', p_index, '` ON `', p_table, '` (', p_columns, ')');
        PREPARE stmt FROM @ddl;
        EXECUTE stmt;
        DEALLOCATE PREPARE stmt;
    END IF;
END //
DELIMITER ;

CALL add_index_if_not_exists('rejected_logs', 'idx_matched_hash', '`matched_hash`');

DROP PROCEDURE IF EXISTS add_column_if_not_exists;
DROP PROCEDURE IF EXISTS add_index_if_not_exists;

CREATE TABLE IF NOT EXISTS job_descriptions (
    id          BIGINT UNSIGNED NOT NULL AUTO_INCREMENT COMMENT '岗位 ID',
    title       VARCHAR(100)    NOT NULL             COMMENT '岗位名称',
    content     TEXT            NOT NULL             COMMENT '岗位 JD 原文',
    version     INT             NOT NULL DEFAULT 1   COMMENT '版本号，更新时递增',
    is_active   TINYINT(1)      NOT NULL DEFAULT 1   COMMENT '是否启用',
    updated_at  DATETIME        DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    PRIMARY KEY (id),
    KEY idx_active (is_active)
) ENGINE = InnoDB
  DEFAULT CHARSET = utf8mb4
  COLLATE = utf8mb4_unicode_ci
  COMMENT = '岗位 JD';

INSERT INTO job_descriptions (id, title, content, version, is_active)
SELECT 1, '默认岗位', '熟悉Python、MySQL，有AI项目经验优先。', 1, 1
WHERE NOT EXISTS (SELECT 1 FROM job_descriptions WHERE id = 1);
