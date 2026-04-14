# ────────────────────────────────────────────────────────────────────────────
# Stage 1: Build — компилируем Java-приложение через Gradle Wrapper
# ────────────────────────────────────────────────────────────────────────────
FROM eclipse-temurin:21-jdk-jammy AS build
WORKDIR /app

# Копируем gradle wrapper отдельно для кэширования слоя зависимостей
COPY gradlew ./
COPY gradle/ gradle/
RUN chmod +x ./gradlew

# Скачиваем зависимости (слой кэшируется если build.gradle не меняется)
COPY build.gradle.kts settings.gradle.kts ./
RUN ./gradlew dependencies --no-daemon 2>/dev/null || true

# Компилируем и собираем fat-jar
COPY src/ src/
RUN ./gradlew bootJar --no-daemon -x test

# ────────────────────────────────────────────────────────────────────────────
# Stage 2: Runtime — только JRE + готовый jar
# ────────────────────────────────────────────────────────────────────────────
FROM eclipse-temurin:21-jre-jammy
WORKDIR /app

COPY --from=build /app/build/libs/*.jar app.jar

EXPOSE 8080

ENTRYPOINT ["java", "-jar", "app.jar"]
