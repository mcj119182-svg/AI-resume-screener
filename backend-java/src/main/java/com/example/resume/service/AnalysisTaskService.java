package com.example.resume.service;

import com.baomidou.mybatisplus.core.conditions.query.LambdaQueryWrapper;
import com.baomidou.mybatisplus.extension.plugins.pagination.Page;
import com.example.resume.common.BusinessException;
import com.example.resume.common.PageResult;
import com.example.resume.entity.AnalysisTask;
import com.example.resume.mapper.AnalysisTaskMapper;
import java.time.LocalDateTime;
import java.util.UUID;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;

@Service
public class AnalysisTaskService {
    private final AnalysisTaskMapper taskMapper;

    public AnalysisTaskService(AnalysisTaskMapper taskMapper) {
        this.taskMapper = taskMapper;
    }

    @Transactional
    public AnalysisTask create(String name, String resumeHash, Long jobId, Integer version,
                               String jobTitle, String jdHash) {
        AnalysisTask task = new AnalysisTask();
        task.setTaskId(UUID.randomUUID().toString());
        task.setCandidateName(name);
        task.setResumeHash(resumeHash);
        task.setJobId(jobId);
        task.setJobVersion(version);
        task.setJobTitleSnapshot(jobTitle);
        task.setJdHash(jdHash);
        task.setStatus("PENDING");
        task.setCacheHit(false);
        task.setDuplicate(false);
        task.setCreatedAt(LocalDateTime.now());
        taskMapper.insert(task);
        return task;
    }

    @Transactional
    public void processing(String taskId) {
        AnalysisTask task = get(taskId);
        task.setStatus("PROCESSING");
        task.setStartedAt(LocalDateTime.now());
        taskMapper.updateById(task);
    }

    public void success(String taskId, Long candidateId, boolean cacheHit, boolean duplicate) {
        AnalysisTask task = get(taskId);
        task.setStatus("SUCCESS");
        task.setCandidateId(candidateId);
        task.setCacheHit(cacheHit);
        task.setDuplicate(duplicate);
        task.setErrorMessage(null);
        task.setCompletedAt(LocalDateTime.now());
        taskMapper.updateById(task);
    }

    @Transactional
    public void fail(String taskId, String message) {
        AnalysisTask task = get(taskId);
        task.setStatus("FAILED");
        task.setErrorMessage(sanitize(message));
        task.setCompletedAt(LocalDateTime.now());
        taskMapper.updateById(task);
    }

    public AnalysisTask get(String taskId) {
        AnalysisTask task = taskMapper.selectOne(new LambdaQueryWrapper<AnalysisTask>()
                .eq(AnalysisTask::getTaskId, taskId));
        if (task == null) {
            throw BusinessException.notFound("分析任务不存在");
        }
        return task;
    }

    public PageResult<AnalysisTask> list(long page, long size, String status, Long jobId) {
        Page<AnalysisTask> result = taskMapper.selectPage(new Page<>(page, size),
                new LambdaQueryWrapper<AnalysisTask>()
                        .eq(status != null && !status.isBlank(), AnalysisTask::getStatus, status)
                        .eq(jobId != null, AnalysisTask::getJobId, jobId)
                        .orderByDesc(AnalysisTask::getCreatedAt).orderByDesc(AnalysisTask::getId));
        return new PageResult<>(result.getRecords(), result.getTotal(), result.getCurrent(),
                result.getSize(), result.getPages());
    }

    private String sanitize(String message) {
        if (message == null) {
            return "未知错误";
        }
        String sanitized = message.replaceAll("(?i)(api[_-]?key|token|password)=\\S+", "$1=***")
                .replaceAll("[\\r\\n]+", " ");
        return sanitized.substring(0, Math.min(500, sanitized.length()));
    }
}
