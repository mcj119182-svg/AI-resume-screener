package com.example.resume.service;

import com.baomidou.mybatisplus.core.conditions.query.LambdaQueryWrapper;
import com.baomidou.mybatisplus.extension.plugins.pagination.Page;
import com.example.resume.common.BusinessException;
import com.example.resume.common.PageResult;
import com.example.resume.config.AnalysisProperties;
import com.example.resume.dto.JobRequests;
import com.example.resume.entity.JobDescription;
import com.example.resume.entity.JobDescriptionVersion;
import com.example.resume.mapper.JobDescriptionMapper;
import com.example.resume.mapper.JobDescriptionVersionMapper;
import com.fasterxml.jackson.databind.ObjectMapper;
import java.nio.charset.StandardCharsets;
import java.security.MessageDigest;
import java.security.NoSuchAlgorithmException;
import java.time.Duration;
import java.time.LocalDateTime;
import java.util.HexFormat;
import java.util.List;
import org.springframework.data.redis.core.StringRedisTemplate;
import org.springframework.http.HttpStatus;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;

@Service
public class JobService {
    private final JobDescriptionMapper jobMapper;
    private final JobDescriptionVersionMapper versionMapper;
    private final StringRedisTemplate redis;
    private final ObjectMapper objectMapper;
    private final AnalysisProperties properties;

    public JobService(JobDescriptionMapper jobMapper, JobDescriptionVersionMapper versionMapper,
                      StringRedisTemplate redis, ObjectMapper objectMapper, AnalysisProperties properties) {
        this.jobMapper = jobMapper;
        this.versionMapper = versionMapper;
        this.redis = redis;
        this.objectMapper = objectMapper;
        this.properties = properties;
    }

    public PageResult<JobDescription> list(long page, long size, Boolean active, String keyword) {
        LambdaQueryWrapper<JobDescription> query = new LambdaQueryWrapper<JobDescription>()
                .eq(active != null, JobDescription::getIsActive, active)
                .like(keyword != null && !keyword.isBlank(), JobDescription::getTitle,
                        keyword == null ? "" : keyword.trim())
                .orderByDesc(JobDescription::getUpdatedAt).orderByDesc(JobDescription::getId);
        Page<JobDescription> result = jobMapper.selectPage(new Page<>(page, size), query);
        return new PageResult<>(result.getRecords(), result.getTotal(), result.getCurrent(),
                result.getSize(), result.getPages());
    }

    public List<JobDescription> activeJobs() {
        return jobMapper.selectList(new LambdaQueryWrapper<JobDescription>()
                .eq(JobDescription::getIsActive, true).orderByAsc(JobDescription::getTitle));
    }

    public JobDescription get(long id) {
        JobDescription job = jobMapper.selectById(id);
        if (job == null) {
            throw BusinessException.notFound("岗位不存在");
        }
        return job;
    }

    public JobDescription getActive(long id) {
        String key = properties.cachePrefix() + ":java:jd:current:" + id;
        try {
            String cached = redis.opsForValue().get(key);
            if (cached != null) {
                JobDescription value = objectMapper.readValue(cached, JobDescription.class);
                if (Boolean.TRUE.equals(value.getIsActive())) {
                    return value;
                }
            }
        } catch (Exception ignored) {
            // 缓存异常不能影响数据库中的岗位事实。
        }
        JobDescription job = get(id);
        if (!Boolean.TRUE.equals(job.getIsActive())) {
            throw new BusinessException(HttpStatus.CONFLICT, 40901, "岗位已停用，不能提交新的分析");
        }
        try {
            redis.opsForValue().set(key, objectMapper.writeValueAsString(job),
                    Duration.ofSeconds(properties.jdCacheTtlSeconds()));
        } catch (Exception ignored) {
            // Redis 不可用时直接回源 MySQL。
        }
        return job;
    }

    @Transactional
    public JobDescription create(JobRequests.Create request) {
        JobDescription job = new JobDescription();
        job.setTitle(request.title().trim());
        job.setContent(request.content().trim());
        job.setVersion(1);
        job.setIsActive(true);
        job.setJdHash(hash(job.getContent()));
        LocalDateTime now = LocalDateTime.now();
        job.setCreatedAt(now);
        job.setUpdatedAt(now);
        jobMapper.insert(job);
        insertVersion(job);
        return job;
    }

    @Transactional
    public JobDescription update(long id, JobRequests.Update request) {
        JobDescription current = get(id);
        String title = request.title().trim();
        String content = request.content().trim();
        if (current.getTitle().equals(title) && current.getContent().equals(content)) {
            return current;
        }
        current.setTitle(title);
        current.setContent(content);
        current.setVersion(current.getVersion() + 1);
        current.setJdHash(hash(content));
        current.setUpdatedAt(LocalDateTime.now());
        jobMapper.updateById(current);
        insertVersion(current);
        evict(id);
        return current;
    }

    @Transactional
    public JobDescription changeStatus(long id, boolean active) {
        JobDescription job = get(id);
        job.setIsActive(active);
        job.setUpdatedAt(LocalDateTime.now());
        jobMapper.updateById(job);
        evict(id);
        return job;
    }

    @Transactional
    public void disable(long id) {
        changeStatus(id, false);
    }

    public List<JobDescriptionVersion> versions(long id) {
        get(id);
        return versionMapper.selectList(new LambdaQueryWrapper<JobDescriptionVersion>()
                .eq(JobDescriptionVersion::getJobId, id)
                .orderByDesc(JobDescriptionVersion::getVersion));
    }

    public JobDescriptionVersion version(long id, int version) {
        JobDescriptionVersion value = versionMapper.selectOne(new LambdaQueryWrapper<JobDescriptionVersion>()
                .eq(JobDescriptionVersion::getJobId, id).eq(JobDescriptionVersion::getVersion, version));
        if (value == null) {
            throw BusinessException.notFound("岗位 JD 版本不存在");
        }
        return value;
    }

    public JobDescriptionVersion versionById(long versionId) {
        JobDescriptionVersion value = versionMapper.selectById(versionId);
        if (value == null) {
            throw BusinessException.notFound("岗位 JD 版本不存在");
        }
        return value;
    }

    private void insertVersion(JobDescription job) {
        JobDescriptionVersion version = new JobDescriptionVersion();
        version.setJobId(job.getId());
        version.setVersion(job.getVersion());
        version.setTitle(job.getTitle());
        version.setContent(job.getContent());
        version.setJdHash(job.getJdHash());
        version.setCreatedAt(LocalDateTime.now());
        versionMapper.insert(version);
    }

    private void evict(long id) {
        try {
            redis.delete(properties.cachePrefix() + ":java:jd:current:" + id);
        } catch (Exception ignored) {
            // 版本键仍能保证新请求不会命中旧分析缓存。
        }
    }

    public static String hash(String content) {
        try {
            return HexFormat.of().formatHex(MessageDigest.getInstance("SHA-256")
                    .digest(content.getBytes(StandardCharsets.UTF_8)));
        } catch (NoSuchAlgorithmException exception) {
            throw new IllegalStateException("JDK 缺少 SHA-256", exception);
        }
    }
}
