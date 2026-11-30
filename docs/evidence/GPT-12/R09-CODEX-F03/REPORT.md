# CODEX-GPT12-R09-F03 — Groovy 기본키와 서브키 만료 판정

**서명 증거 확인 / 통합 PARTIAL / AUD-R04-05 OPEN.** 두 POM은 신뢰 승인 대기다. 제품 NO-GO, PR #2·#3·#5·#6·#7 HOLD.

기준 main `33c172ff3dc651a3ad1437564e5849417f8d0343`, R08 제출 `c54e31109ddba08c4a0688f43d91f2235a57f1fe`. [지정된 GPT 독립 검수](https://github.com/scarlel96-design/AURA-Ultra/blob/3aa3edfbf839cd8ac0de15ee1642c0e1c1e99272/docs/evidence/GPT-12/R08-CODEX-F03-INDEPENDENT-REVIEW.md)는 실제 기본키와 만료 서브키를 구별했다. 그 판정을 새로 받은 ASF 키 및 동일 POM과 서명으로 재검증했다. 최신 AGENTS 및 필수 PRE-FLIGHT 문서, 소유권, F03 승인 조건과 기존 PR을 대조했다. [기준 기록](preflight.json).

## 실제 서명 검증

[Groovy 프로젝트 KEYS](https://downloads.apache.org/groovy/KEYS)와 [ASF 커미터 공개 키](https://people.apache.org/keys/committer/paulk.asc)를 호스팅에서 각각 새로 받았다. 두 요청 모두 HTTP 200이었다. [ASF 이사회 공개 기록](https://whimsy.apache.org/board/minutes/Groovy.html)은 Paul King의 Groovy 프로젝트 역할 및 같은 ASF UID를 확인할 수 있는 근거다. 두 공식 공개 키 묶음의 SHA-256 및 지문은 [서명 증거](groovy-signer-receipt.json)에 있다.

| 지문 | 키 역할 | 관측 상태 |
|---|---|---|
| `34441E504A937F43EB0DAEF96A65176A0FB1CD0B` | 기본키. 이 POM의 실제 서명 키 | 만료일 없음. 2026-11-30 UTC 공개 키 자료에서 폐기 상태 미관측 |
| `297A57B020EF30EBB6DC93EFCA890A5FA09CFD80` | 암호화 서브키 | 2024-10-21 08:08:51 UTC 만료. 이 POM 서명에 미사용 |
| `5697E2DF257752D9ED0CD127EA8543C570FAF804` | 서명·인증 서브키 | 같은 시각 만료. 이 POM 서명에 미사용 |

아카이브 원본 POM SHA-256 `c24277dec93f146bcda25f5ae4391d6527e384e2132efa32184c1e852b42bca9`, 분리 서명 SHA-256 `18cefff302dd9d0db04daeda26cf6c418168611f82ae690506c7d3ad10848edf`. 양쪽 ASF 키로 검증했다. `VALIDSIG`의 서명·기본 지문은 모두 위 기본키와 일치했다. SHA-512이며, 서명 생성 시각은 2025-10-15 01:06:04 UTC, 분리 서명 만료값은 0이다. `EXPKEYSIG`, `REVKEYSIG`, `KEYREVOKED`는 나오지 않았다. 이 결과는 확인한 공개 키 자료와 관측 시점에 한정한다.

**`KEYEXPIRED` 두 건은 이 POM에 사용되지 않은 서브키의 상태였다.** 임시 진단 키 묶음에서 해당 서브키 두 개만 제외했다. 동일 원본 POM과 서명을 다시 검증하자 경고만 사라졌고, 기본키의 `VALIDSIG`는 유지됐다. 원래의 전체 공개 키를 사용하고 POM 복사본에 개행을 추가한 대조군은 `BADSIG`와 종료 1을 냈다. [GnuPG 상태 설명](https://github.com/gpg/gnupg/blob/master/doc/DETAILS#keyexpired-expire-timestamp) · [실제 호스팅 실행](https://github.com/scarlel96-design/AURA-Ultra/actions/runs/46344199547/job/141602593249).

임시 진단 키는 후보에 넣지 않았다. R08의 기존 서명 정책은 그대로다. 이번 증거는 위 지문과 이 파일에 대한 **개별 신뢰 검토 자료**다. 그룹 신뢰 규칙, 만료 경고 완화, 키서버만을 근거로 한 예외를 도입하지 않았다. JUnit POM은 R08의 정확한 SHA-512 서명과 [공식 키](https://github.com/junit-team/junit-framework/blob/9e8abddfcf3f0eb960658fca6f5b27b4d148ebe6/KEYS)를 재사용했다. 두 POM 모두 `UNREVIEWED`다.

## 보존 범위와 남은 작업

R05·R07·R08 원본 아카이브로 검증 목록 357개와 별도 POM 2건을 대조했다. 두 POM을 검증 목록에 추가하지 않았다. R05 라이선스 기록 202개 좌표 중 선언 134개, 직접 선언 없음 36개, 정확한 캐시 POM 없음 32개다. 357개 파일에 이 기록을 연결했다. 두 직접 POM의 Apache-2.0 및 EPL-2.0 선언과 기존 공식 NOTICE 참조도 기록했다. [라이선스 범위 요약](archived-input-license-summary.json) · [357개 원본 입력 원장·실제 로그](https://github.com/scarlel96-design/AURA-Ultra/actions/runs/46344199547/artifacts/15343945464). 전체 라이선스, 배포 NOTICE, 최종 SBOM 적합성은 OPEN이다. 이 원장은 출시 SBOM이 아니다.

총괄 승인 전이므로 R09의 후보 Strict 잠금 생성·clean replay, 16개 Assemble/Lint, 격리 호출자, 필수 회귀, 공식 APK 검증은 모두 **NOT RUN**이다. 프로젝트의 마지막 실제 Strict 결과는 R08의 `write-locks` 종료 1이다. 이번에는 새 의존성 해석을 실행하지 않아 신규 누락 여부는 미확정이다.

총괄이 두 파일의 지문·SHA-256·서명 증거를 승인한 후, 격리 후보에 해당 파일 두 개만 추가한다. 기존 357개 핀과 정책을 그대로 유지한다. 전체 Strict 검증을 한 번 수행한다. 새 미확정 파일이 나오면 원본 로그와 요청 경로를 남기고 중단한다.

| 게이트 | 판정 |
|---|---|
| G0 | main, R08 제출과 지정된 독립 검수, 필수 문서 및 기존 PR 확인. |
| G1 | 진단 코드 및 별도 호스팅 감사만 추가. 신뢰 조건과 제품 소스 변경 없음. |
| G2 | Windows 및 호스팅의 진단 시험 각 8 PASS. 거부 조건을 제거한 대조군의 6개 하위 단언이 실패. |
| G3 | 실제 POM 서명 양성·대조군 확인. 후보 Gradle 검증 NOT RUN. |
| G4 | 현재 공개 키의 기본·서브키 및 경고 원인 확인. 전체 NOTICE/SBOM과 후보 APK OPEN. |
| G5 | 개발 측 결과 제출. GPT 총괄의 R09 독립 판정 대기. |
| G6 | PARTIAL, AUD-R04-05 OPEN, 제품 NO-GO 및 기존 PR HOLD. |
| G7 | 원본 실행, SHA-256, 검증 명령·종료 코드, diff 및 롤백 기록. |
