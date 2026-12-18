package com.example.resume.entity;

import com.baomidou.mybatisplus.annotation.IdType;
import com.baomidou.mybatisplus.annotation.TableId;
import com.baomidou.mybatisplus.annotation.TableName;
import java.time.LocalDateTime;
import lombok.Data;

@Data
@TableName("job_descriptions")
public class JobDescription {
    @TableId(type = IdType.AUTO)
    private Long id;
    private String title;
    private String content;
    private Integer version;
    private Boolean isActive;
    private String jdHash;
    private LocalDateTime createdAt;
    private LocalDateTime updatedAt;
}
