package com.example.resume.dto;

import jakarta.validation.constraints.NotBlank;
import jakarta.validation.constraints.NotNull;
import jakarta.validation.constraints.Size;

public final class ResumeRequests {
    private ResumeRequests() {}

    public record Screen(
            @NotBlank(message = "简历内容不能为空") String resumeText,
            @NotNull(message = "必须选择岗位") Long jobId,
            @Size(max = 50) String candidateName,
            @Size(max = 180) String source) {}
}
