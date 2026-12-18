package com.example.resume.dto;

import com.example.resume.entity.Candidate;

public record ScreenResult(
        String taskId,
        String status,
        Candidate candidate,
        boolean cacheHit,
        boolean duplicate,
        boolean semanticDuplicate,
        String message) {
}
