# CODEX-GPT12-R15-F03 — 실제 Strict clean replay 진입 검토

**PARTIAL / 실행 HOLD.** 격리 런처를 구현했다. Windows에서 새 시험 17개를 통과했다. 네이티브 하드링크 시험 1개는 호스트 접근 제한으로 미실행이다. Linux 실제 격리 경계와 완전한 제품 스테이징은 미검증이다. 제품 Gradle은 실행하지 않았다.

## 기준과 범위

- 최신 main: `33c172ff3dc651a3ad1437564e5849417f8d0343`. [총괄 판정](https://github.com/scarlel96-design/AURA-Ultra/commit/edd08c8f724a12e400943d5fc2797ce4f5621533): `edd08c8f724a12e400943d5fc2797ce4f5621533`. R14 증거: `67ddcd28958f4f98de6a60d9886ebc19bc1af8c6`.
- 재생 대상 제품 원본: `fa74ed550565fef3d8d3aa11457d8cea0fdedfa4`. 420개 추적 경로의 blob과 파일 모드를 원장에 고정했다. 원장 SHA-256: `30eb7af9903fe2439c67ece8c1e1c2f0dfbdf63725ad786a0dd3d5751798aaf2`.
- main의 AGENTS, STATUS 및 필수 개발 문서를 대조했다. 독립 판정의 승인 범위를 사용했다. 최신 main에 별도 R15 작업지시서 경로는 없다.
- 워크플로 6개를 확인했다. Bootstrap, Windows repro, Doc budget은 필터 없는 push로 실행된다. 나머지 경로 필터에는 R15 증거 디렉터리가 없다. 읽기 전용 제출 커밋에 [skip ci]를 적용한다. PR 생성과 workflow dispatch는 하지 않는다. [GitHub 문서](https://docs.github.com/en/actions/how-tos/manage-workflow-runs/skip-workflow-runs)는 적용 범위를 push 및 pull_request로 제한한다.
- 공통 CI, 제품, 모듈, 기존 PR, 원본 보안 정책은 수정하지 않았다. R14 부수 CI 결과를 R15 근거로 사용하지 않았다.

## 런처와 실패 차단

1. `replay.py execute`는 검토된 실행 승인 없이는 입력을 열기 전에 거부한다. 현재 기본값은 `AUTHORIZATION = None`이다. 옵션, 환경 변수, 파일로 이 값을 바꿀 수 없다.
2. 승인된 진입은 R13/R14 코드와 원본 ZIP을 고정 해시에서 연다. 비공개 사본에 읽은 바이트의 해시를 확인한다. 확인한 사본에서만 ZIP 또는 TAR를 읽는다. 별도 승인 목록, 대체 해시 또는 임의 보류 목록을 받지 않는다.
3. 전체 입력 389개, 승인 54개, 보류 6개, 기존 XML 359개, 정확한 GET 404 155개를 고정한다. 과거 제품에서 읽은 363개만 재생의 필수 요청 집합이다. 존재만 확인한 26개는 격리에 남긴다. Coroutines 루트 1.8.0은 허용하지 않는다.
4. 정확한 제품 원본을 복사한다. 고정된 스크립트만 루프백 보호 계층에 연결한다. Plugin Portal 응답은 허용하지 않는다. 잠금 4개와 XML 1개는 누락, 해시 차이, 중복에서 실패한다. 정책 파일을 읽기 전용으로 마운트한다.
5. Linux 실행 경로는 호스트와 다른 네트워크 이름공간에서 루프백만 허용한다. 보호 계층과 자식이 이 네트워크를 사용한다. 자식은 별도 PID·마운트 환경, 비관리자 UID/GID, 제거된 권한, 빈 캐시와 빈 홈으로 시작한다. bwrap 자식 PID와 실제 이름공간을 확인한다.
6. 정확한 승인마다 루트 전용 원장에 한 번의 시도만 기록한다. 과거 검증한 Gradle ZIP과 Wrapper 해시를 확인한다. 외부 URL에서 도구를 받지 않는다. JDK 17·SDK 37을 포함한 Linux 이미지와 호스트 도구의 정확한 해시 승인이 필요하다.
7. 자식 실행을 허용한 경우 명령, PID, 종료 코드와 세션을 연결한다. 판정 전에 원본 로그, 추적, 캐시, 잠금, 그래프와 APK를 보존한다. Gradle 종료와 감사 결과는 별도다. 요청, 추적, 캐시 바이트 또는 그래프가 다르면 보류한다.
8. 기존 잠금 4개를 재사용하도록 고정했다. `--write-locks`는 사용하지 않는다. 기존 그래프 87개와 Assemble/Lint 16개를 비교한다. 공식 WFF, APK, Manifest, 메모리, debug 서명, 격리 호출자, 필수 회귀는 승인 후 검증할 항목이다.

## 출처·라이선스·NOTICE·SBOM

총괄 R14 재검증은 389개 중 387개 행에서 POM 선언 또는 상위 계층의 라이선스 근거를 확인했다. 확인된 고지 파일 해시는 115개다. R15에서는 두 빈 항목의 공식 POM 표기를 확인했다. [Sonatype OSS Parent 7](https://central.sonatype.com/artifact/org.sonatype.oss/oss-parent/7)과 [Sonatype OSS Parent 9](https://central.sonatype.com/artifact/org.sonatype.oss/oss-parent)의 POM 주석은 Apache-2.0을 표시한다. 이 근거를 하위 구성 요소의 라이선스로 일반화하지 않는다.

`license_scope.py`는 중첩 JAR/AAR/ZIP의 NOTICE를 경로와 해시로 기록한다. 기존 그래프에서 런타임과 비런타임 구성 요소를 구분한다. 합성 중첩 보관본 시험이 통과했다. 전체 원본 확장 스캔, 전체 출처의 게시자 근거 및 출시 APK의 고지 의무 검토는 미완료다. 출시 SBOM은 실제 승인된 결과물을 기준으로 확정한다.

새 공식 Coroutines 배포자 근거가 없었다. 이전 키·서명·원본 수집을 반복하지 않았다. 정확한 POM/Module 6개의 보류를 유지한다. 공식 키 연결을 확보하거나, 별도 사용자 결정으로 정확한 6개의 1회 격리 진단 예외를 검토한다. 이 보고서는 예외나 제품 신뢰를 승인하지 않는다.

## 검증 및 재개 조건

| 게이트 | 이번 결과 |
|---|---|
| G0 | 최신 main, 필수 문서, R14 독립 판정과 CI 확인. |
| G1 | R15 증거 범위만 변경. 워크플로 6개 확인. 공통 워크플로와 필수 정책 유지. |
| G2 | 새 시험 18개 중 17개 통과, 네이티브 하드링크 1개 NOT RUN. 별도 복사본 역적용 성공. |
| G3 | 승인 없는 진입 종료 3 확인. Linux 실제 격리 및 제품 Strict clean replay NOT RUN. |
| G4 | 기존 389/54/155/4/359/87 근거 재사용. POM 2개 라이선스 표기 확인. Linux 스테이징·고지·출시 SBOM OPEN. |
| G5 | 총괄 독립 검수 대기. Coroutines 보류 6개와 Linux 이미지·도구 해시의 별도 승인 필요. |
| G6 | AUD-R04-05 OPEN, F04/C01 HOLD, 기존 PR HOLD, 제품 NO-GO. |
| G7 | 변경, 원본 로그, 명령, 종료 코드, SHA-256과 복사본 롤백 결과 제출. |

Linux에서 제품을 호출하지 않는 격리 검사로 UID, 외부 네트워크 차단, 캐시 차단, 자식 PID 및 마운트 경계를 확인한다. Linux 이미지와 호스트 도구의 정확한 바이트를 검토한다. Coroutines 6개에 대한 결정을 기록한다. 총괄이 실행을 승인한 뒤 정확한 스테이지에서 Strict clean replay를 한 번 수행한다. 새 경로, 바이트 차이 또는 격리 실패가 나타나면 원본 증거를 보존하고 중단한다.
