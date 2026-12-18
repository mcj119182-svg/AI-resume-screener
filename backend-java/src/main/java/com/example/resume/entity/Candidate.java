package com.example.resume.entity;

import com.baomidou.mybatisplus.annotation.IdType;
import com.baomidou.mybatisplus.annotation.TableId;
import com.baomidou.mybatisplus.annotation.TableLogic;
import com.baomidou.mybatisplus.annotation.TableName;
import java.time.LocalDateTime;
import lombok.Data;

@Data
@TableName("candidates")
public class Candidate {
    @TableId(type = IdType.AUTO)
    private Long id;
    private String taskId;
    private String name;
    private String skills;
    private Integer matchScore;
    private String aiReview;
    private String matchReasons;
    private String riskItems;
    private String resumeFilePath;
    private String resumeHash;
    private Long jobId;
    private Integer jobVersion;
    private Long jdVersionId;
    private String jobTitleSnapshot;
    private String jdHash;
    private String status;
    @TableLogic
    private Boolean archived;
    private LocalDateTime createTime;
}
