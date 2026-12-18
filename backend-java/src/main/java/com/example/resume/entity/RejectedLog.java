package com.example.resume.entity;

import com.baomidou.mybatisplus.annotation.IdType;
import com.baomidou.mybatisplus.annotation.TableId;
import com.baomidou.mybatisplus.annotation.TableName;
import java.math.BigDecimal;
import java.time.LocalDateTime;
import lombok.Data;

@Data
@TableName("rejected_logs")
public class RejectedLog {
    @TableId(type = IdType.AUTO)
    private Long id;
    private String taskId;
    private String name;
    private String reason;
    private String resumeHash;
    private Integer rawScore;
    private Long jobId;
    private Integer jobVersion;
    private String jdHash;
    private BigDecimal similarity;
    private String matchedHash;
    private LocalDateTime createTime;
}
