# CODEX-GPT12-R11-F03 — 메타데이터 리다이렉션과 신뢰 범위

**PARTIAL.** 원본 POM 30개와 대응하는 `.module` 30개를 확보했다. Gradle 9.9.3 재현 시험을 완료했다. Kotlin 1.8.0 루트 파일의 해시가 기존 목록에 없어 제품 진단은 시작 전에 중단했다. **AUD-R04-05 OPEN / F04·C01 HOLD / 제품 NO-GO / 기존 PR HOLD.**

## 기준과 범위

- main: `33c172ff3dc651a3ad1437564e5849417f8d0343`. R10 제출: `01543821c61ff89113e769cf1fbe285c7e8e853c`.
- [총괄 판정 `3d47bb8811d6ecc2e80d1cd4b0e2c015ccb79371`](https://github.com/scarlel96-design/AURA-Ultra/commit/3d47bb8811d6ecc2e80d1cd4b0e2c015ccb79371). 총괄은 R10의 Strict 잠금 명령 종료 0, 16개 Assemble/Lint, 보관 그래프 87개를 인정했다.
- [PRE-FLIGHT](preflight.json)에 문서 blob, 기본 소스, CI, 담당 범위와 기존 PR HEAD를 기록했다. R11 승인 범위는 총괄 판정에 있다.
- 로컬 Maven Central·Google Maven DNS는 두 명령 모두 curl 종료 6이었다. 동일 실패를 반복하지 않았다. GitHub Linux 실행기에서 JDK 17과 서명 검증을 통과한 Gradle 9.9.3을 사용했다.
- 기존 359개 검증 XML SHA-256: `2a4961934ebb93fa9060fb11f438f5a62681a0c08b393f3e728aaa3c7f8bde06`. 기존 및 신규 해시 변경 0개. 리다이렉션과 메타데이터 검증 설정을 유지했다.

## 원본과 출처

[원본 ZIP](https://github.com/scarlel96-design/AURA-Ultra/actions/runs/46368984258/artifacts/15353133725)에 POM 30개, `.module` 30개와 분리 서명 56개를 보존했다. Google Maven 13쌍, Maven Central 17쌍이다. 30개 POM에서 XML 주석의 실제 리다이렉션 마커를 확인했다. 모든 `.module` SHA-256이 359개 목록의 해당 파일과 일치했다. 두 Jetifier POM 및 대응 `.module`의 서명 URL은 HTTP 404였다.

[단일 검토 목록](trust-review.json)에 정확한 URL, SHA-256, 바이트 수, 라이선스 선언, 서명 지문과 상위 POM/BOM을 정리했다. 목록의 게시자 근거는 프로젝트 확인, 서명 패킷 주장, 실제 서명 일치를 구분한다. JUnit Platform 3종과 Apache Groovy 1종의 POM·`.module`에 대해 기존 프로젝트 공개 키와 실제 서명 8개를 대조했다. Groovy는 유효한 일치 지문과 함께 `KEYEXPIRED` 진단이 남아 있다. 이전 BOM에 대한 승인 범위를 확대하지 않았다. 나머지는 서명 파일 또는 패킷과 공식 프로젝트 출처까지 확보했다. 파일별 독립 게시자 인증은 미확정이다.

29개 POM은 라이선스를 직접 선언했다. Guava는 상위 POM을 참조한다. [공식 Guava 태그의 상위 POM](https://raw.githubusercontent.com/google/guava/v33.8.0/pom.xml)은 Apache-2.0을 선언한다. Maven Central에서 확보한 Guava 자식 POM은 이전 R05 SHA-256과 일치한다. 직접 부모 1종과 BOM을 가져오는 POM 9개를 기록했다. 이 결과는 배포물의 전체 라이선스, NOTICE 또는 SBOM 검증을 대신하지 않는다.

## Gradle 동작과 실제 해석 경로

[원본 시험 결과](fixture-results.json): 11개 명령을 각각 한 번 실행했다. 처음 집계는 거절 메시지 형식을 세 건에서 놓쳐 시험 단계가 종료 1이었다. [별도 원본 로그 재검증](https://github.com/scarlel96-design/AURA-Ultra/actions/runs/46369492617/job/141682772755)에서 각 로그의 SHA-256과 정확한 거절 파일명을 확인했다. 이 재검증은 종료 0이며 시험을 재실행하지 않았다.

| 시험 | 실제 결과 |
|---|---|
| 마커 유지 및 정상 `.module` | 0. `.module` 전용 자식 선택. |
| `.module` 변조 | 1. `target-1.module` 검증 거절. |
| 마커 유지 및 POM 내용 변경 | 0. `.module` 전용 자식 유지. |
| `.module` 누락 또는 마커 제거 및 고정 POM | 각 0. POM 전용 자식으로 전환. |
| 대체 POM의 해시 누락 또는 POM 변조 | 각 1. `target-1.pom` 거절. |
| 부모 속성으로 BOM을 가져오는 POM | 0. 관리되는 의존성 버전 7 선택. |
| 부모 POM 또는 BOM 해시 누락 | 각각 1. 누락된 해당 파일을 거절. |
| 리다이렉션 마커와 정상 `.module`이 있고, 부모 POM·BOM 해시 누락 | 1. 부모 POM과 BOM 모두 거절. |

[보관 R10 추적 대조](r10-request-reconciliation.json)에서 30쌍 모두 같은 상위 작업 아래 POM 수신 후 `.module` 수신을 확인했다. 60개 응답의 수신 길이는 새로 확보한 바이트 길이와 일치했다. R10에는 응답 본문이 없다. 따라서 과거 응답의 SHA-256 동일성이나 제품의 최종 선택 파일을 판정하지 않았다. R11의 Gradle 캐시 사본도 제품 진단 중단으로 NOT RUN이다.

[코루틴 변형 비교](variant-links.json)에서 두 JVM 파일 모두 루트 GMM을 가리키고, 루트의 `available-at`가 JVM 파일을 가리키는 것을 확인했다. 1.9.0 루트 해시는 목록과 일치했다. 1.8.0 루트 `org.jetbrains.kotlinx:kotlinx-coroutines-core:1.8.0`의 SHA-256은 `144eecd5365de3e30d7b46226c058051e39955b5c189e31fa4c7cffb99d620ba`이며 목록에 없다. R10 추적에 이 루트 경로의 요청이 없었다. 보관 그래프 부분에 해당 좌표 문자열도 없었다. 이 파일은 새로 확인한 연결 대상이다. 기존 빌드의 선택 또는 누락된 필수 입력으로 단정하지 않는다.

## 증거 보존과 판정

[진단 코드](diagnostic.py)는 감사 전에 명령 종료 코드, 실제 작업, 원본 로그, 프로젝트 잠금 파일, 그래프, APK 해시를 수집한다. 상태를 명령, 증거 수집, 감사, 통합 추진으로 나눴다. 단위 시험 4개와 잠금 파일 보존을 제거한 사본의 결함 주입으로 확인했다. **실제 제품 산출물에 적용한 결과는 NOT RUN이다.** 첫 사전 게이트는 JVM 메타데이터의 다른 컴포넌트 ID 두 개를 거절했다. 확인한 불일치를 따라 상호 연결을 검사한 두 번째 사전 게이트는 1.8.0 루트의 해시가 없어서 종료 1이었다. 두 번 모두 Gradle 제품 명령은 실행하지 않았다.

| 게이트 | 결과 |
|---|---|
| G0 | 최신 main, 총괄 판정, 필수 문서 및 기존 PR 확인. |
| G1 | 359개 기준 유지. R11 증거 및 독립 호스팅 감사만 변경. |
| G2 | 로컬 4/4 PASS. 결함 주입 사본이 예상대로 실패. 사본 롤백 PASS. |
| G3 | Gradle 재현 시험 11개 원본 로그 확인. R11 제품 진단 NOT RUN. |
| G4 | 원본 30쌍과 실제 요청 경로 확인. 개별 유효 입력·추가 게시자 승인·NOTICE·SBOM OPEN. |
| G5 | R10 총괄 판정 재사용. 이번 개발 실행과 보관 로그 재검증은 R11 총괄 판정과 별개. |
| G6 | 통합 PARTIAL. AUD-R04-05 OPEN / F04·C01·기존 PR HOLD / 제품 NO-GO. |
| G7 | 실제 명령, 종료 코드, 원본 기록과 ZIP 해시를 증거 브랜치에 제출. |

재개 전에 1.8.0 루트의 실제 소비 여부와 새 파일 신뢰 조건을 총괄이 판정한다. [미승인 검토 목록](trust-review.json)의 POM 30개에는 일괄 등록 결정을 적용하지 않는다. 제품 잠금·그래프·APK 해시 수집, Strict clean replay, 격리 호출자, 필수 후보 회귀와 공식 APK 검증은 NOT RUN이다. 전체 공급망 출처, 배포 라이선스, NOTICE 및 SBOM은 OPEN이다.
