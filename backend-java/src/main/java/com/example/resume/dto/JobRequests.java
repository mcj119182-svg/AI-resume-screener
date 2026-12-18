package com.example.resume.dto;

import jakarta.validation.constraints.NotBlank;
import jakarta.validation.constraints.NotNull;
import jakarta.validation.constraints.Size;

public final class JobRequests {
    private JobRequests() {}

    public record Create(
            @NotBlank(message = "岗位名称不能为空") @Size(max = 100) String title,
            @NotBlank(message = "JD 内容不能为空") @Size(max = 30000) String content) {}

    public record Update(
            @NotBlank(message = "岗位名称不能为空") @Size(max = 100) String title,
            @NotBlank(message = "JD 内容不能为空") @Size(max = 30000) String content) {}

    public record Status(@NotNull Boolean active) {}
}
