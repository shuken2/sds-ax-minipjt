# 빌드도 컨테이너 안에서 한다. 호스트에 JDK, Maven 이 없어도 된다.
FROM maven:3.9-eclipse-temurin-21 AS build
WORKDIR /build
COPY pom.xml .
# 의존성만 먼저 받아 두면 소스만 고쳤을 때 다시 받지 않는다
RUN mvn -B -q dependency:go-offline
COPY src ./src
RUN mvn -B -q -DskipTests package

FROM eclipse-temurin:21-jre
WORKDIR /app
COPY --from=build /build/target/emm-server.jar /app/emm-server.jar
EXPOSE 8080
# exec 형식이라 java 가 PID 1 이 된다 (로그의 PID 칸이 샘플 로그처럼 1 로 찍힌다)
ENTRYPOINT ["java", "-Dfile.encoding=UTF-8", "-jar", "/app/emm-server.jar"]
