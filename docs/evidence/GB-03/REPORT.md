# 작업 보고서 — GPT12-GB03 / 회차 02
상태: PARTIAL
일자, 작업자, 검토자: 2026-12-07, Grok Build, 자기 재검토. 독립 검수 아님.
기준 브랜치/HEAD: audit/gpt12-integration-preflight @ 49c37be203ebf9ef79135b44a6a5c8beb7924918
PRE-FLIGHT: PASS, 범위 한정. 아래 문서를 이 SHA에서 읽었다. 활성 작업은 F03 R16 계속, F04/C01 HOLD, 제품 NO-GO. 기존 제품 FAIL은 유지한다.
검증 대상 코드 SHA: 제품 소스를 바꾸지 않았다. 검토 모듈은 Domain 6964bd7d0111180242447addba378f480b2049eb와 Intelligence 35df27efe26540cd9b81a65fa6bde2962fe5ceac에 대해 컴파일했다.
관련 요구사항 / WO / GPT ID: R-11, R-12, R-13, R-17, R-18, R-21, R-22. WO-17~23, WO-33. GPT-12 F04/C01 선행. R16은 범위 밖.
관련 정본 문서: AGENTS.md, STATUS, ROADMAP, MASTER_ARCHITECTURE, REQUIREMENTS, QUALITY_GATES, GPT-12, PROJECT_INVARIANTS, agent-orders/README, REMEDIATION-PLAN, DATA_INTELLIGENCE, ADR-008.
작업 목표, 포함/제외 범위: Domain과 Intelligence를 제품 소비자에 붙일 때 호출할 소스 변경안과 검토용 패치를 만든다. 제품 모듈, 중앙 문서, 게이트, 기존 PR, R16 공급망 작업은 제외한다.
선행 조건 및 이전 실패: F03 AUD-R04-05 OPEN. F04 AUD-R03-01은 G01 계약과 F03 전 구현 착수 금지. C01은 별도 승인. 이 회차는 그 금지를 유지하고, 승인 후 적용할 패치만 검증했다.
변경 파일 소유권 / 변경 영향: 신규 소유는 docs/evidence/GB-03/** 뿐이다. 제품 동작은 변하지 않는다.
참조 자료: 저장소 핀과 기존 PR #3 #5 #6 #7. 확인일 2026-12-07.
가정 / 위험 / 승인 필요 사항: AUTHORIZATION = None. 패치를 제품 트리에 적용하는 것은 승인되지 않았다. PolicyCandidates.documented()와 시험용 receipt lifetime 10000ms는 승인된 제품 상수가 아니다. Gradle 9.3.1로 이 검토 모듈이 통과한 것은 과거 실행 기록이다. F03이나 제품 도구 체계의 승인이 아니다.
성공 기준 / 롤백 방법: 패치가 기존 파일과 충돌하지 않고, 핀 소스에 대해 JVM 시험이 통과한다. 롤백은 이 evidence 커밋을 버리며, 제품 파일은 원래 없다.

## PRE-FLIGHT에서 읽은 문서
AGENTS.md, docs/STATUS.md, docs/ROADMAP.md, docs/MASTER_ARCHITECTURE.md, docs/REQUIREMENTS.md, docs/QUALITY_GATES.md, docs/operations/RESUME_PROTOCOL.md, PROJECT_INVARIANTS.md, TASK_RECORD_PROTOCOL.md, VERIFICATION_PROTOCOL.md, TASK_REPORT_TEMPLATE.md, GPT_EXECUTION_PLAN.md, BLOCKERS.md, WORK_LOG.md의 관련 항목, GPT-12.md, agent-orders/README.md, evidence/MID-AUDIT/REMEDIATION-PLAN.md, DATA_INTELLIGENCE.md, modules/domain/docs/INTERFACE_CONTRACT.md.

직접 의존 증거: GPT-12 R01 inventory, INTEGRATION-PREFLIGHT, PROTECTED-CONSUMER-PREFLIGHT, GPT-CONSOLE-PREP/BUILD-WIRING.md, GPT-CONSUMER-PREP, R16 reservation preflight, RV02 R04 review. evidence/archive는 열지 않았다.

## STATUS와 최신 증거의 차이
중앙 STATUS는 2026-11-29 체크포인트다. 정본 main, 검증 코드 b7c8542123901cc49430a35f696a01e21efba915, 다음 행동을 GPT-12 R07 Codex 진단으로 적는다. 출시 NO-GO와 PR HOLD는 최신 증거와 같다.

이 브랜치 HEAD 49c37be203ebf9ef79135b44a6a5c8beb7924918는 2026-12-07 R16 mount plan 커밋이다. main HEAD는 aaa3bbc9ff523f05d900bef79a6e1988eca4e01a이고, 기준 커밋과 diverged다. ahead 43, behind 2. main의 최신 완료 CI는 Bootstrap 46600114953, doc 46600114781, Windows 46600114918, 모두 SUCCESS, head aaa3bbc9다. STATUS가 인용하는 46117540962 대역이 아니다.

R08 이후 R16 증거는 STATUS의 "다음 행동"에 반영되지 않았다. 최신 R16 문서는 AUTHORIZATION=None, AUD-R04-05 OPEN, F04/C01 HOLD, 기존 PR HOLD, 제품 NO-GO를 유지한다. 중앙 STATUS, WORK_LOG, BLOCKERS는 GPT 소유라 이 회차에서 수정하지 않았다.

## 구현 및 결정
| 파일·모듈 | 변경 및 이유 | 관련 요구사항 | 확인할 영향 |
|---|---|---|---|
| docs/evidence/GB-03/review-module/** | 신규 JVM 모듈 후보. ProtectedBoundary와 step만 호출한다. | R-17, R-18 | 제품 빌드에 포함되지 않음 |
| docs/evidence/GB-03/patches/product-seam.patch | 위 모듈을 modules/product-seam으로 추가하는 패치. 기존 파일 수정 없음. | R-22 | git apply --check exit 0. 적용하지 않음 |
| 제품 소스, settings.gradle.kts, apps/watchface | 변경 없음. WFF hasCode=false 유지. | R-18, R-22 | Android 빌드 NOT RUN |

결정: 보호 판정은 Domain Authority와 Intelligence ProtectedBoundary, revision, freshness에 둔다. 어댑터는 상태별로 그 API를 고르고, 판정 공식을 다시 쓰지 않는다. 보호 값은 OfflineFallback, WeatherRecovery, ComplicationProjection, HealthInput으로 보내지 않는다. 그 모듈은 Gradle 기술자가 없고, 기존 준비 문서가 보호 데이터와 섞지 말라고 이미 정했다.

시도한 접근과 실패 원인: 회차 01의 첫 컴파일은 ProtectionDecision.receipt의 모듈 밖 smart cast로 실패했다. 지역 변수로 받은 뒤 재시험했다. 로그 verification/jvm-seam-test-r01-compile.log.

회차 02는 독립 검수의 GB03-R02-01부터 04를 수정 전에 재현했다. 수정 전 시험은 21건 중 10건 실패, exit 1이다. 기존 11건은 그 실행에서도 통과했다. 실패 원본은 verification/junit/TEST-io.github.scarlel96.aura.seam.ProductSeamTest-r02-red.xml 과 verification/jvm-seam-test-r02-red.log 다.

수정은 검토 모듈만 고친다. Domain과 Intelligence 알고리즘은 바꾸지 않았다. 보유한 ProtectionDecision은 현재 read와 같은 공개 기록일 때만 값을 돌려준다. 이미 호출자가 복사한 값은 지우지 않는다. 비동기 권한은 beginCheck와 completeCheck, 비동기 수집은 beginAcquisition과 completeAcquisition이다. 지연된 콜백은 티켓과 receipt를 새로 만들지 않는다. 동기 onTrustedPlatformCheck와 submitCurrent는 요청과 완료가 같은 호출일 때만 남긴다. 개별 오류는 observeStreamFault로 시점을 고정하고 reportStreamFault로 나중에 적용한다. onDisconnected와 onMissing은 현재 연결 사건이라 그 시점에 캡처한다. stepPublic은 공개 표시 인자만 받고, 보호 숫자는 stepProtected가 현재 스칼라만 복사한다. DisplayRelease에는 보호 결정, 보호 기록, 원본 관측을 넣지 않는다.

사용법: [CODEX-FOLLOWUP.md](CODEX-FOLLOWUP.md). 제품 루트 settings에 include하지 않는다.

## 요구사항 및 검증 추적표
상세 표는 [REQUIREMENTS-TRACE.md](REQUIREMENTS-TRACE.md). 이 회차의 시험은 검토 모듈의 JVM 시험이다. 실기기와 Android 제품 빌드는 NOT RUN이다.

## 검증 결과
| 시험 ID | 필수/선택 | 종류 | 명령·대상 버전 | 기대 결과 | 실제 결과 | 판정 | 로그 |
|---|---|---|---|---|---|---|---|
| GB03-JVM-01 | 필수, 검토 코드 | JVM 단위 | JAVA_HOME=Temurin 17.0.20.1, gradlew 9.3.1 -p product-seam test. Domain 6964bd7, Intelligence 35df27e | 회차 01 시험 통과 | 11 tests, 0 failures, 0 skipped, 0 errors. exit 0 | PASS, 회차 01 | verification/jvm-seam-test.log, verification/junit/TEST-io.github.scarlel96.aura.seam.ProductSeamTest.xml |
| GB03-COMPILE-R01 | 필수 | 컴파일 | 같은 명령의 첫 실행 | 컴파일 성공 | smart cast 오류, exit 1 | FAIL, 같은 변경에서 수정 후 GB03-JVM-01 PASS | verification/jvm-seam-test-r01-compile.log |
| GB03-JVM-R02-RED | 필수, 재현 | JVM 단위 | 같은 JDK와 wrapper. 수정 전 검토 모듈. --offline | 네 결함이 실패로 보여야 함 | 21 tests, 10 failures, 0 errors, 0 skipped. exit 1. 기존 11건은 통과 | FAIL, 수정 전 기준선 | verification/jvm-seam-test-r02-red.log, verification/junit/TEST-io.github.scarlel96.aura.seam.ProductSeamTest-r02-red.xml |
| GB03-JVM-R02 | 필수, 검토 코드 | JVM 단위 | 같은 JDK와 wrapper. 수정 후. --offline | 기존 11건과 추가 시험 통과 | 20 tests, 0 failures, 0 errors, 0 skipped. exit 0 | PASS | verification/jvm-seam-test-r02.log, verification/junit/TEST-io.github.scarlel96.aura.seam.ProductSeamTest-r02.xml |
| GB03-PATCH-01 | 필수 | 정적 | git apply --check patches/product-seam.patch. 재구성 5개 파일과 review-module LF 바이트 비교 | exit 0, 기존 파일 무변경, 5/5 일치 | exit 0, mismatches 0 | PASS | verification/patch-check.log |
| GB03-SCAN-01 | 필수 | 소스 검사 | ProductSeamTest.sourceScanRejectsPlatformAndReimplementedProtection | 금지 호출 없음. DisplayRelease에 보호 원본 없음 | PASS, GB03-JVM-R02에 포함 | PASS | 같은 JUnit XML |
| Domain 113 + Intelligence 164 = 277 | 기존 증거, 합계 | JVM | 이 회차에서 재실행하지 않음 | 기존 기록 유지. Intelligence만 277이 아님 | NOT RUN | NOT RUN | R01 inventory와 RV02 R04 review |
| Android 제품 빌드 | 금지된 범위 | 기기/AGP | 실행하지 않음 | — | NOT RUN | NOT RUN | — |
| 실기기, Data Layer, Complication SDK | C01 승인 전 | 실기기 | 실행하지 않음 | — | NOT RUN | NOT RUN | — |

환경 및 도구 버전: [verification/environment.txt](verification/environment.txt).
총 시험 수, PASS, FAIL, SKIP, NOT RUN, PENDING: 회차 02 수정 후 검토 모듈 20 PASS, 0 FAIL, 0 SKIP. 그중 11건은 회차 01 시험이다. 수정 전 재현은 10 FAIL, exit 1. 회차 01 컴파일 1 FAIL은 그 회차에서 해소됐다. 제품 회귀와 실기기는 NOT RUN. Gradle 9.3.1 통과를 도구 체계 승인으로 읽지 않는다.
CI 실행 ID / head SHA: 이 작업용 CI를 시작하지 않았다. main의 최신 완료 run은 위 STATUS 차이 절. 커밋 메시지에 [skip ci]를 넣어 제품 workflow를 다시 돌리지 않는다.
정상/실패/경계/회귀: 현재 값 공개, 권한 철회 후 다른 스트림 유지, 결측과 단절의 0 치환 금지, 중복과 오래된 revision 거절, 만료 입력 미공개, 이력·예측·미부여 거절, 재시작 후 값 삭제, 거절된 step의 숫자 미공개, 패딩 토큰 거절.
검사 도구의 실패 검출: source scan은 android import, deriveStatus, applyRevision, validateObservation, chooseOfflineFallback, projectFixture, inspectHealthInput, 시계 직접 호출을 거절한다. 시험이 변조 문자열 세 건을 검출한다.
실기기 및 성능 시험 미실시 이유: C01과 기기 승인이 없고, 이 작업은 Android 제품 빌드와 설치를 금지한다.

## 구현 후 검토
검토 유형: 자기 재검토.
검토 대상 diff: docs/evidence/GB-03/** 만. 제품 diff 없음.
| 결함 ID | 심각도 | 위치·재현 | 증거 | 수정/이관 | 재검증 |
|---|---|---|---|---|---|
| GB03-R01 | P2, 검토 코드 | receipt 공개 속성의 모듈 밖 smart cast | r01 로그 | 지역 변수로 수정 | GB03-JVM-01 PASS. 회차 02에서도 통과 |
| GB03-R02-01 | P1, 검토 코드 | 철회 뒤 보유 결정이 이전 값을 반환 | r02 red XML | 현재 read와 같은 기록만 공개. 복사본 삭제는 주장하지 않음 | GB03-JVM-R02 PASS |
| GB03-R02-02 | P1, 검토 코드 | 결과 도착 때 티켓과 capability를 새로 발급 | r02 red XML | beginCheck, completeCheck, beginAcquisition, completeAcquisition | GB03-JVM-R02 PASS |
| GB03-R02-03 | P2, 검토 코드 | 전달 시점에 캡처한 오류가 새 공개 값을 삭제 | r02 red XML | observeStreamFault의 시점을 유지. 현재 단절은 onDisconnected | GB03-JVM-R02 PASS |
| GB03-R02-04 | P2, 검토 코드 | stepPublic이 임의 샘플의 보호 숫자를 통과시킴 | r02 red XML | stepPublic은 공개 인자만. stepProtected는 현재 스칼라만 | GB03-JVM-R02 PASS |

독립 검토자가 승인하지 않았다. 제품 GO로 읽지 않는다.

## 종료 게이트
| 게이트 | 결과 | 증거 또는 미적용 사유 |
|---|---|---|
| G0 사전 검증 | PASS, 범위 한정 | 이 보고서의 PRE-FLIGHT. 제품 NO-GO는 그대로 |
| G1 구현/요구사항 | PARTIAL | 호출 경로와 패치는 있다. 실제 소비자 연결은 없다 |
| G2 검증 도구 | PASS, 검토 시험에 한정 | 소스 검사의 양성 11건과 변조 검출 |
| G3 시험/회귀 | PARTIAL | 검토 모듈 20 PASS. 기존 합계 277은 Domain 113 + Intelligence 164이며 재실행하지 않음. 제품 CI는 NOT RUN |
| G4 분야별 검증 | PARTIAL | 데이터 경계는 JVM. WFF, 그래픽, 전력, SDK, 기기는 NOT RUN |
| G5 별도 재검토 | PARTIAL | 자기 재검토만. GB03-R01 수정 후 재시험 |
| G6 증거 및 판정 | PARTIAL | 로그, 핀, exit code를 기록. 제품 NO-GO |
| G7 문서/재개 | PARTIAL | 이 evidence와 후속 지시. 중앙 STATUS는 제안만 있고 수정하지 않음 |

최종 작업 판정 및 이유: PARTIAL. Codex가 F03 종료 후 적용할 호출 코드와 패치, JVM 증거는 준비됐다. F04/C01 통합 자체는 시작하지 않았다.
제품 출시 판정: NO-GO. 변경 없음.
미해결 장애 / 이관: [BLOCKERS.md](BLOCKERS.md), [CODEX-FOLLOWUP.md](CODEX-FOLLOWUP.md).
다음 작업: GPT 총괄의 독립 검수. Codex는 R16을 이 패치와 섞지 않는다.
STATUS / WORK_LOG / BLOCKERS: 수정하지 않음. 중앙 문서 제안은 아래에만 둔다.
저장소 반영 확인: 커밋 후 원격 blob를 다시 읽어 SHA256SUMS와 대조한다. 보고서 본문에 자기 커밋 SHA를 적지 않는다.

## 중앙 문서 갱신 제안 — 적용하지 않음
STATUS의 다음 행동 칸만, 총괄이 별도 커밋으로 바꿀 문구:

GPT12-GB03 검토 패치는 docs/evidence/GB-03. 제품 소스 미변경. F03 R16과 AUD-R04-05는 계속 OPEN. F04/C01 HOLD. 기존 PR HOLD. 제품 NO-GO. 기준 브랜치 audit/gpt12-integration-preflight는 main aaa3bbc9와 diverged.

이 문장이 게이트를 열지 않는다.
