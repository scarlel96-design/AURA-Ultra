# CODEX-GPT12-R07-F03 — Strict 메타데이터 범위

**PARTIAL / 새 후보 실행 BLOCKED / AUD-R04-05 OPEN.** 제품 NO-GO, PR #2·#3·#5·#6·#7 HOLD. R-02/20/21/22/25, WO-02/33/37. 개발 측 제출이며 GPT 총괄의 독립 검수는 별도다.

## 기준과 실제 실패

- 최신 main `33c172ff3dc651a3ad1437564e5849417f8d0343`, 트리 `f1c7656bf73d8047fda0d67dbdf464ec66049502`. 작업 브랜치 `codex/gpt12-r07-f03-coverage`. AGENTS, STATUS, 작업지시서, 필수 운영 규정과 기술 문서, 소유권, 설정·빌드·CI를 같은 SHA에서 확인했다. [소스와 CI 기준](preflight.json).
- 원본 R05 `f51612c55e6f94903eba5eded006b223c7e4d124`, R07 `fa74ed550565fef3d8d3aa11457d8cea0fdedfa4`. [R05](../R05/REPORT-RESULT.md), [R06](../R06/REPORT.md), [R07](../R07/REPORT.md), [F03 승인 조건](../../MID-AUDIT/F03/PROVENANCE-HANDOFF.md), [별도 GPT 출처 검토](https://github.com/scarlel96-design/AURA-Ultra/blob/acb5f2dd7f636c1f39373f32fec90a026b57e060/docs/evidence/GPT-12/R07/GPT-INDEPENDENT-PROVENANCE-REPORT.md)를 대조했다.
- [기존 R07 실제 Job](https://github.com/scarlel96-design/AURA-Ultra/actions/runs/46324685896/job/141540638649)에서 명령별 종료 코드를 직접 읽었다. Wrapper 0, 시험물 잠금 생성 0, 양성 0, 파일 변조 1, 복원 0, 잠금 누락 1이다. 프로젝트 `write-locks`는 1이다. [원본 CI 발췌](r07-job-141540638649-excerpt.log)에는 원문 시간과 출력이 있다. 이번에 재사용한 수신 검증기는 동일 원본 발췌에서 `BLOCKED`를 반환했다. 독립 ZIP 대조나 새 Gradle 실행으로 계산하지 않는다.
- 원본 [ZIP 15335605628](https://github.com/scarlel96-design/AURA-Ultra/actions/runs/46324685896/artifacts/15335605628)의 CI 출력 SHA-256은 `78165d7eabbe2429b220bdeec46a889efe308fe9c46b452a2128e5f2a94df74a`다. 연결 서비스는 파일 참조를 반환했다. 로컬 전달 호스트는 DNS 오류 6이다. 이번 로컬의 ZIP 실바이트, CRC, XML/graph/HTML/fixture 파일별 재검증은 NOT RUN이다. 다음 단락의 세부 결과는 이전 GPT 원본 ZIP·HTML 검토에서 얻었다.
- 이전 검토는 XML 351개 해시 유지 및 6개 추가를 확인했다. R07 목록 357개 SHA-256은 `11c3de04e8d215032434d3aaac2872c1870d37656f7023b67b4422c44f35968f`다. 원래 그래프 키 86개는 그대로였다. 유일하게 추가된 `(:apps:watchface,project,androidApis)`는 모듈이 없었다. `:apps:watchface:parseWff2DebugLocalResources`에서 두 BOM의 **POM** 체크섬이 누락됐다. 두 좌표의 `.module` 체크섬과 좌표 스캔은 POM의 체크섬을 대체하지 않는다. 새 제안은 357개 목록을 입력으로만 읽으며 한 줄도 변경하지 않는다.

## 원인과 남은 확인

기존 `gradle_inventory.init.gradle`은 `projectsEvaluated` 이후 프로젝트와 buildscript의 등록된 resolvable 구성만 순회한다. `incoming.resolutionResult`에서 선택된 모듈 ID를 기록한다. Settings/Plugin 초기 해석, 구성 컨테이너 밖 detached 해석, 태스크 중 요청한 파일과 저장소를 이 목록으로 증명할 수 없다. [Gradle 해석 단계](https://docs.gradle.org/current/userguide/dependency_resolution.html)와 [ConfigurationContainer](https://docs.gradle.org/current/javadoc/org/gradle/api/artifacts/ConfigurationContainer.html)가 그래프와 파일 요청의 차이를 설명한다.

R05는 그래프를 따로 만든 뒤 16개 태스크에서 체크섬 목록을 수집했다. R07은 프로젝트 전체와 buildscript classpath 잠금을 활성화한 후 `--write-locks`, 그래프 태스크, 제품 태스크를 한 호출에 실행했다. 따라서 그래프 키·모듈의 일치로 수집 당시와 잠금 적용 당시의 해석 경로가 같다고 볼 수 없다. 기존 원본은 R06 root classpath 6개와 R07 자원 파싱 2개가 각각 검증되지 않은 메타데이터에서 중단됨을 보여 준다. **근본적인 수집 결함은 선택 모듈이나 이전 체크섬 목록만으로 파일 요청 범위를 대체한 데 있다.** 두 POM 각각을 처음 요청한 AGP/Gradle 내부 작업, 직접 저장소 URL, 잠금 활성화와의 인과관계는 새 추적 전까지 미확정이다.

| 경로 | 현재 증거 | 새 런타임 검증 |
|---|---|---|
| Settings | main은 PluginManagement의 Google, Central, Plugin Portal과 일반 해석 저장소를 별도 선언한다. | NOT RUN |
| Plugin / root classpath | Plugin marker와 classpath 의존성은 각각 파일 유형과 저장소를 확인해야 한다. 기존 R06 root FAIL은 이전 증거다. | NOT RUN |
| Detached | 등록 구성 열거로 범위를 확인할 수 없다. 실제 부모 작업과 외부 요청의 결합이 필요하다. | NOT RUN |
| 태스크 / androidApis | R07 기존 원본 검토에서 빈 그래프 및 자원 파싱 POM 2개 누락을 확인했다. | 정확한 부모 작업, 요청 URL, 두 POM의 바이트는 NOT RUN |

## 수집 도구와 출처

[`coverage_inventory.py`](coverage_inventory.py)는 Gradle 9.9.3의 [BuildOperationTrace](https://github.com/gradle/gradle/blob/v9.9.3/platforms/core-runtime/build-operations-trace/src/main/java/org/gradle/internal/operations/trace/BuildOperationTrace.java) JSONL을 읽는다. Gradle 시작부터 수집한 별도 추적 로그마다 요청을 작업 ID·부모 작업과 연결한다. 등록 경로와 미분류 요청, 실패·미완료 작업, 체크섬·서명 부속 요청을 보존한다. 알려진 파일명과 미등록 파일명을 구분한다. 한 프로젝트에 대한 목록 일치가 다른 경로나 실제 바이트 일치를 뜻하지 않는다. 캐시 적중에 원격 요청이 없거나 중간에서 빌드가 실패하면 관측 범위도 제한된다. 수집기는 체크섬 등록, 신뢰 판정, 네트워크 요청, Gradle 실행을 하지 않는다.

| 정확한 POM | 검증 대상 원본 | 게시자 근거와 한계 |
|---|---|---|
| `org.apache.groovy:groovy-bom:4.0.29` | [Central POM](https://repo.maven.apache.org/maven2/org/apache/groovy/groovy-bom/4.0.29/groovy-bom-4.0.29.pom), 같은 경로의 `.asc` | [Apache 변경 이력](https://groovy-lang.org/changelogs/changelog-4.0.29.html)과 [ASF Groovy KEYS](https://archive.apache.org/dist/groovy/KEYS)를 확인했다. 이 POM과 공개 키의 서명 연결은 NOT RUN. |
| `org.junit:junit-bom:5.13.3` | [Central POM](https://repo.maven.apache.org/maven2/org/junit/junit-bom/5.13.3/junit-bom-5.13.3.pom), 같은 경로의 `.asc` | [JUnit 공식 릴리스](https://github.com/junit-team/junit-framework/releases/tag/r5.13.3)를 확인했다. 이 POM의 서명 키와 공식 게시자 연결은 미확정. |

두 Central 요청은 DNS 오류 6이다. 두 POM의 원본 SHA-256과 서명 확인은 NOT RUN이며 승인한 게시자·파일은 없다. 기존 GPT 검토의 357개 중 222개는 이전 직접 바이트 비교가 있다. 이전의 정확한 핀 기반 검증 10건은 이 비교와 다른 분류다. 세 Kotlin Gradle 변형 JAR의 경로, 나머지 서명, 전체 라이선스 및 NOTICE, 빌드·런타임을 구분한 SBOM은 미완료다. 기존 OSV 204좌표는 서로 다른 시점의 범위 합계이며 새 스캔이 아니다.

## 실행 결과와 재개 조건

| 게이트 | 판정과 근거 |
|---|---|
| G0 | 최신 문서·소스·원격 상태 확인. 로컬 JDK 17/SDK 37 확인. 공식 배포와 원본 ZIP 수신은 BLOCKED. 최신 main 공통 CI에는 취소된 실행이 있다. |
| G1 | 추적과 고정 목록의 대조 도구 및 시험만 추가했다. 변경 전후 diff와 대상 범위를 확인했다. |
| G2 | Python 시험 11 PASS. 잘못된 멤버십 판정 결함 1건을 시험이 검출했다. |
| G3 | 새 Strict 빌드, 잠금 생성과 깨끗한 재실행, 16개 Assemble/Lint, 필수 회귀, 실제 Gradle 변조/잠금 누락 및 격리 호출자 시험은 NOT RUN. 원래 R07 시험물 결과는 위 원본 증거에 한정한다. |
| G4 | 새 공식 WFF 검증, APK 8개 구조·Manifest·메모리·debug 서명은 NOT RUN. [공식 WFF](https://developer.android.com/training/wearables/wff), [Google 검사 도구](https://github.com/google/watchface), [apksigner](https://developer.android.com/tools/apksigner). 이전 R05 APK 검사 결과를 이번 후보에 전용하지 않는다. 출처·라이선스·NOTICE·SBOM OPEN. 출시 서명 미승인. |
| G5 | 개발 측 단독 검토 및 별도 복사본 롤백 확인. 새 제출에 대한 GPT 총괄 독립 검수 대기. |
| G6 | PARTIAL. AUD-R04-05 OPEN, 제품 NO-GO, 기존 PR HOLD. |
| G7 | 원격 제출용 보고서, 실행 명령·종료 코드, 원본 로그 위치, 해시 목록, diff와 롤백. |

1. 격리 호스트에서 원본 R05·R07 ZIP의 핀, CRC, XML 351+6, 그래프 86+빈 1, HTML과 로그를 확인한다.
2. 공식 Gradle 9.9.3 ZIP과 Wrapper의 실바이트·서명·독립 키 핀을 확인한다. 같은 JDK 17/SDK 37에 전용 Gradle home을 사용한다.
3. 기존 잠금과 그래프 init을 그대로 두고 [추적 실행안](VERIFICATION.txt)을 한 번 적용한다. 원본 그래프 및 잠금과 비교한다. 정확한 실제 요청 경로의 POM과 서명을 확보한다. 단순 경로 발견은 신뢰 승인으로 처리하지 않는다.
4. 미확정 파일의 실제 바이트, 게시자 및 예외 여부를 독립 검토한다. 첫 미확정 실패에서 로그를 보존한다. 자동 해시 등록이나 같은 실패 반복은 하지 않는다.
5. 검토된 후보에만 전체 Strict 잠금과 clean replay를 실행한다. 16개 태스크, 실제 바이트 변조, 잠금 누락, 격리 호출, 필수 회귀와 공식 APK 검사를 원본 로그와 함께 대조한다.

운영 문서, 제품 소스, Domain·Intelligence, 공통 CI, 기존 PR과 main은 변경하지 않았다.
