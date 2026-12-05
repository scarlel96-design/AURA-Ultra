# R16 resume — bounded integration proposal (not applied)

Base private activation commit: 3fcd16ca7ee30f6990d372139a9e5696a0a936c5. Do not change the approved scope, keys, input bytes or admission logic. Do not dispatch a product run.

## Preserve the full one-shot result

The existing replay captures APKs, four lockfiles and verification XML, graphs, raw trace, cache bodies, Gradle log, HTTP events and audit documents under product-evidence. The workflow only uploads selected JSON and supervisor log. Preserve the complete root-controlled evidence after the supervisor exits, even if its exit code is nonzero. Copy capture_retained_evidence.py into the private runtime directory and pin its hash. It is a local-tested candidate, not a deployed change. Execute it only on the supervisor-created evidence directory, after the child is joined or the supervisor terminates. The trusted runner/root is in the threat boundary. Do not use it to read arbitrary host folders or an active child workspace. The limits of 4096 entries and 4 GiB are provisional; reconcile against actual retained data before reservation. Preserve previous evidence if packaging fails.

Proposed step, immediately before the existing always upload step (not a new workflow):

```yaml
      - name: Preserve retained product evidence
        if: always()
        shell: bash
        run: |
          set -euo pipefail
          umask 077
          out="$RUNNER_TEMP/r16-activation"
          locked="/var/lib/aura-f03/reservation-$GITHUB_RUN_ID"
          if sudo -n /usr/bin/test -d "$out/product-evidence"; then
            sudo -n /usr/bin/env -i PATH=/usr/bin:/bin LC_ALL=C TZ=UTC \
              /usr/bin/python3 -I -B runtime/R16-CODEX-F03/capture_retained_evidence.py \
              "$out/product-evidence" "$locked/product-evidence.tar" > "$out/retained-evidence.txt"
            set -o noclobber
            sudo -n /usr/bin/cat "$locked/product-evidence.tar" > "$out/product-evidence.tar"
            read -r observed _ < <(sha256sum "$out/product-evidence.tar")
            grep -Fxq "RETAINED_EVIDENCE_SHA256=$observed; ENTRIES=$(sed -n 's/.*ENTRIES=\([0-9]*\); BYTES=.*/\1/p' "$out/retained-evidence.txt"); BYTES=$(sed -n 's/.*BYTES=\([0-9]*\)$/\1/p' "$out/retained-evidence.txt")" "$out/retained-evidence.txt"
          fi
```

For integration, simplify the digest check to compare the first semicolon-delimited field exactly (the archive digest must match the collector's output). Add product-evidence.tar and retained-evidence.txt to the existing private upload paths. Keep the small failure logs. Check runner capacity and artifact retention before the irreversible claim. Do not upload keys, tokens, custody directories, or host environment. Do not publish raw dependency or APK payloads to the public repository. Preserve the result privately before expiry. Test failure preservation and archive readability with a synthetic fixture on the real runner; actual product evidence capture remains NOT RUN.

## Resolve actual prerequisites before claiming scope

1. Use the existing authorized local interaction to issue the two 24-hour tokens only after account-owner consent. Verify actual rule, scoped registrar, epoch anchor and readiness-only signatures. No credentials in GitHub.
2. GitHub official REST release list docs state draft listings require push access (https://docs.github.com/en/rest/releases/releases#list-releases). This does not establish the result of GET-by-ID for this workflow's read-only token. Test exactly the existing private release/asset access with that identity before real claim. Do not widen runner permissions or publish the draft automatically. If denied, use an owner-approved private input transport with the same nine exact asset bytes.
3. Resolve Linux ssh-keygen pin before constructing ready.json: check existing applicable host evidence first. If absent, measure only the necessary host and restricted asset access in a product-disabled probe, with no grant or product Run reservation. Do not substitute the Windows hash. No dispatch API available in this chat connector. A later real run must remeasure and match.
4. Correct ready.json, code pins, actual activation commit, public keys and exact workflow SHA after the retention change is reviewed. Freeze the same-run identity. Keep the proposed plan hash distinct from live mount proof. Confirm the 600-second relay window, custodian availability, and sufficient expiry before any claim; do not consume on a dead or canceled run.
5. Submit final unsigned candidate; wait for separate GPT execution decision and local custodian signature. No exception consumption or Gradle until separately approved.

Rollback: remove only the proposed new helper/step/upload-path additions from a separate candidate copy. Preserve the original activation commit. The original active branch is unchanged by GPT.
