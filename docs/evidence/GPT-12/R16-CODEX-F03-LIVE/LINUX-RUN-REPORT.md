# CODEX-GPT12-R16-F03 — 전용 Linux 격리 실측

**비제품 Linux 격리 실측 PASS. 제품 Gradle NOT RUN.**

AURA-Ultra 기준은 `33c172ff3dc651a3ad1437564e5849417f8d0343`이다.
총괄 및 사용자 판정은 [`6ee9646ec558e1bf7ed6b884a583901a03b7427e`](https://github.com/scarlel96-design/AURA-Ultra/commit/6ee9646ec558e1bf7ed6b884a583901a03b7427e)이다.
[이전 PRE-FLIGHT](REPORT.md)를 재사용했다. 게시 직전 기준, 공통 CI 실행 조건 및 PR #2·#3·#5·#6·#7의 상태와 HEAD를 확인했다.

R13의 과거 호스팅 실행은 비교 근거로만 사용했다. 제품 저장소의 R13 워크플로는 재실행하지 않았다.
별도의 [비공개 시험 저장소](https://github.com/scarlel96-design/aura-r16-inert-linux-verification)에서 수동 워크플로만 실행했다.
최종 트리는 워크플로 1개, Python 파일 7개, 해시 원장 1개다. 제품 소스, 제품 파이프라인, 비밀키는 포함하지 않았다.
시험 경로의 `gradle.log`, 잠금 파일 네 개, 검증 XML은 기존 시험 도구의 이름을 유지한 합성 시험 파일이다.

## 실행 기록

| Linux 실행 | 시험 소스 SHA | 워크플로 종료 | 원본에서 확인한 결과 |
| --- | --- | ---: | --- |
| [46585865229](https://github.com/scarlel96-design/aura-r16-inert-linux-verification/actions/runs/46585865229) · 24.04 | `c58bf81f3566a52925a76a97ea79228a2737ddda` | 3 | `R16 HOLD: Unsafe relative path`. 파일시스템 입력 검사에서 중단. |
| [46586502560](https://github.com/scarlel96-design/aura-r16-inert-linux-verification/actions/runs/46586502560) · 24.04 | `da3876fc351f720039fbca1e13770770272273df` | 3 | 입력 검사 통과. `bwrap: setting up uid map: Permission denied`. 시험 자식 미시작. |
| [46586862547](https://github.com/scarlel96-design/aura-r16-inert-linux-verification/actions/runs/46586862547) · 26.04 | `fe2df9eaf427021efa9c55961b429c07be118114` | 3 | 마운트 단계 도달. `bwrap: Can't mkdir /opt/gradle: Read-only file system`. |
| [46587147978](https://github.com/scarlel96-design/aura-r16-inert-linux-verification/actions/runs/46587147978) · 26.04 | `bb2a8b8cd59ec2e836da015348b2cea55d247040` | 3 | 정상 종료 PASS, 자식 코드 0. 다음 시험의 서버 재수신에서 `[Errno 98] Address already in use`. |
| [46587530824](https://github.com/scarlel96-design/aura-r16-inert-linux-verification/actions/runs/46587530824) · 26.04 | `5e8cc91e00245cd4456d9b91e282eac157be2d32` | 0 | 정상·비정상·시간 초과 3/3 PASS. |

각 행은 `workflow_dispatch`로 시작한 별도의 첫 번째 실행이다. 같은 실패의 작업 다시 실행은 사용하지 않았다.
첫 변경은 런타임에 필요하지 않은 `var/lib/dpkg/info/*:*`만 시험용 tar에서 제외했다. 두 번째 실행은 제외 목록을 보존했다.
26.04에서는 기본 AppArmor 제한값 `1`과 `bwrap (enforce)`를 확인했다. AppArmor 정책과 커널 설정은 변경하지 않았다.
마운트 수정은 시험용 루트에 빈 디렉터리만 준비한다. 마운트 권한과 기존 단언은 변경하지 않았다.
마지막 수정은 기존 `linux_probe.py`의 루프백 서버에 `allow_reuse_address=True`를 추가했다.
서버는 계속 `127.0.0.1:18616`에서만 수신한다. R16 제품 저장소 코드는 변경하지 않았다.
기존 probe SHA-256은 `89907200d8db44ff504a8cf108175a23db71ac3d0b2e54f0a9708bedb2524f05`이다.
최종 probe SHA-256은 `d546377c0036e636ed2befd5c67a5077f1ab3b0ab86829a01f19c449378d3569`이다.

## 최종 명령과 결과

시험 입력은 Ubuntu 서명 원장으로 검증한 Noble 패키지에서 구성한 Python 전용 tar다.
워크플로 [고정 소스](https://github.com/scarlel96-design/aura-r16-inert-linux-verification/blob/5e8cc91e00245cd4456d9b91e282eac157be2d32/.github/workflows/r16-inert.yml)에 전체 준비 명령이 있다.

```sh
sudo -n unshare --net -- /usr/bin/true
sudo -n unshare --net -- env -i PATH=/usr/bin:/bin /usr/bin/python3 -I -B "$GITHUB_WORKSPACE/probe/linux_probe.py" --rootfs "$tarpath" --sha256 "$hash" --output "$ev/live"
```

첫 명령은 `0`으로 종료했다. 둘째 명령은 기록한 tar SHA-256을 받아 `0`으로 종료했다.
세 경우 모두 `R15_SANDBOX_READY uid=65534 network=lo homes=empty permissions=readonly`와 `R16 INERT`를 기록했다.

| 사례 | 자식 종료 | Linux PID → 실행기 PID → 감독자 PID | 증거 |
| --- | ---: | --- | --- |
| 정상 | `0` | `11182 → 11181 → 11178` | 프로세스, 원본 로그, 추적 보존. |
| 의도한 실패 | `23` | `11185 → 11184 → 11178` | 프로세스, 원본 로그, 추적 보존. |
| 시간 초과 | `-9` | `11189 → 11188 → 11178` | `Bounded child time elapsed`, 프로세스 회수, 원본 로그와 추적 보존. |

세 자식은 내부 PID `1`, UID/GID `65534`, 추가 그룹 없음, capability `0`, `NoNewPrivs=1`이었다.
IPv4와 IPv6 연결 시도는 모두 `101` (`ENETUNREACH`)이었다. 루프백 대조군은 응답했다.
호스트 캐시 표식은 보이지 않았다. 격리 캐시는 시작 시 비어 있었다.
`/project`, `/opt/gradle`, `/init`, `/state`, `/gate`의 읽기 전용 마운트를 확인했다.
잠금 파일 네 개와 검증 XML에 대한 실제 쓰기 시도는 모두 거부됐다. 세 경우에서 증거 수집 오류는 없었다.

## 최종 환경 SHA-256

GitHub `ubuntu-26.04` 이미지 `20261122.9.1`; Linux `7.0.0-1020-azure`.

| 입력 | SHA-256 |
| --- | --- |
| 커널 이미지 | `3d8ba4b1c3db27ba6cc078e00c9e05884cc1133f6ddead9908b9c2b8dd75d580` |
| 커널 버전 기록 | `952fffcccbcad23057b741b3f62df923ec07c4729e03efe265557c37a447b7bc` |
| 커널 notes | `e450e3e9b5bb90fe8ee6c16e50d20062e103ea01c2cc90c8a82869897d0fc21c` |
| Linux 시험 tar · 182528000 bytes | `85e0c276b78bd059ee8ad8dbebb5fbd1e69ba2144f31a812d8174b886d7aae64` |
| `/usr/bin/bwrap` | `a85b0ff8664c52ab923e0daf7e20cbc394272cd3831cc492ab144105d8091361` |
| `/usr/bin/unshare` | `ee6c2a2518a428ed491fa116154a14202dd2e4b61ff94960312aa420f1d11182` |
| `/usr/bin/ip` | `adb31e532301a786b696787319e996da3d731724dc79e636b4c115300d66d1b8` |
| `/usr/bin/python3.14` | `be9a2a5eada8c89c1c399fdfb8397179e877c20d8db0739c802f726d4d0e69fd` |

## 원본 증거 및 판정

ZIP은 GitHub Actions에서 내려받은 원본이다. GitHub의 ZIP 해시와 ZIP 내부 `EVIDENCE.sha256` 전체를 대조했다.
[LINUX-READBACK.json](LINUX-READBACK.json)은 실제 자식 증거와 내부 해시의 로컬 검산 결과다.

- [ACTIONS-46585865229.zip](ACTIONS-46585865229.zip): `4f4371232c39590e92701d0721cb7420c7c566fdd7c693a04ca9544039836155`.
- [ACTIONS-46586502560.zip](ACTIONS-46586502560.zip): `b1e5dee681dfcac0c4056ec8132c7edc7839455e951383309a8816c4458fd4b3`.
- [ACTIONS-46586862547.zip](ACTIONS-46586862547.zip): `94a8ad8dcc8b3d65557533bfb70c39c32b2dbe6fdee18e8fde3cce19394ab55b`.
- [ACTIONS-46587147978.zip](ACTIONS-46587147978.zip): `7e8cc51ee3312eea35f71cf3c2ad0297ca1d5b6775bd9f8576191dc00097eb8d`.
- [ACTIONS-46587530824.zip](ACTIONS-46587530824.zip): `1f7f346c4ca9c1cbc0db75242017f44b3642f0cdbbf8882a6947c0463998f8ad`.

| 검증 규정 | 이 제출의 판정 |
| --- | --- |
| G0 | PASS — 기준 SHA, 문서, 승인을 확인. |
| G1 | PASS — 비제품 시험 요구 충족. 제품 적용과 CI 변경 없음. |
| G2 | PASS — 수정 Python 문법 확인, 실제 실행에서 시험 도구의 해시 검증, ZIP 전체 검산. |
| G3 | PASS — 비제품 3/3. 제품 회귀 NOT RUN. |
| G4 | PASS — 비제품 네트워크, 자식의 권한, 캐시, 마운트 실측. 제품 기술 검증 NOT RUN. |
| G5 | PENDING — GPT 총괄 독립 검수. |
| G6 | PASS — 확보한 런타임 원본과 SHA-256 대조. 실제 제품 JDK/SDK 환경은 미측정. |
| G7 | PASS — 원본, 이전 중단 기록, 재개 조건을 기존 증거 경로에 보존. |

총괄의 독립 판정을 요청한다. 제품에서 사용할 정확한 JDK/SDK rootfs와 실행 환경을 확인한 뒤 별도 실행 승인을 판단해 달라.
Coroutines 6개 파일의 1회 예외는 소비하지 않았다. `execution_grant=NOT_ISSUED` 상태를 유지한다.
제품 Gradle, 제품 Strict clean replay, 실제 잠금 파일 및 APK 검증은 `NOT RUN`이다.

**AUD-R04-05 OPEN · F04/C01 HOLD · 기존 PR HOLD · 제품 NO-GO.**
