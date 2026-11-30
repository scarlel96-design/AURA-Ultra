# CODEX-GPT12-R14-F03 — 승인 전 검토

판정: **PARTIAL / replay HOLD**. AUD-R04-05 OPEN, F04/C01 HOLD, 기존 PR HOLD, 제품 NO-GO를 유지한다.

## 기준과 정확한 입력

- 최신 main: `33c172ff3dc651a3ad1437564e5849417f8d0343`. [총괄 판정](https://github.com/scarlel96-design/AURA-Ultra/commit/edace50fcb32118374035cff1ad0061be5ea91db): `edace50fcb32118374035cff1ad0061be5ea91db`. R13 제출: `c21d1a79d02f48faafbba62c4f5ab34117555de8`.
- 실제 과거 제품 후보의 원본 소스: `fa74ed550565fef3d8d3aa11457d8cea0fdedfa4`. 최신 main과 과거 제품 원본 SHA를 구분한다.
- [호스팅 읽기 전용 실행](https://github.com/scarlel96-design/AURA-Ultra/actions/runs/46414113524)은 보관 ZIP 7개를 재사용했다. 종료는 0이다. [원본 결과 ZIP](https://github.com/scarlel96-design/AURA-Ultra/actions/runs/46414113524/artifacts/15375458547)의 게시 SHA-256은 `edbae6578e3d838a80424beecedbedbee0270025b6b25226706c3a3f44aae2f7`다. 워크플로는 이 ZIP의 모든 입력을 자체 해시 검사했다. Windows에서는 게시 ZIP 내려받기가 DNS 때문에 차단되어 별도 해시 검사는 하지 못했다.
- 승인 54개(이전 8+36, 신규 10)의 정확한 SHA-256과 원본을 대조했다. 서명 승인 항목은 기존 서명 원본의 SHA-256도 대조했다. Jetifier 신규 4개는 총괄이 승인한 AOSP 배포 원본과 일치했다. 새 신뢰 승인은 없다.
- 기존 389개(기존 XML 359개와 리다이렉션 POM 30개), GET 404 경로 155개를 대조했다. 기존 XML의 SHA-256은 `2a4961934ebb93fa9060fb11f438f5a62681a0c08b393f3e728aaa3c7f8bde06`이다. 검증 원본과 잠금 4개를 변경하지 않았다. 원본 추적의 Coroutines 루트 1.8.0 미관측 상태를 유지한다. GET 404를 HEAD에 확대하지 않았다.

## Coroutines 게시자 권한

세 쌍은 보류한다. 기존 서명 검증은 서명 서브키 `E7DC75FC24FB3C8DFE8086AD3D5839A2262CBBFB`와 기본키 `BC900CD2FC9A9D906ECBA48BE3822B59020A349D`를 연결한다. 이 연결만으로 해당 키의 게시 권한은 입증되지 않는다.

| 좌표 | POM SHA-256 | Module SHA-256 |
|---|---|---|
| kotlinx-coroutines-core-jvm:1.8.0 | a5633abd53467ceb91622d81f2e982080877145e0b76e1b75788715434885d0b | ff6a22da40040938751db0ae21177e76517dbf126a76796f5426727bf76c1228 |
| kotlinx-coroutines-core-jvm:1.9.0 | 19c4889941b3aa098bd57cc64f02f9adacc654d571a12a956de4b5bb148c6499 | b321a899e40d3ce345707aa2cfda9983ad0dcc69fea74a9b8bf906a16c1cf8a9 |
| kotlinx-coroutines-core:1.9.0 | 770f2793d05e2b027b9c799938ec1d2d4ef141ce5819c780c32c3995cadb0a47 | ad534034a953b4e12cbeeb874c66adf8b1ca14df15fe0d2e6547aa34e86dfeca |

- [Kotlin 릴리스 1.8.0 커밋](https://github.com/Kotlin/kotlinx.coroutines/commit/8c516f5ab1fcc39629d2838489598135eedd7b80)과 [1.9.0 커밋](https://github.com/Kotlin/kotlinx.coroutines/commit/d8d6f8f37978b8e202d93b34f23f101df9c5724d)은 GitHub API에서 `verified=false, reason=unsigned`다.
- 두 버전의 [공식 Maven 게시 코드](https://github.com/Kotlin/kotlinx.coroutines/blob/d8d6f8f37978b8e202d93b34f23f101df9c5724d/buildSrc/src/main/kotlin/Publishing.kt)는 동일한 Git blob `2e5028a82844303410944beba884817d4c32c729`다. 코드는 JetBrains를 개발자로 표시하고 외부 키 입력으로 서명한다. 공개 지문이나 해당 릴리스에 사용한 키는 기록하지 않는다.
- JetBrains 도메인의 WKD 고급 및 직접 경로에서 키 바이트를 얻지 못했다. HTTP 404로 판정하지 않았다. [AndroidX의 기존 키 정책](https://android.googlesource.com/platform/frameworks/support/%2B/0df7f573d8b5642503b4d8f1425f5574876fbbc4/gradle/verification-metadata.xml)은 소비자 증거다. 게시자 권한을 보강하려면 JetBrains의 공식 지문 연결, 또는 정확한 여섯 바이트에 대한 별도 총괄 판정이 필요하다.

## 제품 경로와 추적

원본 Settings와 재구성한 과거 후보의 저장소 호출을 세션 주소로 바꿨다. Plugin Management, Dependency Resolution Management, root Buildscript의 순서를 유지한다. Plugin Portal 자리는 차단 경로로 바꿨다. 승인된 Portal 응답은 없다. Detached Configuration과 태스크 실행의 저장소 선택은 재실행에서 확인해야 한다. 신규 호출의 허용 또는 예상 실패를 추정하지 않는다.

로컬 시험은 실제 후보 설정 복사본과 루프백 보호 계층을 연결했다. 합성 입력 응답은 200, 승인된 시험 경로는 404, 보류 파일은 403, 이후 요청은 409였다. 실제 389개를 이 서버로 제품에 제공하지 않았다. 런처, 실제 프로세스 PID/argv 연결, OS 격리와 캐시 차단은 제품 실행에서 확인해야 한다.

기존 제품 원본 추적에서 시작·종료 각 11,581개와 진행 170,572개를 검사했다. 기존 중립 원본에서는 시작·종료 각 244개와 진행 72개를 검사했다. 중립의 양성 GET 12개를 보존된 세션 기록과 대조했다. 과거 세션 HMAC 비밀은 보관하지 않았으므로 새로 검증하지 않았다.

## 공급망과 실행 상태

결과 ZIP의 `input-inventory.json`은 정확한 389개 파일에 출처, 해시, 승인 상태와 라이선스 증거를 연결한다. POM의 라이선스는 해당 POM 또는 재사용한 부모 POM에서 찾았다. 직접 보관된 JAR/AAR/ZIP의 NOTICE와 라이선스 파일 이름 및 해시를 기록했다. 이 목록은 빌드 입력 원장이다. 출시 SBOM, 중첩 아카이브의 전체 고지 의무 및 최종 배포물 비교는 미완료다.

R14의 전용 작업과 로컬 시험은 Gradle을 실행하지 않았다. 별도 증거 분기 게시로 [기존 공통 Bootstrap](https://github.com/scarlel96-design/AURA-Ultra/actions/runs/46414113651)이 자동 실행됐다. `gh run cancel 46414113651 --repo scarlel96-design/AURA-Ultra`는 연결 오류로 종료 1이었다. 공통 실행의 debug APK 및 격리 Material APK 단계가 완료됐다. 이 실행은 R14 후보 보호 계층, 잠금 재생 또는 Strict 검증 증거가 아니다. 분기 게시에 따른 부수 실행이며 승인 전 실행 제한을 위반했다.

| 게이트 | 결과 |
|---|---|
| G0 | 기준 main, AGENTS/PRE-FLIGHT 문서, R13·총괄 원본 및 CI 확인. |
| G1 | 전용 검토 분기. 제품 소스·공통 CI·main·기존 PR 수정 없음. 분기 게시 시 공통 CI 부수 실행 발생. |
| G2 | R13 기준 6개, R14 로컬 11개, 별도 복사본의 역적용 후 R13 6개 확인. |
| G3 | 읽기 전용 archive 실행 종료 0. 제품 후보 Strict clean replay, 소비 경로 실측, 16개 Assemble/Lint, 공식 R14 APK 검증: NOT RUN. |
| G4 | 389개/155개/54개 원본 재검사. Coroutines 6개, 전체 라이선스 고지, 출시 SBOM, 실제 입력 봉쇄는 OPEN. |
| G5 | 총괄 독립 검수 대기. 제품 재실행 승인 요청 전 미해결 조건을 확인한다. |
| G6 | PARTIAL. AUD-R04-05 OPEN, F04/C01 HOLD, 기존 PR HOLD, 제품 NO-GO. |
| G7 | 명령과 종료 코드, 보관한 원본 근거, SHA-256을 제출한다. |

재개 조건: Coroutines 6개와 Portal 차단 경로를 총괄이 검토한다. 승인된 스테이징 SHA와 격리 런처를 확정한다. 공통 제품 CI를 자동 기동하는 게시 경로를 피한다. 명시적인 재실행 승인이 나면 보존한 잠금 4개를 사용한다. 승인 전 Strict 후보를 실행하지 않는다.
