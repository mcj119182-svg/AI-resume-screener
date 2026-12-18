package com.example.resume.entity;

import com.baomidou.mybatisplus.annotation.IdType;
import com.baomidou.mybatisplus.annotation.TableId;
import com.baomidou.mybatisplus.annotation.TableName;
import java.time.LocalDateTime;
import lombok.Data;

@Data
@TableName("job_description_versions")
public class JobDescriptionVersion {
    @TableId(type = IdType.AUTO)
    private Long id;
    private Long jobId;
    private Integer version;
    private String title;
    private String content;
    private String jdHash;
    private LocalDateTime createdAt;
}
