package com.sds.emm.push;

import java.io.IOException;
import java.io.UncheckedIOException;
import java.net.InetAddress;
import java.net.ServerSocket;
import java.net.Socket;
import java.net.SocketTimeoutException;
import java.nio.charset.StandardCharsets;

import org.slf4j.Logger;
import org.springframework.stereotype.Component;

import com.sds.emm.support.EmmLog;

/**
 * 푸시 게이트웨이 클라이언트.
 * 목업에는 실제 게이트웨이가 없으므로, 연결만 받고 응답하지 않는 소켓을 열어 그쪽으로 보낸다.
 * 읽기 타임아웃(java.net.SocketTimeoutException)은 실제로 발생한 것이다.
 */
@Component
public class PushGatewayClient {

    /** 로그에 적는 게이트웨이 이름 (가상 주소). */
    public static final String GATEWAY = "push-gw.emm.internal:8443";
    public static final int TIMEOUT_MS = 500;
    public static final int MAX_ATTEMPTS = 3;

    private static final Logger log = EmmLog.of(PushGatewayClient.class);

    public void send(String deviceId, String payload) {
        SocketTimeoutException last = null;
        try (ServerSocket silentGateway = new ServerSocket(0, 50, InetAddress.getLoopbackAddress())) {
            for (int attempt = 1; attempt <= MAX_ATTEMPTS; attempt++) {
                try (Socket socket = new Socket()) {
                    socket.connect(silentGateway.getLocalSocketAddress(), TIMEOUT_MS);
                    socket.setSoTimeout(TIMEOUT_MS);
                    socket.getOutputStream().write(payload.getBytes(StandardCharsets.UTF_8));
                    socket.getOutputStream().flush();
                    socket.getInputStream().read(); // 응답이 오지 않아 여기서 타임아웃이 난다
                    return;
                } catch (SocketTimeoutException e) {
                    last = e;
                    log.warn("푸시 게이트웨이 응답 지연 deviceId={} attempt={}/{} timeoutMs={} gateway={}",
                            deviceId, attempt, MAX_ATTEMPTS, TIMEOUT_MS, GATEWAY);
                }
            }
        } catch (IOException e) {
            throw new UncheckedIOException(e);
        }
        throw new PushTimeoutException(
                "푸시 게이트웨이 응답 없음 (" + TIMEOUT_MS + "ms 초과, 재시도 " + MAX_ATTEMPTS + "회 소진)", last);
    }
}
