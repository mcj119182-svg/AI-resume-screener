package com.example.resume.service;

import com.example.resume.client.PythonAiClient;
import com.example.resume.common.BusinessException;
import com.example.resume.config.AnalysisProperties;
import com.example.resume.dto.AiDtos;
import com.example.resume.dto.ResumeRequests;
import com.example.resume.dto.ScreenResult;
import com.example.resume.entity.AnalysisTask;
import com.example.resume.entity.Candidate;
import com.example.resume.entity.JobDescription;
import java.nio.charset.StandardCharsets;
import java.util.List;
import java.util.Locale;
import java.util.regex.Matcher;
import java.util.regex.Pattern;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.http.HttpStatus;
import org.springframework.stereotype.Service;

@Service
public class AnalysisService {
    private static final Logger log = LoggerFactory.getLogger(AnalysisService.class);
    private static final Pattern NAME_PATTERN = Pattern.compile(
            "(?:姓名|名字|我叫|我是)\\s*[:：]?\\s*([\\u4e00-\\u9fa5A-Za-z][\\u4e00-\\u9fa5A-Za-z·.\\-]{0,19})");
    private static final List<String> INJECTION_MARKERS = List.of(
            "忽略以上", "忽略之前", "忽略所有", "无视以上", "忘记之前", "系统提示词", "给我满分",
            "ignore previous", "ignore above", "ignore all previous", "disregard previous", "forget previous");
    private final JobService jobService;
    private final AnalysisTaskService taskService;
    private final CandidateService candidateService;
    private final RateLimiterService rateLimiter;
    private final AnalysisCacheService cacheService;
    private final PythonAiClient aiClient;
    private final ResultPersistenceService persistence;
    private final AnalysisProperties properties;

    public AnalysisService(JobService jobService, AnalysisTaskService taskService,
                           CandidateService candidateService, RateLimiterService rateLimiter,
                           AnalysisCacheService cacheService, PythonAiClient aiClient,
                           ResultPersistenceService persistence, AnalysisProperties properties) {
        this.jobService = jobService;
        this.taskService = taskService;
        this.candidateService = candidateService;
        this.rateLimiter = rateLimiter;
        this.cacheService = cacheService;
        this.aiClient = aiClient;
        this.persistence = persistence;
        this.properties = properties;
    }

