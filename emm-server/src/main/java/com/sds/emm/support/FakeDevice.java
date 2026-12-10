package com.sds.emm.support;

import java.util.concurrent.ThreadLocalRandom;

/**
 * 로그에 찍을 가상 단말 정보. 전부 지어낸 값이고 실제 단말, 사용자와 무관하다.
 * 형식은 고정 샘플 로그와 같다: IMEI 15자리(990000...), 전화 010-0000-XXXX, 이메일 @example.com.
 */
public record FakeDevice(String deviceId, String imei, String phone, String email) {

    private static final String IMEI_PREFIX = "99000086247";

    public static FakeDevice random() {
        ThreadLocalRandom r = ThreadLocalRandom.current();
        int no = r.nextInt(500, 1000);
        return new FakeDevice(
                String.format("DEV-%04d", no),
                IMEI_PREFIX + String.format("%04d", r.nextInt(10000)),
                String.format("010-0000-%04d", r.nextInt(10000)),
                String.format("user%04d@example.com", no));
    }

    public FakeDevice withImei(String otherImei) {
        return new FakeDevice(deviceId, otherImei, phone, email);
    }

    /** 가상 푸시 토큰. 샘플 로그의 fcm_FAKE_... 꼴이다. */
    public static String fakePushToken() {
        String chars = "ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz23456789";
        ThreadLocalRandom r = ThreadLocalRandom.current();
        StringBuilder sb = new StringBuilder("fcm_FAKE_");
        for (int i = 0; i < 20; i++) {
            sb.append(chars.charAt(r.nextInt(chars.length())));
        }
        return sb.toString();
    }
}
