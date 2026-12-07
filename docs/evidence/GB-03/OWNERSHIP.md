# GPT12-GB03 통합 대상과 파일 소유권

기준: 49c37be203ebf9ef79135b44a6a5c8beb7924918. 이 문서는 소유권 선언이지 승인이 아니다.

## 이 회차가 쓴 경로
| 경로 | 소유 | 상태 |
|---|---|---|
| docs/evidence/GB-03/** | Grok Build GPT12-GB03 | 신규 evidence. 제품 빌드 입력 아님 |

다른 경로는 추가하거나 수정하지 않았다.

## 호출 대상. 수정 금지
| 대상 | 핀 또는 위치 | 소유 | GB-03 사용 |
|---|---|---|---|
| modules/domain/** | 6964bd7d0111180242447addba378f480b2049eb, codex/rv02-domain-fence | Domain fence. PR #5는 별도 HOLD | Authority, Observation, SourceId, TrustedCheckResult만 호출 |
| modules/intelligence/** | 35df27efe26540cd9b81a65fa6bde2962fe5ceac | RV02 R04. PR #7 HOLD와 다름 | ProtectedBoundary, step, deliveredIntent, PolicyCandidates |
| apps/watchface/** | 이 HEAD | 제품 WFF. hasCode=false | 수정 금지. 실행 코드를 넣지 않음 |
| settings.gradle.kts | 이 HEAD. include는 :apps:watchface뿐 | GPT 제품 루트 | include 추가 금지 |
| docs/STATUS.md, WORK_LOG.md, BLOCKERS.md, operations/GPT-12.md | GPT | 중앙 문서 | 제안만 REPORT에 기록 |
| docs/evidence/GPT-12/**, MID-AUDIT/** | GPT 및 기존 감사 | 기존 증거 | 읽기만 |
| .github/workflows/** | GPT | CI | 수정 금지 |
| PR #2 #3 #5 #6 #7 | 각 head 유지 | 기존 HOLD | push, merge, retarget 금지 |

이 HEAD의 modules/domain은 핀과 다르다. Authority.kt가 없다. Intelligence 디렉터리는 없다. 패치는 그 차이를 메우려고 체크아웃 Domain을 고치지 않는다.

## 승인 후 Codex가 새로 만들 경로
아직 파일이 없다. GB-03 패치가 만드는 후보는 modules/product-seam/** 하나다.

| 미래 경로 | 담당 | 선행 | 같은 파일을 다른 작업이 수정하는가 |
|---|---|---|---|
| modules/product-seam/** | Codex가 패치를 적용 | F03 종료, F04 계약 합의, C01 승인 | 현재 소유자 없음 |
| modules/cache, weather, health, sensors, complications, configuration의 신규 build.gradle.kts | Codex | 같은 게이트와 BUILD-WIRING.md | 소스 kt는 기존 후보 소유. Gradle 파일만 신규 |
| 미래 Wear Services 모듈 | Codex | C01, SDK 승인 | watchface와 분리 |
| 미래 Mobile Studio 모듈 | Codex | C01 | Wear Services와 다른 디렉터리 |
| Data Layer 어댑터 | Codex | C01, 패키지 서명 조건 | product-seam에 Android import를 넣지 않음 |

## 제품에 연결할 기존 타입
| 소비자 상황 | 호출 | 구현 위치 |
|---|---|---|
| 플랫폼이 권한 확인을 시작했다 | ProductSeam.beginCheck | AuthorityCoordinator.issueCheck. 지연 콜백은 이 메서드를 다시 부르지 않음 |
| 플랫폼 권한 결과가 도착했다 | ProductSeam.completeCheck(ticket, TrustedCheckResult) | AuthorityCoordinator.complete. 요청 시점의 CheckTicket만 |
| 요청과 결과가 같은 호출이다 | ProductSeam.onTrustedPlatformCheck | beginCheck 직후 completeCheck. 비동기 경로가 아님 |
| 권한 철회 | submitCurrent status DENIED 또는 onRevoked | ProtectedBoundary.invalidate |
| 데이터 수집을 시작했다 | beginAcquisition | acquire와 begin은 이 시점. faultContext도 이 시점 |
| 수집 결과가 도착했다 | completeAcquisition(started, ...) | 시작 시점의 receipt와 faultContext만. 다시 acquire하지 않음 |
| 데이터 결측 | onMissing, 또는 시작 시점 컨텍스트의 UNAVAILABLE | captureStreamFaultContext + noteStreamFault(UNAVAILABLE) |
| 현재 단절 | onDisconnected | 지금 캡처한 뒤 noteStreamFault(ERROR) |
| 이전 개별 요청의 오류 | observeStreamFault 뒤 reportStreamFault | 관측 시점의 StreamFaultContext. 더 새로운 공개 값은 유지 |
| 재연결 후 새 값 | 새 beginAcquisition. 이전 receipt를 저장하지 않음 | begin, accept, read |
| 오래된 값, 중복, 역전 revision | submitCurrent가 accept 결과를 그대로 반환 | 경계 내부 applyRevision. SUPERSEDED면 이전 공개 값 유지 |
| 만료 | 경계가 TTL_SEPARATE 또는 이후 read의 EXPIRED | deriveStatus를 seam이 다시 부르지 않음 |
| 이력, 예측, 추정 | RefuseReason. 경계 accept를 부르지 않음 | ResultProvenance.CURRENT와 ObservationKind.OBSERVED만 전달 |
| 프로세스 재시작 | ProductSeam.restart. 인자로 이전 값이 없다 | 새 AuthorityCoordinator |
| 오프라인 캐시 | seam에 캐시 쓰기 메서드가 없다 | 승인 후 chooseOfflineFallback은 CacheScope.UNPROTECTED만 |
| 공개 표시 | stepPublic | referenceTime, motionReduction, ambientDisplay만. 보호 관측 인자가 없음 |
| 보호 숫자의 표시 | stepProtected | publishedPayload가 현재 기록일 때만 스칼라를 복사. UI에는 Double만 |
| 플랫폼 시계 | DisplayRelease.suppressPlatformClock는 false로 고정 | WFF 시계를 이 모듈이 끄지 않음 |
| 사용자 설정 | seam 밖 | UserPreferences.apply, PreferenceSync. 승인 후 모션 감소와 ambient만 IntelligenceSample로 전달 |
| Complication | seam 밖 | projectFixture는 FixtureScope.PUBLIC_SYNTHETIC만 |

## Gradle과 Android 조건
검토 모듈은 Kotlin JVM 2.4.21, JDK 17, 기존 Domain/Intelligence와 같은 foojay 1.0.0과 mavenCentral만 사용한다. 새 라이브러리 좌표는 없다.

settings.gradle.kts는 제품 루트가 아니다. modules/product-seam에서 ../domain과 ../intelligence를 includeBuild 한다. Intelligence 쪽 설정이 다시 ../domain을 본다. R04 트리 안에 들어 있는 다른 Domain 사본을 쓰지 않는다.

Android Gradle Plugin, compileSdk, 기기 설치는 이 모듈에 없다. 공식 Complication API와 Wearable Data Layer는 C01에서 별도 모듈이 SDK 타입을 Observation과 TrustedCheckResult로 바꾼 뒤에만 seam을 호출한다. WFF APK는 리소스 전용으로 남긴다.

## 병렬로 나눌 수 있는 작업
게이트가 열리기 전에는 이 evidence 검수가 독립 작업이다. R16과 파일이 겹치지 않는다.

게이트가 열린 뒤 파일 소유가 겹치지 않는 작업:

1. modules/product-seam 패치 적용과 JVM 재시험.
2. BUILD-WIRING.md의 여섯 콘솔 모듈 Gradle 기술자. product-seam 소스를 수정하지 않는다.
3. Wear Services 어댑터. Android 타입은 그 모듈에만 둔다.
4. Mobile Studio의 PreferenceSync와 UserPreferences. Data Layer byte를 그 모듈에서 푼다.

2와 4는 seam 적용을 기다리지 않고 시작할 수 있다. 1과 3은 seam API가 적용된 뒤 연결한다. 네 작업 모두 F03 종료, F04 계약, C01 승인 전엔 시작하지 않는다.
