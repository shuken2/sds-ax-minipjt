package com.sds.emm.enroll;

import java.util.Map;
import java.util.concurrent.ConcurrentHashMap;

import org.springframework.stereotype.Component;

/** 등록된 단말의 IMEI 장부. IMEI 하나는 단말 하나에만 등록된다. */
@Component
public class DeviceRegistry {

    /** 이미 등록되어 있는 단말(DEV-0188)의 가상 IMEI. */
    public static final String REGISTERED_IMEI = "990000862470188";
    private static final String REGISTERED_DEVICE_ID = "DEV-0188";

    private final Map<String, String> deviceIdByImei = new ConcurrentHashMap<>();

    public DeviceRegistry() {
        deviceIdByImei.put(REGISTERED_IMEI, REGISTERED_DEVICE_ID);
    }

    public void assertUnique(String imei) {
        String owner = deviceIdByImei.get(imei);
        if (owner != null) {
            throw new DuplicateDeviceException("IMEI가 다른 단말(" + owner + ")에 등록되어 있음");
        }
    }

    public void save(String deviceId, String imei) {
        deviceIdByImei.put(imei, deviceId);
    }
}
