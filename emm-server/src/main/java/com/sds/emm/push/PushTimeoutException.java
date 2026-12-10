package com.sds.emm.push;

public class PushTimeoutException extends RuntimeException {

    public PushTimeoutException(String message, Throwable cause) {
        super(message, cause);
    }
}
