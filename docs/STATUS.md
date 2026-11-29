# 프로젝트 상태 — 단일 재개 체크포인트
2026-11-29 KST. [AGENTS.md](../AGENTS.md) PRE-FLIGHT를 적용한다. 최신 HEAD와 실제 CI를 확인한다. [archive](archive/README.md).

| 항목 | 현재 값 |
|---|---|
| 정본 | main |
| 최종 검증 코드 | b7c8542123901cc49430a35f696a01e21efba915 |
| main 회귀 | [46117540962](https://github.com/scarlel96-design/AURA-Ultra/actions/runs/46117540962) Linux 383 PASS; [46117540990](https://github.com/scarlel96-design/AURA-Ultra/actions/runs/46117540990) Windows 383×2 PASS; [Domain](https://github.com/scarlel96-design/AURA-Ultra/actions/runs/46117540979) 81 PASS·검사기 15 PASS; doc SUCCESS. |
| GPT-06 | 독립 준비 종료·중단 / PARTIAL (실기기 및 동적 효과 미검증) |
| GPT-04/05 | PARTIAL |
| GPT-07 | 독립 종료 / PARTIAL ([마감](operations/GPT-07.md)) |
| GPT-08 | 독립 종료 / PARTIAL ([마감](operations/GPT-08.md)) |
| GPT-09 | 독립 종료 / PARTIAL ([마감](operations/GPT-09.md)) |
| 정식 WO GO | 0/38 |
| GPT 묶음 GO | 3/12 (PARTIAL 독립 준비 종료는 GO에 포함하지 않음) |
| 출시 | NO-GO |
| 다음 행동 | GPT-09 R05 76 PASS·8 소스/4 로그 exact·후보 CI 3/3 SUCCESS. [마감](evidence/GPT-09/R05/REPORT.md). Codex R02 6964bd7 Domain 113 PASS·9/9 결함 검출 검수. [R02 CI 등록](evidence/MID-AUDIT/CODEX-RV02-ENTRY-REPAIR-R02-REVIEW.md) e718ea6 strict CI 113/30 PASS·Domain 범위 GO. R03 b4fc387 Windows 260 PASS·10/10, 기존4 red→green. [독립 검수](evidence/MID-AUDIT/CODEX-RV02-ENTRY-REPAIR-R03-REVIEW.md) 동일 세대 fault 2 FAIL. 다음 [R04](operations/agent-orders/CODEX-RV02-ENTRY-REPAIR-R04.md); Linux 전체 복합 NOT RUN, 통합 차단 유지. |

## 근거 및 이관
- [GPT-06 전체 종료 보고](evidence/GPT-06/REPORT-FINAL-CLOSURE.md). R01~R06 및 OPS-07 독립 준비 산출물 통합·자동 검증 완료. 결합 후보와 main 코드·시험·자산·CI 102개, 보호 경로 38개 blob 동일. 원본 아카이브 8개 SHA 동일. 활성 8개 문서 500021→24609 B(검증 코드 기준).
- [최종 개발용 APK](https://github.com/scarlel96-design/AURA-Ultra/actions/runs/46083911786/artifacts/15238910535): 114716 B, 직접 다운로드·SHA256·CRC·XML·PNG·RGBA 검증 PASS. WFF2~5 각 공식 평가기 2412312 B active/3181712 B AOD. 정적 Balanced 후보. 실제 RAM/전력 아님.
- [R05](evidence/GPT-06/REPORT-05-INTEGRATED.md): 152 SVG, 36 PNG, 최소 호스트 대비 5.729308:1, PNG 1266831→139710 B. [R06](evidence/GPT-06/REPORT-FINAL-INTEGRATION.md).
- [실기기 및 승격 게이트](operations/SIGNATURE_DEVICE_GATE.md): 실제 설치·렌더링·센서·동적 효과·발광 픽셀·전력 NOT RUN. Bootstrap 제품 리소스 유지. 실제 후보 프리뷰·육안 승인·사용자 승인 필요. 브랜치 보호 비활성화 확인(AUD-R01-01).
- AG-01 PR #2 HOLD, HEAD fc98c3ad5993e131f733a9444b5849e737a49086. GB-02 PR #3 HOLD, HEAD 0c4890ea7f69c6145791d17d51b98c97fed45c1d; 최종 XML 108/81·8 jobs 및 PR 인계 확인. [최종 검토](evidence/MID-AUDIT/GB-02-R08-CLOSEOUT-REVIEW.md). G01 독립 종료. [Host](evidence/MID-AUDIT/HOST-REPRO/REPORT.md) main 374×3 PASS, 범위 GO. [배정](operations/agent-orders/README.md). B-002/003/004/005/006/007/008 유지; [차단점](operations/BLOCKERS.md).
- [GPT-06](operations/GPT-06.md), [계획](operations/GPT_EXECUTION_PLAN.md), [이력](operations/WORK_LOG.md). 종료 기록 커밋은 문서만 변경한다. 검증 코드 SHA와 종료 기록 SHA를 구분한다. 새 문서 커밋 CI는 별도 상태를 확인한다.

## 중단
GPT-06 독립 준비 종료/PARTIAL. 2026-11-28 사용자 승인으로 GPT-07 격리 개발 재개. 제품 NO-GO.

## 전체 중간 감사 — F01/F02 종료 / F03 진입
[최종 보고](evidence/MID-AUDIT/REPORT-FINAL.md) · [통합 결함 등록부](evidence/MID-AUDIT/FINDINGS.md) · [후속 개선 계획](evidence/MID-AUDIT/REMEDIATION-PLAN.md) · [26개 요구사항 추적](evidence/MID-AUDIT/REQUIREMENTS-TRACE.md).
- R01~R04 감사 보고와 증거를 유지한다. FINAL: GPT-06 대비 비문서 114/114 blob/mode 동일, 보존 ZIP 5/5 hash/CRC, Kotlin XML 17/162 cases, 외부 dependency 29/29 재검사.
- 40개 ID→39개(중복 1), P1 12/P2 24/P3 1/정책 2. 해결 판정 전 전부 OPEN. 전체 감사 접근 가능 조사 종료, 실기기/보안 전체 검증 PARTIAL, 출시 NO-GO.
- F01 검증기 → F02 재현성 → F03 공급망 → F04 보호 계약. G01/AG A01은 별도 사용자 지시 및 소유권, D01 별도 배정. F00 관리자 보호 설정, C01 실제 통합/실기기 별도 승인. 외부 PR HOLD, 감사 브랜치 병합 금지. GPT-07 독립 허용. B-002~008 유지.
- 최신 확인 main CI 46087742551 SUCCESS, doc 46088719146 SUCCESS; 46088719175 PENDING at report drafting. 기록 커밋 후 CI 별도 확인.

- F01/F02 및 F03 R01~17 상세 이력: [직전 STATUS 원본](archive/2026-11-29-gpt09-r01/STATUS.md) (기준 01f1fceb44a160b52be434dd7af4dceef2fc10c4). 현재 차단은 [BLOCKERS](operations/BLOCKERS.md). 기존 증거 보존.
