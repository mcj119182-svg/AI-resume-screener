package com.example.resume.controller;

import com.example.resume.common.ApiResponse;
import com.example.resume.common.PageResult;
import com.example.resume.entity.Candidate;
import com.example.resume.service.CandidateService;
import io.swagger.v3.oas.annotations.tags.Tag;
import jakarta.validation.constraints.Max;
import jakarta.validation.constraints.Min;
import java.nio.charset.StandardCharsets;
import java.time.LocalDateTime;
import org.springframework.format.annotation.DateTimeFormat;
import org.springframework.http.HttpHeaders;
import org.springframework.http.MediaType;
import org.springframework.http.ResponseEntity;
import org.springframework.validation.annotation.Validated;
import org.springframework.web.bind.annotation.DeleteMapping;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.PathVariable;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RequestParam;
import org.springframework.web.bind.annotation.RestController;

@Validated
@RestController
@RequestMapping("/api/candidates")
@Tag(name = "候选人与历史记录")
public class CandidateController {
    private final CandidateService candidateService;

    public CandidateController(CandidateService candidateService) { this.candidateService = candidateService; }

    @GetMapping
    public ApiResponse<PageResult<Candidate>> list(
            @RequestParam(defaultValue = "1") @Min(1) long page,
            @RequestParam(defaultValue = "10") @Min(1) @Max(100) long size,
            @RequestParam(required = false) String name,
            @RequestParam(required = false) String skill,
            @RequestParam(required = false) Long jobId,
            @RequestParam(required = false) Integer jobVersion,
            @RequestParam(required = false) @Min(0) @Max(100) Integer minScore,
            @RequestParam(required = false) @Min(0) @Max(100) Integer maxScore,
            @RequestParam(required = false) @DateTimeFormat(iso = DateTimeFormat.ISO.DATE_TIME) LocalDateTime startTime,
            @RequestParam(required = false) @DateTimeFormat(iso = DateTimeFormat.ISO.DATE_TIME) LocalDateTime endTime,
            @RequestParam(defaultValue = "createTime") String sortBy,
            @RequestParam(defaultValue = "desc") String sortOrder) {
        return ApiResponse.ok(candidateService.list(page, size, name, skill, jobId, jobVersion,
                minScore, maxScore, startTime, endTime, sortBy, sortOrder));
    }

    @GetMapping("/{id}")
    public ApiResponse<CandidateService.CandidateDetail> detail(@PathVariable long id) {
        return ApiResponse.ok(candidateService.detail(id));
    }

    @DeleteMapping("/{id}")
    public ApiResponse<Void> archive(@PathVariable long id) {
        candidateService.archive(id);
        return ApiResponse.ok(null);
    }

    @GetMapping("/export")
    public ResponseEntity<byte[]> export(
            @RequestParam(required = false) String name,
            @RequestParam(required = false) String skill,
            @RequestParam(required = false) Long jobId,
            @RequestParam(required = false) Integer jobVersion,
            @RequestParam(required = false) Integer minScore,
            @RequestParam(required = false) Integer maxScore,
            @RequestParam(required = false) @DateTimeFormat(iso = DateTimeFormat.ISO.DATE_TIME) LocalDateTime startTime,
            @RequestParam(required = false) @DateTimeFormat(iso = DateTimeFormat.ISO.DATE_TIME) LocalDateTime endTime,
            @RequestParam(defaultValue = "createTime") String sortBy,
            @RequestParam(defaultValue = "desc") String sortOrder) {
        byte[] csv = candidateService.exportCsv(name, skill, jobId, jobVersion, minScore, maxScore,
                startTime, endTime, sortBy, sortOrder);
        return ResponseEntity.ok()
                .header(HttpHeaders.CONTENT_DISPOSITION, "attachment; filename*=UTF-8''candidates.csv")
                .contentType(new MediaType("text", "csv", StandardCharsets.UTF_8)).body(csv);
    }
}
