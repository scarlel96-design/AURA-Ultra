# CODEX-GPT12-R08-F03 — 실제 Gradle 요청과 Strict 차단점

**PARTIAL / 프로젝트 Strict FAIL / AUD-R04-05 OPEN.** 제품 NO-GO, PR #2·#3·#5·#6·#7 HOLD. 개발 측 결과다. GPT 총괄의 R08 독립 검수와 통합 판정은 대기한다.

## 기준과 분석기

기준 main `33c172ff3dc651a3ad1437564e5849417f8d0343`, R07 제출 `9860137b07c4dbe0942e27917244066a871299a3`, 실제 R07 빌드 기준 `fa74ed550565fef3d8d3aa11457d8cea0fdedfa4`. [GPT R07 독립 검수](https://github.com/scarlel96-design/AURA-Ultra/blob/479901378b0a5b8d86730e6e1a2deb611cb3e33e/docs/evidence/GPT-12/R07-CODEX-F03-INDEPENDENT-REVIEW.md)를 확인했다. 필수 AGENTS/PRE-FLIGHT 문서, 소유권, F03 승인 조건, CI와 기존 PR을 같은 main에서 다시 대조했다. 로컬 DNS 실패는 이전 기록을 재사용했다.

INV-01 진행 이벤트의 요청과 부모를 보존한다. INV-02 시작 없는 진행 이벤트를 표시한다. INV-03 역전된 시간 또는 해당 구간 밖 진행을 구분한다. INV-04 중복 JSON 키를 거절한다. 원본 시험 파일은 같은 바이트다. 기존 11개와 신규 5개가 Windows와 호스팅 Linux에서 모두 통과했다. 원본 분석기에 신규 시험을 적용한 기준선은 종료 코드 1이었다. 별도 복사본을 원본 Git blob으로 복구한 뒤 기존 11개를 재확인했다.

## 실제 요청과 실패 지점

[Strict 추적 Job](https://github.com/scarlel96-design/AURA-Ultra/actions/runs/46339600715/job/141587861264)의 격리 입력은 JDK 17, SDK 37.0, 서명된 Gradle 9.9.3과 Wrapper다. 허용한 Gradle 기본키 `EA96F38569C044AAEF7FCF732887F479B0B9771A` 및 서명 서브키 `F3FF33E96F18AA62DD580F9651FBF517CE6D6B80`가 배포 ZIP과 Wrapper JAR에서 일치했다. 둘 다 SHA-512 VALIDSIG다. 배포 ZIP SHA-256은 `4f2135b741f272acc88c168a52202a0a63fceee0cd61ee753da79694cd2b1e4b`, 생성한 Wrapper는 `621008afc4f5d59357fcf06ffa644dd5aade5e091bdc363742710445f73cdaf8`였다. [Gradle 공식 체크섬](https://gradle.org/release-checksums/).

원본 R05·R07 아카이브를 검증했다. 351개 해시는 그대로이고 R07 메타데이터 6개를 합한 357개를 그대로 사용했다. R07 XML SHA-256은 `11c3de04e8d215032434d3aaac2872c1870d37656f7023b67b4422c44f35968f`다. 원본 그래프 86개와 추가 빈 `androidApis` 1개를 대조했다. 신규 해시 등록은 0개다.

| POM | 실제 최초 관측 다운로드 문맥 | Maven Central 요청 ID | 정확한 SHA-256 |
|---|---|---:|---|
| `org.apache.groovy:groovy-bom:4.0.29` | `auraAuditDependencyGraph` → `androidLintTool` → `org.apache.groovy:groovy:4.0.29` | 8505 | `c24277dec93f146bcda25f5ae4391d6527e384e2132efa32184c1e852b42bca9` |
| `org.junit:junit-bom:5.13.3` | `auraAuditDependencyGraph` → `unified-test-platform-gradle-work-action` → `org.junit.platform:junit-platform-launcher:1.13.3` | 8654 | `e3b93e9bb8871969cf11c0e8ff10f507841db1885ca10578e290846f660fd68e` |

두 파일 모두 Google 저장소에서 not-found 작업이 두 번 관측됐다. 이어 Maven Central에서 받았다. 각 공식 URL은 [빌드 입력 대조표](bom-input-delta.json)에 있다. 별도 [아카이브 재검증](https://github.com/scarlel96-design/AURA-Ultra/actions/runs/46340030378/job/141589251571)에서 44개 ZIP 멤버 CRC, 원본 추적 SHA-256, 작업 ID, Central에서 별도로 얻은 바이트와 Gradle 캐시 바이트가 모두 일치했다.

다운로드와 검증 실패는 별개다. 두 POM을 내려받은 상위 작업은 그래프 수집 태스크였다. 이후 `:apps:watchface:parseWff2DebugLocalResources`가 `androidApis`의 의존성 검증에서 이 POM들을 거절했다. 빈 모듈 그래프로 파일 요청과 검증 범위를 추정할 수 없다. R08 추적은 8,493개 작업, 73,373개 진행 이벤트, 766개 요청 레코드를 읽었다. 관측 범위의 무결성 이상은 0건이다. 중간에서 멈춘 이 실행은 Settings·Plugin·Detached·다른 격리 호출자 전체의 범위를 보장하지 않는다.

## 게시자·라이선스와 남은 차단점

- **JUnit:** [공식 5.13.3 태그의 KEYS](https://github.com/junit-team/junit-framework/blob/9e8abddfcf3f0eb960658fca6f5b27b4d148ebe6/KEYS) Git blob 및 SHA-256을 검증했다. 원본 POM과 분리 서명에 대해 `FF6E2C001948C5F2F38B0CC385911F425EC61B51`의 SHA-512 VALIDSIG를 확인했다.
- **Groovy:** [ASF 프로젝트 KEYS](https://downloads.apache.org/groovy/KEYS)와 [ASF 커미터 공개 키](https://people.apache.org/keys/committer/paulk.asc)로 같은 서명 지문 `34441E504A937F43EB0DAEF96A65176A0FB1CD0B`를 확인했다. 두 검증 모두 `VALIDSIG`와 `KEYEXPIRED`를 같이 냈다. 명령 종료 0만으로 만료 상태를 통과시키지 않았다. Groovy 신뢰 미확정이다. [실제 서명 원본과 실행](https://github.com/scarlel96-design/AURA-Ultra/actions/runs/46340338381/job/141590237838).
- 원본 POM의 Apache-2.0 / EPL-2.0 선언을 각 공식 태그의 LICENSE·NOTICE와 대조했다. 새 발견 2개의 출처·실바이트·서명·라이선스 기록을 분리했다. 두 행은 전체 SBOM이나 제품 NOTICE 적합성 증명이 아니다. 전체 빌드/런타임 SBOM, 배포 NOTICE, 기존 변형 JAR 및 게시자 잔여 증거는 OPEN이다.

프로젝트 `write-locks`는 종료 1였다. 새 격리 시험물의 생성/양성/실제 파일 변조/복원/잠금 누락은 각각 0/0/1/0/1로 기대값과 일치했다. 프로젝트 잠금 생성 완료, Strict clean 재실행, 16개 Assemble/Lint 완주, 후보 전용 회귀·격리 호출자, 공식 WFF/APK/Manifest/메모리/개발용 서명은 NOT RUN이다. 호스팅 공통 Bootstrap·Windows·문서 CI 성공은 후보 Strict 성공과 별개다.

## G0~G7

| 게이트 | 실제 판정 |
|---|---|
| G0 | 기준 main·R07 제출·GPT 독립 검수·문서·원본 CI 확인. 로컬 DNS 재시도 없이 검증된 호스팅 활용. |
| G1 | R08 분석기 수정, 기존 시험 유지. 호스팅 변경은 새 전용 브랜치의 감사 워크플로와 증거 코드에 한정. |
| G2 | 새 분석기 16 PASS. R07 기준선에 신규 시험을 적용하면 FAIL. 롤백 복사본 기존 11 PASS. |
| G3 | 실제 Gradle 음성 시험 PASS. 프로젝트 Strict FAIL. 전체 후보 및 회귀 NOT RUN. |
| G4 | Gradle/Wrapper 서명, 두 POM 경로와 원본 바이트 확인. JUnit 서명 확인. Groovy 만료 및 전체 NOTICE/SBOM OPEN. |
| G5 | 개발 측 아카이브 재검증과 별도 호스팅 서명 확인. GPT 총괄의 R08 독립 검수 대기. |
| G6 | PARTIAL. AUD-R04-05 OPEN. 제품 NO-GO, PR HOLD. |
| G7 | 실행 명령·종료 코드·원본 로그·SHA-256·변경 diff·롤백을 제출한다. |

Groovy의 현재 유효한 게시자 증거, 또는 정확히 동일한 POM을 뒷받침하는 별도 권위 증거를 확보하고 독립 검토를 받는다. 그 결정과 승인 후 검토된 후보에서만 전체 Strict를 한 번 실행한다. 기존 357개 핀을 유지한다. 잠금과 그래프의 정확한 일치, 실패 차단, 전용 회귀, 전체 라이선스/NOTICE/SBOM을 확인한 후에만 다음 판정을 한다.
