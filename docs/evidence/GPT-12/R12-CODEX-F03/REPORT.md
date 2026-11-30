# CODEX-GPT12-R12-F03 — 게시자 검토, 바이트 보호, 재실행 선행 조건

**PARTIAL.** 잔여 POM·Module 26쌍의 단일 검토 원장을 제출한다. 24쌍의 분리 서명이 암호학적으로 일치했다. 두 Jetifier 쌍은 원래 서명 URL이 HTTP 404였다. 새 신뢰 등록은 0건이다. 보호 계층과 증거 보존 시험을 통과했다. 제품 Strict clean replay는 총괄 승인과 제품 소비 경로 검증을 기다린다.

## 기준

최신 main: `33c172ff3dc651a3ad1437564e5849417f8d0343`. [총괄 판정](https://github.com/scarlel96-design/AURA-Ultra/commit/d4f4622de2c2c76d38bc5a9ee5dc64e6f1d89370), [GPT 원본 대조](https://github.com/scarlel96-design/AURA-Ultra/commit/f4f21e2b64efd2c5ade880195f1cd6df904f6b70), [GPT 실제 빌드 ZIP 15349222080](https://github.com/scarlel96-design/AURA-Ultra/actions/runs/46358666463/artifacts/15349222080)을 확인했다. 파일별 문서 blob, 원본 소스, PR 및 CI는 [PRE-FLIGHT](preflight.json)에 있다. 로컬 HTTPS DNS 조회는 종료 6이었다. 기존 아카이브를 GitHub Linux 실행기에서 직접 재검증했다.

기존 359개 XML SHA-256은 `2a4961934ebb93fa9060fb11f438f5a62681a0c08b393f3e728aaa3c7f8bde06`이다. 기록된 SHA-256과 원본 바이트가 일치했다. 변경된 해시, 신규 루트 pin, 보안 정책 변경은 0개다. 제품 진단과 기존 Gradle 리다이렉션 시험을 반복하지 않았다.

## 게시자와 아티팩트

[단일 신뢰 원장](trust-ledger.json)은 잔여 26쌍의 정확한 URL, 파일, SHA-256, 서명 해시, 기본키와 서브키, 라이선스, 승인 조건을 담는다. 공식 Codex 수집, 공식 GPT 수집, 실제 GPT 캐시 사본의 POM 30개·Module 30개가 **60/60 바이트 동일**했다. 각 캐시 파일은 하나만 있었다. 경로의 SHA-1 표기 정규화는 신뢰 판정에 사용하지 않았다. SHA-256과 실제 바이트 비교를 유지했다.

| 범위 | POM·Module 쌍 | 실제 검토 결과 |
|---|---:|---|
| Android 빌드 도구 | 11 | Google 공개 기본키와 서명 서브키가 일치했다. 해당 공개 문서의 범위는 Linux 패키지다. Maven 범위와 `KEYEXPIRED` 진단의 구체적 키 귀속은 미확정이다. |
| Jetifier | 2 | 정확한 주소의 POM 및 Module 서명 4개가 HTTP 404다. 무서명 예외를 등록하지 않았다. |
| Kotlin | 7 | GnuPG가 실제 서명 서브키를 JetBrains가 공개한 Maven Central 기본키에 연결했다. 초기 자동 문구는 서브키와 기본키의 문자열 차이만 표시했다. 실제 기본키가 공식 지문과 일치하므로 원장에서 구분했다. |
| Coroutines | 3 | 키서버에서 받은 키의 실제 서명이 일치했다. 프로젝트가 이 키의 서명 권한을 공개한 근거는 추가 검토가 필요하다. |
| Guava, JSpecify, OpenTest4J | 3 | 실제 서명은 일치했다. Guava는 AndroidX 소비자 근거와 R05 POM 해시가 있다. JSpecify는 대체 키로 성공했다. OpenTest4J는 JUnit 키의 해당 배포 범위를 더 확인한다. |

[Kotlin 공식 Maven 서명 기본키](https://kotlinlang.org/docs/security.html) · [Google 공식 키 게시 범위](https://www.google.com/linuxrepositories/) · [원본 GnuPG 상태 ZIP](https://github.com/scarlel96-design/AURA-Ultra/actions/runs/46372389382/artifacts/15355485635). 폐기 관련 표시는 검토한 공개 키 자료의 상태까지만 의미한다. 실시간의 독립 폐기 권한 확인과 별도 총괄 승인을 대신하지 않는다.

기존 승인 4쌍은 총괄 결정의 정확한 본문과 서명 SHA-256만 사용했다. 다른 26쌍은 보호 계층에 등록하지 않았다. Coroutines 1.8.0 루트는 총괄이 인정한 두 제품 실행의 추적·그래프·잠금·캐시 미관측 판정을 유지한다. 상호 메타데이터 링크는 사용 증명이 아니다. 향후 요청·그래프·잠금·캐시에 루트가 나타나면 차단한다.

## 보호 계층과 실제 보존

[보호 코드](byte_guard.py)는 승인 원장 자체의 SHA-256, XML 359개 원본, 파일의 좌표·경로·SHA-256을 확인한다. 승인 파일을 메모리의 불변 바이트에 결합한다. 로컬 HTTP 응답은 사전 검증한 동일 바이트만 전달한다. 원격 서버, 리다이렉션 또는 캐시 대체 경로가 없다. 예상하지 못한 요청이 한 번이라도 발생하면 그 세션의 정상 제공과 사후 검증도 차단한다. 캐시에서는 파일마다 정확히 하나의 동일 사본을 요구한다. 실제 응답 기록, 수신 경로·길이, 캐시 바이트가 모두 일치해야 소비 증거를 인정한다.

[실행 결과](guard-and-retention-result.json): 최종 Linux 시험 9/9, 실제 기존 승인 파일 8/8 HTTP 응답 및 보관 캐시 바이트 일치. 경로 정규화 별칭과 알려지지 않은 HTTP 메서드도 차단했다. 이는 보호 계층을 통과한 HTTP 클라이언트 시험이다. 현재 제품 Gradle 소비의 증거는 아니다. 최초 로컬 Windows 실행에서는 loopback 연결 재설정으로 전체 시험이 종료 1이었다. 사본의 SHA-256 비교만 제거한 결함 주입은 예상대로 실패했다.

[보존 코드](retention.py)는 실제 명령 상태, 산출물 보존, 감사, 통합 여부를 별도 필드로 쓴다. 감사 전에 정확한 잠금 경로 4개, 그래프 3개, APK 원본 8개, XML과 원본 로그를 보존한다. 누락·이름 변경·변조를 통과시키지 않는다. 원본 GPT ZIP으로 보존 기능을 실행했다. 원본의 잠금·APK 바이트가 모두 동일했고, 의도한 감사 차단 뒤에도 남았다. [최종 보존 ZIP 15355805787](https://github.com/scarlel96-design/AURA-Ultra/actions/runs/46373494730/artifacts/15355805787). 이 시험에서 Gradle은 시작하지 않았다.

## 통합 판정 요청과 재개 조건

1. [단일 원장](trust-ledger.json)의 파일별 게시자 증거와 정확한 SHA-256을 총괄이 검토한다. 26쌍 전체를 한 번에 신뢰 처리하지 않는다.
2. 기존 359개 XML과 보존된 4개 잠금 파일을 사용한다. `--write-locks`를 사용하지 않는다. 검증된 전체 저장소 입력과 기존 규칙을 그대로 준비한다.
3. 깨끗한 Gradle 사용자 홈에서 실제 settings·plugin·buildscript·detached·작업 요청이 검증 계층만 통과하도록 연결한다. 실행기에서 외부 네트워크 경로를 차단한다. 우회 불가와 저장소의 정상적인 조회 실패를 사전 검증한다. 라이브 프로젝트의 이러한 연결은 현재 NOT RUN이다.
4. 별도 승인 후 Strict clean replay를 1회 실행한다. 4개 잠금 파일의 바이트와 87개 그래프를 비교한다. 새 요청·루트·캐시 중복 및 바이트 차이가 발생하면 증거를 보존하고 중단한다.

라이선스 직접 선언은 29개 POM에서 확인했다. Guava는 [공식 태그의 부모 POM](https://raw.githubusercontent.com/google/guava/v33.8.0/pom.xml)의 Apache-2.0 선언을 근거로 분리 기록했다. 기존 359개 전체의 출처, 배포 라이선스, NOTICE, 최종 SBOM은 OPEN이다. 과거 373개 임시 CycloneDX 조사는 최종 빌드에 연결된 SBOM이 아니다. Kotlin 컴파일러 두 버전의 정확한 배포 경로와 marker 저장소 차이도 미해결이다. 기존 공식 APK, Flavor·Basic·Material 및 회귀 검증은 NOT RUN이다.

| 게이트 | 실제 상태 |
|---|---|
| G0 | 최신 main·판정·실제 캡처·기존 PR·필수 문서를 확인했다. |
| G1 | 359개와 보호 경로를 유지했다. 변경은 R12 증거와 독립 실행용 감사에 한정했다. |
| G2 | Linux 9/9, SHA-256 검사 결함 주입 검출, 별도 복사본 롤백. Windows loopback 오류 보존. |
| G3 | 60/60 메타데이터 대조, 8/8 보호 응답, 실제 원본 잠금 4개·APK 8개 보존. 제품 재실행 NOT RUN. |
| G4 | 24쌍 실제 서명 일치. 2쌍 서명 없음. 파일별 권한, 배포 라이선스·NOTICE·SBOM 및 제품 소비 연결은 OPEN. |
| G5 | GPT 총괄에 원장과 보호 증거를 제출한다. R12 독립 판정과 재실행 승인은 대기 상태다. |
| G6 | PARTIAL. AUD-R04-05 OPEN · F04/C01 HOLD · 기존 PR HOLD · 제품 NO-GO. |
| G7 | [명령·종료 코드·증거 해시](VERIFICATION.txt), 원본 로그와 ZIP 링크를 제출했다. |
