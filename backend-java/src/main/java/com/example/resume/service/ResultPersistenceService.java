package com.example.resume.service;

import com.example.resume.dto.AiDtos;
import com.example.resume.entity.AnalysisTask;
import com.example.resume.entity.Candidate;
import com.example.resume.entity.JobDescriptionVersion;
import com.example.resume.entity.RejectedLog;
import com.example.resume.mapper.CandidateMapper;
import com.example.resume.mapper.RejectedLogMapper;
import com.fasterxml.jackson.core.JsonProcessingException;
import com.fasterxml.jackson.databind.ObjectMapper;
import java.math.BigDecimal;
import java.time.LocalDateTime;
import java.util.List;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;

@Service
public class ResultPersistenceService {
    private final CandidateMapper candidateMapper;
    private final RejectedLogMapper rejectedLogMapper;
    private final AnalysisTaskService taskService;
    private final ObjectMapper objectMapper;
    private final JobService jobService;

    public ResultPersistenceService(CandidateMapper candidateMapper, RejectedLogMapper rejectedLogMapper,
                                    AnalysisTaskService taskService, ObjectMapper objectMapper,
                                    JobService jobService) {
        this.candidateMapper = candidateMapper;
        this.rejectedLogMapper = rejectedLogMapper;
        this.taskService = taskService;
        this.objectMapper = objectMapper;
        this.jobService = jobService;
    }

    @Transactional
    public Candidate saveSuccess(AnalysisTask task, AiDtos.Response response, String source) {
        Candidate candidate = new Candidate();
        candidate.setTaskId(task.getTaskId());
        candidate.setName(response.name().trim());
        candidate.setSkills(join(response.skills(), 1000));
        candidate.setMatchScore(response.matchScore());
        candidate.setAiReview(trim(response.aiReview(), 2000));
        candidate.setMatchReasons(json(response.matchReasons()));
        candidate.setRiskItems(json(response.riskItems()));
        candidate.setResumeFilePath(trim(source, 200));
        candidate.setResumeHash(task.getResumeHash());
        candidate.setJobId(task.getJobId());
        candidate.setJobVersion(task.getJobVersion());
        JobDescriptionVersion jdVersion = jobService.version(task.getJobId(), task.getJobVersion());
        candidate.setJdVersionId(jdVersion.getId());
        candidate.setJobTitleSnapshot(task.getJobTitleSnapshot());
        candidate.setJdHash(task.getJdHash());
        candidate.setStatus("SUCCESS");
        candidate.setArchived(false);
        candidate.setCreateTime(LocalDateTime.now());
        candidateMapper.insert(candidate);
        taskService.success(task.getTaskId(), candidate.getId(), false, false);
        return candidate;
    }

    @Transactional
    public void reject(AnalysisTask task, String reason, Integer score,
                       Double similarity, String matchedHash, String displayMessage) {
        RejectedLog log = new RejectedLog();
        log.setTaskId(task.getTaskId());
        log.setName(task.getCandidateName());
        log.setReason(trim(reason, 255));
        log.setResumeHash(task.getResumeHash());
        log.setRawScore(score);
        log.setJobId(task.getJobId());
        log.setJobVersion(task.getJobVersion());
        log.setJdHash(task.getJdHash());
        log.setSimilarity(similarity == null ? null : BigDecimal.valueOf(similarity));
        log.setMatchedHash(trim(matchedHash, 64));
        log.setCreateTime(LocalDateTime.now());
        rejectedLogMapper.insert(log);
        taskService.fail(task.getTaskId(), displayMessage);
    }

    private String json(List<String> values) {
        try {
            return objectMapper.writeValueAsString(values == null ? List.of() : values);
        } catch (JsonProcessingException exception) {
            throw new IllegalArgumentException("AI 列表字段无法序列化", exception);
        }
    }

    private String join(List<String> values, int max) {
        return trim(values == null ? "" : String.join(", ", values.stream().filter(v -> v != null && !v.isBlank()).toList()), max);
    }

    private String trim(String value, int max) {
        if (value == null) {
            return null;
        }
        return value.substring(0, Math.min(max, value.length()));
    }
}
