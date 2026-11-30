# CODEX-GPT12-R10-F03 — 359개 격리 후보와 Strict 중단 근거

**잠금 명령 성공 / 추적 게이트에서 중단 / 통합 PARTIAL.** AUD-R04-05 OPEN, 제품 NO-GO, PR #2·#3·#5·#6·#7 HOLD. GPT 총괄 최종 판정 대기.

## 승인 범위와 실제 입력

최신 main `33c172ff3dc651a3ad1437564e5849417f8d0343`, R09 제출 `6b065d489a1dbb063b8a5909bb4dcafaad068a48`, [총괄 승인 `ed7b5f393bca79d530d8e8cb456ba7bade641e98`](https://github.com/scarlel96-design/AURA-Ultra/blob/ed7b5f393bca79d530d8e8cb456ba7bade641e98/docs/evidence/GPT-12/R09-CODEX-F03-INDEPENDENT-DECISION.md). AGENTS, 필수 PRE-FLIGHT, 운영 규정, F03 승인 조건과 연관 CI를 확인했다. 격리 실제 빌드 기준은 R07 `fa74ed550565fef3d8d3aa11457d8cea0fdedfa4`다. 제품·비감사 시험 경로 120개가 최신 main과 Git blob 및 모드가 일치했다.

[호스팅 후보 Job](https://github.com/scarlel96-design/AURA-Ultra/actions/runs/46347396631/job/141612823828)에서 JDK 17과 SDK 37.0을 썼다. 공식 Gradle 9.9.3 ZIP과 별도 공개 서명 및 생성한 Wrapper를 확인했다. 배포 ZIP SHA-256 `4f2135b741f272acc88c168a52202a0a63fceee0cd61ee753da79694cd2b1e4b`, Wrapper SHA-256 `621008afc4f5d59357fcf06ffa644dd5aade5e091bdc363742710445f73cdaf8`. 기존 공개 키와 일치했고 부정 서명 시험은 거부됐다. [Gradle 공식 체크섬](https://gradle.org/release-checksums/).

원본 R05/R07/R08/R09 ZIP과 POM 바이트, 캐시 사본, 분리 서명, 승인 지문을 대조했다. 기존 357개 항목을 모두 보존했다. 다음 두 항목만 격리 후보 XML에 추가했다.

| 파일 | 승인 SHA-256 |
|---|---|
| `groovy-bom-4.0.29.pom` | `c24277dec93f146bcda25f5ae4391d6527e384e2132efa32184c1e852b42bca9` |
| `junit-bom-5.13.3.pom` | `e3b93e9bb8871969cf11c0e8ff10f507841db1885ca10578e290846f660fd68e` |

**357 유지 + 2 추가 + 0 삭제 = 359.** 실제 후보 XML SHA-256 `2a4961934ebb93fa9060fb11f438f5a62681a0c08b393f3e728aaa3c7f8bde06`. 복사본에서 두 항목만 제거하면 원본 R07 XML SHA-256 `11c3de04e8d215032434d3aaac2872c1870d37656f7023b67b4422c44f35968f`와 정확히 일치했다. 기존 후보 설정 `verify-metadata=true`, `verify-signatures=false`는 그대로다. 두 POM의 게시자 서명 검토는 별도다. 공개 키, 버전, 원래 검증 정책 및 기존 시험은 바꾸지 않았다.

## 잠금 명령 통과와 중단 근거

- **Gradle Strict `write-locks`: 종료 0.** `BUILD SUCCESSFUL in 54s`. WFF2~5의 Debug/Release Assemble 8개와 Lint 8개에 대해 16개 실행 줄을 원본 로그에서 확인했다. 기존 두 BOM에 대한 Gradle 검증 거부는 없었다.
- 실제 Gradle 시험물의 생성/양성/파일 변조/복원/잠금 누락 종료 코드는 **0/0/1/0/1**이었다. 이 증거는 프로젝트의 잠금 재실행 증명이 아니다.
- **R10 추적 게이트: 중단, 전용 호스팅 Job 종료 1.** 실제 수신 바이트가 있는 30개 POM이 359개 검증 목록에 없었다. Google Maven 13개, Maven Central 17개다. 30개 모두 같은 좌표·파일·URL이 R08에도 있었다. 30개 모두 같은 좌표의 `.module` 항목은 현재 목록에 있다. 이 기록은 새 버전 30개나 Gradle의 검증 오류 30건을 뜻하지 않는다. Gradle의 성공과 감사 목록의 범위 불일치를 구분한다.
- 정확한 URL, 작업 ID, 수신 바이트 수, 상위 작업은 [경로 목록](unlisted-request-routes.json)에 있다. 예를 들어 AGP와 Kotlin POM은 루트 buildscript classpath 해석에서 관측됐다. Lint와 UTP의 세부 요청은 경로 목록에 따로 남겼다. `.module` 존재만으로 해당 POM이 해석에 사용되지 않았다고 판정하지 않았다.
- Gradle 원본 로그에는 잠금 상태 저장 4건이 있다. 후속 검토 게이트에서 중단되어 **프로젝트 잠금 파일의 바이트는 내보내지 못했다.** 보존된 `fixture-gradle.lockfile`은 별도 시험물이다. 잠금 파일과 그래프의 바이트 대조는 미실행이다.

[원본 후보 ZIP](https://github.com/scarlel96-design/AURA-Ultra/actions/runs/46347396631/artifacts/15345161525) SHA-256 `0167bddb175989d41ef83ec99dd4221c29d76644108fa3525fa463c0cb2e7709`. 원본 추적은 38,625,473바이트, SHA-256 `de5165b616e8e5ae85daafea80b9352ac5c50b180bdf8c9181aefd973aca08e9`였다. 11,581개 작업과 794개 요청을 기록했다. [별도 보관 증거 재검증](https://github.com/scarlel96-design/AURA-Ultra/actions/runs/46347920489/job/141614519244)은 Gradle을 재실행하지 않았다. R10 ZIP 31개와 R08 ZIP 44개 멤버의 CRC 및 고유 경로를 확인했다.

## 남은 작업과 G0~G7

필수 후보 회귀, Flavor·Basic·Material의 실제 Strict 실행 및 파일/잠금 스냅샷, clean replay, 그래프·잠금 동일성, 공식 WFF·APK·Manifest·메모리·개발용 서명 검증은 **NOT RUN**이다. [공식 WFF](https://developer.android.com/training/wearables/wff)와 [APK 서명 검사](https://developer.android.com/tools/apksigner) 기준은 유지한다. 호스팅 공통 Bootstrap·Windows·문서 CI 성공은 후보 회귀와 별개다.

보관 입력 원장 357개를 다시 대조했다. 과거 라이선스 분류는 선언 236개, 직접 선언 없음 58개, 정확한 캐시 POM 없음 61개, R05 좌표 없음 2개다. 두 승인 POM의 Apache-2.0/EPL-2.0 선언과 이전 NOTICE 소스 참조를 보존했다. 전체 공급망 출처, Kotlin 변형 JAR 경로, 배포 NOTICE, 출시 SBOM은 OPEN이다.

다음 판정 전 30개 POM 각각의 해석 사용 여부, 공식 바이트, 게시자, 라이선스 및 검증 적용 범위를 대조한다. 목록에 없는 네트워크 요청을 일괄 등록하지 않는다. 총괄이 범위와 재실행을 승인하기 전에는 동일 검증을 반복하지 않는다.

| 게이트 | 결과 |
|---|---|
| G0 | 최신 main·R09·총괄 승인·필수 문서 확인. 호스팅 경로와 기존 PR 확인. |
| G1 | 승인 2개만 적용. 357개 원본 일치, 정책 및 소유 코드 유지. |
| G2 | 새 단위 시험 6 PASS. 격리 입력 검사를 제거한 대조본 FAIL. 별도 복사본 롤백 확인. |
| G3 | 실제 Gradle 잠금 명령 0, 16개 작업 실행, 시험물 변조·잠금 누락 차단. 추적 게이트 중단; clean replay와 후보 회귀 NOT RUN. |
| G4 | 배포본·Wrapper·원본 입력 확인. 30개 미등록 요청과 잔여 라이선스/NOTICE/SBOM/공식 패키지 OPEN. |
| G5 | 실제 보관 ZIP 및 추적 재검증 완료. GPT 총괄 최종 통합 판정 대기. |
| G6 | 통합 PARTIAL, 제품 NO-GO, PR HOLD. |
| G7 | 원본 로그, 산출물, SHA-256, 명령·종료 코드, diff 및 롤백 제출. |
