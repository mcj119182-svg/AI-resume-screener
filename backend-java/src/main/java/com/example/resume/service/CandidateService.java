package com.example.resume.service;

import com.baomidou.mybatisplus.core.conditions.query.QueryWrapper;
import com.baomidou.mybatisplus.extension.plugins.pagination.Page;
import com.example.resume.common.BusinessException;
import com.example.resume.common.PageResult;
import com.example.resume.entity.Candidate;
import com.example.resume.entity.JobDescriptionVersion;
import com.example.resume.mapper.CandidateMapper;
import java.io.ByteArrayOutputStream;
import java.io.IOException;
import java.nio.charset.StandardCharsets;
import java.time.LocalDateTime;
import java.util.List;
import java.util.Map;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;

@Service
public class CandidateService {
    private static final Map<String, String> SORT_COLUMNS = Map.of(
            "createTime", "create_time", "matchScore", "match_score", "name", "name");
    private final CandidateMapper candidateMapper;
    private final JobService jobService;

    public CandidateService(CandidateMapper candidateMapper, JobService jobService) {
        this.candidateMapper = candidateMapper;
        this.jobService = jobService;
    }

    public PageResult<Candidate> list(long page, long size, String name, String skill, Long jobId,
                                      Integer jobVersion, Integer minScore, Integer maxScore,
                                      LocalDateTime startTime, LocalDateTime endTime,
                                      String sortBy, String sortOrder) {
        Page<Candidate> result = candidateMapper.selectPage(new Page<>(page, Math.min(size, 100)),
                query(name, skill, jobId, jobVersion, minScore, maxScore, startTime, endTime, sortBy, sortOrder));
        return new PageResult<>(result.getRecords(), result.getTotal(), result.getCurrent(),
                result.getSize(), result.getPages());
    }

    public Candidate get(long id) {
        Candidate candidate = candidateMapper.selectById(id);
        if (candidate == null) {
            throw BusinessException.notFound("候选人记录不存在或已归档");
        }
        return candidate;
    }

    public CandidateDetail detail(long id) {
        Candidate candidate = get(id);
        JobDescriptionVersion version = null;
        try {
            if (candidate.getJdVersionId() != null) {
                // 新数据优先按不可变版本主键关联，避免依赖可能变化的版本号。
                version = jobService.versionById(candidate.getJdVersionId());
            } else if (candidate.getJobId() != null && candidate.getJobVersion() != null) {
                // 兼容已存在但尚未写入 jd_version_id 的中间版本数据。
                version = jobService.version(candidate.getJobId(), candidate.getJobVersion());
            }
        } catch (BusinessException ignored) {
            // 极端旧数据仍展示已保存的岗位名称和版本号。
        }
        return new CandidateDetail(candidate, version);
    }

    @Transactional
    public void archive(long id) {
        get(id);
        candidateMapper.deleteById(id);
    }

    public Candidate findDuplicate(String name, String hash, Long jobId, String jdHash,
                                   int days, int score) {
        return candidateMapper.findRecentDuplicate(name, hash, jobId, jdHash,
                LocalDateTime.now().minusDays(days), score);
    }

    public byte[] exportCsv(String name, String skill, Long jobId, Integer jobVersion,
                            Integer minScore, Integer maxScore, LocalDateTime startTime,
                            LocalDateTime endTime, String sortBy, String sortOrder) {
        try (ByteArrayOutputStream output = new ByteArrayOutputStream()) {
            writeRow(output, List.of("ID", "姓名", "岗位", "JD版本", "技能", "匹配分数", "AI点评", "分析时间"));
            for (long page = 1; page <= 100; page++) {
                PageResult<Candidate> result = list(page, 100, name, skill, jobId, jobVersion,
                        minScore, maxScore, startTime, endTime, sortBy, sortOrder);
                for (Candidate item : result.records()) {
                    writeRow(output, List.of(str(item.getId()), str(item.getName()), str(item.getJobTitleSnapshot()),
                            str(item.getJobVersion()), str(item.getSkills()), str(item.getMatchScore()),
                            str(item.getAiReview()), str(item.getCreateTime())));
                }
                if (page >= result.pages() || result.records().isEmpty()) {
                    break;
                }
            }
            return output.toByteArray();
        } catch (IOException exception) {
            throw new IllegalStateException("生成 CSV 失败", exception);
        }
    }

    private QueryWrapper<Candidate> query(String name, String skill, Long jobId, Integer jobVersion,
                                           Integer minScore, Integer maxScore, LocalDateTime startTime,
                                           LocalDateTime endTime, String sortBy, String sortOrder) {
        QueryWrapper<Candidate> query = new QueryWrapper<>();
        query.like(name != null && !name.isBlank(), "name", name == null ? "" : name.trim())
                .like(skill != null && !skill.isBlank(), "skills", skill == null ? "" : skill.trim())
                .eq(jobId != null, "job_id", jobId)
                .eq(jobVersion != null, "job_version", jobVersion)
                .ge(minScore != null, "match_score", minScore)
                .le(maxScore != null, "match_score", maxScore)
                .ge(startTime != null, "create_time", startTime)
                .le(endTime != null, "create_time", endTime);
        String column = SORT_COLUMNS.getOrDefault(sortBy, "create_time");
        query.orderBy(true, "asc".equalsIgnoreCase(sortOrder), column).orderByDesc("id");
        return query;
    }

    private void writeRow(ByteArrayOutputStream output, List<String> values) throws IOException {
        StringBuilder row = new StringBuilder();
        for (String value : values) {
            if (!row.isEmpty()) {
                row.append(',');
            }
            String safe = value == null ? "" : value;
            if (safe.matches("^[=+\\-@\\t\\r].*")) {
                safe = "'" + safe;
            }
            row.append('"').append(safe.replace("\"", "\"\"")
                    .replace("\r", " ").replace("\n", " ")).append('"');
        }
        row.append("\r\n");
        output.write(row.toString().getBytes(StandardCharsets.UTF_8));
    }

    private String str(Object value) { return value == null ? "" : String.valueOf(value); }

    public record CandidateDetail(Candidate candidate, JobDescriptionVersion jdVersion) {}
}
