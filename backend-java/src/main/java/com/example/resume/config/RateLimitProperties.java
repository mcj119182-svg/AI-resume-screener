package com.example.resume.config;

import org.springframework.boot.context.properties.ConfigurationProperties;

@ConfigurationProperties(prefix = "app.rate-limit")
public record RateLimitProperties(int windowMinutes, int maxAnalyses, String backend, String onRedisError) {
}
