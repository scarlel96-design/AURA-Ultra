# CODEX-GPT12-R16-F03 — Linux 실측 재개

**BLOCKED — 전용 Linux 실행기 미확보.** 기존 시험 코드는 변경하지 않았다. Linux 실측, 환경 해시 측정과 제품 Gradle은 실행하지 않았다.

## 기준과 사용자 예외

- 최신 main은 `33c172ff3dc651a3ad1437564e5849417f8d0343`이다. 해당 기준에서 AGENTS, STATUS 및 필수 운영·검증 문서를 확인했다.
- [총괄 판정](https://github.com/scarlel96-design/AURA-Ultra/commit/6ee9646ec558e1bf7ed6b884a583901a03b7427e)의 정확한 예외 원장을 읽었다. Git blob은 `2755fd2cf252cffee8b3a160163f23d490b49c93`이다.
- 원장에 있는 6개의 좌표, 파일명, 경로와 SHA-256이 R15의 변경하지 않은 HELD 원장과 모두 일치했다. 예외는 별도 총괄 승인 후에만 적용된다. 최대 제품 시도는 1회이며 `execution_grant`는 `NOT_ISSUED`다.
- 예외를 실행에 적용하지 않았다. 신규 핀, 배포자 신뢰 또는 제품 승인을 만들지 않았다. 기존 게시자, 하드링크와 아카이브 검사를 반복하지 않았다.

## R13 호스팅 환경 재사용 검토

[R13 성공 실행](https://github.com/scarlel96-design/AURA-Ultra/actions/runs/46378180690/job/141710600815)은 `ubuntu-latest`에서 `sudo -n unshare --net`으로 중립 Gradle 시험을 완료했다. 이 기록은 그때 실제 Linux 네트워크 이름공간이 동작했음을 보여준다. R16의 bubblewrap, PID, IPv6, 마운트 또는 도구 해시를 검증하지는 않는다.

현재 R13 전용 워크플로는 브랜치의 `push`로만 실행된다. `workflow_dispatch`를 선언하지 않으며 해당 파일은 main에 없다. 같은 브랜치의 다른 푸시에서 공통 [Bootstrap](https://github.com/scarlel96-design/AURA-Ultra/actions/runs/46378537789)도 실제로 성공했다. 기존 실행을 다시 실행하면 과거 검사를 반복한다. R13의 현재 푸시 경로와 과거 실행 재시작은 사용하지 않았다. [GitHub 수동 실행 조건](https://docs.github.com/en/actions/how-tos/manage-workflow-runs/manually-run-a-workflow)을 확인했다.

Windows 호스트를 다시 확인했다. `docker version`은 Linux 엔진 파이프를 찾지 못해 종료 코드 1을 반환했다. GitHub API 호스트의 로컬 DNS 조회는 접근 거부였다. GitHub 커넥터를 사용해 원격 읽기는 완료했다. Windows·WSL·Docker 설정과 공통 CI는 변경하지 않았다.

## 실제 상태와 재개 조건

| 항목 | 결과 |
|---|---|
| 기존 R16 시험 파일 | 4개 로컬 파일의 Git blob이 원격 R16 제출본과 일치. SHA-256은 READBACK.json에 기록. |
| 정상 종료 / 비정상 종료 / 타임아웃 | NOT RUN — Linux 시험 실행기 없음. |
| IPv4·IPv6, 호스트 캐시, 잠금/XML 읽기 전용 마운트 | NOT RUN. |
| 실제 Linux rootfs, 커널, bwrap, ip, unshare, Python SHA-256 | NOT MEASURED. |
| 이번 Linux 시험의 원본 로그와 추적 | 생성되지 않음. 과거 R13 증거와 호스트 진단을 새 Linux 증거로 사용하지 않음. |
| 제품 실행과 총괄 제품 실행 승인 요청 | NOT RUN / 요청하지 않음. Linux 실측 통과가 선행 조건. |

전용 Linux VM의 접속 위치 또는 제품 작업과 분리된 전용 실행 워크플로가 필요하다. 검토된 rootfs와 그 SHA-256을 해당 실행기에 준비한다. 기존 `linux_probe.py`를 한 번 호출하고 정상·실패·타임아웃의 원본과 `platform.json`을 보존한다. 실제 재생에 사용할 JDK/SDK rootfs의 동일성은 별도로 확인한다.

**AUD-R04-05 OPEN, F04/C01 HOLD, 기존 PR HOLD, 제품 NO-GO.**
