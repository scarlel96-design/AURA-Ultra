# Codex 후속 작업지시 — GPT12-GB03

이 지시는 F03이 끝난 뒤에 시작한다. 지금은 AUTHORIZATION = None이다. R16, lock, rootfs, publisher, reservation을 이 패치로 대신하지 않는다. 기존 PR을 병합하지 않는다. 제품 NO-GO와 F04/C01 HOLD를 유지한다.

## 시작 조건
세 가지가 모두 문서상 닫혀 있어야 한다.

1. F03 AUD-R04-05가 기존 Codex R16 경로로 종료된다.
2. F04 AUD-R03-01의 G01 보호 계약이 합의된다.
3. C01에 대해 사용자 승인이 있다. SDK, Wear Services, Mobile Studio, 실기기가 그 승인에 포함된다.

Signature 실기기 승인 전 테마 확장은 계속 금지한다.

## 적용하는 패치
저장소 루트에서 확인만 먼저 한다.

```
git apply --check docs/evidence/GB-03/patches/product-seam.patch
```

기대: exit 0. 패치는 modules/product-seam/** 만 추가한다. Domain, Intelligence, watchface, 제품 settings.gradle.kts를 건드리지 않는다.

적용 후에는 다음 핀을 형제로 둔다.

- modules/domain = 6964bd7d0111180242447addba378f480b2049eb 의 modules/domain
- modules/intelligence = 35df27efe26540cd9b81a65fa6bde2962fe5ceac 의 modules/intelligence

35df27e 안에 같이 들어 있는 Domain 파일은 쓰지 않는다. 그 사본은 fence 핀과 다르다. PR #3 #5 #6 #7을 통째로 병합하지 않는다.

## 재시험
JDK 17. 저장소 wrapper Gradle 9.3.1. 제품 루트가 아니라 seam 디렉터리만 시험한다.

```
JAVA_HOME=<jdk17>
gradlew -p modules/product-seam test --no-daemon
```

기대: ProductSeamTest 20건, failures 0, errors 0. 그중 11건은 회차 01 시험이다. 수정 후 원본은 verification/jvm-seam-test-r02.log 다. 수정 전 재현은 21건 중 10건 실패, exit 1, verification/jvm-seam-test-r02-red.log 다. Gradle 9.3.1 통과는 이 검토 모듈의 실행 기록이지 F03이나 제품 도구 체계의 승인이 아니다. apps:watchface assemble은 실행하지 않는다. WFF 패키지에 kt를 넣지 않는다.

## 호출 순서
한 스레드에서 ProductSeam 메서드를 순서대로 호출한다. 판정 함수를 새로 쓰지 않는다.

1. openTrusted 또는 open. 세션과 스트림 토큰은 기존 parse를 통과해야 한다.
2. 권한 확인을 요청할 때 beginCheck를 호출하고, 그 CheckTicket만 결과가 도착했을 때 completeCheck에 넘긴다. 지연된 콜백에서 beginCheck나 onTrustedPlatformCheck를 호출하지 않는다. onTrustedPlatformCheck는 요청과 신뢰 결과가 같은 호출에 있을 때만 쓴다. Boolean이나 DTO를 권한으로 쓰지 않는다.
3. 수집을 시작할 때 beginAcquisition을 호출한다. 관측이 도착하면 그 SeamSubmit.Started만 completeAcquisition에 넘긴다. 지연된 콜백에서 submitCurrent나 beginAcquisition을 다시 호출하지 않는다. submitCurrent는 관측이 이미 손에 있는 동기 호출만 담당한다.
4. DENIED는 invalidate다. 지연된 ERROR와 UNAVAILABLE은 시작 시점의 faultContext로 noteStreamFault를 호출한다. 개별 오류를 먼저 본 경우에는 observeStreamFault로 시점을 고정하고, 나중에 reportStreamFault를 호출한다. onDisconnected와 onMissing은 지금 일어난 연결 사건이다. 이력과 예측은 accept로 들어가지 않는다.
5. publishedPayload(decision, referenceTime)가 null이 아닐 때만 그 숫자를 화면에 쓴다. null이면 숫자를 만들지 않는다. 예전에 복사해 둔 값을 이 호출이 지우지는 않는다. 이전 결정, 다른 세션의 결정, 만료된 결정, 이전 revision은 null이다.
6. 공개 표시는 stepPublic(referenceTime, motionReduction, ambientDisplay)만 쓴다. 보호 숫자는 stepProtected에 현재 결정을 넘긴다. 화면은 DisplayRelease의 batteryPercent와 precipitationPercent만 읽는다. result는 다음 step의 previous로만 쓴다. ProtectionDecision, ProtectedRecord, 원본 Observation을 UI에 넘기지 않는다. result.deliveredIntent()가 null이면 기존 모션 제한을 풀지 않는다.
7. 프로세스 복구는 restart다. 이전 ProtectionDecision, CheckTicket, receipt를 넘기지 않는다.
8. 단절 후 재연결은 새 beginAcquisition이다. 예전 capability와 receipt를 저장해 재사용하지 않는다.

## Codex만 하는 Android 작업
별도 모듈에서 한다. product-seam에 android 또는 androidx import를 추가하지 않는다.

| 작업 | 기존 API | 제약 |
|---|---|---|
| Wear Services 권한 어댑터 | beginCheck, completeCheck | 요청 시점에 티켓을 받고, 공식 권한 결과를 TrustedCheckResult로 매핑해 그 티켓만 완료. 거부 시 onRevoked. 늦은 GRANTED로 티켓을 새로 만들지 않음 |
| 건강, 배터리, 연결 공급자 | beginAcquisition, completeAcquisition | 읽기 전에 시작한다. 누락은 UNAVAILABLE, 통신 실패는 ERROR, 값은 null. 0을 만들지 않음. 늦은 관측으로 capability를 새로 만들지 않음 |
| 폰과 워치 Data Layer | UserPreferences.apply, PreferenceSync, 그리고 seam | 바이트 디코드는 어댑터. 보호 건강 값을 preference map에 넣지 않음 |
| 공식 Complication | projectFixture | FixtureScope.PUBLIC_SYNTHETIC만. PROTECTED와 UNKNOWN은 Clear |
| 오프라인 | chooseOfflineFallback | CacheScope.UNPROTECTED만. PROTECTED와 UNKNOWN은 저장하지 않음 |
| 기상 복구 | WeatherRecovery.poll, complete | CacheScope.PROTECTED를 넘기지 않음. 위치 식별자로 권한 범위를 추정하지 않음 |
| 건강 디코드 | inspectHealthInput | 권한 부여가 아니다. 통과한 값만 보호 스트림의 현재 관측이 된다 |
| 시계 얼굴 | 없음 | apps/watchface의 hasCode=false를 유지 |

여섯 콘솔 모듈의 Gradle 연결은 docs/evidence/GPT-12/GPT-CONSOLE-PREP/BUILD-WIRING.md를 따른다. 그 문서를 다시 쓰지 않는다. 콘솔 main()을 JUnit으로 바꾸지 않는다.

## 하지 말 것
- R16 작업을 이 패치에 포함하지 않는다.
- 보호 계약을 느슨하게 만들지 않는다. receipt lifetime과 PolicyCandidates.documented()를 제품 상수로 승인하지 않는다.
- 새 보안 저장소, 인증 서버, 의존성을 추가하지 않는다.
- 기존 Domain과 Intelligence 시험을 삭제하거나 기대값을 낮추지 않는다.
- 게이트 문서와 중앙 STATUS를 에이전트 커밋에서 직접 고치지 않는다.
- 패치 적용 커밋과 실기기 검증 커밋을 한 변경으로 섞지 않는다.

## 병렬
게이트 이후 파일 소유는 OWNERSHIP.md의 표와 같다. Gradle 기술자, Mobile Studio 설정, seam 적용은 서로 다른 디렉터리라 병렬이다. Wear Services가 seam을 호출하는 코드만 seam 적용 뒤에 둔다.