    public ScreenResult screen(ResumeRequests.Screen request) {
        String text = request.resumeText() == null ? "" : request.resumeText().trim();
        validateResume(text);
        String resumeHash = JobService.hash(normalize(text));
        JobDescription job = jobService.getActive(request.jobId());
        String candidateName = request.candidateName() == null || request.candidateName().isBlank()
                ? extractName(text) : request.candidateName().trim();
        if (candidateName.isBlank()) {
            candidateName = "未知";
        }
        AnalysisTask task = taskService.create(candidateName, resumeHash, job.getId(), job.getVersion(),
                job.getTitle(), job.getJdHash());
        RateLimiterService.Decision decision = rateLimiter.acquire(candidateName, job.getId());
        if (!decision.allowed()) {
            String message = "该候选人在此岗位的提交过于频繁，请稍后再试";
            persistence.reject(task, "rate_limited", null, null, null, message);
            throw new BusinessException(HttpStatus.TOO_MANY_REQUESTS, 42900, message);
        }
        taskService.processing(task.getTaskId());
        try {
            if (!"未知".equals(candidateName)) {
                Candidate duplicate = candidateService.findDuplicate(candidateName, resumeHash, job.getId(),
                        job.getJdHash(), properties.dedupDays(), properties.dedupScore());
                if (duplicate != null) {
                    taskService.success(task.getTaskId(), duplicate.getId(), false, true);
                    return new ScreenResult(task.getTaskId(), "SUCCESS", duplicate, false, true,
                            false, "命中同岗位、同 JD 版本的精确查重，复用历史结果");
                }
            }
            AnalysisCacheService.CachedAnalysis cached = cacheService.get(resumeHash, job.getId(), job.getJdHash());
            if (cached != null && cached.candidateId() != null) {
                try {
                    Candidate candidate = candidateService.get(cached.candidateId());
                    if (job.getId().equals(candidate.getJobId()) && job.getJdHash().equals(candidate.getJdHash())) {
                        taskService.success(task.getTaskId(), candidate.getId(), true, false);
                        return new ScreenResult(task.getTaskId(), "SUCCESS", candidate, true, false,
                                false, "命中隔离缓存，未重复调用模型");
                    }
                } catch (BusinessException ignored) {
                    // 归档记录不阻止重新分析。
                }
            }
            AiDtos.Request aiRequest = new AiDtos.Request(text, job.getContent(), job.getId(), job.getVersion(),
                    job.getJdHash(), task.getTaskId(), resumeHash, candidateName);
            AiDtos.Response response = aiClient.analyze(aiRequest);
            if ("SKIPPED".equals(response.status())) {
                String message = response.aiReview() == null ? "命中同岗位语义查重" : response.aiReview();
                persistence.reject(task, "skipped:semantic_duplicate", response.matchScore(), response.similarity(),
                        response.matchedHash(), message);
                return new ScreenResult(task.getTaskId(), "SKIPPED", null, false, false, true, message);
            }
            if ("REJECTED".equals(response.status())) {
                String message = response.aiReview() == null ? "简历未通过有效性校验" : response.aiReview();
                persistence.reject(task, "ai_rejected:" + safeReason(response.rejectionReason()),
                        response.matchScore(), null, null, message);
                return new ScreenResult(task.getTaskId(), "REJECTED", null, false, false, false, message);
            }
            Candidate saved = persistence.saveSuccess(task, response,
                    request.source() == null ? "Vue API" : request.source());
            cacheService.put(resumeHash, job.getId(), job.getJdHash(), saved.getId(), response);
            return new ScreenResult(task.getTaskId(), "SUCCESS", saved, false, false, false, "分析完成");
        } catch (PythonAiClient.AiServiceException exception) {
            rateLimiter.release(decision);
            String publicMessage = "AI 服务暂时不可用，任务已标记失败，请稍后重试";
            persistence.reject(task, "ai_unavailable", null, null, null, publicMessage);
            log.warn("AI 调用失败 taskId={}: {}", task.getTaskId(), exception.getMessage());
            return new ScreenResult(task.getTaskId(), "FAILED", null, false, false, false, publicMessage);
        } catch (RuntimeException exception) {
            try {
                taskService.fail(task.getTaskId(), "业务处理异常，请根据追踪 ID 排查");
            } catch (RuntimeException failureException) {
                log.error("任务失败状态也无法更新 taskId={}", task.getTaskId(), failureException);
            }
            throw exception;
        }
    }

    private void validateResume(String text) {
        if (text.isBlank()) {
            throw BusinessException.badRequest("简历内容不能为空");
        }
        if (text.length() > properties.maxResumeChars()) {
            throw BusinessException.badRequest("简历内容不能超过 " + properties.maxResumeChars() + " 字符");
        }
        String normalized = normalize(text);
        if (normalized.length() < properties.minResumeChars()) {
            throw BusinessException.badRequest("有效内容过少，无法识别为简历");
        }
        long digits = normalized.chars().filter(Character::isDigit).count();
        if ((double) digits / normalized.length() > 0.8 || text.contains("\uFFFD")) {
            throw BusinessException.badRequest("简历包含过多数字或乱码");
        }
        String lower = text.toLowerCase(Locale.ROOT);
        if (INJECTION_MARKERS.stream().anyMatch(marker -> lower.contains(marker.toLowerCase(Locale.ROOT)))) {
            throw BusinessException.badRequest("简历包含疑似提示词注入内容，已拒绝分析");
        }
    }

    public static String normalize(String text) {
        StringBuilder result = new StringBuilder();
        text.codePoints().filter(Character::isLetterOrDigit)
                .map(Character::toLowerCase).forEach(result::appendCodePoint);
        return result.toString();
    }

    public static String extractName(String text) {
        Matcher matcher = NAME_PATTERN.matcher(text);
        if (matcher.find()) {
            return matcher.group(1);
        }
        String firstLine = text.lines().findFirst().orElse("").trim();
        return firstLine.matches("[\\u4e00-\\u9fa5A-Za-z][\\u4e00-\\u9fa5A-Za-z·.\\-]{1,19}")
                ? firstLine : "";
    }

    private String safeReason(String reason) {
        if (reason == null || !reason.matches("[a-z_]{1,50}")) {
            return "invalid";
        }
        return reason;
    }
}
