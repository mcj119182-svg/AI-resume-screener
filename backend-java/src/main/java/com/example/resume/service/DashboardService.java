package com.example.resume.service;

import com.example.resume.dto.DashboardStats;
import com.example.resume.mapper.AnalysisTaskMapper;
import com.example.resume.mapper.CandidateMapper;
import com.example.resume.mapper.RejectedLogMapper;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import org.springframework.stereotype.Service;

@Service
public class DashboardService {
    private final AnalysisTaskMapper taskMapper;
    private final CandidateMapper candidateMapper;
    private final RejectedLogMapper rejectedLogMapper;
    private final AnalysisTaskService taskService;

    public DashboardService(AnalysisTaskMapper taskMapper, CandidateMapper candidateMapper,
                            RejectedLogMapper rejectedLogMapper, AnalysisTaskService taskService) {
        this.taskMapper = taskMapper;
        this.candidateMapper = candidateMapper;
        this.rejectedLogMapper = rejectedLogMapper;
        this.taskService = taskService;
    }

    public DashboardStats stats() {
        List<Map<String, Object>> jobCounts = candidateMapper.countByJob().stream().map(row -> {
            Map<String, Object> item = new LinkedHashMap<>();
            item.put("label", row.get("label"));
            item.put("count", row.getOrDefault("total", row.get("count")));
            return item;
        }).toList();
        return new DashboardStats(taskMapper.countAll(), candidateMapper.countActive(),
                rejectedLogMapper.selectCount(null), candidateMapper.averageScore(), jobCounts,
                taskService.list(1, 10, null, null).records());
    }
}
