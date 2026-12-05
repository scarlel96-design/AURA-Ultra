# R16 final live deployment

Status: PARTIAL. Product execution remains HOLD.

The Windows controller import was fixed. Two targeted CLI tests passed. The original defect was reproduced and recovered on a separate rollback copy.

Two existing Actions archives and seven corpus archives are now preserved in the existing private GitHub staging repository. The nine server SHA-256 digests and byte counts match the reviewed local copies. No rootfs or dependency was collected again.

A dispatch-only staging workflow is present on the dedicated private branch. It contains no product entry or Gradle invocation. It was not dispatched and cannot supply an execution authorization.

The Cloudflare API rejected the unauthenticated policy GET. Product registrar permissions and the fixed epoch anchor remain unverified. Both existing key identities were reused, but the production readiness challenge was not signed.

| Gate | Result |
|---|---|
| G0 | Confirmed main and scoped independent review. |
| G1 | Preserved approved originals and recorded nine remote digest matches. |
| G2 | Fixed the controller import and deployed a closed preparation workflow. |
| G3 | Two scoped Windows tests passed. Actual R2 permission and key readiness tests remain NOT RUN. |
| G4 | Authenticated R2 rule, fixed epoch, same-run delivery, and real mounts remain NOT RUN. |
| G5 | Public report and private original evidence are separate. |
| G6 | The unsigned candidate has no actual Run ID or live environment hash. |
| G7 | AUTHORIZATION is None. No real exception consumption or product Gradle execution. |

AUD-R04-05 OPEN. F04/C01 and existing PR HOLD. Product NO-GO.
