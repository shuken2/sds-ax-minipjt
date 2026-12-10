package com.sds.emm.auth;

public class TokenValidationException extends RuntimeException {

    private final String reason;

    public TokenValidationException(String reason, Throwable cause) {
        super("인증 토큰 검증 실패: " + reason, cause);
        this.reason = reason;
    }

    public String getReason() {
        return reason;
    }
}
