# GPT12-GB03 재사용 목록

새로 구현하지 않은 것이다. 핀은 2026-12-07에 원격에서 다시 확인했다.

| 자산 | 식별자 | 이 회차의 사용 |
|---|---|---|
| Domain fence | 6964bd7d0111180242447addba378f480b2049eb | 컴파일 입력. 소스 수정 없음. 기존 113 PASS는 재실행하지 않음 |
| Intelligence R04 | 35df27efe26540cd9b81a65fa6bde2962fe5ceac | 컴파일 입력. ProtectedBoundary 4인자 생성자와 captureStreamFaultContext를 호출. 시험용 2인자 브리지는 복사하지 않음. 기존 시험 164건은 재실행하지 않음 |
| PR #3 GB-02 | 0c4890ea7f69c6145791d17d51b98c97fed45c1d HOLD | 상태만 확인. 브랜치 수정 없음 |
| PR #5 D01 | d847028dc914ebb0acfbf47ff6b83a179d9bf486 HOLD | 인벤토리와 동일. 병합하지 않음. fence 핀을 대체하지 않음 |
| PR #6 RV01 | 68f52ebd1914c7045e34f093fd91516c73af116b HOLD | 상태만 확인 |
| PR #7 RV02 | 7501dcfe990c7f16123b8fdc44a90baf7354533b HOLD | R04 핀과 다른 head. R04를 대체하지 않음 |
| R01 inventory | docs/evidence/GPT-12/R01/CANDIDATE-INVENTORY.json | 여덟 모듈 핀의 출처. 선택 가드를 다시 만들지 않음 |
| INTEGRATION-PREFLIGHT | selection-check.mjs와 REPORT | 모듈 선택 규칙은 유지. 더미 앱을 추가하지 않음 |
| PROTECTED-CONSUMER-PREFLIGHT | consumer-fixture-check.mjs 14건 | 합성 fixture를 반복하지 않음. seam은 그 시나리오를 기존 Kotlin API에 연결 |
| BUILD-WIRING.md | GPT-CONSOLE-PREP | 여섯 모듈의 JavaExec 계획. 이 회차는 Gradle 기술자를 다시 쓰지 않음 |
| GPT-CONSUMER-PREP | consumer-acceptance-matrix.json | 보호 스트림을 OfflineFallback과 WeatherRecovery에 넣지 않는 결론을 코드 경계로 고정 |
| Cache, Weather, Health, Sensors, Complications, Configuration | 2815254a60c1cb1cf5e27298fc4bce55b4552365, 4f4e7d31e6233fa8c3cb2150e22f9a8bd6377d11, b906790f976af242460b7239735ee94dc2dc14cb | 공개 함수를 호출 목록에만 적음. seam 의존성에 넣지 않음 |
| Kotlin 2.4.21, JDK 17, Gradle wrapper 9.3.1 | 기존 모듈과 wrapper | 새 버전과 새 의존성을 제안하지 않음 |
| apps/watchface hasCode=false | 현재 manifest | 유지 |

다시 고치지 않은 결함: D01 불변 페이로드, RV01 권한 계약, RV02 R04에서 이미 green이 된 순수 복합 실패. seam 시험은 그 시험을 복제하지 않고 호출 순서만 본다. R04 합계 277은 Domain 113과 Intelligence 164를 더한 값이다. Intelligence만 277이라고 적지 않는다. 이 회차는 그 277건을 다시 실행하지 않았다.

R16 공급망, provenance, reservation, publisher, lock, rootfs는 읽지 않고 수정하지 않았다. 최신 HEAD가 R16 커밋이라는 사실만 STATUS 차이에 적었다.
