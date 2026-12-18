package com.example.resume.dto;

import com.example.resume.entity.AnalysisTask;
import java.util.List;
import java.util.Map;

public record DashboardStats(
        long totalScreenings,
        long successCount,
        long rejectedCount,
        double averageScore,
        List<Map<String, Object>> jobCounts,
        List<AnalysisTask> recentTasks) {
}
