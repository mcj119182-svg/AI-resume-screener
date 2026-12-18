package com.example.resume.config;

import org.springframework.boot.context.properties.ConfigurationProperties;

@ConfigurationProperties(prefix = "app.ai")
public record AiProperties(
        String baseUrl,
        String internalToken,
        int connectTimeoutMs,
        int readTimeoutMs,
        String model,
        String promptVersion) {
}
