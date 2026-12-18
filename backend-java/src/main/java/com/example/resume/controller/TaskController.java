package com.example.resume.controller;

import com.example.resume.common.ApiResponse;
import com.example.resume.common.PageResult;
import com.example.resume.entity.AnalysisTask;
import com.example.resume.service.AnalysisTaskService;
import io.swagger.v3.oas.annotations.tags.Tag;
import jakarta.validation.constraints.Max;
import jakarta.validation.constraints.Min;
import org.springframework.validation.annotation.Validated;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.PathVariable;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RequestParam;
import org.springframework.web.bind.annotation.RestController;

@Validated
@RestController
@RequestMapping("/api/tasks")
@Tag(name = "分析任务")
public class TaskController {
    private final AnalysisTaskService taskService;

    public TaskController(AnalysisTaskService taskService) { this.taskService = taskService; }

    @GetMapping
    public ApiResponse<PageResult<AnalysisTask>> list(
            @RequestParam(defaultValue = "1") @Min(1) long page,
            @RequestParam(defaultValue = "10") @Min(1) @Max(100) long size,
            @RequestParam(required = false) String status,
            @RequestParam(required = false) Long jobId) {
        return ApiResponse.ok(taskService.list(page, size, status, jobId));
    }

    @GetMapping("/{taskId}")
    public ApiResponse<AnalysisTask> get(@PathVariable String taskId) {
        return ApiResponse.ok(taskService.get(taskId));
    }
}
