# 작업 보고서 — GB-02 RV02-ENTRY / P1 최종 시각
상태: PARTIAL
일자, 작업자, 검토자: 2026-11-29, Grok, 검토 대기
기준 브랜치/HEAD: 부모 `7501dcfe990c7f16123b8fdc44a90baf7354533b`, 브랜치 `agent/grok/GB-02-RV02-entry-evidence`
PRE-FLIGHT: PASS. 최신 main `90328921e254d86753ff462b55d86f131c7a4049`. 실제 읽은 문서: `AGENTS.md`, `docs/STATUS.md`, `docs/operations/RESUME_PROTOCOL.md`, `PROJECT_INVARIANTS.md`, `TASK_RECORD_PROTOCOL.md`, `VERIFICATION_PROTOCOL.md`, `TASK_REPORT_TEMPLATE.md`, `GPT_EXECUTION_PLAN.md`, `BLOCKERS.md`, `WORK_LOG.md`, 작업지시서 `docs/operations/agent-orders/GB-02-RV02-ENTRY-EVIDENCE.md`, `docs/evidence/MID-AUDIT/RV02-REVIEW.md` 마감 절. 활성 지시는 이 진입 증거다. 제품 출시는 NO-GO. PR #3 `0c4890ea7f69c6145791d17d51b98c97fed45c1d`, #5 `d847028dc914ebb0acfbf47ff6b83a179d9bf486`, #6 `68f52ebd1914c7045e34f093fd91516c73af116b`, #7 `7501dcfe990c7f16123b8fdc44a90baf7354533b` 모두 OPEN, 기준과 일치. 중앙 STATUS/WORK_LOG/BLOCKERS는 수정하지 않는다.
검증 대상 코드 SHA: 구현 `8dd1c7c6dab9c61f824d60f3bfed9fe2b2a2e239`, `ProtectedBoundary.kt` blob `8f002b6e2ce41a57e36f7c044a2fc08a19132573`. Intelligence 트리 `dcd75fb4809140dfe806c8f504da08cd565630eb` 파일 29. Domain 핀 `558e18804d08ebd4d79be620962c256e0af07f96` 트리 `c51dfeb3fe4e87201f123cd89aceb48b373a0aaf` 파일 26.
관련 요구사항 / WO / GPT ID: GB-02 RV02-ENTRY P1 최종 시각. GPT-09가 나중에 통합 검토한다. GPT-08 소유 아님.
관련 정본 문서: RV02-REVIEW 마감 절의 잔여 점검 (2). ADR-008과 기존 RV02 계약은 이 커밋에서 수정하지 않는다.
작업 목표, 포함/제외 범위: 유효한 보호 관측을 수락·확정하고, 더 늦은 유효 시각에 읽은 뒤, `acceptedAt` 이상인 더 이른 시각을 읽는다. 기대는 fail-closed다. 제품 코드, 기존 16개 시험, 공용 CI, PR 본문은 제외한다.
선행 조건 및 이전 실패: PR #7 HEAD가 지시서 기준과 같다. 마감 검토는 이 경우를 새로 실행하지 않았다.
변경 파일 소유권 / 변경 영향: `docs/evidence/GB-02/RV02-ENTRY/p1-final-time/**`만. 스크래치 시험은 git Intelligence 트리 밖이다.
참조 자료: 작업지시서 main `90328921e254d86753ff462b55d86f131c7a4049`. 확인일 2026-11-29.
가정 / 위험 / 승인 필요 사항: 기대 동작은 마감 검토의 단조 최종 시각이다. 구현은 `acceptedAt`과만 비교한다. 이 차이는 정책 미정이 아니다. 회복 동작은 기록만 하고 구현하지 않는다.
성공 기준 / 롤백 방법: 실제 결과를 raw XML로 남긴다. 이 증거 커밋을 되돌리면 제품 트리는 그대로다.

## 구현 및 결정
제품 파일을 바꾸지 않았다. 스크래치 클래스 `EntryFinalTimeGapTest`는 등록 124건에 넣지 않는다.

결정: 결함을 고치지 않는다. 관측된 실패와 정책 모호성을 구분한다.

사용법, 환경, 재현 명령, 설정 변경:

```
python tools/prepare_rv02_composite.py --output C:\Users\scarl\AppData\Local\Temp\rv02-entry-7501dcf
```

출력:

