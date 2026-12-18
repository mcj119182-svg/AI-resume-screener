package com.example.resume.service;

import com.example.resume.config.AnalysisProperties;
import com.example.resume.config.AiProperties;
import com.example.resume.dto.AiDtos;
import com.fasterxml.jackson.databind.ObjectMapper;
import java.time.Duration;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.data.redis.core.StringRedisTemplate;
import org.springframework.stereotype.Service;

@Service
public class AnalysisCacheService {
    private static final Logger log = LoggerFactory.getLogger(AnalysisCacheService.class);
    private final StringRedisTemplate redis;
    private final ObjectMapper objectMapper;
    private final AnalysisProperties properties;
    private final AiProperties aiProperties;

    public AnalysisCacheService(StringRedisTemplate redis, ObjectMapper objectMapper,
                                AnalysisProperties properties, AiProperties aiProperties) {
        this.redis = redis;
        this.objectMapper = objectMapper;
        this.properties = properties;
        this.aiProperties = aiProperties;
    }

    public CachedAnalysis get(String resumeHash, Long jobId, String jdHash) {
        if (!properties.cacheEnabled()) {
            return null;
        }
        try {
            String json = redis.opsForValue().get(key(resumeHash, jobId, jdHash));
            return json == null ? null : objectMapper.readValue(json, CachedAnalysis.class);
        } catch (Exception exception) {
            log.warn("读取分析缓存失败，将回源 AI 服务：{}", exception.getMessage());
            return null;
        }
    }

    public void put(String resumeHash, Long jobId, String jdHash, Long candidateId, AiDtos.Response response) {
        if (!properties.cacheEnabled()) {
            return;
        }
        try {
            String json = objectMapper.writeValueAsString(new CachedAnalysis(candidateId, response));
            redis.opsForValue().set(key(resumeHash, jobId, jdHash), json,
                    Duration.ofSeconds(properties.cacheTtlSeconds()));
        } catch (Exception exception) {
            log.warn("写入分析缓存失败，不影响业务结果：{}", exception.getMessage());
        }
    }

    public String key(String resumeHash, Long jobId, String jdHash) {
        return String.join(":", properties.cachePrefix(), "java", "analysis", "v2", resumeHash,
                String.valueOf(jobId), jdHash, aiProperties.model(), aiProperties.promptVersion());
    }

    public record CachedAnalysis(Long candidateId, AiDtos.Response response) {}
}
