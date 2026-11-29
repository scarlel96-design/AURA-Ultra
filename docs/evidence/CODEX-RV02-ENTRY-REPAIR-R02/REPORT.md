# CODEX-RV02-ENTRY-REPAIR R02 — Domain 발급 경계

2026-11-29 KST · Codex · **Domain 후보 구현 및 Windows 검증 완료 / 통합 보류**. 제품 **NO-GO**. GPT 총괄 독립 검수 대기.

- [작업지시서](https://github.com/scarlel96-design/AURA-Ultra/blob/646d11308bb9e724fe34a2a876a1fba31314fdbd/docs/operations/agent-orders/CODEX-RV02-ENTRY-REPAIR-R02.md): R-17/21/22, WO-17/20/21/23. 사용자는 Domain 한정 소유권과 구현을 명시적으로 승인했다.
- PRE-FLIGHT 기준 main: `646d11308bb9e724fe34a2a876a1fba31314fdbd`. AGENTS, STATUS, RESUME, INVARIANTS, TASK_RECORD, VERIFICATION, TEMPLATE, 계획·차단점·이력·배정표, README, 아키텍처, 요구사항, 품질, 로드맵, SECURITY와 DATA_INTELLIGENCE를 확인했다. ADR-008, 원 지시서, R02, GPT 총괄 독립 검수 및 718ffdb 증거를 대조했다.
- 정확한 출발점: Domain `558e18804d08ebd4d79be620962c256e0af07f96`, 트리 `c51dfeb3fe4e87201f123cd89aceb48b373a0aaf`, 26개 파일. 독립 후보 브랜치 `codex/rv02-domain-fence`.
- 로컬 시험 소스: `ca37da5072e288bbc738bc8fecf07b6193949afc`. GitHub의 소스 커밋 `3f718ee93f0403c607d3349c9664a8d967d6f768`은 같은 부모와 같은 전체 트리 `eb10a126f290196b1779fd3dd8c7061748a8ca89`를 가리킨다. 후보 Domain 트리 `4b151ff2e29d54086e316c15e42f1e91d188c716`.
- main의 Bootstrap 46238692466, Windows 46238692496, 문서 46238692468은 기준 SHA에서 성공했다. Grok 종료 상태와 원격 PR #7 `7501dcf`, 원래 증거 `09c0641`을 확인했다. 기존 Grok 수정 6개와 미추적 3개는 상태 및 SHA-256을 전후 대조했다. [전](grok-before.json) · [후](grok-after.json).

## 구현과 계약

`Authority.kt`의 `snapshotAcquisitionFence(scope)`는 현재의 잠기지 않은 GRANTED 레코드만 읽는다. 마지막 발급 ID는 첫 발급 전 0, 일반 상태에서 다음 ID보다 1 작다. 마지막 ID 발급이 끝나면 `Long.MAX_VALUE`를 기록한다. 발급 경계는 비공개 불변 구현이며 숫자나 발급 표식을 노출하지 않는다.

`wasAcquiredAfter(capability, fence, scope, request)`는 기존 `permits`를 호출한다. 발급자, 현재 비공개 발급 표식, session, scope, generation을 확인한다. 유효한 capability의 ID가 발급 경계보다 큰 경우에만 참이다. 같은 ID는 거부한다. 두 API는 권한·티켓·카운터·레코드를 변경하지 않는다. 기존 발급, 비정상 처리, 포화와 잠금 계약은 그대로다.

제품 소스 변경은 `Authority.kt` 한 파일의 추가 코드뿐이다. 신규 `AuthorityAcquisitionFenceTest.kt`와 Domain `INTERFACE_CONTRACT.md`를 추가 또는 갱신했다. 기존 시험, 공용 검사기, Gradle, CI, Intelligence와 기존 PR은 변경하지 않았다. `MAX_VALUE` 시험은 테스트 코드에서만 카운터를 준비한다. 권한은 실제 티켓 확인으로 획득한다. 프로덕션 훅은 추가하지 않았다.

## 실제 실행과 증거

Windows 11 amd64, Git 2.49.0.windows.1, Python 3.14.7, Temurin 17.0.20.1+1, Gradle 9.3.1, 빌드 Kotlin 2.4.21. 기존 승인 환경의 격리 Gradle 캐시를 재사용하고 offline으로 실행했다. 도구나 의존성을 설치하거나 변경하지 않았다. Windows 각 build의 보고된 `TEST_JVM`은 17이었다.

| 단계 | 입력 | 결과 | 증거 |
|---|---|---|---|
| BASELINE | 출발점의 새 detached worktree | Gradle exit 0, 102 PASS, 원시 XML 9개 | [로그](baseline.log) · [XML](junit/baseline/) |
| MODIFIED | 정확한 세 변경 파일이 있는 Domain 후보 | Gradle exit 0, 113 PASS. 기존 102개 식별자 일치, 신규 11개, FAIL/ERROR/SKIP 0 | [로그](modified.log) · [XML](junit/modified/) · [신규 식별자](new-identities.txt) |
| ROLLBACK | 후보 소스 커밋에서 만든 별도 깨끗한 복사본 | 역패치 검사·적용 exit 0, 기준 루트 트리로 복원, Gradle exit 0, 기존 102개 exact, XML 9개 | [로그](rollback.log) · [XML](junit/rollback/) |
| 결함 주입 | 후보와 동일한 별도 소스 작업트리, 한 번에 가드 하나만 변경 | 9/9가 실제 단언 실패, 모든 Gradle exit 1. 원래 소스로 복원 | [요약](mutants/summary.json) · [원시 로그/XML](mutants/) |
| Linux | 제출 커밋 `0b89f8bd12eb5a801ea173885244d5c7be9e7abe` | Gradle 113 PASS. Windows와 같은 시험명. CI 판정 FAIL: 기존 baseline 등록에서 신규 suite 거부. 원시 XML 업로드 SUCCESS | [CI 증거](LINUX-CI.txt) |
| POSIX 롤백 스크립트 | 같은 후보 복사본 | Git for Windows sh가 시작 전 권한 오류로 exit -1073741502. 동일 검사·패치 명령을 native Git에서 성공적으로 완료 | [로그](rollback.log) |

세 Gradle 회귀의 정확한 명령과 입력, 역패치 명령 및 리터럴 결과는 [VERIFICATION.txt](VERIFICATION.txt)에 있다. [SHA-256 목록](SHA256SUMS.txt)으로 원시 XML과 로그를 대조한다. 변경 패치와 실행용 스크립트는 [authority-fence.diff](authority-fence.diff), [ROLLBACK.sh](ROLLBACK.sh)다. 롤백은 현재 작업 브랜치 대신 소스 커밋의 깨끗한 복사본에서 수행한다.

### 결함 주입 결과

| 주입한 결함 | JUnit 단언 실패 수 | Gradle exit |
|---|---:|---:|
| `equal-is-newer` | 4 | 1 |
| `uses-next-id` | 11 | 1 |
| `ignores-saturation` | 1 | 1 |
| `drops-fence-context` | 3 | 1 |
| `bypasses-permits` | 4 | 1 |
| `accepts-forged-fence` | 1 | 1 |
| `accepts-non-granted-snapshot` | 2 | 1 |
| `consumes-acquisition-id` | 7 | 1 |
| `creates-missing-record` | 1 | 1 |

각 실행은 신규 11개만 실행했다. 사전에 등록한 시험명에서 `AssertionFailedError`를 확인했다. 설정·컴파일 실패는 검출로 계산하지 않았다. [재실행 도구](run_mutations.py)는 후보 SHA와 깨끗한 스크래치를 확인하고 모든 실행을 마치면 원래 소스를 복원한다.

## 종료 게이트와 검수 조건

| 게이트 | 확인 |
|---|---|
| G0 | 최신 정본, 사용자 승인, Grok 종료 기록, 고정 부모·트리 및 26개 파일 확인 |
| G1 | 발급 경계 계약과 지시서 경로를 확인. 사용자 허용 범위의 소스·시험·문서만 변경 |
| G2 | 결함 주입 9/9 단언 실패 검출. 원본 복구 확인 |
| G3 | Windows 기준 102, 후보 113, 복구 102 PASS. Linux Gradle 113 PASS. 등록 검사 FAIL |
| G4 | 권한, scope, 요청, 포화 및 원래 잠금 동작 검사. SDK, 기기, 동시성, 실제 보호 데이터 NOT RUN |
| G5 | Codex 자기 재검토. GPT 독립 검수 대기 |
| G6 | 실제 XML·로그·종료 코드, 고정 Git 트리와 식별자 대조 |
| G7 | 소스/증거 별도 커밋. 중앙 문서와 기존 시험 등록은 GPT 총괄 소유 |

로컬 Linux는 WSL 접근 거부로 실행하지 않았다. GitHub에 제출할 때 같은 소스 트리의 Linux Domain 작업이 자동 실행됐다. 신규 11개 식별자의 등록을 GPT에 제안한다. 기존 materializer는 예전 Domain 핀을 읽는다. R02 후보의 테스트에 사용하지 않았다. 이후 Intelligence 작업은 별도 승인과 후보 Domain을 정확히 고정하는 복합 시험이 필요하다. 기존 RV02 진입 실패 4건은 이 R02에서 수정하거나 다시 실행하지 않았다.

제품 **NO-GO**, PR **#2/#3/#5/#6/#7 HOLD** 유지. main 병합과 새 PR은 수행하지 않았다.
