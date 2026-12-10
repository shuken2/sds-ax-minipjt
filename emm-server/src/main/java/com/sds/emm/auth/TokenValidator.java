package com.sds.emm.auth;

import java.time.Instant;
import java.time.temporal.ChronoUnit;
import java.util.Date;

import javax.crypto.SecretKey;

import org.springframework.stereotype.Component;

import io.jsonwebtoken.ExpiredJwtException;
import io.jsonwebtoken.JwtException;
import io.jsonwebtoken.Jwts;

/** 단말 인증 토큰(JWT) 발급과 검증. 서명 키는 기동할 때마다 새로 만드는 임시 키다. */
@Component
public class TokenValidator {

    private final SecretKey key = Jwts.SIG.HS256.key().build();

    /** 한 시간 전에 만료된 토큰을 발급한다 (장애 시나리오용). subject 는 가상 값이다. */
    public String issueExpired(String subject) {
        Instant now = Instant.now();
        return Jwts.builder()
                .subject(subject)
                .issuedAt(Date.from(now.minus(2, ChronoUnit.HOURS)))
                .expiration(Date.from(now.minus(1, ChronoUnit.HOURS)))
                .signWith(key)
                .compact();
    }

    public void validate(String token) {
        try {
            Jwts.parser().verifyWith(key).build().parseSignedClaims(token);
        } catch (ExpiredJwtException e) {
            throw new TokenValidationException("토큰 만료", e);
        } catch (JwtException e) {
            throw new TokenValidationException("토큰 형식 또는 서명 오류", e);
        }
    }
}
