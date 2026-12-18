package com.example.resume.service;

import com.example.resume.config.AnalysisProperties;
import com.example.resume.config.RateLimitProperties;
import com.example.resume.mapper.AnalysisTaskMapper;
import java.time.Instant;
import java.time.LocalDateTime;
import java.util.List;
import java.util.UUID;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.dao.DataAccessException;
import org.springframework.data.redis.core.StringRedisTemplate;
import org.springframework.data.redis.core.script.DefaultRedisScript;
import org.springframework.stereotype.Service;

@Service
public class RateLimiterService {
    private static final Logger log = LoggerFactory.getLogger(RateLimiterService.class);
    private static final String LUA = """
            redis.call('ZREMRANGEBYSCORE', KEYS[1], '-inf', ARGV[1])
            local count = redis.call('ZCARD', KEYS[1])
            if count >= tonumber(ARGV[3]) then
              return {0, count, 0}
            end
            redis.call('ZADD', KEYS[1], ARGV[2], ARGV[4])
            redis.call('PEXPIRE', KEYS[1], ARGV[5])
            return {1, count + 1, tonumber(ARGV[3]) - count - 1}
            """;
    private final StringRedisTemplate redis;
    private final AnalysisTaskMapper taskMapper;
    private final RateLimitProperties properties;
    private final AnalysisProperties analysisProperties;

    public RateLimiterService(StringRedisTemplate redis, AnalysisTaskMapper taskMapper,
                              RateLimitProperties properties, AnalysisProperties analysisProperties) {
        this.redis = redis;
        this.taskMapper = taskMapper;
        this.properties = properties;
        this.analysisProperties = analysisProperties;
    }

    public Decision acquire(String name, Long jobId) {
        String nameHash = JobService.hash(name.toLowerCase()).substring(0, 32);
        String key = analysisProperties.cachePrefix() + ":java:rate:candidate_job:" + nameHash + ":" + jobId;
        String member = UUID.randomUUID().toString();
        if ("redis".equalsIgnoreCase(properties.backend())) {
            try {
                long now = Instant.now().toEpochMilli();
                long window = properties.windowMinutes() * 60_000L;
                DefaultRedisScript<List> script = new DefaultRedisScript<>(LUA, List.class);
                @SuppressWarnings("unchecked")
                List<Long> result = (List<Long>) redis.execute(script, List.of(key),
                        String.valueOf(now - window), String.valueOf(now),
                        String.valueOf(properties.maxAnalyses()), member, String.valueOf(window));
                if (result == null || result.size() < 3) {
                    throw new IllegalStateException("Redis 限流脚本返回格式异常");
                }
                return new Decision(result.get(0) == 1, result.get(1).intValue(), result.get(2).intValue(),
                        "redis", false, key, member);
            } catch (DataAccessException | IllegalStateException exception) {
                log.warn("Redis 限流不可用，按配置降级：{}", exception.getMessage());
                if ("open".equalsIgnoreCase(properties.onRedisError())) {
                    return new Decision(true, 0, properties.maxAnalyses(), "open", true, key, member);
                }
            }
        }
        long count = taskMapper.countRecent(name, jobId, LocalDateTime.now().minusMinutes(properties.windowMinutes()));
        boolean allowed = count <= properties.maxAnalyses();
        return new Decision(allowed, (int) count,
                Math.max(0, properties.maxAnalyses() - (int) count), "db", true, key, member);
    }

    public void release(Decision decision) {
        if (decision == null || !"redis".equals(decision.backend()) || !decision.allowed()) {
            return;
        }
        try {
            redis.opsForZSet().remove(decision.key(), decision.member());
        } catch (DataAccessException exception) {
            log.warn("释放 Redis 限流名额失败，名额将随窗口自动过期");
        }
    }

    public record Decision(boolean allowed, int count, int remaining, String backend,
                           boolean degraded, String key, String member) {}
}
