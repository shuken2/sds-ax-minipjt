package com.sds.emm.report;

import java.sql.Connection;
import java.sql.SQLException;
import java.util.ArrayList;
import java.util.List;
import java.util.Map;

import javax.sql.DataSource;

import org.springframework.stereotype.Component;

import com.sds.emm.device.DeviceRepository;
import com.zaxxer.hikari.HikariDataSource;

/**
 * 단말 현황 리포트 작업.
 * 장애 시나리오에서는 풀의 커넥션을 전부 쥔 채로 조회를 실행한다.
 * 조회가 커넥션을 얻지 못해 HikariCP 가 실제로 SQLTransientConnectionException 을 낸다.
 */
@Component
public class InventoryReportJob {

    private final DataSource dataSource;
    private final DeviceRepository deviceRepository;

    public InventoryReportJob(DataSource dataSource, DeviceRepository deviceRepository) {
        this.dataSource = dataSource;
        this.deviceRepository = deviceRepository;
    }

    public synchronized List<Map<String, Object>> runWithExhaustedPool() throws SQLException {
        int poolSize = dataSource instanceof HikariDataSource hikari ? hikari.getMaximumPoolSize() : 10;
        List<Connection> held = new ArrayList<>();
        try {
            for (int i = 0; i < poolSize; i++) {
                held.add(dataSource.getConnection());
            }
            return deviceRepository.findInventory();
        } finally {
            for (Connection connection : held) {
                try {
                    connection.close();
                } catch (SQLException ignored) {
                    // 반납 실패는 시나리오 결과에 영향이 없다
                }
            }
        }
    }
}
