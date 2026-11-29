# CODEX-RV02-ENTRY-REPAIR R04 — 장애 발생 순서

2026-11-29 KST · R-17/21/22 · WO-17/20/21/23 · 제품 **NO-GO** · 기존 PR **HOLD**. GPT 총괄 독립 검수 대기.

## 사전 확인과 입력

[최신 main](https://github.com/scarlel96-design/AURA-Ultra/commit/ef6b9cc1dbf6c8e6a44ad2c26b895e71a27944a3)의 AGENTS와 [R04 지시서](https://github.com/scarlel96-design/AURA-Ultra/blob/ef6b9cc1dbf6c8e6a44ad2c26b895e71a27944a3/docs/operations/agent-orders/CODEX-RV02-ENTRY-REPAIR-R04.md)를 확인했다. README·STATUS·설계·요구사항·품질·로드맵·SECURITY·DATA_INTELLIGENCE·ADR-008을 대조했다. RESUME·INVARIANTS·TASK_RECORD·VERIFICATION·TEMPLATE·계획·차단점·이력·배정표를 확인했다. R03 지시서·정책·소유자 증거와 [GPT 독립 검수](https://github.com/scarlel96-design/AURA-Ultra/blob/ef6b9cc1dbf6c8e6a44ad2c26b895e71a27944a3/docs/evidence/MID-AUDIT/CODEX-RV02-ENTRY-REPAIR-R03-REVIEW.md)를 검토했다. 재개 시 같은 main SHA에서 필수 문서를 새로 읽었다.

| 항목 | 정확한 값 |
|---|---|
| R04 브랜치 | `codex/rv02-entry-repair-r04` |
| 부모 | R03 증거 `b4fc387d4202af06b1e429e3b5b91ca05bfb1719` |
| 기존 Intelligence | `30470a3c91081cab7440a699760eaf2ae330ada7` · 34개 파일 |
| 로컬 및 [원격 소스](https://github.com/scarlel96-design/AURA-Ultra/commit/174dcf56f6a598a343e836b6974543b88cf27fac) | 로컬 `601748b49df6b68aafab3920cce0997aa48434b2`, 원격 `174dcf56f6a598a343e836b6974543b88cf27fac` |
| 두 소스의 루트 | `b695903ea7309fe858342e23daf4aaade4e0fb7e` |
| 후보 Intelligence | `644d3725452df27c54cb534656616b0659054cd0` · 36개 파일 |
| 승인 Domain 합성 핀 | `6964bd7d0111180242447addba378f480b2049eb`의 `4b151ff2e29d54086e316c15e42f1e91d188c716` · 27개 파일 |
| GPT 독립 probe 소스 | 감사 ref `e3e9f2d3b24d4ca368f0fd80b05058041ab2b190`, blob `7ab26013ff65506eef53f2689cb78e101c764357` 동일 |

후보의 소스 변경은 `ProtectedBoundary.kt`, Intelligence 계약, 원본 probe 및 새 집중 시험이다. 기존 Domain·Intelligence 시험 파일이나 단언을 변경하지 않았다. 이전 materializer로 별도 합성을 만들었다. 로컬 R02 객체와 원격 Domain 핀의 트리가 일치한다. [합성 manifest](composite-manifest.json)의 67개 경로, Git 모드, blob 및 SHA-256을 확인했다. 원래 브랜치의 Domain 경로를 변경하지 않았다.

Grok 작업 종료 기록을 확인했다. 원본 작업트리의 HEAD와 9개 수정·미추적 파일을 이전 기록과 대조했다. [로컬 비교](grok-after.json)와 [원격 상태](remote-preflight.json)를 남겼다. Domain 후보, Grok, 공통 CI, 기존 PR과 main을 수정하지 않았다.

## 장애 순서 규칙

- 장애를 관측할 때 현재 권한 문맥, Domain 발급 경계와 스트림 순서를 함께 기록한다. 지연된 처리에서 새 cutoff를 만들지 않는다.
- 장애 이후 발급 capability가 발표한 최신 값이 있으면 `REJECTED/STALE_FAULT`를 반환한다. 새 철회는 없다. 장애 전 capability의 늦은 완료는 복구가 아니다.
- 적용 가능한 장애는 오래된 상태만 제거한다. 새 열린·대기 영수증과 각 수명·시도 예산은 유지한다. 새 대기 관측의 revision과 스트림 시각 상한은 유지한다.
- 철회 순서는 장애 시점 순서와 제거된 상태 순서의 최댓값이다. 더 새 영수증의 순서를 소비하지 않는다. 더 높은 순서의 기존 철회도 덮지 않는다.
- scope, stream, 발급 인스턴스, 세대, 권한 상태, 잠금 및 최신 단일 사용 문맥 검사를 유지한다. 발급 경계가 없으면 권한이 확인된 새 세대까지 닫는다.

## 실제 결과

| ID | 독립 Linux 기준선 (R03) | R04에서 실행한 동일 probe |
|---|---|---|
| 정상 대조 | 즉시 장애 철회, 사전 발급 거절, 새 값 7.0 공개 | PASS |
| R03-FAULT-ORDER-01 | WITHDRAWN, 현재 값 null, sibling 9.0 | REJECTED/STALE_FAULT, 철회 null, 현재 7.0, sibling 9.0, 세대 1 |
| R03-FAULT-ORDER-02 | 사전·사후 발급 모두 FAULT_FENCE | 사전 거절, 사후 ACCEPTED, 세대 1 |

[독립 Linux 원본 job](https://github.com/scarlel96-design/AURA-Ultra/actions/runs/46245709954/job/141292253012)의 실패 2건을 재사용했다. R04 Windows에서 probe 원본을 byte 단위로 유지하고 JUnit으로 세 사례를 호출했다. [정확한 출력과 시험 목록 대조](identity-verification.log)가 세 결과를 확인했다.

Windows JDK 17 / Gradle 9.3.1 clean 합성 시험: **Domain 113, Intelligence 164 PASS**. 기존 Intelligence 147개와 신규 17개다. 실패·오류·건너뜀 0이다. [XML](junit/)과 [정확한 식별자](exact-junit-identities.tsv)를 보존했다. 신규 시험은 혼재 상태, 장애 후 복구, 권한 세대, 재시도, 두 만료 경계, 스트림 격리 및 포화를 다룬다.

첫 후보 시험은 신규 fixture 1건에서 실패했다. 권한 부여 전에 문맥을 잡아 이후 세대에 적용한 입력이었다. 같은 세대의 대기 보존을 시험하도록 capture 전 grant를 설정했다. 원래 외부 probe, 기존 시험과 생산 소스는 그 조정에서 바꾸지 않았다. [첫 Gradle 로그](first-intelligence.log)와 [실패 XML](first-Rv04FaultOrderTest.xml)을 보존했다. 첫 mutation 실행은 최종 수치에 포함하지 않았다.

최종 합성 결함 주입 8건은 모두 목표 검증을 실패시켰다. 7건은 JUnit 단언이다. 1건은 원본 독립 probe의 `check` 실패이며 메시지까지 일치했다. Gradle 종료 코드는 모두 1이다. [묶음 A](mutations-final-a/summary.json)·[묶음 B](mutations-final-b/summary.json)와 원본 XML을 보존했다. 별도 작업 복사본의 역패치는 65개 파일과 원본 Intelligence 34개 파일을 복구했다. 기존 Intelligence **147 PASS**를 다시 확인했다.

## 인계

G0 입력·소유권 대조. G1 독립 실패 2건 및 정상 대조군 확인. G2 결함 주입 8/8. G3 Windows 합성·역패치 회귀 성공. G4 실제 SDK·소비자·동시성·실기기 NOT RUN. G5 코드 및 증거 자체 검토; GPT 독립 검수 대기. G6 XML·파일 대조 완료. G7 별도 R04 후보와 증거 제출.

R04 Linux 전체 합성은 **NOT RUN**이다. 공통 CI 등록을 바꾸지 않았다. GPT 총괄은 후보 Intelligence 및 승인 Domain 트리를 사용해 독립 Linux 합성과 신규 인벤토리를 검토한다. 제품 **NO-GO**와 PR **#2/#3/#5/#6/#7 HOLD**를 유지한다.
