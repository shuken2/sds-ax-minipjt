package com.sds.emm.admin;

import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.concurrent.ThreadLocalRandom;

import org.slf4j.Logger;
import org.springframework.http.HttpStatus;
import org.springframework.http.ResponseEntity;
import org.springframework.web.bind.annotation.ExceptionHandler;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.PathVariable;
import org.springframework.web.bind.annotation.PostMapping;
import org.springframework.web.bind.annotation.RestController;

import com.sds.emm.auth.TokenValidationFilter;
import com.sds.emm.auth.TokenValidator;
import com.sds.emm.device.DeviceRepository;
import com.sds.emm.enroll.DeviceRegistry;
import com.sds.emm.enroll.EnrollmentService;
import com.sds.emm.push.PolicyPushService;
import com.sds.emm.report.InventoryReportJob;
import com.sds.emm.support.EmmLog;
import com.sds.emm.support.FakeDevice;

/**
 * Admin 페이지(static/index.html)가 부르는 API.
 * 장애 발생 버튼 4개는 각 서비스를 실제로 실패시킨다. ERROR 로그와 스택트레이스는 예외가 난 서비스가 남긴다.
 */
@RestController
public class AdminController {

    private static final Logger log = EmmLog.of(AdminController.class);

    private final DeviceRepository deviceRepository;
    private final EnrollmentService enrollmentService;
    private final PolicyPushService policyPushService;
    private final InventoryReportJob inventoryReportJob;
    private final TokenValidator tokenValidator;
    private final TokenValidationFilter tokenValidationFilter;

    public AdminController(DeviceRepository deviceRepository, EnrollmentService enrollmentService,
            PolicyPushService policyPushService, InventoryReportJob inventoryReportJob,
            TokenValidator tokenValidator, TokenValidationFilter tokenValidationFilter) {
        this.deviceRepository = deviceRepository;
        this.enrollmentService = enrollmentService;
        this.policyPushService = policyPushService;
        this.inventoryReportJob = inventoryReportJob;
        this.tokenValidator = tokenValidator;
        this.tokenValidationFilter = tokenValidationFilter;
    }

    @GetMapping("/api/devices")
    public List<Map<String, Object>> devices() {
        return deviceRepository.findInventory();
    }

    /** scenario: enrollment(EMM-ENR-001), push(EMM-PUSH-002), db(EMM-DB-003), auth(EMM-AUTH-004) */
    @PostMapping("/api/failures/{scenario}")
    public ResponseEntity<Map<String, String>> triggerFailure(@PathVariable String scenario) throws Exception {
        FakeDevice device = FakeDevice.random();
        log.info("장애 시나리오 실행 scenario={} deviceId={}", scenario, device.deviceId());
        switch (scenario) {
            case "enrollment" -> enrollmentService.enroll(device.withImei(DeviceRegistry.REGISTERED_IMEI));
            case "push" -> policyPushService.deploy(
                    "POL-" + ThreadLocalRandom.current().nextInt(2000, 3000), device.deviceId(),
                    FakeDevice.fakePushToken());
            case "db" -> inventoryReportJob.runWithExhaustedPool();
            case "auth" -> tokenValidationFilter.authenticate(
                    device, tokenValidator.issueExpired("FAKE-USER-" + device.deviceId().substring(4)));
            default -> {
                return ResponseEntity.status(HttpStatus.NOT_FOUND).body(Map.of("status", "알 수 없는 시나리오"));
            }
        }
        // 네 시나리오는 모두 예외로 끝나므로 여기까지 오면 장애가 재현되지 않은 것이다
        return ResponseEntity.ok(Map.of("status", "예외가 발생하지 않음", "scenario", scenario));
    }

    /** 예외는 서비스에서 이미 ERROR 로 기록됐다. 여기서는 화면에 보여줄 요약만 돌려준다. */
    @ExceptionHandler(Exception.class)
    public ResponseEntity<Map<String, String>> onFailure(Exception e) {
        Map<String, String> body = new LinkedHashMap<>();
        body.put("status", "예외 발생, ERROR 로그 기록됨");
        body.put("exception", e.getClass().getName());
        body.put("message", String.valueOf(e.getMessage()));
        if (e.getCause() != null) {
            body.put("causedBy", e.getCause().getClass().getName());
        }
        return ResponseEntity.status(HttpStatus.INTERNAL_SERVER_ERROR).body(body);
    }
}
