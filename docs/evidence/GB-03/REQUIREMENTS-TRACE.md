# GPT12-GB03 요구사항 추적

판정은 이 검토 패치에 대한 것이다. 제품 출시 판정이 아니다.

| 요구사항 | 구현 | 시험 | 예상 | 실제 | 증거 | 판정 |
|---|---|---|---|---|---|---|
| R-17 누락, 오래된 값, 거부, 오류를 구분 | onMissing, onDisconnected, onRevoked, TTL은 경계에 위임. 늦은 개별 오류는 관측 시점의 컨텍스트를 유지. 숫자의 기본값은 없다 | 회차 01 결측, 단절, 철회, 만료와 회차 02 지연 오류 | 0으로 바꾸지 않고, 오래된 오류가 새 값을 지우지 않음 | PASS | jvm-seam-test-r02.log | PARTIAL. SDK 오류 본문 NOT RUN |
| R-18 장애 중 시간과 날짜 | suppressPlatformClock = false. WFF에 코드 없음 | rejectedDelivery 시험 | 시계를 끄지 않음 | PASS | 같은 로그. manifest는 변경 없음 | PARTIAL. 실기기 NOT RUN |
| R-11 모션 감소, AOD, 품질 | deliveredIntent가 null이면 motionAllowed를 공개하지 않음 | 거절된 policy로 stepPublic | 기존 완화를 풀지 않음 | PASS | 같은 로그 | PARTIAL. 프로필 렌더 NOT RUN |
| R-12 상황별 강조 | 기존 step 호출. FSM을 다시 쓰지 않음 | policy 거절 경로만 | null intent는 숫자를 숨김 | PASS | 같은 로그 | PARTIAL. 실제 센서 입력 NOT RUN |
| R-13 건강 지표 | 건강 값을 보호 스트림으로만 다룸. HealthInput을 호출하지 않음 | 철회가 형제 스트림을 지우지 않음 | 범위 밖 값 유지 | PASS | 같은 로그 | NOT RUN. 공식 건강 API |
| R-21 개인정보와 철회 | 보유 결정은 현재 경계와 같을 때만 공개. restart와 다른 세션은 이전 객체를 거절. 이미 복사된 값의 삭제는 주장하지 않음 | 철회, 단절, 만료, 이전 revision, 재시작, 다른 seam, 형제 격리 | 현재가 아닌 핸들은 null. 복사본은 그대로 | PASS | jvm-seam-test-r02.log | PARTIAL. OS 캐시 삭제 지연 NOT RUN |
| R-22 재현 가능한 빌드 | 핀, wrapper 9.3.1, JDK 17, 패치 check. 9.3.1 통과는 도구 승인 아님 | GB03-JVM-R02, GB03-PATCH-01 | 같은 핀에서 20 PASS | PASS | environment.txt, patch-check.log | PARTIAL. 제품 CI는 재실행하지 않음 |
| WO-17~23 데이터 제품 | 연결 순서만 문서화 | 소비자 모듈 시험은 재실행하지 않음 | 기존 콘솔 시험 유지 | NOT RUN | BUILD-WIRING.md를 재사용 | NOT RUN |
| F04 보호 계약 | 계약을 완화하거나 게이트 문서를 바꾸지 않음 | 해당 없음 | HOLD 유지 | HOLD | REMEDIATION-PLAN, BLOCKERS | HOLD |
| C01 실제 통합 | 패치를 적용하지 않음 | Android와 기기 | 미실행 | NOT RUN | — | HOLD |
| R16 공급망 | 인수하지 않음 | 실행하지 않음 | 기존 Codex 경로 유지 | NOT RUN | — | 범위 밖 |
