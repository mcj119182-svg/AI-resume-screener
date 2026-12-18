package com.example.resume.common;

import java.util.UUID;
import org.slf4j.MDC;

public final class TraceContext {
    public static final String KEY = "traceId";
    private TraceContext() {}

    public static String traceId() {
        String value = MDC.get(KEY);
        return value == null ? "" : value;
    }

    public static String ensure(String candidate) {
        String value = candidate == null || candidate.isBlank() || candidate.length() > 64
                ? UUID.randomUUID().toString() : candidate;
        MDC.put(KEY, value);
        return value;
    }

    public static void clear() {
        MDC.remove(KEY);
    }
}
