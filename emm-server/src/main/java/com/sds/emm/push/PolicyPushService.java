package com.sds.emm.push;

import org.slf4j.Logger;
import org.springframework.stereotype.Service;

import com.sds.emm.support.EmmLog;

@Service
public class PolicyPushService {

    private static final Logger log = EmmLog.of(PolicyPushService.class);

    private final PushGatewayClient gateway;

    public PolicyPushService(PushGatewayClient gateway) {
        this.gateway = gateway;
    }

    public void deploy(String policyId, String deviceId, String pushToken) {
        try {
            gateway.send(deviceId, "{\"policyId\":\"" + policyId + "\"}");
            log.info("정책 배포 완료 policyId={} deviceId={}", policyId, deviceId);
        } catch (PushTimeoutException e) {
            log.error("[EMM-PUSH-002] 정책 배포 푸시 타임아웃 policyId={} deviceId={} pushToken={} gateway={} timeoutMs={} retry={}/{}",
                    policyId, deviceId, pushToken, PushGatewayClient.GATEWAY, PushGatewayClient.TIMEOUT_MS,
                    PushGatewayClient.MAX_ATTEMPTS, PushGatewayClient.MAX_ATTEMPTS, e);
            throw e;
        }
    }
}
