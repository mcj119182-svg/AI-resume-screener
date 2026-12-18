package com.example.resume.controller;

import com.example.resume.common.ApiResponse;
import com.example.resume.common.BusinessException;
import com.example.resume.dto.ResumeRequests;
import com.example.resume.dto.ScreenResult;
import com.example.resume.service.AnalysisService;
import io.swagger.v3.oas.annotations.tags.Tag;
import jakarta.validation.Valid;
import java.io.IOException;
import java.nio.charset.CharacterCodingException;
import java.nio.charset.CodingErrorAction;
import java.nio.charset.StandardCharsets;
import java.nio.file.Path;
import org.springframework.web.bind.annotation.PostMapping;
import org.springframework.web.bind.annotation.RequestBody;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RequestParam;
import org.springframework.web.bind.annotation.RestController;
import org.springframework.web.multipart.MultipartFile;

@RestController
@RequestMapping("/api/resumes")
@Tag(name = "简历筛选")
public class ResumeController {
    private final AnalysisService analysisService;

    public ResumeController(AnalysisService analysisService) { this.analysisService = analysisService; }

    @PostMapping("/screen")
    public ApiResponse<ScreenResult> screen(@Valid @RequestBody ResumeRequests.Screen request) {
        return ApiResponse.ok(analysisService.screen(request));
    }

    @PostMapping(value = "/screen/upload", consumes = "multipart/form-data")
    public ApiResponse<ScreenResult> upload(@RequestParam("file") MultipartFile file,
                                            @RequestParam("jobId") Long jobId,
                                            @RequestParam(required = false) String candidateName) throws IOException {
        String original = file.getOriginalFilename();
        String filename = original == null ? "resume.txt" : Path.of(original).getFileName().toString();
        String lower = filename.toLowerCase();
        if (!(lower.endsWith(".txt") || lower.endsWith(".md"))) {
            throw BusinessException.badRequest("当前仅支持 UTF-8 编码的 TXT、MD 文件");
        }
        if (file.isEmpty() || file.getSize() > 2 * 1024 * 1024) {
            throw BusinessException.badRequest("文件不能为空且不能超过 2MB");
        }
        String text;
        try {
            text = StandardCharsets.UTF_8.newDecoder().onMalformedInput(CodingErrorAction.REPORT)
                    .onUnmappableCharacter(CodingErrorAction.REPORT)
                    .decode(java.nio.ByteBuffer.wrap(file.getBytes())).toString();
        } catch (CharacterCodingException exception) {
            throw BusinessException.badRequest("文件不是有效的 UTF-8 文本");
        }
        String safeSource = ("API文件上传:" + filename).replaceAll("[\r\n\\/]", "_");
        return ApiResponse.ok(analysisService.screen(new ResumeRequests.Screen(text, jobId, candidateName, safeSource)));
    }
}
