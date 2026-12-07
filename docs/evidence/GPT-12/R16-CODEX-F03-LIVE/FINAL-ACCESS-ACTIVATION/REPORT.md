# R16 final access activation: PARTIAL / HOLD

Date: 2026-12-07 KST. Main: `aaa3bbc9ff523f05d900bef79a6e1988eca4e01a`. Independent review: `41c0b4177f8415d7da708c80c4b0bce31ccd19ec`.
Product activation source: `760cf488b08289dac7f4045835a40cb48055e801`. No product run was dispatched.

GitHub reports that the preservation repository is private. Release ID `470399042` remains a draft and a prerelease. It still has nine assets. The GitHub connector rejected the collaborator listing endpoint. The repository access page required GitHub sudo-mode reauthentication. The current reader and installed access lists were not verified. The release was not published. The Git refs API returned 404 for the tag name on the draft. Verify the tag resolves to the reviewed target after publication.

The nine preserved local ZIPs matched the approved SHA-256 and byte sizes: 922,402,191 bytes total. The scanner inspected 350,611 entries in 584 archive streams. There were no archive parse errors. It reported ten flagged files. Targeted inspection matched the complete test-key payloads to [GnuTLS self-test source](https://github.com/gnutls/gnutls/blob/3.8.13/lib/crypto-selftests-pk.c) and [Google test fixtures](https://github.com/googleapis/google-http-java-client/blob/v1.42.2/google-http-client/src/main/java/com/google/api/client/testing/json/webtoken/TestCertificates.java). Both Google trust stores listed 70 trusted certificates and zero private or secret key entries. Provider-ID patterns were substrings inside longer library data. The title and body matched none of the checked credential patterns. This pattern scan cannot establish the absence of arbitrary secrets.

The existing private manual probe now requires the exact published prerelease and its tag target. It reuses the product capsule verifier to download and hash all nine ZIPs. The runner keeps `contents: read`. The candidate contains no product execution step. Local YAML and permission validation and isolated rollback passed. Windows Git Bash could not start, so Bash execution was not verified. The private commit is `465c9d32fd832fdb9f3276d79b06404aaa48de00`. Remote readback matched all 19 files byte for byte. The workflow SHA-256 is `a519e2f928946d08790ad186cbb8908066e3211d60ef04a82f1bb9502b2bc0c2`.

| Evidence | SHA-256 |
| --- | --- |
| Archive inventory and SHA-256 results | `d0d9dfe75292d610ccd49aa751196a411d3fc1611f0d7d1afe19a9b8a9b906e7` |
| Flag review | `1e2aa6d0ff5deea397c846f415f3ee9d5899a149736976b7e9cf42a13da697d7` |
| Vendor fixture digest comparison | `729cc48012e014832094d24158dee74764e0af0be39eb9a048ab320bd8f4c659` |
| Commands, outputs and exits | `2bc1ce9ab8bb0fa6f9fc52237f80af143e2e5df33159366409fb0ff1ac44e3ba` |
| Evidence SHA-256 ledger | `d7b5e20dd11577cc218694dbc0855bab37f0692137a324105b72f7e6c8d1b0ff` |

| Gate | Result |
| --- | --- |
| G0: Source, review and release baseline | PASS for readback. Access inventory is BLOCKED. |
| G1: Scoped change review | PASS for new private read-only probe. Release change NOT RUN. |
| G2: Test and rollback | PASS for local YAML, scope and restored bytes. Hosted Bash NOT RUN. |
| G3–G5: Hosted and live operations | NOT RUN. Prior hosted draft probe returned HTTP 403 for metadata and all nine binary requests. |
| G6: Evidence | Private evidence posted and verified. |
| G7: Operational readiness | PARTIAL / HOLD. |

Cloudflare tokens were not renewed. Live policy, registrar authority, exact exception state and anchor checks were not run. The two new operational signatures and final readiness document were not generated. No private material was included in the evidence.

Complete GitHub reauthentication. Verify the existing repository readers and installed access. Publish the approved private prerelease only if the audience check passes. Run the read-only hosted ZIP verification once. After it passes, renew the two approved 24-hour credentials and use the existing local form for tokens and passphrases. Finish live R2 and signature checks before creating the final readiness document or reserving an execution.

`AUTHORIZATION=None`. AUD-R04-05 OPEN. F04/C01 HOLD. Existing PR HOLD. Product HOLD / NO-GO.
