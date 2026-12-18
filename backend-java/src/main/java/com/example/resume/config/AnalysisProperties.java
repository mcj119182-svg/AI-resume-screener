package com.example.resume.config;

import org.springframework.boot.context.properties.ConfigurationProperties;

@ConfigurationProperties(prefix = "app.analysis")
public record AnalysisProperties(
        boolean cacheEnabled,
        String cachePrefix,
        long cacheTtlSeconds,
        long jdCacheTtlSeconds,
        int dedupDays,
        int dedupScore,
        int maxResumeChars,
        int minResumeChars) {
}
