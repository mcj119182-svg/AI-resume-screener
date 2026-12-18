package com.example.resume.entity;

import com.baomidou.mybatisplus.annotation.IdType;
import com.baomidou.mybatisplus.annotation.TableId;
import com.baomidou.mybatisplus.annotation.TableName;
import java.time.LocalDateTime;
import lombok.Data;

@Data
@TableName("analysis_tasks")
public class AnalysisTask {
    @TableId(type = IdType.AUTO)
    private Long id;
    private String taskId;
    private String candidateName;
    private String resumeHash;
    private Long jobId;
    private Integer jobVersion;
    private String jobTitleSnapshot;
    private String jdHash;
    private String status;
    private Long candidateId;
    private String errorMessage;
    private Boolean cacheHit;
    private Boolean duplicate;
    private LocalDateTime createdAt;
    private LocalDateTime startedAt;
    private LocalDateTime completedAt;
}
