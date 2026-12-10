package com.sds.emm;

import org.springframework.boot.SpringApplication;
import org.springframework.boot.autoconfigure.SpringBootApplication;

/** EMM 서버 목업. Admin 페이지의 '장애 발생' 버튼으로 ERROR 로그를 만든다. */
@SpringBootApplication
public class EmmServerApplication {

    public static void main(String[] args) {
        SpringApplication.run(EmmServerApplication.class, args);
    }
}
