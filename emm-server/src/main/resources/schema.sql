CREATE TABLE device (
    device_id    VARCHAR(16) PRIMARY KEY,
    model        VARCHAR(32) NOT NULL,
    os_version   VARCHAR(32) NOT NULL,
    status       VARCHAR(16) NOT NULL,
    last_checkin VARCHAR(32) NOT NULL
);
