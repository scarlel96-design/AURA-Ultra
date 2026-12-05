# Resume retention proposal correction and remote readback

Prior proposal commit ede8075fb77bb18e060b6dc7c3c004385978dfe2 preserved. Simplified the transfer digest assertion to an exact first-field comparison. Local shell fixture accepted matching bytes and denied changed bytes; exit 0. No host workflow run.

Local git hash-object and remote commit blobs match for all four tested files: capture_retained_evidence.py b6508130862f5842ab4bb7d36553910cd4c771ee; test_capture_retained_evidence.py 69f42a770a97a347837b8d8292f1f61d812db541; BASELINE.log 5749fcd8e4f56e647b9e73340ea6642d5d97abfa; TEST.log 1c7127ec0d75ed751f5bfc7854087e6625d89350. Original SHA256 values in REPORT.md. No changes to tested Python bytes. Proposal only; no active branch implementation or product execution.
