# 작업 보고서 — GB-02 RV02-ENTRY / 기존 composite
상태: PARTIAL
일자: 2026-11-29. 작업자: Grok. 검토 대기.
부모: `ff0d4215da61b705bf386c43cb8b60b93882b01b`. 제품 기준 `7501dcfe990c7f16123b8fdc44a90baf7354533b`.
이 실행은 세 진입 그룹 보고서가 적었던 선택 항목이다. 그 보고서의 NOT RUN을 이 기록이 대체한다. 세 간격의 수용 실패는 그대로다.

범위: 추가 시험 클래스가 없는 새 스크래치 `C:\Users\scarl\AppData\Local\Temp\rv02-entry-baseline-ff0d421`. 제품 소스와 등록 시험은 수정하지 않았다.

준비와 시험 후 검증은 같다.

```
RV02_DOMAIN commit=558e18804d08ebd4d79be620962c256e0af07f96 tree=c51dfeb3fe4e87201f123cd89aceb48b373a0aaf files=26
RV02_INTELLIGENCE commit=ff0d4215da61b705bf386c43cb8b60b93882b01b tree=dcd75fb4809140dfe806c8f504da08cd565630eb files=29
```

Intelligence 트리는 제품 기준과 같다. 도구가 현재 HEAD를 출력한다.

명령:

```
$env:JAVA_HOME='C:\Users\scarl\.jdks\temurin-17'
.\gradlew.bat -p C:\Users\scarl\AppData\Local\Temp\rv02-entry-baseline-ff0d421\modules\domain clean test --offline --no-daemon --no-build-cache
.\gradlew.bat -p C:\Users\scarl\AppData\Local\Temp\rv02-entry-baseline-ff0d421\modules\intelligence clean test --offline --no-daemon --no-build-cache
python tools/check_domain_results.py <domain-test-results> --profile rv01
python tools/check_intelligence_results.py <intelligence-test-results> --profile rv02
```

결과:

```
DOMAIN_INVENTORY rv01
DOMAIN_RESULT 102 PASS / 0 FAIL / 0 ERROR / 0 SKIP
INTELLIGENCE_INVENTORY rv02
INTELLIGENCE_RESULT 124 PASS / 0 FAIL / 0 ERROR / 0 SKIP
```

raw XML 합계: Domain 9개 파일, 102, 실패 0, 오류 0, 생략 0, `2026-11-29T03:00:57.810Z`–`2026-11-29T03:00:58.359Z`. Intelligence 14개 파일, 124, 실패 0, 오류 0, 생략 0, `2026-11-29T03:01:58.368Z`–`2026-11-29T03:02:05.087Z`. `Round05Test.longRunKeepsInvariants` PASSED. 두 실행 모두 `TEST_JVM version=17 vendor=Eclipse Temurin path=C:\Users\scarl\.jdks\temurin-17`. Domain BUILD SUCCESSFUL 1m 5s. Intelligence BUILD SUCCESSFUL 1m 8s. `INTELLIGENCE_GRADLE_EXIT:0`.
환경: Temurin 17.0.20.1, Gradle 9.3.1, Python 3.14.7.
raw 로그: `gradle-baseline.log`. XML 원본은 스크래치에 있고 이 커밋은 로그와 이 보고만 담는다. 마감 CI 46145897193 / 46145902681을 이 로컬 실행과 합치지 않는다. 원격 CI는 이 브랜치에서 실행하지 않았다.

판정: 기존 102/124 기준은 이 로컬 실행에서 PASS. 진입 간격 4건의 FAIL과 완료 정책 미정은 해결되지 않았다. 124 PASS를 계약 종료로 보지 않는다.
제품 출시: NO-GO. PR #3/#5/#6/#7 HOLD, 미병합. 중앙 문서 미수정. GO 승격 없음. GPT-09 검토 전 통합하지 않는다.
