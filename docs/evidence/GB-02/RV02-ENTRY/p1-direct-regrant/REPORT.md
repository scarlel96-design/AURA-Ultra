# 작업 보고서 — GB-02 RV02-ENTRY / P1 직접 재부여
상태: PARTIAL
일자, 작업자, 검토자: 2026-11-29, Grok, 검토 대기
기준 브랜치/HEAD: 부모 `3d459e33986a85d9487d118d721a4737d85fac6f`. 제품 기준은 그대로 `7501dcfe990c7f16123b8fdc44a90baf7354533b`.
PRE-FLIGHT: 앞 그룹과 같다. main `90328921e254d86753ff462b55d86f131c7a4049`. PR #7 HEAD는 `7501dcf`로 유지된다. 제품 NO-GO. 이 그룹 전에 중앙 문서를 다시 수정하지 않았다.
검증 대상 코드 SHA: 구현 `8dd1c7c6dab9c61f824d60f3bfed9fe2b2a2e239`. Intelligence 트리 `dcd75fb4809140dfe806c8f504da08cd565630eb` 파일 29. Domain 핀 `558e18804d08ebd4d79be620962c256e0af07f96` 트리 `c51dfeb3fe4e87201f123cd89aceb48b373a0aaf` 파일 26.
관련 요구사항: 지시서 P1 직접 coordinator invalidate/regrant. 경계의 `invalidate`가 아니라 coordinator를 직접 호출한다.
작업 목표, 포함/제외 범위: 옛 open 영수증이 남은 채 재부여한 뒤 새 begin이 막히는지, 옛 공개 형제를 다시 검사하면 새 generation 공개가 지워지는지, 무관 scope가 유지되는지를 실행한다. 재현되지 않은 효과는 결함으로 적지 않는다. 제품 수정 없음.
변경 파일 소유권: `docs/evidence/GB-02/RV02-ENTRY/p1-direct-regrant/**`만.

## 구현 및 결정
스크래치 클래스 `EntryDirectRegrantTest`만 추가했다. 등록 124건에 넣지 않는다. 결함은 고치지 않는다.

재현 명령은 앞 그룹과 같은 스크래치 `C:\Users\scarl\AppData\Local\Temp\rv02-entry-7501dcf`다. 디렉터리를 다시 만들지 않았다. 시험 후 검증:

```
python tools/prepare_rv02_composite.py --output C:\Users\scarl\AppData\Local\Temp\rv02-entry-7501dcf --verify-only
```

```
RV02_DOMAIN commit=558e18804d08ebd4d79be620962c256e0af07f96 tree=c51dfeb3fe4e87201f123cd89aceb48b373a0aaf files=26
RV02_INTELLIGENCE commit=3d459e33986a85d9487d118d721a4737d85fac6f tree=dcd75fb4809140dfe806c8f504da08cd565630eb files=29
```

도구는 현재 HEAD를 출력한다. Intelligence 트리는 제품 기준 `7501dcf`와 같다. 스크래치의 추가 시험 파일은 이 검사 대상이 아니다.

```
$env:JAVA_HOME='C:\Users\scarl\.jdks\temurin-17'
.\gradlew.bat -p C:\Users\scarl\AppData\Local\Temp\rv02-entry-7501dcf\modules\intelligence clean test --offline --no-daemon --no-build-cache --tests io.github.scarlel96.aura.intelligence.EntryDirectRegrantTest
```

## 요구사항 및 검증 추적표
| 요구사항/완료 기준 | 시험 ID | 예상 결과 | 실제 결과 | 판정 |
|---|---|---|---|---|
| 직접 무효화·재부여 뒤 남은 open이 새 begin을 막지 않는다 | `freshBeginAfterDirectRegrantWithOldOpenReceipt` | 새 capability `begin` `ACCEPTED`. 무관 scope 유지 | `REJECTED` `DUPLICATE_ACQUISITION`. steps `PUBLISHED` 9.0 | FAIL, 차단 재현 |
| 옛 공개 형제 검사가 새 generation 공개를 지우지 않는다 | `oldPublishedSiblingCheckKeepsFreshGeneration` | gait `PUBLISHED` 3.0 유지. generation 유지. steps 유지 | 검사 `WITHDRAWN` `NOT_PERMITTED`. gait와 pulse `WITHDRAWN` `NOT_PERMITTED` 값 없음. generation 3 유지. steps `PUBLISHED` 9.0 | FAIL, 거짓 삭제 재현 |

