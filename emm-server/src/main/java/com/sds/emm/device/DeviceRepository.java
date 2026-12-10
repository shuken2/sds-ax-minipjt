package com.sds.emm.device;

import java.util.List;
import java.util.Map;

import javax.sql.DataSource;

import org.slf4j.Logger;
import org.springframework.jdbc.CannotGetJdbcConnectionException;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.stereotype.Repository;

import com.sds.emm.support.EmmLog;
import com.zaxxer.hikari.HikariDataSource;
import com.zaxxer.hikari.HikariPoolMXBean;

@Repository
public class DeviceRepository {

    private static final Logger log = EmmLog.of(DeviceRepository.class);

    private final JdbcTemplate jdbc;
    private final DataSource dataSource;

    public DeviceRepository(JdbcTemplate jdbc, DataSource dataSource) {
        this.jdbc = jdbc;
        this.dataSource = dataSource;
    }

    /** 단말 목록. 커넥션을 얻지 못하면 EMM-DB-003 을 남기고 예외를 그대로 던진다. */
    public List<Map<String, Object>> findInventory() {
        try {
            return jdbc.queryForList(
                    "SELECT device_id, model, os_version, status, last_checkin FROM device ORDER BY device_id");
        } catch (CannotGetJdbcConnectionException e) {
            log.error("[EMM-DB-003] DB 커넥션 풀 고갈 {} query=\"selectDeviceInventory\"", poolState(), e);
            throw e;
        }
    }

    private String poolState() {
        if (dataSource instanceof HikariDataSource hikari && hikari.getHikariPoolMXBean() != null) {
            HikariPoolMXBean pool = hikari.getHikariPoolMXBean();
            return "pool=" + hikari.getPoolName()
                    + " active=" + pool.getActiveConnections()
                    + " idle=" + pool.getIdleConnections()
                    + " total=" + pool.getTotalConnections()
                    + " timeoutMs=" + hikari.getConnectionTimeout();
        }
        return "pool=unknown";
    }
}
