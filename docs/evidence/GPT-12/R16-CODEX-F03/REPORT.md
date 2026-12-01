# CODEX-GPT12-R16-F03 — Linux 재실행 진입 증거

**PARTIAL / Linux 실측 BLOCKED / 제품 Gradle NOT RUN.** PID 검증, 실패 증거 보존과 캐시 경로를 보완했다. Linux 격리 경계를 실제로 실행할 수 있는 호스트는 확보하지 못했다. 환경 해시를 추정하거나 실행 승인으로 등록하지 않았다.

## 기준과 실행 범위

- 최신 main은 `33c172ff3dc651a3ad1437564e5849417f8d0343`이다. main의 AGENTS, STATUS, 필수 운영 문서와 워크플로 6개를 확인했다.
- [총괄 판정](https://github.com/scarlel96-design/AURA-Ultra/commit/2d2efe23c0eaa971a0f7285e97dd440464fc283e)은 제품 재실행을 승인하지 않았다. R15 원본 구현은 `39bb5680d3c429fe99d8e9aab8b92712f320e513`이다.
- GPT가 이미 실제 Linux에서 확인한 하드링크 거부와 보관 바이너리 148개 검사 결과를 재사용한다. 마지막 115개 NOTICE/라이선스 파일 해시는 R15 증거다. 이번에 다시 실행하지 않았다. Coroutines 게시자 조사를 반복하지 않았다.
- R16은 새 증거 경로만 추가한다. 원본 잠금 4개, 검증 XML 359개, 승인 54개, 보류 6개와 공통 CI를 변경하지 않는다.

## 실제 실행 결과

| 검증 | 결과 |
|---|---|
| Docker Linux 엔진 | BLOCKED. `docker context show`는 `desktop-linux`였다. Desktop 프로세스 시작 뒤 종료됐고, 엔진 파이프가 생성되지 않았다. `docker version` 종료 1. |
| WSL | BLOCKED. `wsl --status`는 `Wsl/E_ACCESSDENIED`, 종료 -1. |
| Linux 전용 시험 입구 | Windows에서 종료 3. 실제 자식 또는 결과 디렉터리를 만들기 전에 중단했다. |
| 새 로컬 시험 | 10/10, 종료 0. 실제 Windows 자식은 별도로 비정상 종료 코드 23을 반환했다. PID·argv, 원본 로그와 추적, 누락 산출물 오류를 보존했다. |
| Linux UID/GID/권한·PID 부모 관계 | NOT RUN. 구문과 판정 논리는 합성 proc 기록으로 검증했다. |
| Linux IPv4·IPv6·호스트 캐시·읽기 전용 마운트 | NOT RUN. 실제 커널 경계에 대한 PASS가 아니다. |
| Linux 정상/실패/시간 초과 보존 | NOT RUN. 실제 Windows 비정상 종료 증거만 확보했다. |
| Linux rootfs·kernel·bwrap·ip·unshare 해시 | NOT MEASURED. 승인 원장의 해시 필드는 채우지 않았다. |
| 제품 Gradle, Strict clean replay | NOT RUN. `AUTHORIZATION=None`을 유지한다. |

## 진입 보완

- 실제 실행 전 자식을 읽기 전용 게이트에서 대기시킨다. 관리 프로세스가 보고한 PID를 Linux proc 정보와 대조한다. 부모 사슬, 시작 tick, 명령, UID/GID, 보조 그룹, 권한 비트와 이름공간을 확인한다. 같은 PID가 실제 자식일 때만 세션 게이트를 연다. [bubblewrap 소스](https://raw.githubusercontent.com/containers/bubblewrap/main/bubblewrap.c)에서 부모가 보고하는 PID와 UID 매핑 방식을 확인했다.
- 자식을 호스트에서도 비관리자로 시작한다. 작업 프로젝트, 잠금/XML, 도구, 게이트와 캐시 상위 디렉터리를 읽기 전용으로 마운트한다. 지정된 빈 캐시와 산출물 디렉터리만 쓰기 가능하다.
- 산출물 디렉터리를 옮기지 않는다. 자식 종료 정보와 HTTP 사건을 먼저 보존한다. 로그·추적·캐시 수집은 산출물 경로가 잘못돼도 독립적으로 진행한다. 자식이 종료되지 않았다면 쓰기 가능 경로를 증거로 봉인하지 않는다.
- 캐시 SHA-1 경로는 실제 바이트에 대응하는 전체 소문자 40자리 또는 선행 0을 제거한 기존 Gradle 형식만 허용한다. 잘못된 경로의 원본은 보존하되 승인하지 않는다. SHA-1은 경로 정합성 검사다. 공급망 신뢰는 기존 SHA-256과 정확 바이트 대조를 사용한다.

## Linux 재개 조건

1. Linux 격리용 실행기를 제공한다. 전용 네트워크 이름공간과 비관리자 bubblewrap을 허용해야 한다.
2. 검토한 Linux rootfs TAR와 그 정확한 SHA-256을 준비한다. rootfs에 Python을 포함한다. 제품 입력과 제품 Gradle은 이 시험에 사용하지 않는다.
3. 준비한 Linux에서 다음 명령을 한 번 실행한다. 경로는 Linux 실환경의 절대 경로로 바꾼다.

```sh
sudo unshare --net -- /usr/bin/python3 -I -B /absolute/R16-CODEX-F03/linux_probe.py \
  --rootfs /absolute/runner-rootfs.tar --sha256 REVIEWED_ROOTFS_SHA256 \
  --output /absolute/new-r16-evidence
```

4. `platform.json`의 실제 rootfs, 커널 식별 정보, 호스트 도구 해시를 검토한다. 커널 이미지가 없으면 이미지 해시는 미측정으로 둔다. 정상 0, 비정상 23, 시간 초과 -9의 실제 PID 및 원본 로그·추적을 확인한다.
5. IPv4와 IPv6의 외부 연결이 둘 다 차단됐는지 확인한다. 루프백 연결은 양성 대조다. 읽기 전용 마운트에서 잠금 4개와 XML 시험 파일에 쓰기가 거부돼야 한다.
6. 실제 제품 재실행 승인은 별도로 받는다. Coroutines 보류 6개와 정확한 주입 환경을 검토 전 변경하지 않는다.

## G0–G7

G0 최신 기준·총괄 판정 확인. G1 증거 경로만 추가, 공통 CI 보존. G2 로컬 새 시험과 별도 복사본 롤백 확인. G3 Linux 실측 BLOCKED, 제품 NOT RUN. G4 플랫폼 해시와 실제 경계 미확정. G5 총괄 독립 검수 대기. G6 AUD-R04-05 OPEN, F04/C01 HOLD, 기존 PR HOLD, 제품 NO-GO. G7 명령·종료 코드·원본 증거와 SHA-256 제출.

게시 전 워크플로 6개를 검토한다. 필터 없는 공통 push 실행을 막기 위해 증거 전용 커밋에 [skip ci]를 적용한다. [GitHub 실행 조건](https://docs.github.com/en/actions/how-tos/manage-workflow-runs/skip-workflow-runs)을 사용한다. PR을 만들거나 공통 CI 설정을 수정하지 않는다.
