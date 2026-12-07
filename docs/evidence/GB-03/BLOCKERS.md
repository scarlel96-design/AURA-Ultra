# GPT12-GB03 미해결 차단

이 목록은 중앙 BLOCKERS.md를 대체하지 않는다. 제품 NO-GO, F04/C01 HOLD, 기존 PR HOLD, AUTHORIZATION = None은 그대로다.

| ID | 상태 | 이 회차에서 한 일 | 푸는 조건 |
|---|---|---|---|
| AUD-R04-05 | OPEN | 인수하지 않음 | 기존 Codex R16. GB-03 패치로 닫지 않음 |
| F04 AUD-R03-01 | OPEN | 보호 판정을 재구현하지 않음 | F03 종료와 G01 계약 합의 |
| C01 | HOLD | Android 빌드와 설치를 하지 않음 | 별도 사용자 승인 후 CODEX-FOLLOWUP 적용 |
| PR #2 #3 #5 #6 #7 | HOLD | head를 재확인만 함. #3 0c4890ea, #5 d847028, #6 68f52eb, #7 7501dcf | 총괄 승인 전 병합 금지 |
| 체크아웃 Domain과 fence 핀 불일치 | OPEN | 핀을 임시 디렉터리에서만 컴파일 | 적용 시 6964bd7을 사용. 이 HEAD의 domain을 패치하지 않음 |
| Intelligence 부재 | OPEN | 35df27e를 임시 디렉터리에서만 컴파일 | 제품 트리에 넣기 전 R04 핀에서 domain 사본을 제외 |
| 실기기, Data Layer, Complication SDK | NOT RUN | 호출 계약만 작성 | C01 |
| 중앙 STATUS 지연 | 문서 차이 | 수정하지 않음 | 총괄이 R16과 GB-03 결과를 반영 |
| GB03-R01 smart cast | 검토 코드에서 수정 | r01 FAIL 후 JVM 11 PASS. 회차 02의 20건에도 포함 | 추가 조치 없음 |
| GB03-R02-01..04 | 검토 코드에서 수정. 총괄 재검수 전 | 보유 공개, 비동기 발급, 지연 오류, 표시 유입. 수정 전 10 FAIL, 수정 후 20 PASS | 총괄 검수. 이 패치로 F04/C01을 열지 않음 |

다음 안전한 행동: GPT 총괄이 이 evidence를 검수한다. Codex는 R16이 끝난 뒤에만 CODEX-FOLLOWUP.md의 시작 조건을 다시 읽는다.
