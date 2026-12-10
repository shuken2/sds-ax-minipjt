package com.sds.emm.support;

import org.slf4j.Logger;
import org.slf4j.LoggerFactory;

/**
 * 로거 이름을 고정 샘플 로그(data/logs/emm-server-sample.log)와 같은 표기로 맞춘다.
 * 샘플은 com.sds.emm.enroll.EnrollmentService 를 c.s.emm.enroll.EnrollmentService 로 적는데,
 * logback 은 40자 이하인 이름을 줄이지 않으므로 이름 자체를 그렇게 준다.
 */
public final class EmmLog {

    private EmmLog() {
    }

    public static Logger of(Class<?> type) {
        return LoggerFactory.getLogger(type.getName().replaceFirst("^com\\.sds\\.", "c.s."));
    }
}
