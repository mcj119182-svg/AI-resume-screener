package com.example.resume.client;

import com.example.resume.common.TraceContext;
import com.example.resume.config.AiProperties;
import com.example.resume.dto.AiDtos;
import java.util.List;
import java.util.Map;
import org.springframework.core.ParameterizedTypeReference;
import org.springframework.http.HttpStatus;
import org.springframework.stereotype.Component;
import org.springframework.web.client.RestClient;
import org.springframework.web.client.RestClientException;

@Component
public class PythonAiClient {
    private final RestClient restClient;
    private final AiProperties properties;

    public PythonAiClient(RestClient pythonAiRestClient, AiProperties properties) {
        this.restClient = pythonAiRestClient;
        this.properties = properties;
    }

    public AiDtos.Response analyze(AiDtos.Request request) {
        try {
            AiDtos.Response response = restClient.post().uri("/internal/ai/analyze")
                    .header("X-Internal-Token", properties.internalToken())
                    .header("X-Request-Id", TraceContext.traceId())
                    .body(request).retrieve()
                    .onStatus(status -> status.is4xxClientError() || status.is5xxServerError(), (req, res) -> {
                        throw new AiServiceException("AI 服务返回 HTTP " + res.getStatusCode().value());
                    }).body(AiDtos.Response.class);
            if (response == null || response.status() == null
                    || !List.of("SUCCESS", "REJECTED", "SKIPPED").contains(response.status())) {
                throw new AiServiceException("AI 服务响应结构不完整");
            }
            if ("SUCCESS".equals(response.status()) && !response.isSuccessful()) {
                throw new AiServiceException("AI 成功响应缺少必要字段");
            }
            return response;
        } catch (RestClientException exception) {
            throw new AiServiceException("AI 服务暂时不可用", exception);
        }
    }

    public boolean healthy() {
        try {
            Map<String, Object> body = restClient.get().uri("/health")
                    .retrieve().body(new ParameterizedTypeReference<>() {});
            return body != null && "ok".equals(body.get("status"));
        } catch (RestClientException exception) {
            return false;
        }
    }

    public static class AiServiceException extends RuntimeException {
        public AiServiceException(String message) { super(message); }
        public AiServiceException(String message, Throwable cause) { super(message, cause); }
    }
}
