package com.example.resume.controller;

import com.example.resume.client.PythonAiClient;
import com.example.resume.common.ApiResponse;
import java.sql.Connection;
import java.util.LinkedHashMap;
import java.util.Map;
import javax.sql.DataSource;
import org.springframework.data.redis.connection.RedisConnection;
import org.springframework.data.redis.connection.RedisConnectionFactory;
import org.springframework.http.HttpStatus;
import org.springframework.http.ResponseEntity;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.RestController;

@RestController
public class HealthController {
    private final DataSource dataSource;
    private final RedisConnectionFactory redisConnectionFactory;
    private final PythonAiClient aiClient;

    public HealthController(DataSource dataSource, RedisConnectionFactory redisConnectionFactory,
                            PythonAiClient aiClient) {
        this.dataSource = dataSource;
        this.redisConnectionFactory = redisConnectionFactory;
        this.aiClient = aiClient;
    }

    @GetMapping("/api/health")
    public ResponseEntity<ApiResponse<Map<String, Object>>> health() {
        Map<String, Object> components = new LinkedHashMap<>();
        boolean database = databaseHealthy();
        boolean redis = redisHealthy();
        boolean pythonAi = aiClient.healthy();
        components.put("database", database ? "UP" : "DOWN");
        components.put("redis", redis ? "UP" : "DOWN");
        components.put("pythonAi", pythonAi ? "UP" : "DOWN");
        String status = !database ? "DOWN" : (redis && pythonAi ? "UP" : "DEGRADED");
        Map<String, Object> data = new LinkedHashMap<>();
        data.put("status", status);
        data.put("components", components);
        return ResponseEntity.status(database ? HttpStatus.OK : HttpStatus.SERVICE_UNAVAILABLE)
                .body(ApiResponse.ok(data));
    }

    private boolean databaseHealthy() {
        try (Connection connection = dataSource.getConnection()) {
            return connection.isValid(2);
        } catch (Exception exception) {
            return false;
        }
    }

    private boolean redisHealthy() {
        try (RedisConnection connection = redisConnectionFactory.getConnection()) {
            return "PONG".equalsIgnoreCase(connection.ping());
        } catch (Exception exception) {
            return false;
        }
    }
}