## 검증 결과
환경: Temurin 17.0.20.1. 로그 `TEST_JVM version=17 vendor=Eclipse Temurin path=C:\Users\scarl\.jdks\temurin-17`. Gradle 9.3.1. Python 3.14.7.
이 클래스 2건, FAIL 2, ERROR 0, SKIP 0. timestamp `2026-11-29T02:54:35.013Z`.
XML sha256 `4b7fa91f8b527d56c0032c39f75cfe4c514a5a67c0cc666e84d69cf954481a7f`. 시험 소스 sha256 `feb7552c9947d821ac2c4901544abfd61017cb593684f2fb687254a4a8b81621`. 로그 sha256 `037c87dc0f8e715f9df44e7eb19effcc9c829bab8adf477a4c2ddc7463601eea`.
실패 줄: `EntryDirectRegrantTest.kt:55`, `EntryDirectRegrantTest.kt:101`. 그 앞의 준비 단언은 통과한 뒤에 실패했다. 새 gait 공개 3.0은 옛 기록 검사 전에 만들어졌다.
기존 composite 102/124: NOT RUN. P1 완료 의미: NOT RUN. CI: 없음.
앞 그룹 XML의 git blob은 `744c980b3b0d747770375afc613e9a204848b14f`다. 그 보고서의 sha256은 커밋 전 작업 사본이다.

## 구현 후 검토
| 결함 ID | 심각도 | 위치·재현 | 증거 | 수정/이관 |
|---|---|---|---|---|
| ENTRY-REGRANT-01 | P1 | 직접 재부여 뒤 `slot.open`이 남아 새 begin이 `DUPLICATE_ACQUISITION` | 첫 실패 | 수정하지 않음 |
| ENTRY-REGRANT-02 | P1 | 아직 공개 중인 옛 기록을 검사하면 `withdrawScope(NOT_PERMITTED)`가 같은 scope의 새 공개까지 지운다 | 둘째 실패 | 수정하지 않음 |

재현 상태: 두 효과 모두 재현됨. 무관 scope steps는 두 시험 모두 `PUBLISHED` 9.0으로 남았다. 이 유지는 결함이 아니다. generation은 데이터 삭제 때 3에서 바뀌지 않았다. 정책 모호성이 아니다. 마감 검토가 두 효과를 잔여 정적 한계로 적었고, 이번 실행이 그 경로에 도달했다.

의도한 회복: 새 begin을 받기 전에 이전 generation의 open 영수증을 조정한다. 권한이 끝난 옛 공개 기록은 그 기록만 거절하고, 현재 generation의 다른 스트림을 `withdrawScope`로 지우지 않는다. 무관 scope와 명시적 AOD·모션 설정은 범위 밖이다. 시스템 시계나 SDK 적용을 주장하지 않는다. 이 작업은 회복을 구현하지 않는다.

최소 통합 수용 조건: 같은 핀에서 새 begin이 `ACCEPTED`이고, 옛 형제 검사 뒤 새 gait 값이 3.0으로 남으며, steps 9.0과 generation이 유지된다. 기존 108+16 단언을 약화하지 않는다.

## 종료 게이트
G0 PASS. G1 재현만. G2 NOT RUN. G3 이 그룹 FAIL 2, composite NOT RUN. G4 NOT RUN. G5 GPT-09 NOT RUN. G6 이 그룹 증거 PARTIAL. G7 다음은 완료 의미.
최종 판정: 이 그룹 증거는 완료, 수용 조건은 실패. 전체 지시는 PARTIAL.
제품 출시: NO-GO.
다음 행동: 같은 핀에서 무효 응답 뒤 같은 영수증의 두 번째 수락, 그리고 장애 전에 발급되고 장애 후에 처음 begin되는 capability를 실행한다.
중앙 문서와 기존 PR은 수정하지 않는다. 이 파일에 자기 커밋 SHA를 적지 않는다.
