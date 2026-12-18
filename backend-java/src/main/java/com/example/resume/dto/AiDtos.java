package com.example.resume.dto;

import com.fasterxml.jackson.annotation.JsonIgnoreProperties;
import jakarta.validation.constraints.Max;
import jakarta.validation.constraints.Min;
import jakarta.validation.constraints.NotBlank;
import jakarta.validation.constraints.NotNull;
import jakarta.validation.constraints.Size;
import java.util.List;

public final class AiDtos {
    private AiDtos() {}

    public record Request(
            @NotBlank String resumeText,
            @NotBlank String jdContent,
            @NotNull Long jobId,
            @NotNull Integer jobVersion,
            @NotBlank String jdHash,
            @NotBlank String requestId,
            @NotBlank String resumeHash,
            String candidateName) {}

    @JsonIgnoreProperties(ignoreUnknown = true)
    public record Response(
            String status,
            String name,
            List<@Size(max = 50) String> skills,
            @Min(0) @Max(100) Integer matchScore,
            @Size(max = 2000) String aiReview,
            List<@Size(max = 500) String> matchReasons,
            List<@Size(max = 500) String> riskItems,
            Boolean semanticDuplicate,
            Double similarity,
            String matchedHash,
            String rejectionReason) {
        public boolean isSuccessful() {
            return "SUCCESS".equals(status) && matchScore != null && name != null && !name.isBlank();
        }
    }
}
