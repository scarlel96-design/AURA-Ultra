# CODEX-RV02-ENTRY-REPAIR R03 — Intelligence 보호 경계

2026-11-29 KST · R-17/21/22 · WO-17/20/21/23 · 제품 **NO-GO** · 기존 PR **HOLD**. GPT 총괄 독립 검수 대기.

## 기준과 범위

최신 [main](https://github.com/scarlel96-design/AURA-Ultra/commit/a1287a24f66722973cd00579165f363ed80da673)의 AGENTS 및 [R03 지시서](https://github.com/scarlel96-design/AURA-Ultra/blob/a1287a24f66722973cd00579165f363ed80da673/docs/operations/agent-orders/CODEX-RV02-ENTRY-REPAIR-R03.md)를 사용했다. STATUS, RESUME, INVARIANTS, TASK_RECORD, VERIFICATION, TEMPLATE, GPT 계획·차단점·이력·배정표를 확인했다. README, 아키텍처, 요구사항, 품질 게이트, ROADMAP, SECURITY, DATA_INTELLIGENCE, ADR-008, 원 R01/R02 지시서 및 RV02 리뷰를 확인했다. R02 소유자 기록과 독립 CI 원본을 대조했다. [확인 당시 원격 상태](remote-preflight.json)를 보존한다.

사용자가 Intelligence 한정 개발과 [완료·재시도 정책](POLICY-REVIEW.md)을 승인했다. 승인은 정해진 시험 시각 조정을 포함한다. 수정은 `ProtectedBoundary.kt`, 해당 계약 문서, 원본 집중 시험 3개 파일, 신규 시험·주입 도우미와 등록 시험의 승인된 fixture에 한정했다. Domain, 로드맵, 공유 검사기, CI, 의존성, SDK, 기존 PR을 변경하지 않았다.

| 항목 | 고정 값 |
|---|---|
| 후보 브랜치 | `codex/rv02-entry-repair-r03` |
| 기준 부모 | `718ffdbc1a61a6978254156d7d45f0780bcf0fc0` |
| 기존 Intelligence 트리 | `dcd75fb4809140dfe806c8f504da08cd565630eb` · 29개 파일 |
| R03 로컬 소스 커밋 | `9e1461789c0196aee24a1fe88b9fdcadcb27f47c` |
| [R03 원격 소스 커밋](https://github.com/scarlel96-design/AURA-Ultra/commit/d6501ef61218e737d2c7f8c877d99cedd1c74618) | `d6501ef61218e737d2c7f8c877d99cedd1c74618` · 같은 부모와 루트 트리 |
| 검사한 소스 루트 트리 | `78c25cd4901874b4f336829e4b1e8005ff772a72` |
| 후보 Intelligence 트리 | `30470a3c91081cab7440a699760eaf2ae330ada7` · 34개 파일 |
| 시험 합성에 적용한 승인 Domain | `6964bd7d0111180242447addba378f480b2049eb`, 트리 `4b151ff2e29d54086e316c15e42f1e91d188c716` · 27개 파일 |

로컬 R02 체크아웃 `3c842354b197a5f074c419c262d0f1140b28fd67`의 루트 및 Domain 트리는 원격 핀과 일치했다. 합성은 모든 파일을 Git blob에서 읽었다. [파일·모드·해시 목록](composite-manifest.json)의 65개 파일을 실행 전후 검증했다. 기존 materializer와 브랜치의 Domain 경로는 그대로다. [R02 독립 Linux CI](https://github.com/scarlel96-design/AURA-Ultra/actions/runs/46242078584/job/141280926857)는 같은 Domain 트리에서 Kotlin 113개와 checker 30개에 성공했다. 이 결과는 R03 Linux 실행과 분리한다.

Grok 종료 기록을 확인했다. 원래 worktree HEAD `7501dcfe990c7f16123b8fdc44a90baf7354533b`의 수정 6개와 미추적 3개는 시작과 종료 확인에서 R02 기록과 일치했다. [최종 로컬 비교](grok-after.json)를 남겼다. 원본 집중 시험은 이미 독립 scratch에 보존된 파일을 사용했다. 3개 blob이 R01 증거에 기록된 원본과 일치한다.

## 변경과 시험 근거

| 항목 | 구현 결과 | 원본 집중 시험 |
|---|---|---|
| C2 / ENTRY-TIME-01 | 성공 접수·공개·읽기 시각의 스트림 상한을 유지한다. 이른 최종 읽기는 같은 세대에서 값을 철회한다. | `laterFinalReadThenEarlierTickAtOrAfterAcceptedAt` PASS |
| C3 / ENTRY-REGRANT-01 | 새 begin 전에 이전 세대 열린 영수증을 정리한다. | `freshBeginAfterDirectRegrantWithOldOpenReceipt` PASS |
| C3 / ENTRY-REGRANT-02 | 이전 세대의 슬롯만 정리한다. 새 세대의 gait 및 무관 scope의 steps를 유지한다. | `oldPublishedSiblingCheckKeepsFreshGeneration` PASS |
| C1 / ENTRY-FAULT-01 | 신뢰된 현재 fault에 Domain 발급 경계를 묶는다. 같은 세대의 사전 발급 및 경계에 해당하는 capability를 거절한다. | `preFaultCapabilityFirstBeginAfterFaultFailsClosed` PASS |

정상 완료 하나만 공개 대기로 전환한다. 최대 6회 접수, 발급 시 고정 마감, 취소·출처·권한 무효화에 따른 종료를 검증했다. 영수증 마감과 관측 TTL을 분리했다. 미등록 권한, 위조·외부·오래된 문맥, 시각·발급 상한, 스트림 격리 및 동등 시각을 시험했다. 실제 SDK는 연결하지 않았다.

[승인된 기존 시험 diff](legacy-test-times.diff)는 한 시험의 시간 fixture만 바꾼다. 보호 조건, 시험 이름 및 단언 수와 기대값은 유지했다. 후속 gait 격리 읽기는 그 스트림의 기존 공개 시각인 02:00이다. pulse 0 값 복구도 02:00에 수행했다. 이 시각은 pulse의 검증된 최종 상한 01:00 이상이다. 02:00에 받은 별도 관측의 만료는 03:00이다. 기존 만료 관측의 재사용이 없다. `exactOldGaitReadAt0010WithdrawsAfter0200WithoutTouchingPulse`는 기존 이른 시각을 별도로 실행했다. 원본 집중 시험 7개는 단언을 포함해 수정하지 않았다.

## 실행 증거

| 구분 | 결과 | 원본 |
|---|---|---|
| 과거 기준선 재사용 | Domain 102, Intelligence 124 PASS. 집중 7개에서 단언 실패 4개. | [R01 보고서](../CODEX-RV02-ENTRY-REPAIR/REPORT.md) |
| Windows R03 합성 | Domain **113 PASS**. Intelligence **147 PASS**: 등록 124, 원본 집중 7, 신규 16. 실패·오류·건너뜀 0. | [Domain 로그](domain.log), [Intelligence 로그](intelligence.log), [JUnit](junit/), [정확한 목록](exact-junit-identities.tsv) |
| 검증기와 장기 회귀 | 기존 식별자 정확히 일치. 과거 실패 4개 및 `longRunKeepsInvariants` PASS. | [교차 대조](identity-verification.log) |
| 결함 주입 | **10/10 검출**. 각 실행은 기대한 단언에서 실패했다. 각 Gradle 종료 코드 1, 오류·건너뜀 0. 임시 소스를 매번 복구했다. | [묶음 A](mutations-a-retry/summary.json), [묶음 B](mutations-b/summary.json), [독립 XML 대조](mutation-verification.log) |
| 롤백 | 별도 합성에서 역패치 후 60개 파일 검증. Intelligence 원본 29개 파일 및 등록 시험 124 PASS. | [역패치 로그](rollback-exact-apply.log), [시험 로그](rollback.log), [등록 검증](rollback-inventory.log) |
| Linux R03 합성 | NOT RUN. R03 브랜치는 현행 RV02 복합 CI에 등록되어 있지 않다. 이 호스트의 WSL 접근은 거부됐다. | [원격 기록](remote-preflight.json) |

원격 소스 커밋의 문서 예산과 Windows 재현성 워크플로는 성공했다. [AURA Bootstrap](https://github.com/scarlel96-design/AURA-Ultra/actions/runs/46244337306/job/141287962533)의 APK 빌드 단계는 Maven Central `httpmime:4.5.6` 다운로드 HTTP 429로 실패했다. 이 작업은 R03 합성 시험을 실행하지 않았다.

## 독립 검수 인계

G0: 정확한 입력과 범위 대조. G1: 네 결함의 원본 집중 시험이 성공했다. G2: 실제 단언으로 결함 주입 10/10을 검출했다. G3: Windows 정확한 합성 및 복구 시험 성공. G4: 실제 SDK·소비자·동시 호출·기기 NOT RUN. G5: Codex 소스/증거 재검토, GPT 독립 검수 대기. G6: Windows 원본 XML과 소스 목록 대조, R03 Linux는 미검증. G7: R03 별도 후보와 증거를 제출한다. 중앙 파일 갱신은 GPT 총괄이 판단한다.

GPT 총괄은 후보 Intelligence 트리와 승인 Domain 트리를 고정한다. [정확한 시험 목록](exact-junit-identities.tsv)에서 원본 집중 7개 및 신규 16개를 검토한다. 기존 엄격 검사기를 유지하고 R03 전용 등록 및 Linux 합성 실행을 검토한다. 실제 SDK와 소비자 통합은 별도 게이트다. 제품 **NO-GO**, 기존 PR **#2/#3/#5/#6/#7 HOLD**를 유지한다.
