# CODEX-GPT12-R13-F03 — 공급망 원본, 보호 저장소, 재실행 준비

**PARTIAL / 제품 재실행 승인 대기.** 기존 359개 검증 항목과 리다이렉션 POM 30개, 총 389개의 정확한 바이트를 확보했다. 별도 Gradle에서 실제 소비 경로 5종을 검증했다. 제품 replay로 승격할 수 있는 신뢰 범위와 저장소 조회 실패 목록의 총괄 판정은 열려 있다.

## 기준

최신 main `33c172ff3dc651a3ad1437564e5849417f8d0343`, [총괄 판정 `3da9ad94d6f5852850405f57ad986e1cd5d78682`](https://github.com/scarlel96-design/AURA-Ultra/commit/3da9ad94d6f5852850405f57ad986e1cd5d78682), R12 제출 `18abf4bfd595fa66cb31b6fb072f3127eb0596ad`를 확인했다. 필수 문서와 기존 PR 및 CI는 [PRE-FLIGHT](preflight.json)에 기록했다. 실제 R11 캡처는 [Artifact 15349222080](https://github.com/scarlel96-design/AURA-Ultra/actions/runs/46358666463/artifacts/15349222080)이다. 그 제품 진단과 이전 Gradle 리다이렉션 시험은 반복하지 않았다.

새 승인 36개와 이전 승인 8개의 정확한 본문과 분리 서명 SHA-256을 모두 대조했다. [새 승인 원본](lead-approval.json)의 SHA-256은 `1ad705548de7e8b7b2081ec0feefafadae9745c1061a921dffccf865176f626d`다. [이전 승인 원본](prior-approval.json)의 SHA-256은 `f7de1bf5a668364aefdf759971d6ae95a87b2b630fbe3946e2cf75ade3ca290b`다. 기존 359개 XML SHA-256 `2a4961934ebb93fa9060fb11f438f5a62681a0c08b393f3e728aaa3c7f8bde06`을 유지했다. 신규 해시 등록, 키 예외, 정책 변경은 0개다.

## 잔여 8쌍

[단일 잔여 신뢰 원장](remaining-trust.json)에 각 POM·Module의 정확한 URL, SHA-256, 분리 서명과 파일별 판정 조건을 정리했다.

| 범위 | 결과 | 후속 판정 |
|---|---|---|
| Jetifier 2쌍 | 공식 Google Maven 그룹 인덱스가 두 beta10 좌표를 확인한다. [AOSP prebuilt 고정 태그](https://android.googlesource.com/platform/prebuilts/tools/+/refs/tags/studio-2026.1.1/common/m2/repository/com/android/tools/build/jetifier/)에서 POM·Module·JAR 6개를 가져왔다. **6/6**이 Google Maven 원본 SHA-256과 일치했다. | [정확한 근거](jetifier-provenance.json)로 파일별 판정을 요청한다. 과거 정확한 분리 서명 URL은 HTTP 404였다. 무서명 예외는 등록하지 않았다. |
| Guava와 JSpecify 2쌍 | [Guava 릴리스](https://github.com/google/guava/releases/tag/v33.8.0)와 [JSpecify 릴리스](https://github.com/jspecify/jspecify/releases/tag/v1.0.1)의 게시 계정은 둘 다 `cpovirk`다. [계정 공개 키](https://github.com/cpovirk.gpg)의 두 기본키 전체 지문이 R12에서 검증한 각각의 파일 서명 지문과 일치했다. | [키 파싱 증거](publisher-account-key-result.json)와 기존 실제 서명으로 정확한 4개 파일을 검토 요청한다. 전체 키 신뢰 또는 실시간 폐기 확인으로 확대하지 않는다. |
| OpenTest4J 1쌍 | [공식 1.3.0 릴리스](https://github.com/ota4j-team/opentest4j/releases/tag/r1.3.0)의 서명된 Git 태그를 원본 JUnit 키 자료로 직접 검증했다. GnuPG 종료 0. R12에서 Maven 두 파일을 검증한 키와 전체 기본키·서명 지문이 같다. | 정확한 두 파일의 프로젝트 연결을 근거로 총괄 판정을 요청한다. |
| Coroutines 3쌍 | [1.8.0](https://github.com/Kotlin/kotlinx.coroutines/releases/tag/1.8.0) 및 [1.9.0](https://github.com/Kotlin/kotlinx.coroutines/releases/tag/1.9.0) 공식 릴리스, R12의 서명 6개 일치와 AndroidX 소비자 근거를 확인했다. | JetBrains 측에서 해당 라이브러리 서명 기본키의 권한을 명시한 독립 근거가 남았다. 키서버 항목은 권한 증거로 쓰지 않는다. |

새 승인으로 처리한 항목은 없다. Coroutines 1.8.0 루트 파일의 기존 미관측 판정도 유지한다. 해당 루트의 신규 요청은 허용하지 않는다.

## 불변 입력 물리 증거

- [원본 요청 363개 ZIP](https://github.com/scarlel96-design/AURA-Ultra/actions/runs/46376789215/artifacts/15356677543). R11 원본 추적의 정확한 양성 URL을 기준으로 원본 아카이브를 재사용했다. 없는 바이트만 그 URL에서 한 번 수집했다.
- [가용성 25개와 조회 실패 증거 ZIP](https://github.com/scarlel96-design/AURA-Ultra/actions/runs/46377583590/artifacts/15357167481). 본문 수신 기록이 없는 26개 묶음에서 25개를 같은 좌표의 확인된 공식 저장소에서 확보했다. 원래 빌드에서 소비됐다는 판정은 아니다.
- [마지막 Kotlin JAR ZIP](https://github.com/scarlel96-design/AURA-Ultra/actions/runs/46377850927/artifacts/15357525695). Maven Central 301이 [JetBrains의 정확한 2.4.0 배포 파일](https://github.com/JetBrains/kotlin/releases/tag/v2.4.0)로 연결됐다. 배포 원본 60,351,320바이트의 SHA-256은 `c2b25e8c1c93ec416ba4327f5e31eaec0f0c8847241b9353e294b8db9dce564f`로 기존 pin과 일치했다. 승인 후 사용할 수 있는 물리 가용성 증거다. R11의 실제 소비 증거는 아니다.

R11의 원래 실패 관측 155개를 같은 URL·메서드로 한 차례 확인했다. 현재 결과는 전부 HTTP 404였다. 이 키는 메서드와 경로를 묶어 별도로 기록했다. 일반 404 규칙 또는 경로 와일드카드로 승격하지 않았다.

[통합 불변 입력 인덱스](https://github.com/scarlel96-design/AURA-Ultra/actions/runs/46378536945/artifacts/15357811193)를 별도 실행으로 생성했다. 정확한 389개 본문을 ZIP에서 다시 열어 검증했다. 인덱스는 파일별 보관 ZIP, 멤버 경로와 해시, 과거 관측 여부, 155개 미승인 조회 실패를 연결한다. [조립 검증 결과](assembly-receipt.json)는 제품 제공을 `QUARANTINED_PENDING_LEAD`로 기록한다.

## 실제 Gradle과 보호 계층

[최종 테스트](https://github.com/scarlel96-design/AURA-Ultra/actions/runs/46378180690/job/141710600815)는 서명된 Gradle 9.9.3과 JDK 17을 사용했다. 별도 Linux 네트워크 네임스페이스에 loopback만 두고 기본 외부 경로를 제거했다. 관리 프로세스와 실제 Gradle 자식의 OS 권한을 분리했다. Gradle 사용자 홈은 새로 만들었다. JVM의 외부 연결과 감독자 소켓 대조는 둘 다 네트워크 도달 불가를 반환했다.

Gradle Strict 명령 종료 0. **Settings·Plugin·Buildscript·Detached·태스크** 다섯 경로가 실제 실행됐다. 사용할 수 있는 파일 14개 중 12개를 사용했다. 정확히 등록된 정상 404 응답 8건은 정상 대체 조회로 이어졌다. 실제 응답 이벤트, 원본 Gradle 추적 및 캐시의 정확한 바이트가 일치한 뒤 세션을 봉인했다. [원본 로그·추적 ZIP](https://github.com/scarlel96-design/AURA-Ultra/actions/runs/46378180690/artifacts/15358080044).

[보호 코드](sealed_guard.py)는 본문 누락·중복·변조, 미승인 URL, 예상하지 못한 추적, 교차 세션과 증거 위조를 실패 처리한다. 종료 뒤 요청에는 본문 없이 410을 반환하고 기존 세션의 판정을 무효로 만든다. 사용하지 않은 승인 파일은 별도 집합으로 둔다. 원본은 실제 보호 서버가 별도로 기록한 이벤트와 대조한다. 세션 봉인은 해당 감독자에서 검증한다. 외부 독립 서명이나 임의의 악성 빌드에 대한 일반적 증명으로 해석하지 않는다.

로컬 제어 시험 6/6, 최종 Linux 6/6, 기존 정책 10/10. SHA 검증 제거 결함 주입은 실패했다. 별도 복사본 롤백도 확인했다. 중립 시험 첫 실행은 알려지지 않은 정확한 marker JAR 경로를 차단했다. 그 파일이 존재하지 않는 중립 저장소의 정확한 404를 명시한 뒤 Settings 실행을 확인했다. 이어 Gradle의 쓰기 요구에 맞춰 보호된 시험 디렉터리만 수정한 최종 실행이 성공했다. 초기 감사 브랜치 고정 Action 구성 불일치는 최종 독립 워크플로에서 원래 정책의 순서로 바로잡았다. 기존 정책 테스트와 공통 워크플로는 수정하지 않았다.

## 총괄 판정 요청

- 5쌍의 새 게시자·출처 근거를 정확한 파일 단위로 판정한다. Coroutines 3쌍의 미해결 권한은 별도 판정한다.
- 389개 바이트 보관본의 제품 사용 범위와 155개 정상 조회 실패 후보를 승인할지 검토한다. 중립 Gradle에서 검증한 외부 경로 차단과 세션 보호를 제품에 연결하는 것은 별도 단계다.
- 승인 뒤에만 R11의 기존 잠금 파일 4개로 Strict clean replay를 한 차례 실행한다. `--write-locks`는 사용하지 않는다. 4개 잠금 바이트, 그래프 87개, Assemble/Lint 16개, 공식 APK 검사, 격리 호출자, 회귀 시험은 **NOT RUN**이다.
- 직접 라이선스 선언, Guava 부모 POM 및 Jetifier Apache-2.0 증거를 재사용했다. 전체 배포 출처·라이선스 의무, NOTICE와 최종 SBOM은 OPEN이다. 이 저장소 입력 인덱스는 사용 범위나 최종 유통 SBOM을 증명하지 않는다.

| 게이트 | 상태 |
|---|---|
| G0 | 최신 main·판정·선행 증거 확인. |
| G1 | 359개 pin, 제품 코드, 기존 정책 및 PR 유지. |
| G2 | 보호 제어 6/6, 결함 주입 검출, 롤백. |
| G3 | 중립 실제 Gradle Strict 종료 0, 소비 경로 5/5. 제품 replay NOT RUN. |
| G4 | 물리 입력 389개 확보. 개별 신뢰와 제품 입력 승인·라이선스·NOTICE·SBOM OPEN. |
| G5 | 독립 검수 및 실제 replay 승인 요청. |
| G6 | F03 PARTIAL · AUD-R04-05 OPEN · F04/C01 HOLD · 기존 PR HOLD · 제품 NO-GO. |
| G7 | [명령·종료 코드·증거 SHA-256](VERIFICATION.txt)과 원본 ZIP 제출. |
