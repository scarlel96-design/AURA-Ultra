# 작업 보고서 — GB-02 RV02-ENTRY / P1 완료 의미
상태: PARTIAL
일자, 작업자, 검토자: 2026-11-29, Grok, 검토 대기
기준 브랜치/HEAD: 부모 `37415e313d4801ff0052f1c16606f532a8c1852b`. 제품 기준 `7501dcfe990c7f16123b8fdc44a90baf7354533b`.
PRE-FLIGHT: main `90328921e254d86753ff462b55d86f131c7a4049`. PR #7은 `7501dcf`. 제품 NO-GO. 중앙 문서 미수정.
검증 대상: 구현 `8dd1c7c6dab9c61f824d60f3bfed9fe2b2a2e239`. Intelligence 트리 `dcd75fb4809140dfe806c8f504da08cd565630eb` 파일 29. Domain 핀 `558e188` 트리 `c51dfeb3fe4e87201f123cd89aceb48b373a0aaf` 파일 26.
작업 목표: 무효 응답 뒤 같은 영수증의 두 번째 수락, 그리고 장애 전에 발급되어 장애 뒤에 처음 begin되는 capability를 실행한다. 완료 정책의 미정과 관측된 실패를 구분한다. SDK 강제를 주장하지 않는다.
변경 범위: `docs/evidence/GB-02/RV02-ENTRY/p1-completion/**`만. 스크래치 클래스는 등록 124건에 없다.

## 구현 및 결정
제품 코드를 바꾸지 않았다. 등록된 `missingInvalidForecastAndTtlStaySeparateFromAuthority`는 그대로다.

시험 후 검증:

```
RV02_DOMAIN commit=558e18804d08ebd4d79be620962c256e0af07f96 tree=c51dfeb3fe4e87201f123cd89aceb48b373a0aaf files=26
RV02_INTELLIGENCE commit=37415e313d4801ff0052f1c16606f532a8c1852b tree=dcd75fb4809140dfe806c8f504da08cd565630eb files=29
```

명령:

```
$env:JAVA_HOME='C:\Users\scarl\.jdks\temurin-17'
.\gradlew.bat -p C:\Users\scarl\AppData\Local\Temp\rv02-entry-7501dcf\modules\intelligence clean test --offline --no-daemon --no-build-cache --tests io.github.scarlel96.aura.intelligence.EntryCompletionSemanticsTest
```

스크래치는 앞 그룹과 같다. 추가 시험 파일은 핀 검사 대상이 아니다.

## 요구사항 및 검증 추적표
| 시험 ID | 예상과 실제 | 판정 | 구분 |
|---|---|---|---|
| `invalidRejectionLeavesReceiptForSecondAccept` | 빈 단위는 `REJECTED` `INVALID_OBSERVATION`. 같은 영수증의 두 번째 현재 수락은 `ACCEPTED`. 읽기 `PUBLISHED` 2.0, 같은 acquisitionId | PASS, 관측 | 정책 미정. 검증 시도로 남고 영수증을 소비하지 않는다 |
| `historicalProvenanceConsumesReceipt` | `HISTORICAL`는 `PROVENANCE_REJECTED`. 두 번째는 `STALE_RECEIPT`. 읽기 `ABSENT`. `permits`는 참 | PASS, 관측 | 출처 거절은 이미 종료 완료. 어댑터 분류 의무. SDK 아님 |
| `preFaultCapabilityFirstBeginAfterFaultFailsClosed` | 기대 `REJECTED`. 실제 `ACCEPTED`, issue null, generation 1 | FAIL, 재현 | 관측된 실패. 장애는 권한을 바꾸지 않았고 `permits`는 참이었다 |
| `capabilityAcquiredAfterFaultCanBegin` | 장애 뒤 새 acquire의 begin은 `ACCEPTED` | PASS, 관측 | 장애 뒤의 모든 begin이 막힌다는 주장 금지 |

## 검증 결과
환경: Temurin 17.0.20.1. `TEST_JVM version=17 vendor=Eclipse Temurin path=C:\Users\scarl\.jdks\temurin-17`. Gradle 9.3.1. Python 3.14.7.
4건, PASS 3, FAIL 1, ERROR 0, SKIP 0. timestamp `2026-11-29T02:57:58.873Z`. 실패 줄 `EntryCompletionSemanticsTest.kt:86`.
XML sha256 `68b4991552071bfb004f3f5e5ee4bb122553cde66eb5b8b25191dd38662cb7f5`. 시험 소스 sha256 `d1fc8b44b5190157779a9eb514dbb5ec193070cf5ac5ff5805e18381e273f023`. 로그 sha256 `1bbf7cf6a8bdd41569781612e0a2a5c868c0d4f7308503a3105a0fbc473a4aa1`.
`UNKNOWN` 출처는 이 그룹에서 NOT RUN. 기존 composite 102/124는 NOT RUN. CI 없음.

## 구현 후 검토
| 결함 ID | 심각도 | 위치·재현 | 수정/이관 |
|---|---|---|---|
| ENTRY-FAULT-01 | P1 | 장애 전 capability를 장애 후 처음 begin하면 `ACCEPTED`. `seenAcquisition`은 begin 전에 0이다 | 수정하지 않음 |
| ENTRY-COMPLETE-01 | 정책 | 화면 거절은 영수증을 남기고, 출처 거절은 소비한다 | 정책을 고르기 전 결함 단정 금지 |

ENTRY-FAULT-01은 재현된 실패다. 장애 뒤 새로 acquire한 capability는 begin된다. 회복은 장애 전 발급을 begin에서 거절하고, 권한 generation은 그대로 둔 채 새 acquire만 받게 하는 것이다. 구현하지 않는다.

ENTRY-COMPLETE-01은 정책 미정이다. 등록 시험이 무효 화면 결과 뒤 같은 영수증 재시도를 이미 요구한다. 이 지시는 그 단언을 약화하거나 완료 정책을 대신 고르지 않는다. 통합 수용은 종료 완료와 검증 시도 중 하나를 명시한 뒤, 한 번의 종료 완료와 제한된 취소·회복을 시험하는 것이다. `CURRENT`와 `HISTORICAL`/`UNKNOWN` 분류는 어댑터 의무다. 실제 SDK 인증을 주장하지 않는다.

최소 수용 조건: ENTRY-FAULT-01 단언이 `REJECTED`가 되고, 장애 후 새 acquire는 `ACCEPTED`로 남는다. 완료 정책은 선택된 한 가지 의미와 등록 124건이 동시에 성립한다.

## 종료 게이트
G0 PASS. G1 재현과 정책 구분. G2 NOT RUN. G3 이 그룹 FAIL 1 / PASS 3. 기존 composite NOT RUN. G4 NOT RUN. G5 GPT-09 NOT RUN. G6 세 그룹 증거 완료, 수용은 실패, PARTIAL. G7 중앙 문서 미수정. 다음 통합은 GPT-09.
최종 판정: 지시된 세 그룹의 증거는 커밋된다. 제품 수정과 GO 승격은 없다.
제품 출시: NO-GO.
남은 선택 작업: 시간 여유가 있으면 추가 시험이 없는 새 스크래치에서 기존 102/124를 실행한다. 그렇지 않으면 NOT RUN으로 유지한다.
이 파일에 자기 커밋 SHA를 적지 않는다.
