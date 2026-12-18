package com.example.resume;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertFalse;
import static org.junit.jupiter.api.Assertions.assertTrue;
import static org.mockito.ArgumentMatchers.any;
import static org.mockito.ArgumentMatchers.anyList;
import static org.mockito.ArgumentMatchers.eq;
import static org.mockito.Mockito.mock;
import static org.mockito.Mockito.verify;
import static org.mockito.Mockito.when;

import com.baomidou.mybatisplus.extension.plugins.pagination.Page;
import com.example.resume.config.AnalysisProperties;
import com.example.resume.config.RateLimitProperties;
import com.example.resume.entity.Candidate;
import com.example.resume.mapper.AnalysisTaskMapper;
import com.example.resume.mapper.CandidateMapper;
import com.example.resume.service.CandidateService;
import com.example.resume.service.JobService;
import com.example.resume.service.RateLimiterService;
import java.nio.charset.StandardCharsets;
import java.util.List;
import org.junit.jupiter.api.Test;
import org.springframework.data.redis.RedisConnectionFailureException;
import org.springframework.data.redis.core.StringRedisTemplate;
import org.springframework.data.redis.core.ZSetOperations;
import org.springframework.data.redis.core.script.RedisScript;

class RateLimiterAndCsvTest {
    private final AnalysisProperties analysis = new AnalysisProperties(false, "scr", 60, 60, 3, 80, 8000, 20);

    @Test
    void redisSuccessUsesAtomicScriptAndReleasesSlot() {
        StringRedisTemplate redis = mock(StringRedisTemplate.class);
        AnalysisTaskMapper taskMapper = mock(AnalysisTaskMapper.class);
        @SuppressWarnings("unchecked")
        ZSetOperations<String, String> zset = mock(ZSetOperations.class);
        when(redis.opsForZSet()).thenReturn(zset);
        when(redis.execute(any(RedisScript.class), anyList(), any(Object[].class)))
                .thenReturn(List.of(1L, 1L, 1L));
        RateLimiterService service = new RateLimiterService(redis, taskMapper,
                new RateLimitProperties(60, 2, "redis", "db"), analysis);
        RateLimiterService.Decision decision = service.acquire("张三", 7L);
        assertTrue(decision.allowed());
        assertEquals("redis", decision.backend());
        assertEquals(1, decision.remaining());
        assertTrue(decision.key().contains("candidate_job") && decision.key().endsWith(":7"));
        service.release(decision);
        verify(zset).remove(eq(decision.key()), eq(decision.member()));
    }

    @Test
    void redisFailureFallsBackToDatabaseWindow() {
        StringRedisTemplate redis = mock(StringRedisTemplate.class);
        AnalysisTaskMapper taskMapper = mock(AnalysisTaskMapper.class);
        when(redis.execute(any(RedisScript.class), anyList(), any(Object[].class)))
                .thenThrow(new RedisConnectionFailureException("Redis 不可用"));
        when(taskMapper.countRecent(eq("张三"), eq(7L), any())).thenReturn(3L);
        RateLimiterService service = new RateLimiterService(redis, taskMapper,
                new RateLimitProperties(60, 2, "redis", "db"), analysis);
        RateLimiterService.Decision decision = service.acquire("张三", 7L);
        assertFalse(decision.allowed());
        assertEquals("db", decision.backend());
        assertTrue(decision.degraded());
    }

    @Test
    void csvExportPreventsFormulaInjectionAndHasNoBom() {
        CandidateMapper mapper = mock(CandidateMapper.class);
        JobService jobService = mock(JobService.class);
        Candidate candidate = new Candidate();
        candidate.setId(1L); candidate.setName("=SUM(1,2)"); candidate.setJobTitleSnapshot("Python 工程师");
        candidate.setJobVersion(2); candidate.setSkills("Python,Redis"); candidate.setMatchScore(88);
        candidate.setAiReview("含逗号, 引号\"与\n换行"); candidate.setCreateTime(java.time.LocalDateTime.of(2026, 12, 18, 10, 0));
        Page<Candidate> page = new Page<>(1, 100);
        page.setRecords(List.of(candidate)); page.setTotal(1);
        @SuppressWarnings("unchecked")
        Page<Candidate> anyPage = any(Page.class);
        when(mapper.selectPage(anyPage, any())).thenReturn(page);
        CandidateService service = new CandidateService(mapper, jobService);
        byte[] bytes = service.exportCsv(null, null, null, null, null, null, null, null, "createTime", "desc");
        assertFalse(bytes.length >= 3 && bytes[0] == (byte) 0xEF && bytes[1] == (byte) 0xBB && bytes[2] == (byte) 0xBF);
        String csv = new String(bytes, StandardCharsets.UTF_8);
        assertTrue(csv.contains("\"'=SUM(1,2)\""));
        assertTrue(csv.contains("\"含逗号, 引号\"\"与 换行\""));
        assertTrue(csv.startsWith("\"ID\",\"姓名\",\"岗位\",\"JD版本\""));
    }
}
