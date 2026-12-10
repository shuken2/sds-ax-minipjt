package com.sds.emm.enroll;

import org.slf4j.Logger;
import org.springframework.stereotype.Service;

import com.sds.emm.support.EmmLog;
import com.sds.emm.support.FakeDevice;

@Service
public class EnrollmentService {

    private static final Logger log = EmmLog.of(EnrollmentService.class);

    private final DeviceRegistry registry;

    public EnrollmentService(DeviceRegistry registry) {
        this.registry = registry;
    }

    public void enroll(FakeDevice device) {
        try {
            registry.assertUnique(device.imei());
            registry.save(device.deviceId(), device.imei());
            log.info("기기 등록 완료 deviceId={}", device.deviceId());
        } catch (DuplicateDeviceException e) {
            EnrollmentException failure = new EnrollmentException("기기 등록 실패: 이미 등록된 IMEI", e);
            log.error("[EMM-ENR-001] 기기 등록 실패 deviceId={} imei={} phone={} email={} reason=\"이미 등록된 IMEI\"",
                    device.deviceId(), device.imei(), device.phone(), device.email(), failure);
            throw failure;
        }
    }
}
