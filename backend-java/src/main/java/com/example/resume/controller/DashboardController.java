package com.example.resume.controller;

import com.example.resume.common.ApiResponse;
import com.example.resume.dto.DashboardStats;
import com.example.resume.service.DashboardService;
import io.swagger.v3.oas.annotations.tags.Tag;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RestController;

@RestController
@RequestMapping("/api/dashboard")
@Tag(name = "仪表盘")
public class DashboardController {
    private final DashboardService dashboardService;

    public DashboardController(DashboardService dashboardService) { this.dashboardService = dashboardService; }

    @GetMapping("/stats")
    public ApiResponse<DashboardStats> stats() { return ApiResponse.ok(dashboardService.stats()); }
}
