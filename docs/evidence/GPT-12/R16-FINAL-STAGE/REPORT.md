# CODEX-GPT12 — R16 최종 제품 실행 준비

**비빌드 준비 PASS. 실행 승인 미발급. 제품 Gradle NOT RUN.**

총괄의 준비 전용 판정: [812008c8ab9df17940fa04f58939f95430738195](https://github.com/scarlel96-design/AURA-Ultra/commit/812008c8ab9df17940fa04f58939f95430738195).
착수 기준 main은 `33c172ff3dc651a3ad1437564e5849417f8d0343`이다.
게시 전 main은 `aaa3bbc9ff523f05d900bef79a6e1988eca4e01a`이었다.
두 기준의 차이는 채팅 이력 문서 한 개 추가다. 필수 운영 문서와 작업 범위는 그대로다.
고정 제품 소스는 `fa74ed550565fef3d8d3aa11457d8cea0fdedfa4`다.
승인된 Linux 격리 시험을 재실행하지 않았다. Coroutines 게시자 조사와 의존성 원본 수집도 재실행하지 않았다.

## 실제 준비 증거

- [최종 rootfs 확인](https://github.com/scarlel96-design/aura-r16-product-staging/actions/runs/46649094297): 종료 0. 비공개 원본 ZIP 15488258003, SHA-256 `d8a0b4ab5382d112729ec4c645b8c56620299d360632ab81c22654ca83054b68`.
- [고정 소스 및 Gradle 배포](https://github.com/scarlel96-design/aura-r16-product-staging/actions/runs/46649159910): 종료 0. 비공개 원본 ZIP 15489791225, SHA-256 `9a2108d842bde047f4482876b16fcf37b614f14a6faf3be7dba40bcb85bb0b48`.
- 로컬에서 두 ZIP의 SHA-256, ZIP CRC와 파일 목록을 검증했다. ZIP에서 꺼낸 제품용 TAR에도 SHA-256을 다시 계산했다.
- 원본 R16 `replay.py`를 수정하지 않았다. 도구 원본은 커밋 `a1e3c513301094ee6f724ea82e7d24cc1e2b2111`, Git blob `7162e76712ae2c51481df158923c6868276dafef`다.
- `python -I -B replay.py verify-inputs --archives … --r13 … --r14 … --output …`: 종료 0, `VERIFIED_NO_BUILD`. 승인한 ZIP 원본 7개와 입력 인덱스를 읽었다.
- `python -I -B verify-stage.py <staging-dir> <stage-manifest> <rootfs-sha256>`: 종료 0. 기존 `source_copy`, `stage_product`, `replay_bodies`를 호출했다. 승인·실행 함수와 Gradle은 호출하지 않았다.
- 결과: `PRODUCT_STAGE_NO_BUILD PASS source=420 corpus=389 admitted=363 quarantine=26 lock=4 xml=359 exception=6`. GET 404는 정확히 155개다.
- 서명 확인이 끝난 Gradle 9.9.3 ZIP의 이전 SHA-256과 실제 바이트가 일치했다. Wrapper 파일 4개도 원본 런처의 기존 해시와 일치했다.
- Coroutines 예외는 지정한 파일 6개의 경로와 바이트에만 연결됐다. 미관측 1.8.0 루트는 포함하지 않았다. 예외는 사용하지 않았다.

첫 [rootfs 준비](https://github.com/scarlel96-design/aura-r16-product-staging/actions/runs/46646916568)는 비관리자 경로 접근 거부로 종료 1이었다.
동일 TAR의 [재검증](https://github.com/scarlel96-design/aura-r16-product-staging/actions/runs/46648267848)은 제한된 PATH에서 `apksigner`가 Java를 찾지 못해 종료 1이었다.
최종 TAR는 기존 항목 23,279개의 원본 바이트를 유지한다. `/usr/bin/java → ../../opt/jdk/bin/java` 링크 한 개만 추가했다.
Git ZIP이 `gradlew.bat`에 변환한 줄바꿈은 원본과 달랐다. 해당 한 파일을 정확한 Git blob으로 대체했다.
그 후 원본 런처가 고정 소스 420개 전부를 대조했다. 임의의 소스 줄바꿈 정규화는 적용하지 않았다.

## 최종 환경

TAR SHA-256: `0f4d21a22c402b8c03427265df96f1192f4e76e251ea567d06155ed816a0a8f3` (848,670,720 bytes).
호스트는 Ubuntu 26.04다. 승인된 커널·도구·AppArmor SHA-256 8개가 모두 일치했다.
TAR에 Temurin JDK 17.0.21.1, Android SDK 플랫폼 37.0 및 Build Tools 36.0.0을 확인했다.
비관리자 bubblewrap에서 `java -version`, `javac -version`, `aapt2 version`, `apksigner version`이 각각 0이었다.
읽기 전용 루트와 `/init`을 확인했다. 실제 제품 프로젝트는 그 Linux 검사에서 실행하지 않았다.
원본 런처의 읽기 전용 대상은 `/`, `/project`, `/opt/gradle`, `/init`, `/state`, `/gate`다.
`/opt/jdk`와 `/opt/android`는 TAR 안에 있다. 빈 캐시, 추적, 그래프와 지정된 빌드 경로만 쓰기를 허용한다.
[환경 원장](ROOTFS.json), [도구 원본 출력](RUNTIME-CHECK.txt), [호스트 SHA-256](HOST-SHA256.txt), [불변 입력 원장](STAGE-MANIFEST.json)을 함께 검토한다.
원본 ZIP과 TAR는 별도 비공개 환경에 있다. Android SDK 바이너리를 AURA-Ultra에 게시하지 않았다.

## 일회성 실행 제한과 독립 승인

[승인 후보](APPROVAL-CANDIDATE.json)는 실제 승인과 별개다. 원본 런처의 `AUTHORIZATION=None`을 유지한다.
별도 컨트롤러의 합성 Git 참조 첫 생성은 성공했다. 같은 이름의 두 번째 생성은 HTTP 422로 거부됐다.
현재 비공개 저장소의 rulesets 조회는 HTTP 403이었다. 삭제 방지가 없는 Git 브랜치 참조는 실행 원장으로 승인하지 않는다.
실제 원장은 새 VM에서도 동일한 예외 식별자를 한 번만 등록할 수 있어야 한다. 삭제 후 재등록도 거부해야 한다.
컨트롤러는 검토된 SHA, 실행 환경 원장, 고정 run ID와 시도 번호 1을 등록한 뒤에만 제품 실행을 허용한다.
실패, 시간 초과, 불명확한 응답은 안전하게 중단한다. 실제로 등록한 시도는 실패해도 소진된 것으로 처리한다.
실행기와 제품 자식에는 원장 수정 권한을 주지 않는다. 기존 로컬 원장은 추가 방어로 유지한다.
총괄은 별도 실행 승인 전에 외부 원장의 삭제 방지, 승인 커밋과 실제 run ID 연결을 확인해야 한다.
현재 실제 원장, 제품 실행 워크플로 승인 및 실행 시도는 모두 미발급이다. 새 입력 요청이나 해시 불일치는 즉시 중단 조건이다.

G0 최신 기준 확인. G1 비빌드 범위 충족. G2 원본 런처 및 해시 대조.
G3 제품 Gradle·회귀 NOT RUN. G4 rootfs 도구 호환성 PASS. G5 총괄 검수 PENDING.
G6 제품용 외부 원장 활성화 HOLD. G7 원본과 후보 원장을 증거 경로에 기록.

**AUD-R04-05 OPEN · F04/C01 및 기존 PR HOLD · 제품 NO-GO.**
