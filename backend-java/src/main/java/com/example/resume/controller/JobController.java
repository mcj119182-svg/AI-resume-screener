package com.example.resume.controller;

import com.example.resume.common.ApiResponse;
import com.example.resume.common.PageResult;
import com.example.resume.dto.JobRequests;
import com.example.resume.entity.JobDescription;
import com.example.resume.entity.JobDescriptionVersion;
import com.example.resume.service.JobService;
import io.swagger.v3.oas.annotations.tags.Tag;
import jakarta.validation.Valid;
import jakarta.validation.constraints.Max;
import jakarta.validation.constraints.Min;
import java.util.List;
import org.springframework.validation.annotation.Validated;
import org.springframework.web.bind.annotation.DeleteMapping;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.PathVariable;
import org.springframework.web.bind.annotation.PostMapping;
import org.springframework.web.bind.annotation.PutMapping;
import org.springframework.web.bind.annotation.RequestBody;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RequestParam;
import org.springframework.web.bind.annotation.RestController;

@Validated
@RestController
@RequestMapping("/api/jobs")
@Tag(name = "岗位与 JD 版本")
public class JobController {
    private final JobService jobService;

    public JobController(JobService jobService) { this.jobService = jobService; }

    @GetMapping
    public ApiResponse<PageResult<JobDescription>> list(
            @RequestParam(defaultValue = "1") @Min(1) long page,
            @RequestParam(defaultValue = "10") @Min(1) @Max(100) long size,
            @RequestParam(required = false) Boolean active,
            @RequestParam(required = false) String keyword) {
        return ApiResponse.ok(jobService.list(page, size, active, keyword));
    }

    @GetMapping("/active")
    public ApiResponse<List<JobDescription>> active() { return ApiResponse.ok(jobService.activeJobs()); }

    @GetMapping("/{id}")
    public ApiResponse<JobDescription> get(@PathVariable long id) { return ApiResponse.ok(jobService.get(id)); }

    @PostMapping
    public ApiResponse<JobDescription> create(@Valid @RequestBody JobRequests.Create request) {
        return ApiResponse.ok(jobService.create(request));
    }

    @PutMapping("/{id}")
    public ApiResponse<JobDescription> update(@PathVariable long id, @Valid @RequestBody JobRequests.Update request) {
        return ApiResponse.ok(jobService.update(id, request));
    }

    @PutMapping("/{id}/status")
    public ApiResponse<JobDescription> status(@PathVariable long id, @Valid @RequestBody JobRequests.Status request) {
        return ApiResponse.ok(jobService.changeStatus(id, request.active()));
    }

    @DeleteMapping("/{id}")
    public ApiResponse<Void> disable(@PathVariable long id) {
        jobService.disable(id);
        return ApiResponse.ok(null);
    }

    @GetMapping("/{id}/versions")
    public ApiResponse<List<JobDescriptionVersion>> versions(@PathVariable long id) {
        return ApiResponse.ok(jobService.versions(id));
    }

    @GetMapping("/{id}/versions/{version}")
    public ApiResponse<JobDescriptionVersion> version(@PathVariable long id, @PathVariable int version) {
        return ApiResponse.ok(jobService.version(id, version));
    }
}
