# CODEX-RV02-ENTRY-REPAIR R03 — 완료·재시도 정책 검토안

상태: **정책 승인 대기 / 구현·시험 NOT RUN**. 제품 NO-GO, 기존 PR HOLD.

## 기준과 확인 결과

- 정본: `main` `a1287a24f66722973cd00579165f363ed80da673`. 같은 SHA의 [AGENTS.md](https://github.com/scarlel96-design/AURA-Ultra/blob/a1287a24f66722973cd00579165f363ed80da673/AGENTS.md)와 [R03 지시서](https://github.com/scarlel96-design/AURA-Ultra/blob/a1287a24f66722973cd00579165f363ed80da673/docs/operations/agent-orders/CODEX-RV02-ENTRY-REPAIR-R03.md)를 대조했다.
- 확인 문서: README, STATUS, 아키텍처, 요구사항, 품질 게이트, ROADMAP, SECURITY, DATA_INTELLIGENCE, ADR-008. 운영 문서는 RESUME, INVARIANTS, TASK_RECORD, VERIFICATION, TEMPLATE, GPT 계획, 차단점, 이력, 배정표를 확인했다. R01·R02 지시서와 소유자·독립 검수 기록을 대조했다.
- Intelligence 입력: `codex/rv02-entry-repair` `718ffdbc1a61a6978254156d7d45f0780bcf0fc0`, 트리 `dcd75fb4809140dfe806c8f504da08cd565630eb`, 29개 파일. 열린 PR #7의 `7501dcfe990c7f16123b8fdc44a90baf7354533b` 대비 35개 추가는 모두 기존 증거다. 로컬 증거 체크아웃의 Intelligence 트리도 일치한다.
- Domain 입력: `codex/rv02-domain-fence` `6964bd7d0111180242447addba378f480b2049eb`, 트리 `4b151ff2e29d54086e316c15e42f1e91d188c716`, 27개 파일. 로컬 후보와 GPT 감사 커밋 `e718ea6539b97a84f97bf9603cadffacc4f3b53f`의 Domain 트리가 일치한다. [감사 CI 원본](https://github.com/scarlel96-design/AURA-Ultra/actions/runs/46242078584/job/141280926857)은 JDK 17, `DOMAIN_INVENTORY rv02-fence`, Kotlin 113 PASS, 검사기 30 PASS를 기록한다.
- Grok 작업트리: 정식 종료 기록과 로컬 `aura-rv02-wt`를 대조했다. HEAD `7501dcfe990c7f16123b8fdc44a90baf7354533b`, 수정 6개, 미추적 3개다. 9개 경로의 상태와 SHA-256이 R02 마지막 기록과 일치했다. 파일을 복사하거나 수정하지 않았다.
- `main`의 문서 예산 및 Windows 재현성 CI는 성공했다. Bootstrap은 첫 조회에서 진행 중이었다. 새 R03 브랜치, 코드, 합성 작업트리, 시험 결과는 없다. 이 기록은 로컬 검토안이다.

## 권고 정책

1. **신뢰 시간.** 직렬 호출자가 주입하는 단조 밀리초 공급원과 양의 유한 구간 `receiptLifetimeMs`를 요구한다. 시간 원점은 프로세스 세션 안에서 고정한다. 공급원은 콜백, 페이로드 또는 `referenceTime`에 의존하지 않는다. 운영 구간은 검증된 상위 작업 수명에서 정한다. R03은 SDK 시간 제한이나 제품 기본값을 정하지 않는다. Domain과 Intelligence 본체는 시스템 시계를 직접 읽지 않는다.
2. **마감.** `begin` 시 `deadline = now + receiptLifetimeMs`를 한 번만 계산한다. 음수, 시계 오류, 오버플로에서는 영수증을 열지 않는다. 유효한 시간은 `startedAt <= now < deadline`이다. 직전 단조 샘플과 같아도 유효하다. 후퇴는 해당 영수증을 종료한다. 만료는 `now >= deadline`이다. 재시도와 성공 접수는 마감을 연장하지 않는다. 이미 공개된 레코드에는 영수증 마감을 적용하지 않는다.
3. **시도 예산.** 진짜 활성 영수증에 최대 6회의 `accept`를 허용한다. 검증 실패 다섯 번 뒤 여섯 번째 정상 시도를 허용한다. `INVALID_OBSERVATION`, `FORECAST_SEPARATE`, `KIND_SEPARATE`, `VALUE_MISSING`, `TTL_SEPARATE`만 재시도 대상으로 둔다. `SUPERSEDED`는 해당 결과를 종료한다. 여섯 번째 재시도 가능 오류는 `RETRY_EXHAUSTED`로 종료한다. 이후 동일 영수증은 `STALE_RECEIPT`다. 잘못된 영수증은 현재 예산이나 시계를 바꾸지 않는다.
4. **단일 완료.** 활성 영수증의 신원과 세대, 유효 시간을 검증한다. 그 뒤에 출처와 관측을 확인한다. 첫 성공이 `OPEN`을 `PENDING`으로 바꾼다. 반복 `accept`는 값을 교체하지 못한다. `HISTORICAL`, `UNKNOWN`, 권한 무효화, 취소, 단조 시계 후퇴 및 만료는 영수증을 종료한다. 진짜 `PENDING`만 마감 전에 공개할 수 있다. `commit`과 `read`는 공개 전에 동일한 보호 조건을 적용한다.
5. **취소와 무결성.** 취소는 정확히 일치하는 현재 `OPEN` 또는 `PENDING`만 대상으로 한다. `OPEN` 종료는 기존 공개 값을 건드리지 않는다. `PENDING` 종료는 해당 스트림을 철회하고 이전 값으로 돌아가지 않는다. 취소, 만료, 소진, 단조 시계 후퇴는 구분할 수 있는 결과로 보고한다. 늦거나 위조된 취소, 완료, fault는 더 새로운 기록을 지우지 않는다.
6. **관측 시간.** 스트림마다 검증 성공 접수와 성공한 최종 공개·읽기의 최대 `referenceTime`을 저장한다. 잘못된 관측, 틀린 영수증, 만료 실패는 이 값을 올리지 않는다. 같으면 허용한다. 현재 레코드의 최종 공개·읽기가 더 이르면 같은 권한 generation에서 `WITHDRAWN/CLOCK_ROLLBACK`, 값 없음이다. 관측은 `referenceTime >= expiresAt`에서 별도로 만료한다. 스트림 fault·만료·재승인 뒤에도 최대값을 유지한다. 복구는 새 acquisition과 최대값 이상의 신선한 관측만 허용한다.
7. **세대와 fault.** 새 `begin`과 최종 `read` 전에 현재 세대를 대조한다. 해당 스트림의 낡은 상태만 정리한다. 다른 스트림의 현재 값과 철회 순서를 보존한다. 신뢰된 직렬 호출자는 fault 발생 시점의 불투명 문맥을 넘긴다. 현재 세대와 스트림이 일치할 때만 Domain 경계를 기록한다. `wasAcquiredAfter`가 참일 때만 같은 세대에서 재개한다. 경계 누락은 거부한다. 진짜 grant 전 fault는 검증된 새 세대에서만 복구한다. 가짜 acquisition이나 권한 회전은 사용하지 않는다.

## 양립하지 않는 단언과 결정 요청

[등록 시험](https://github.com/scarlel96-design/AURA-Ultra/blob/718ffdbc1a61a6978254156d7d45f0780bcf0fc0/modules/intelligence/src/test/kotlin/io/github/scarlel96/aura/intelligence/ProtectedBoundaryTest.kt#L412-L434)은 같은 `gait`를 `02:00`에 `3.0`으로 공개한다. 그 뒤 `00:10` 읽기에도 `3.0`을 요구한다. [R03 C2](https://github.com/scarlel96-design/AURA-Ultra/blob/a1287a24f66722973cd00579165f363ed80da673/docs/operations/agent-orders/CODEX-RV02-ENTRY-REPAIR-R03.md)는 같은 조건에서 `CLOCK_ROLLBACK`, 값 없음을 요구한다. 또한 같은 시험의 `pulse`는 `01:00` 정상 접수와 역행 철회 뒤 `00:10`에 0을 공개하기를 요구한다. 이 정책에서는 해당 복구 시각이 `01:00` 이상이어야 한다.

권고: GPT 총괄이 최소 fixture 변경을 승인하도록 요청한다. 뒤의 `gait` 격리 확인은 `02:00`으로 맞춘다. `pulse` 0 복구의 접수·최종 읽기는 `01:00`으로 맞춘다. 등록 이름, 값, 권한, 오류 단언, 다섯 번 실패 후 성공 흐름은 유지한다. 원래 시간 역행은 기존 7개 재현 시험 및 새 경계 시험으로 검증한다. 승인 전에는 등록된 시험을 수정하지 않는다.

기존 두 인수 생성자와 동기 fault 호출에 필요한 호환성도 검토한다. 실제 호출 경로는 조사한 고정 소스에서 시험뿐이었다. 실제 경계에는 명시적 시간과 신뢰된 fault 문맥을 요구한다. 필요한 경우 테스트 전용 주입 도우미로 기존 호출 형태를 유지한다. 도우미는 테스트 소스에만 위치하며 생성 시 동일한 유한 정책을 사용한다. 생산 경로에 무기한 기본값이나 무문맥 fault 우회는 추가하지 않는다. 공통 계약 또는 기존 fixture 범위 변경은 총괄이 확정한다.

## 승인 이후 검증

`codex/rv02-entry-repair-r03`을 고정 Intelligence 증거 HEAD에서 시작한다. 승인된 Domain Git blob을 별도 합성 작업트리에 넣는다. 기존 합성 도구와 Domain pin을 수정하지 않는다. 합성 전후 경로, 모드, blob과 SHA-256을 기록한다.

기존 226 PASS와 4 FAIL 원본을 재사용한다. 승인 후 Domain 113개, 기존 Intelligence 124개, 기존 집중 7개와 신규 경계 시험을 실행한다. 이전 4개 실패가 성공하는지 확인한다. `longRunKeepsInvariants`와 기존 시험 식별자를 대조한다. 정상, 오류, 경계, 회귀 및 실제 결함 주입 결과를 분리한다. 마감 직전·동일·직후, 단조 시계 후퇴·오버플로, 여섯 번째 성공·소진, 취소, 거짓 출처, 오래된 fault/receipt, 관측 TTL 동일 시각과 scope·generation 격리를 검증한다. Windows와 Linux 증거를 구분한다. 총괄에 정확한 시험 목록과 소스 pin을 제출한다. 실제 SDK·동시성·소비자 통합은 NOT RUN이다.