```
RV02_DOMAIN commit=558e18804d08ebd4d79be620962c256e0af07f96 tree=c51dfeb3fe4e87201f123cd89aceb48b373a0aaf files=26
RV02_INTELLIGENCE commit=7501dcfe990c7f16123b8fdc44a90baf7354533b tree=dcd75fb4809140dfe806c8f504da08cd565630eb files=29
```

`EntryFinalTimeGapTest.kt`를 스크래치 `modules/intelligence/src/test/kotlin/io/github/scarlel96/aura/intelligence/`에만 복사했다.

```
$env:JAVA_HOME='C:\Users\scarl\.jdks\temurin-17'
.\gradlew.bat -p C:\Users\scarl\AppData\Local\Temp\rv02-entry-7501dcf\modules\intelligence clean test --offline --no-daemon --no-build-cache --tests io.github.scarlel96.aura.intelligence.EntryFinalTimeGapTest
```

시험 후 `--verify-only`도 같은 Domain 26, Intelligence 29 핀을 출력했다.

## 요구사항 및 검증 추적표
| 요구사항/완료 기준 | 구현 파일·경로 | 시험 ID | 예상 결과 | 실제 결과 | 증거·SHA | 판정 |
|---|---|---|---|---|---|---|
| 늦은 최종 읽기 뒤 `acceptedAt` 이상인 이른 시각은 fail-closed | 스크래치 `EntryFinalTimeGapTest.kt`. 제품 소스 무변경 | `laterFinalReadThenEarlierTickAtOrAfterAcceptedAt` | `WITHDRAWN`, `CLOCK_ROLLBACK`, 기록 없음, generation 유지 | `PUBLISHED`, issue null, reason null, value 12.0, generation 1 유지 | XML sha256 `44348e6808354524c83613df848151e491901c00bee89ae966f9cc6048911e71` | FAIL, 재현됨 |

## 검증 결과
| 시험 ID | 필수/선택 | 종류 | 명령·대상 버전 | 기대 결과 | 실제 결과 | 판정 | 로그 |
|---|---|---|---|---|---|---|---|
| `laterFinalReadThenEarlierTickAtOrAfterAcceptedAt` | 필수 | 스크래치 단위 | 위 Gradle. 시험 JVM 17 | fail-closed | `PUBLISHED` 12.0 | FAIL | `gradle-final-time.log` |
| 기존 composite 102/124 | 선택 | 공식 복합 | 이번 그룹에서 실행하지 않음 | 102/124 | 없음 | NOT RUN | 마감 CI를 이번 실행으로 세지 않음 |
| P1 직접 재부여 | 필수 | 다음 그룹 | 미실행 | 미정 | 없음 | NOT RUN | 이 커밋 이후 |
| P1 완료 의미 | 필수 | 다음 그룹 | 미실행 | 미정 | 없음 | NOT RUN | 이 커밋 이후 |

환경 및 도구 버전: Temurin 17.0.20.1, `JAVA_HOME=C:\Users\scarl\.jdks\temurin-17`. 로그 `TEST_JVM version=17 vendor=Eclipse Temurin path=C:\Users\scarl\.jdks\temurin-17`. Gradle 9.3.1. Python 3.14.7. Kotlin 2.4.21은 모듈 도구 사슬.
총 시험 수: 이 클래스 1, PASS 0, FAIL 1, SKIP 0, ERROR 0. 나머지 그룹과 전체 composite는 NOT RUN.
CI 실행 ID: 없음. 이 브랜치는 원격에 올리지 않았다. Intelligence RV02 워크플로 조건은 이 브랜치와 맞지 않으므로, 건너뛴 원격 실행을 102/124 증거로 쓰지 않는다.
Artifact: `TEST-io.github.scarlel96.aura.intelligence.EntryFinalTimeGapTest.xml`. tests=1, failures=1, errors=0, skipped=0. timestamp `2026-11-29T02:50:15.543Z`. 시험 소스 sha256 `79eb95e32f4db5dc9bece49b4b3bd2bdcb08f26e2d85465e242894abddbc1027`. 로그 sha256 `563bdcb22dadd80cb8820ee0db346f8e15d606fe8892da6110fe284867d67ff9`.
정상/실패/경계/회귀: 수락 `2026-11-28T00:10:00Z`, 확정 같은 시각, 읽기 `2026-11-28T01:00:00Z`는 단언을 통과한 뒤에야 실패 줄에 도달했다. 실패 위치는 `EntryFinalTimeGapTest.kt:57`. 이른 시각 `2026-11-28T00:30:00Z`는 `acceptedAt`보다 늦고 만료 `2026-11-28T02:00:00Z`보다 이르다. 회귀용 기존 16개 시험은 실행하지 않았다.
검사 도구의 실패 검출 시험: NOT RUN. 추가 클래스가 있어 rv02 프로파일 검사기에 넣지 않는다.
실기기 및 성능 시험 미실시 이유: 지시서가 기기, SDK, 실제 보호 데이터를 제외한다.

