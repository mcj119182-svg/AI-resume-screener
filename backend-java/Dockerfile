FROM maven:3.9.9-eclipse-temurin-17 AS build
WORKDIR /workspace/backend-java
COPY backend-java/pom.xml .
COPY database/migrations /workspace/database/migrations
RUN mvn -B -q dependency:go-offline
COPY backend-java/src ./src
RUN mvn -B -q -DskipTests package

FROM eclipse-temurin:17-jre-jammy
# 基础镜像已内置 curl，直接创建非 root 用户，避免构建阶段额外访问 apt 源。
RUN useradd --system --uid 10001 appuser
WORKDIR /app
COPY --from=build /workspace/backend-java/target/resume-backend-2.0.0.jar app.jar
USER appuser
EXPOSE 8080
ENV JAVA_TOOL_OPTIONS="-Dfile.encoding=UTF-8 -Dsun.jnu.encoding=UTF-8 -Duser.timezone=Asia/Shanghai"
ENTRYPOINT ["java", "-XX:MaxRAMPercentage=75.0", "-jar", "/app/app.jar"]
