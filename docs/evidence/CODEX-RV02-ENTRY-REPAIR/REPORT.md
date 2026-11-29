# CODEX-RV02-ENTRY-REPAIR — 기준 시험 및 계약 차단

2026-11-29 KST · Codex · **PARTIAL / 구현 차단** · 제품 **NO-GO**. GPT 총괄 독립 검수 대기.
작업지시서: [CODEX-RV02-ENTRY-REPAIR](https://github.com/scarlel96-design/AURA-Ultra/blob/1c4db8c8121c10b3ad9f1bf847d9151e27eea39c/docs/operations/agent-orders/CODEX-RV02-ENTRY-REPAIR.md).
사용자는 별도 Codex 브랜치에서 한정된 작업을 시작하도록 승인했다. Domain 계약 변경은 별도 소유자 승인 조건이다.

## PRE-FLIGHT 및 소유권

- 최신 main `1c4db8c8121c10b3ad9f1bf847d9151e27eea39c`. AGENTS, STATUS, RESUME, INVARIANTS, TASK_RECORD, VERIFICATION, TEMPLATE, 계획·차단점·작업 이력, 배정표, README, 아키텍처·요구사항·품질 게이트·로드맵, ADR-008, RV02-REVIEW와 RV02-ENTRY-REVIEW를 해당 SHA에서 읽었다. 재개 요청 후 같은 SHA와 문서 내용을 다시 확인했다.
- 중앙 배정표 및 RV02-ENTRY-REVIEW에서 Grok의 종료를 확인했다. 로컬에서 Grok 이름의 실행 프로세스를 발견하지 않았다. 원격/로컬 PR #7 브랜치 HEAD는 `7501dcfe990c7f16123b8fdc44a90baf7354533b`, 증거 브랜치는 `09c06417c66d0a38171c6546e7965f1c7a40640c`다. 두 원격 ref를 재개 후 다시 확인했다.
- 기존 Grok RV02 로컬 작업트리에는 수정 6개와 미추적 3개가 있었다. 모두 Domain 경로였다. 손대지 않았다. Grok 증거 작업트리는 clean이었다. PR7에서 Grok 증거 HEAD까지의 변경 14개는 모두 기존 증거 경로다.
- 독립 ASCII 저장소 `rv02-entry-repair`의 `codex/rv02-entry-repair`를 정확한 PR7 커밋에서 생성했다. 직접 GitHub 조회는 DNS에서 실패했고, 로컬 clone 두 번은 MSYS `NtCreateDirectoryObject` 권한 오류로 중단됐다. 대신 기존 Git 저장소의 object를 새 `.git/objects`로 복사했다. 기존 작업트리 변경 대신 커밋을 체크아웃했다.
- 기준 Intelligence 트리는 `dcd75fb4809140dfe806c8f504da08cd565630eb`의 29개 파일이다. Domain은 `558e18804d08ebd4d79be620962c256e0af07f96` / `c51dfeb3fe4e87201f123cd89aceb48b373a0aaf`의 26개 파일로 재료화했다. 두 스크래치에서 시험 전후 핀을 확인했다.
- [main Bootstrap 46228590496](https://github.com/scarlel96-design/AURA-Ultra/actions/runs/46228590496), [Windows 46228590473](https://github.com/scarlel96-design/AURA-Ultra/actions/runs/46228590473), [문서 46228590490](https://github.com/scarlel96-design/AURA-Ultra/actions/runs/46228590490) 성공. [PR #7 push 46145897193](https://github.com/scarlel96-design/AURA-Ultra/actions/runs/46145897193) 및 [PR 실행 46145902681](https://github.com/scarlel96-design/AURA-Ultra/actions/runs/46145902681)의 고정 복합 시험 단계가 성공했다. 이는 이전 CI이며 새 로컬 결과와 분리한다.

## 실제 Windows 실행

Windows 11 x64; Git 2.49.0.windows.1; Temurin 17.0.20.1+1; Gradle Wrapper 9.3.1; 빌드 Kotlin 2.4.21; Python 3.14.7. 새 `GRADLE_USER_HOME`으로 기존 의존성 캐시 일부와 wrapper 배포본을 복사했다. 원래 캐시와 SDK는 수정하지 않았다.
첫 두 시도는 offline classpath의 `error_prone_annotations:2.27.0` 해석에서 exit 1이었다. 테스트 미도달이다. 원본 캐시의 해당 파일을 포함해 더 짧은 새 Gradle 사용자 홈으로 캐시를 새로 복사한 뒤 실행했다. 실패 원인이 경로 길이인지 캐시 상태인지는 분리해 입증하지 않았다. [첫 로그](setup-missing-cache.log) · [두 번째 로그](setup-cached-artifact-unresolved.log).

```powershell
# Run from the workspace root. Use the independent Codex repository.
$repo = (Resolve-Path .\rv02-entry-repair).Path
$run = (Resolve-Path .\rv02-validation).Path
$env:JAVA_HOME = 'C:\Users\scarl\.jdks\temurin-17'
$env:GRADLE_USER_HOME = 'C:\Users\scarl\Documents\Codex\rv2e-g17'
$gradle = Join-Path $repo 'gradlew.bat'
$prepare = Join-Path $repo 'tools\prepare_rv02_composite.py'
python $prepare --repo $repo --output "$run\baseline"
python $prepare --repo $repo --output "$run\red"
& $gradle -p "$run\baseline\modules\domain" clean test --offline --no-daemon --no-build-cache
& $gradle -p "$run\baseline\modules\intelligence" clean test --offline --no-daemon --no-build-cache
& $gradle -p "$run\red\modules\intelligence" clean test --offline --no-daemon --no-build-cache `
  --tests io.github.scarlel96.aura.intelligence.EntryFinalTimeGapTest `
  --tests io.github.scarlel96.aura.intelligence.EntryDirectRegrantTest `
  --tests io.github.scarlel96.aura.intelligence.EntryCompletionSemanticsTest
python "$repo\tools\check_domain_results.py" "$run\baseline\modules\domain\build\test-results\test" --profile rv01
python "$repo\tools\check_intelligence_results.py" "$run\baseline\modules\intelligence\build\test-results\test" --profile rv02
python $prepare --repo $repo --output "$run\baseline" --verify-only
python $prepare --repo $repo --output "$run\red" --verify-only
```

red 복합에만 위 3개 Grok 시험 파일을 복사했다. 복사 전후 Git blob은 `fcb31234e810b83094853e79d0bc1c70f8b2e376`, `b0dca4fbc5a2e6eb22216ed6ec27dc7ea2fa499c`, `2aa3a5c7ab3fae765bc554e8bb7fc1c30e96293d`로 증거 커밋과 같다. 원본 단언은 수정하지 않았다.

| 실행 | exit | 실제 결과 | 원본 증거 |
|---|---:|---|---|
| 고정 Domain clean test | 0 | 102 PASS, XML 9개 | [로그](domain-baseline.log) · [XML](junit/baseline-domain/) |
| 고정 Intelligence clean test | 0 | 124 PASS, XML 14개. `longRunKeepsInvariants` PASS | [로그](intelligence-baseline.log) · [XML](junit/baseline-intelligence/) |
| 원본 집중 시험 clean test | 1 | 3 PASS / 4 FAIL, XML 3개. 단언 실패 4건 | [로그](intelligence-red.log) · [XML](junit/red-intelligence/) |
| 등록 인벤토리, 원본 식별자 및 파일 정합성 검사 | 0 | 226개 식별자가 Grok 기준과 일치. ERROR/SKIP 0. 세 실행의 TEST_JVM 17 확인 | [검증 로그](verification.log) · [SHA-256 목록](SHA256SUMS.txt) |

XML 자체 확인 명령의 첫 시도는 로그에서 `:testClasses UP-TO-DATE`를 `:test`로 잘못 분류해 exit 1이었다. 정확한 task 이름만 검사하도록 증거 확인식을 고쳤다. 테스트나 기존 저장소 검사기를 바꾸지 않았다. 같은 XML로 확인 명령만 다시 실행해 exit 0을 얻었다. 이 증거 디렉터리의 Git 속성은 원본 XML과 로그의 바이트를 유지한다.

| ID | 원본 시험 | 관측 |
|---|---|---|
| ENTRY-TIME-01 | `laterFinalReadThenEarlierTickAtOrAfterAcceptedAt` | 이전 시각에서 `PUBLISHED` 12.0. 기대는 `WITHDRAWN/CLOCK_ROLLBACK`, 값 없음, 동일 generation |
| ENTRY-REGRANT-01 | `freshBeginAfterDirectRegrantWithOldOpenReceipt` | `REJECTED/DUPLICATE_ACQUISITION`. 새 begin 기대는 ACCEPTED |
| ENTRY-REGRANT-02 | `oldPublishedSiblingCheckKeepsFreshGeneration` | 이전 형제 확인이 새 gait를 지웠다. 다른 scope의 steps 9.0과 generation 3은 유지됐다 |
| ENTRY-FAULT-01 | `preFaultCapabilityFirstBeginAfterFaultFailsClosed` | 장애 전 capability의 첫 begin이 ACCEPTED. 장애 후 새 capability의 ACCEPTED 대조 시험은 통과했다 |

## 중단 조건 및 정확한 인터페이스 제안

현재 `AuthorityCoordinator.view`는 state, generation, locked만 제공한다. `acquire`가 부여한 acquisitionId는 capability에서 읽을 수 있다. 하지만 장애 시점에 발급된 ID의 상한을 읽는 메서드는 없다. 장애 발생 전에 획득하고 아직 begin하지 않은 capability는 Intelligence의 slot에 기록되지 않는다.

유효한 동일 scope와 request에서 첫 발급을 장애 전 또는 장애 후로 옮기면, 경계가 처음 받는 ID는 둘 다 1일 수 있다. `permits`는 둘 다 참이고 generation도 같다. `seenAcquisition`과 `nextOrder`를 비교해도 발급 순서를 복원할 수 없다. 장애 핸들러에서 더미 `acquire`를 호출하면 실제 데이터 획득 없이 카운터를 소비한다. 상한에서 scope를 잠글 수 있다. `invalidate`는 바꾸면 안 되는 generation을 회전한다. 둘 다 이 계약을 충족하지 않는다.

Domain 소유자 검토 제안:

```kotlin
// Proposed Domain interface. No implementation in this submission.
fun snapshotAcquisitionFence(scope: AuthorityScope): AcquisitionFence?
fun wasAcquiredAfter(
    capability: AcquisitionCapability,
    fence: AcquisitionFence,
    scope: AuthorityScope,
    request: AuthorityRequest,
): Boolean
```

- `AcquisitionFence`는 읽기 전용 불투명 타입이다. 발급자, session, scope, 현재 generation 및 발급된 마지막 ID를 묶는다. 발급 전이면 마지막 ID는 0이다. unknown/locked 권한에서 스냅샷을 만들지 않는다. 재시작, 재부여, foreign issuer 및 위조 스냅샷은 기존 권한 검증과 구분해 처리한다.
- 비교 함수는 `permits`와 fence의 발급자·scope·session·generation을 확인한다. 같은 generation의 capability ID가 마지막 ID보다 클 때만 참이다. 읽기나 비교는 발급, 카운터 소비 또는 권한 변경을 하지 않는다. 포화에서 0으로 돌아가지 않는다.
- 경계는 해당 스트림에 fence를 보관한다. 실제 FSM/소비자 연결 이전에는 직렬화된 호출 계약에서만 검증한다. 권한 정보가 없는 경우에 대한 새 generation의 회복 경로, scope 포화, 서로 다른 두 request를 Domain 소유자와 검토한다.
- 완료 정책 제안: screen 거절은 기존 단언대로 동일 open receipt의 수정 재시도를 허용한다. 유효 수락, 역사/미확인 출처 거절, 명시적 cancel, 만료 및 무효화는 종료다. 종료 receipt의 늦은 결과를 거부한다. retry 기간의 상한, 명시적 cancel, 제한 시간의 출처는 총괄이 승인해야 한다. 검증 없이 무한 open을 승인하지 않는다.
- C2의 별도 설계: 스트림별 성공한 최종 시각의 watermark를 보존한다. 이전 시각은 데이터를 철회하며 권한을 변경하지 않는다. 만료 시각과 같으면 만료다. watermark 이상 시각의 새로운 유효 관측으로 회복한다.
- C3의 별도 설계: 새 begin 앞에서 이전 generation의 open을 정리한다. 이전 generation의 read/commit은 현재 sibling을 지우지 않는다. 실제 철회가 발생한 경우에만 순서가 있는 tombstone을 남긴다. 무관 scope를 건드리지 않는다.

작업지시서의 Domain 계약 중단 조건을 적용했다. C2/C3를 포함한 소스 구현, Green, 새 guard mutant 및 후보 복합 Linux CI는 **NOT RUN**이다. 현재 워크플로의 실제 composite 조건은 main과 Grok RV02 branch/PR에 맞춘 제한이다. 워크플로 정책은 변경하지 않았다. 기기·SDK·실제 보호 데이터는 범위 밖이다.

| 게이트 | 판정 |
|---|---|
| G0 | 기준 및 소유권 확인 PASS. Domain 변경 승인 없음 |
| G1 | 원본 red 4건 재현. 구현 차단 |
| G2 | 기존 인벤토리 검사 PASS, 새 guard mutant NOT RUN |
| G3 | Windows 기준 102/124 PASS, 기존 집중 시험 4 FAIL. Green NOT RUN |
| G4 | 고정 계약 검토 완료, 실제 런타임·동시성·실기기 NOT RUN |
| G5 | Codex 자기 재검토. GPT 독립 검수 대기 |
| G6 | 원본 XML 26개, 정확한 식별자, exit, tree와 파일 해시 확인 |
| G7 | 별도 증거 커밋. 중앙 상태 갱신은 GPT 총괄에 위임 |

롤백: 이 브랜치의 증거 전용 커밋을 `git revert <evidence-commit>`으로 되돌린다. 다른 브랜치를 재작성하지 않는다. 제품 **NO-GO**, PR **#2/#3/#5/#6/#7 HOLD**. main 및 기존 PR 변경 없음.