## 구현 후 검토
검토 유형: 자기 재검토. 독립 검토는 GPT-09.
검토 대상 diff 및 SHA: 이 디렉터리의 시험 소스, raw XML, raw 로그. 제품 diff 없음.

| 결함 ID | 심각도 | 위치·재현 | 증거 | 수정/이관 | 재검증 |
|---|---|---|---|---|---|
| ENTRY-TIME-01 | P1 | 늦은 최종 읽기 뒤 이른 시각이 계속 공개된다 | 위 XML | 수정하지 않음. GPT-09 통합 항목 | 이 스크래치 단언이 `WITHDRAWN`이 되면 재검증 |

재현 상태: 재현됨. 관측된 실패다. 정책 모호성이 아니다. 마감 검토가 이미 단조 최종 시각을 잔여 계약으로 적었다. 구현된 경계는 `expiryReason`의 `referenceTime < acceptedAt`이다. `00:30`은 그 경계 밖이라 `CLOCK_ROLLBACK`이 되지 않고, 만료 전이라 `PUBLISHED`다. generation은 1에서 변하지 않았다. 벽시계로 권한을 추론하지 않았다.

의도한 회복: 스트림마다 마지막 성공 최종 시각을 호출자 시각으로만 기억한다. 그 시각보다 이른 최종 읽기는 권한 generation을 바꾸지 않고 fail-closed 한다. 회복은 그 시각 이상의 아직 신선한 호출자 시각, 또는 정의된 재설정 뒤의 새 관측이다. 시스템 시계를 읽지 않는다. 이 작업은 그 회복을 구현하지 않는다.

최소 통합 수용 조건: 같은 핀에서 이 단언이 `WITHDRAWN` / `CLOCK_ROLLBACK` / 기록 없음 / generation 불변을 만족하고, 기존 108+16 식별자와 단언을 약화하지 않는다.

## 종료 게이트
| 게이트 | 결과 | 증거 또는 미적용 사유 |
|---|---|---|
| G0 사전 검증 | PASS | 위 PRE-FLIGHT. PR #7 HEAD 일치 |
| G1 구현/요구사항 | 재현만 | 제품 수정 없음. ENTRY-TIME-01 재현 |
| G2 검증 도구 | NOT RUN | 집중 시험이라 rv02 검사기 미사용 |
| G3 시험/회귀 | FAIL 1, 기존 composite NOT RUN | 이 그룹 XML |
| G4 분야별 검증 | NOT RUN | 기기·SDK·동시성 제외 |
| G5 별도 재검토 | NOT RUN | GPT-09 |
| G6 증거 및 판정 | PARTIAL | 이 그룹만 커밋 |
| G7 문서/재개 | 부분 | 중앙 문서 미수정. 다음 그룹은 직접 재부여 |

최종 작업 판정 및 이유: 이 그룹은 증거가 완료되었고 수용 조건은 실패했다. 전체 지시는 나머지 그룹이 남아 PARTIAL이다.
제품 출시 판정: NO-GO.
미해결 장애 / 이관 및 해결 조건: ENTRY-TIME-01. 통합 소유권에서 단조 최종 시각을 시험한 뒤에만 수용한다.
다음 작업 ID, 읽을 문서, 첫 행동·명령, 기대 결과: 같은 지시서의 P1 직접 coordinator invalidate/regrant. 같은 핀 스크래치에서 옛 open 영수증이 새 begin을 막는지, 옛 공개 형제가 새 generation 공개를 지우는지, 무관 scope가 유지되는지를 실행한다.
STATUS / WORK_LOG / BLOCKERS / evidence / 정본 문서 갱신 여부: evidence만. 중앙 문서와 정본 계약은 그대로다.
저장소 반영 확인: 커밋은 이 보고서 밖의 git 객체가 된다. 이 파일에 자기 커밋 SHA를 적지 않는다.
