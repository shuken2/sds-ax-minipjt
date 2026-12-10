package com.sds.emm.auth;

import java.time.OffsetDateTime;
import java.time.ZoneId;
import java.time.format.DateTimeFormatter;
import java.time.temporal.ChronoUnit;

import org.slf4j.Logger;
import org.springframework.stereotype.Component;

import com.sds.emm.support.EmmLog;
import com.sds.emm.support.FakeDevice;

import io.jsonwebtoken.ExpiredJwtException;

/**
 * 단말 요청의 인증 토큰을 검사한다.
 * 목업에서는 서블릿 필터 체인에 걸지 않고 Admin 의 장애 발생 버튼이 직접 부른다.
 */
@Component
public class TokenValidationFilter {

    private static final Logger log = EmmLog.of(TokenValidationFilter.class);
    private static final ZoneId KST = ZoneId.of("Asia/Seoul");

    private final TokenValidator validator;

    public TokenValidationFilter(TokenValidator validator) {
        this.validator = validator;
    }

    public void authenticate(FakeDevice device, String token) {
        try {
            validator.validate(token);
        } catch (TokenValidationException e) {
            log.error("[EMM-AUTH-004] 인증 토큰 검증 실패 deviceId={} imei={} phone={} email={} token={} reason=\"{}\"{}",
                    device.deviceId(), device.imei(), device.phone(), device.email(), token, e.getReason(),
                    expiredAt(e), e);
            throw e;
        }
    }

    private static String expiredAt(TokenValidationException e) {
        if (e.getCause() instanceof ExpiredJwtException expired && expired.getClaims().getExpiration() != null) {
            OffsetDateTime at = expired.getClaims().getExpiration().toInstant().atZone(KST).toOffsetDateTime()
                    .truncatedTo(ChronoUnit.SECONDS);
            return " expiredAt=" + DateTimeFormatter.ISO_OFFSET_DATE_TIME.format(at);
        }
        return "";
    }
}
