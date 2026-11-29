# CODEX-GPT12-R02-F03 — 실행 환경 및 공급망 검증

2026-11-30 KST · R-21/22/25 · WO-02/33/37 · **PARTIAL / 후보 실행 BLOCKED**. AUD-R04-05 OPEN. 제품 NO-GO, 기존 PR #2/#3/#5/#6/#7 HOLD.

## 기준과 실제 실행

기준 main은 [`9a72d1780f76b51dcbc36b8aedfe077968dcdcd3`](https://github.com/scarlel96-design/AURA-Ultra/commit/9a72d1780f76b51dcbc36b8aedfe077968dcdcd3)이다. 같은 SHA의 [AGENTS](https://github.com/scarlel96-design/AURA-Ultra/blob/9a72d1780f76b51dcbc36b8aedfe077968dcdcd3/AGENTS.md), STATUS, R02 지시서, GPT-12, 운영 규정·범위·양식·계획·차단점·이력·배정표를 확인했다. README, 아키텍처, 요구사항, 품질, 로드맵, SECURITY, WO-02, R02 원 보고, F03 R08/R10/R11/R12/R17, 이전 Codex 제출·독립 검수 및 provenance handoff를 확인했다. [22개 빌드 파일](source-surfaces.json)은 Git blob과 로컬 계산값이 일치했다. [원격 PRE-FLIGHT](remote-preflight.json)는 기준 main의 공통 CI 3건 성공과 기존 PR의 원격 상태를 기록한다.

Windows에서 Temurin 17.0.20.1+1, Git 2.49.0, Python 3.14.7을 확인했다. SDK의 API 37.0 플랫폼 JAR과 build-tools 36.0.0·36.1.0이 존재한다. AGP가 실제로 사용할 SDK 경로는 미검증이다. Gradle 작업용 새 홈을 만들었고 파일 수는 0이었다. 기존 캐시는 변경하지 않았다.

공식 Gradle, Google Maven, Maven Central, Plugin Portal 및 OSV 주소에 대한 로컬 HTTPS HEAD 7건은 DNS 단계에서 각각 curl exit 6이었다. GitHub Git 조회도 DNS에서 exit 128이었다. 이미 설치한 SDK와 JDK를 바꾸지 않았다. 확인한 배포 캐시 및 다운로드 디렉터리에 지정된 9.9.3 ZIP이 없었다. 원격 기준은 GitHub API에서 읽었다. 로컬 완전한 main 체크아웃, 후보 dependency 해석 및 Gradle 실행은 수행하지 않았다. [로컬 명령과 결과](local-preflight.log).

[후보 바이트 검증기](verify_candidate_inputs.py)는 배포 ZIP과 생성한 wrapper JAR을 실행 전에 검사한다. 지정 파일을 읽기만 하며 Gradle을 실행하지 않는다. 두 공식 해시와 읽은 바이트를 비교한다. 파일이 없거나 달라지면 비정상 종료한다. SHA 일치는 서명·게시자 신뢰 승인으로 표시하지 않는다. 단위 시험 **10 PASS**, 비교를 제거한 대조 1건 **검출**, 실제 staging 경로 ZIP·wrapper 확인은 모두 `MISSING/BLOCKED`, exit 1이다. [상세 기록](VERIFICATION.txt).

첫 도구 시험은 Windows 경로 API와 열린 파일 API가 다른 변경 타임스탬프를 반환해 2건 실패했다. 파일 시스템에서 분산을 관찰했다. Windows에서는 파일 ID·크기·수정 시각과 SHA-256을 비교한다. 최종 시험은 이 동작을 확인한다. 초기 실패 기록을 보존했다. 기존 프로젝트 시험과 검증 정책은 수정하지 않았다.

## Gradle 새 권고 적용 범위

아래 범위는 각 Gradle 유지보수팀 권고의 9.x 구간이다. main의 9.3.1과 R12의 9.6.1은 모두 영향 버전이다. [Gradle 9.9.3 릴리스 노트](https://docs.gradle.org/9.9.3/release-notes.html)와 각 권고에서 9.9.3이 일곱 항목의 명시된 영향 범위 밖임을 확인했다. 실제 취약 동작을 재현하거나 프로젝트 침해를 관측한 것은 아니다.

| 공식 권고 | 9.x 수정 바닥 | 고정 소스 및 노출 판단 |
|---|---:|---|
| [GHSA-3cfg-jpcr-gfp3](https://github.com/gradle/gradle/security/advisories/GHSA-3cfg-jpcr-gfp3) | 9.9.1 | main의 추적 트리에 버전 카탈로그 TOML이 없다. 읽은 root/Domain/Intelligence 설정에도 카탈로그 import가 없다. 외부 init 설정은 미검증이다. |
| [GHSA-gqrr-4j89-5267](https://github.com/gradle/gradle/security/advisories/GHSA-gqrr-4j89-5267) | 9.9.1 | 명시적 공통 CI checkout은 credential 저장을 끈다. 기존 Gradle 홈 레지스트리의 신뢰를 입증하지는 않는다. 공유·미신뢰 작업공간은 격리한다. |
| [GHSA-pcp8-98xm-c6pr](https://github.com/gradle/gradle/security/advisories/GHSA-pcp8-98xm-c6pr) | 9.9.1 | 오래된 로컬 daemon 레지스트리가 전제다. 신규 홈을 사용하고 공유 홈을 재사용하지 않는다. 동작 시험은 미실행이다. |
| [GHSA-4mf6-7pm2-6wm8](https://github.com/gradle/gradle/security/advisories/GHSA-4mf6-7pm2-6wm8) | 9.9.2 | 추적 설정의 저장소는 Google, Maven Central, Plugin Portal이다. SFTP 저장소 선언은 확인되지 않았다. 외부 init/미확정 팀 저장소는 별도 확인한다. |
| [GHSA-7f7r-77ff-fr6f](https://github.com/gradle/gradle/security/advisories/GHSA-7f7r-77ff-fr6f) | 9.9.2 | main에 추적 strict metadata가 없다. 고정 설정에서 변경 버전 저장소를 확인하지 못했다. R08은 과거 pilot이고 후보의 전이 변경 모듈은 미해석이다. |
| [GHSA-99wf-vhq9-wm2x](https://github.com/gradle/gradle/security/advisories/GHSA-99wf-vhq9-wm2x) | 9.9.2 | 검사한 설정·빌드 경로에서 TestKit/GradleRunner 선언을 확인하지 못했다. 미해석된 플러그인·분리 설정 이용은 미검증이다. |
| [GHSA-35pj-rg5r-8rpv](https://github.com/gradle/gradle/security/advisories/GHSA-35pj-rg5r-8rpv) | 9.9.2 | 같은 시스템 사용자 경계와 별도의 로컬 다중 사용자 노출을 구분한다. 기존 레지스트리 권한과 후보 생성 동작은 미검증이다. |

root는 AGP 9.1.1, wrapper 9.3.1, Android API 37이다. Domain KGP 2.4.21/JVM17과 R04 Intelligence KGP 2.4.21/JVM17은 별도 빌드다. [Android 공식 호환성](https://developer.android.com/build/releases/agp-9-5-0-release-notes)은 AGP 9.5 계열에 최소 Gradle 9.6.0, JDK17, 최대 API37을 기록한다. 이는 9.9.3과의 실제 호환성을 증명하지 않는다. [Android의 Kotlin 문서](https://developer.android.com/build/migrate-to-built-in-kotlin)는 AGP 9.0~9.5 기본 런타임 KGP로 2.2.10을 명시한다. R12에도 해당 좌표가 있었다. R02 후보의 실제 해석 버전은 NOT RUN이며 Domain의 버전으로 대체하지 않는다.

공통 Bootstrap은 WFF 검증, Debug APK, memory/signature 및 flavor/basic/material 격리 빌드 경로를 사용한다. Domain CI는 별도 clean JVM 시험이고 Intelligence CI는 특정 분기용 복합 작업이다. 과거 packaging workflow는 고정 과거 소스를 별도 조회한다. 현재 checkout credential 설정과 committed snapshot 도구는 소스에서 대조했다. `--no-daemon` 플래그만으로 홈이나 프로세스 격리까지 증명하지 않는다. 현재 CI 통과는 공통 체크이지 이번 9.9.3 후보의 결과가 아니다.

## 신뢰·잠금 결정

| 입력/범위 | 확인된 근거 | 남은 승인 또는 조치 |
|---|---|---|
| Gradle 9.9.3 binary ZIP | [공식 체크섬](https://gradle.org/release-checksums/) 일치: `4f2135b741f272acc88c168a52202a0a63fceee0cd61ee753da79694cd2b1e4b`. [공식 배포 목록](https://services.gradle.org/distributions/)에 detached 서명 이름이 있다. | 실바이트·서명·독립 signer fingerprint NOT RUN. 신뢰된 환경에서 확인 후 실행한다. 도구 소스 라이선스가 배포 ZIP의 각 번들 구성요소 NOTICE를 대신하지 않는다. |
| 생성 wrapper JAR | 공식 SHA-256 `621008afc4f5d59357fcf06ffa644dd5aade5e091bdc363742710445f73cdaf8`. | 검증한 배포판으로 격리 생성 후 JAR·스크립트·속성·서명 증거를 채운다. 기존 wrapper로 생성하지 않았다. |
| AGP 9.5.3, 설정 플러그인, KGP | Google 공식 안정판 문서, root/Domain/R04 설정, R12의 이전 실측 그래프. | 이번 POM/module/JAR, 게시자 및 서명, 실제 Kotlin·Lint·UTP 해석 경로와 라이선스/NOTICE 미확정. 후보 캐시에 소급 승인 금지. |
| Kotlin compiler 2.2.10/2.4.0, marker POM | 기존 공개 해시/측면 근거와 JetBrains release metadata를 보존했다. [R17](https://github.com/scarlel96-design/AURA-Ultra/blob/9a72d1780f76b51dcbc36b8aedfe077968dcdcd3/docs/evidence/MID-AUDIT/F03/REPORT-R17.md)·Codex 검수의 정확한 증거를 재사용했다. | 두 실바이트의 독립 해시, marker 최초 저장소 경로 및 독립 게시자 신뢰가 미확정이다. 같은 실패 경로를 반복하지 않았다. |
| 이전 F03 664개 | 662개 route-qualified 비교, 추가 두 개는 publisher metadata 비교. 동일 저장소 부속 파일과 관측 증거는 심사 근거다. | 전부 독립 배포 바이트가 아니다. 기존 425개 서명 존재, 12개 강한 확인, trust 승인 0. 해당 수치는 새 후보 승인이나 라이선스 커버리지가 아니다. |
| Strict 검증 및 잠금 | R08의 과거 strict·결함 음성 시험을 재사용했다. 이번 main 트리에는 추적 verification metadata나 lockfile이 없다. | 프로젝트·buildscript와 settings/plugin·detached·test/UTP·격리 호출자를 구분한다. 승인 metadata/정확한 잠금 경로를 committed snapshot 계약에 넣고 누락·변조·잠금 변경 음성 시험을 실행한다. 환경과 커버리지 없이는 적용 금지. |
| 라이선스·SBOM·권고 | 기존 R12 197 좌표를 역사 자료로 유지한다. 빌드 도구와 APK/기기 산출물 경로를 구분한다. | 새 배포판·AGP 내부·전이 의존성의 라이선스 및 NOTICE, 전체 SBOM, 새 실측 그래프의 권고 비교는 미실행이다. 라이선스·정책 승인 없이 제품으로 반영하지 않는다. |

R12의 8개 assemble 및 8개 lint 성공은 AGP 9.5.3/Gradle 9.6.1에만 해당한다. 같은 실측 그래프의 8개 좌표와 9개 권고도 유지한다. 아래 버전은 [기존 검증에 기록된 권고 수정 바닥](https://github.com/scarlel96-design/AURA-Ultra/blob/a1158e8b430c5c7aa7eee437b1d70477e4649662/docs/evidence/MID-AUDIT/F03/PLAN-R12.md)이다. 현 조합을 변경하거나 최신 승인으로 간주하지 않는다.

| R12 클래스패스/도구 좌표 | 잔여 ID / 역사 수정 바닥 | 다음 결정 |
|---|---|---|
| guava 33.4.0-jre | GHSA-xxph-c9ww-hj94 / 33.7.2 | AGP 또는 도구 유지보수자가 지원하는 상향 조합과 실제 graph 확인 |
| commons-lang3 3.16.0 | GHSA-j288-q9x7-2f5v / 3.18.0 | 동일 |
| httpclient 4.5.6 (lint) | GHSA-7r82-7xv7-xcpj / 4.5.13 | 패치 포함 공식 lint 배포판 및 실제 lint 입력 확인 |
| jose4j 0.9.5 | GHSA-3677-xxcr-wjqv / 0.9.6 | 해당 classpath 게시자 지원 수정 릴리스 확인 |
| bcpkix-jdk18on 1.80.2 | GHSA-wg6q-6289-32hp / 1.84 | AGP·lint가 지원하는 BC 계열 전체 정렬과 실제 해시 검증 |
| bcprov-jdk18on 1.80.2 | GHSA-9pwp-9qqc-pr26 (Critical), GHSA-qp49-qgx5-5m26 / 양쪽 충족 바닥 1.85 | 같은 BC 계열 조합. Critical이 미해결인 후보를 출시하지 않는다. |
| jdom2 2.0.6 | GHSA-2363-cqg2-863c / 2.0.6.1 | 상위 도구의 지원 패치 포함 여부와 해석 경로 확인 |
| kotlin-gradle-plugin 2.2.10 | GHSA-r937-wjx7-w2jp / 2.4.20-Beta1 | 안정판 지원 조합이 필요하다. AGP 9.5 기본 2.2.10, 실제 후보 미해석. 알파 AGP·강제 transitive override 금지. |

위 R12 항목의 이번 후보 잔존·해결 상태는 모두 미확정이다. 새 바이너리 또는 실제 후보 그래프 없이 전체 도구체인·번들 구성요소의 신규 권고 비교를 완료로 표기하지 않았다.

## 실행 재개 조건과 인계

승인된 격리 환경에서 공식 배포 호스트·Google Maven·Maven Central·Plugin Portal의 DNS/HTTPS를 확인한다. 검증 가능한 공식 ZIP 및 detached 서명과 독립 signer 확인 근거를 확보한다. 승인된 정확한 체크아웃과 별도 Gradle 홈을 만든다. 배포 ZIP 검증 후 생성한 wrapper와 스크립트 해시를 확인한다. 기존 SDK가 정확한 후보와 호환되는지 조회한다. 승인 없이 JDK·SDK를 설치하거나 변경하지 않는다.

그 후 9.5.3/9.9.3 한 조합에서 WFF2~5의 Debug/Release assemble·lint 16개를 실행한다. Domain/Intelligence의 승인된 원래 시험 목록을 보존한다. WFF 구조/무코드, 서명, 메모리, 격리 caller 및 strict/lock 음성 시험과 실제 원본 증거를 남긴다. 릴리스·APK·동적 구성·실기기 시험은 이번에 NOT RUN이다.

G0 원격 기준/정책·정확한 파일 확인, 로컬 빌드 전제 BLOCKED. G1 권고 7개와 적용 조건 확인. G2 새 검증기의 fixture 10개 및 결함 검출 1개. G3 후보 Gradle·SDK·회귀 NOT RUN. G4 actual dependency/security/licenses 미승인. G5 자체 검토, GPT 독립 검수 대기. G6 PARTIAL. G7 별도 증거 제출. 생산 소스·의존성·SDK·기기·CI·기존 PR 및 main은 수정하지 않았다.
