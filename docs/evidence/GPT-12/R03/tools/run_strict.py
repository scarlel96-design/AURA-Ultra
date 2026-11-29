"""Execute only in the disposable R03 hosted job. Never promote generated trust."""
from collections import Counter
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import zipfile

from audit_gradle_inventory import run_logged, summarize_metadata
from audit_upstream_candidate import graph_index, require_named_coverage, candidate_tasks, scan
from audit_dependency_review import write_json, parse_pom
from patch_constraints import TARGETS, ROOT_TARGETS, LINT_TARGETS, root_constraints, lint_constraints, require_exact_targets, require_clean_target_scan, published_metadata

ROOT = Path(__file__).resolve().parents[5]
TOOLS = Path(__file__).resolve().parent
ZIP_SHA = "4f2135b741f272acc88c168a52202a0a63fceee0cd61ee753da79694cd2b1e4b"
WRAPPER_SHA = "621008afc4f5d59357fcf06ffa644dd5aade5e091bdc363742710445f73cdaf8"
PRIMARY = "EA96F38569C044AAEF7FCF732887F479B0B9771A"
SIGNER = "F3FF33E96F18AA62DD580F9651FBF517CE6D6B80"

def sha(p):
    with p.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()

def verify_wrapper_status(output):
    rows = [line.split() for line in output.splitlines() if line.startswith("[GNUPG:] ")]
    denied = {"BADSIG","ERRSIG","EXPSIG","EXPKEYSIG","REVKEYSIG","KEYEXPIRED","SIGEXPIRED","NO_PUBKEY","NODATA","FAILURE","KEYREVOKED"}
    valid = [r for r in rows if len(r)>1 and r[1]=="VALIDSIG"]
    return (not any(len(r)>1 and r[1] in denied for r in rows)
            and len(valid)==1 and len(valid[0])==12 and valid[0][2]==SIGNER
            and valid[0][9] in {"8","9","10"} and valid[0][11]==PRIMARY)

def candidate_root(text):
    anchor = 'id("com.android.application") version "9.1.1"'
    if text.count(anchor) != 1 or "buildscript" in text:
        raise ValueError("Unexpected root build baseline")
    return ('buildscript {\n    repositories {\n        google()\n        mavenCentral()\n    }\n'
            '    dependencies {\n        classpath("org.jetbrains.kotlin:kotlin-gradle-plugin:2.4.21")\n    }\n}\n\n'
            + text.replace(anchor, 'id("com.android.application") version "9.5.3"'))

def candidate_wff(text):
    anchor = "android {\n"
    if text.count(anchor) != 1 or "enableKotlin" in text:
        raise ValueError("Unexpected WFF build baseline")
    return text.replace(anchor, anchor + "    enableKotlin = false\n", 1)

def require_kgp(modules):
    actual = {m for m in modules if m.startswith("org.jetbrains.kotlin:kotlin-gradle-plugin:")}
    if actual != {"org.jetbrains.kotlin:kotlin-gradle-plugin:2.4.21"}:
        raise ValueError("Unexpected resolved KGP: " + repr(sorted(actual)))

def verify_resource_only(names):
    if len(names) != len(set(names)):
        raise ValueError("Duplicate APK entry")
    if any(n.lower().endswith((".dex", ".class", ".so", ".kotlin_builtins", ".kotlin_module"))
           or n.lower().startswith("kotlin/") for n in names):
        raise ValueError("Unexpected code or Kotlin runtime resource in WFF")

from frozen_inputs import read_bundle, METADATA_SHA
from extend_metadata import prepare, GAPS
from audit_gradle_lock_pilot import compare_graphs, lock_index, graph_index as lock_graph_index, read_graph_parts, fixture
import sys

def main():
    out=Path(os.environ["EVIDENCE"]).resolve()
    signed=Path(os.environ["SIGNED_INPUT"]).resolve()
    distribution=signed/"gradle-9.9.3-bin.zip"
    receipt=json.loads((out/"result.json").read_text())
    if receipt.get("distribution_signature")!="VALID_PINNED_SIGNER" or receipt.get("negative_signature")!="REJECTED" or sha(distribution)!=ZIP_SHA:
        raise ValueError("Signed input gate missing")
    source=subprocess.check_output(["git","rev-parse","HEAD"],cwd=ROOT,text=True).strip()
    result={"sourceCommit":source,"trust":"UNREVIEWED","commands":{},"device":"NOT RUN","strictAdoption":"NOT AUTHORIZED","isolatedCallers":"NOT RUN"}
    try:
        provisional, rows, baseline, osv, expected=read_bundle(Path(os.environ["FROZEN_INPUT"])/"r05.zip")
        result["frozenCoordinates"]=len(osv)
        result["frozenArtifacts"]=len(expected)
        extended=prepare(provisional,rows,osv,Path(os.environ["FROZEN_INPUT"])/"r06.zip",out)
        result["extendedArtifacts"]=len(expected)+len(GAPS)
        extended_sha=hashlib.sha256(extended).hexdigest()
        with tempfile.TemporaryDirectory(prefix="aura-r05-") as folder:
            temp = Path(folder)
            # The ZIP is authenticated above, then unpacked only in private scratch.
            subprocess.run(["unzip","-q",str(distribution),"-d",str(temp)],check=True,timeout=60)
            exe = temp/"gradle-9.9.3/bin/gradle"
            work = temp/"source"
            work.mkdir()
            archive = temp/"source.tar"
            subprocess.run(["git","archive","--format=tar","-o",str(archive),source],cwd=ROOT,check=True,timeout=60)
            subprocess.run(["tar","-xf",str(archive),"-C",str(work)],check=True,timeout=60)
            env = {k:v for k,v in os.environ.items() if k in {"PATH","JAVA_HOME","ANDROID_HOME","ANDROID_SDK_ROOT","LANG","LC_ALL","SYSTEMROOT","TMPDIR","USER"}}
            home = temp/"home"
            home.mkdir()
            env.update(HOME=str(home),GRADLE_USER_HOME=str(temp/"gradle-home"))
            stub = temp/"wrapper-project"
            stub.mkdir()
            (stub/"settings.gradle.kts").write_text('rootProject.name = "verified-wrapper"\n')
            cmd = [str(exe),"--no-daemon","--console=plain","--no-build-cache","--no-configuration-cache"]
            def run(label, args, cwd=work):
                rc = run_logged(cmd + ["-p",str(cwd)] + args,cwd,env,out/(label+".log"))
                result["commands"][label] = rc
                if rc:
                    for report in work.rglob("dependency-verification-report.html"):
                        if report.is_file():
                            dest=out/"failure-reports"/report.parent.name
                            if not dest.exists():shutil.copytree(report.parent,dest)
                    raise ValueError(label+" failed")
            run("wrapper",["wrapper","--gradle-version","9.9.3","--distribution-type","bin","--gradle-distribution-sha256-sum",ZIP_SHA,"--offline"],stub)
            jar = stub/"gradle/wrapper/gradle-wrapper.jar"
            if sha(jar)!=WRAPPER_SHA:
                raise ValueError("Generated wrapper hash mismatch")
            ghome=temp/"gnupg"
            ghome.mkdir(mode=0o700)
            gpg=["gpg","--homedir",str(ghome),"--batch","--no-auto-key-retrieve"]
            subprocess.run(gpg+["--import",str(out/"publisher.asc")],check=True,timeout=20)
            verified=subprocess.run(gpg+["--status-fd","1","--verify",str(out/"gradle-9.9.3-wrapper.jar.asc"),str(jar)],capture_output=True,text=True,timeout=30)
            (out/"wrapper-signature.log").write_text(verified.stdout)
            if verified.returncode or not verify_wrapper_status(verified.stdout):
                raise ValueError("Generated wrapper signature mismatch")
            result["wrapperSignature"]="VALID_PINNED_SIGNER"
            plugin=work/"build.gradle.kts"
            before=plugin.read_text()
            anchor='id("com.android.application") version "9.1.1"'
            if before.count(anchor)!=1 or (work/"gradle/verification-metadata.xml").exists():
                raise ValueError("Unexpected baseline")
            plugin.write_text(root_constraints(candidate_root(before)), encoding="utf-8")
            wff = work/"apps/watchface/build.gradle.kts"
            wff.write_text(lint_constraints(candidate_wff(wff.read_text())), encoding="utf-8")
            paths=["gradlew","gradlew.bat","gradle/wrapper/gradle-wrapper.jar","gradle/wrapper/gradle-wrapper.properties"]
            result["scratchChanges"]={"build.gradle.kts":sha(plugin),"apps/watchface/build.gradle.kts":sha(wff)}
            for name in paths:
                shutil.copy2(stub/name,work/name)
                result["scratchChanges"][name]=sha(work/name)
            write_json(out/"scratch-changes.json",result["scratchChanges"])
            with zipfile.ZipFile(Path(os.environ["FROZEN_INPUT"])/"r05.zip") as archive:
                if result["scratchChanges"]!=json.loads(archive.read("candidate-summary.json"))["scratchChanges"]:
                    raise ValueError("Candidate scratch inputs drift")
            metadata=work/"gradle/verification-metadata.xml"
            if metadata.exists() or list(work.rglob("*.lockfile")):
                raise ValueError("Existing baseline")
            metadata.write_bytes(extended)
            from frozen_inputs import artifact_map
            if artifact_map(summarize_metadata(metadata))!=expected|GAPS:
                raise ValueError("Extended metadata rows differ")
            result["metadataSha256"]=sha(metadata)
            if result["metadataSha256"]!=extended_sha:
                raise ValueError("Extended metadata hash drift")
            result["fixture"]=fixture(exe,temp,env,out)
            f=result["fixture"]
            if not (f.get("knownBytesInMetadata") and f.get("positive")==0 and f.get("tamperRejected") and f.get("restored")==0 and f.get("missingLockRejected")):
                raise ValueError("Actual Gradle negative fixture failed")
            locks_init=TOOLS/"gradle_lock_pilot.init.gradle"
            graph_init=TOOLS/"gradle_inventory.init.gradle"
            graph_tasks=[":auraAuditDependencyGraph",":apps:auraAuditDependencyGraph",":apps:watchface:auraAuditDependencyGraph"]
            tasks=candidate_tasks()
            args=["--dependency-verification=strict","--no-parallel","-I",str(locks_init),"-I",str(graph_init)]
            parts=out/"lock-graph-parts";parts.mkdir()
            env["AURA_INVENTORY_GRAPH_DIR"]=str(parts)
            run("write-locks",args+["--write-locks",*graph_tasks,*tasks])
            locked=read_graph_parts(parts,(":",":apps",":apps:watchface"))
            result["additionalEmptyConfigurations"]=compare_graphs(baseline,locked,"android")
            require_exact_targets(graph_index([json.loads(p.read_text()) for p in sorted(parts.glob("*.json"))]))
            locks=sorted(work.rglob("*.lockfile"))
            if not locks or lock_index(work,locks)!=lock_graph_index(locked):
                raise ValueError("Lock content differs from graph")
            result["lockGraphExact"]=True
            result["locks"]={p.relative_to(work).as_posix():sha(p) for p in locks}
            for p in locks:
                target=out/"UNREVIEWED-locks"/p.relative_to(work);target.parent.mkdir(parents=True,exist_ok=True);shutil.copy2(p,target)
            strict_parts=out/"strict-graph-parts";strict_parts.mkdir()
            env["AURA_INVENTORY_GRAPH_DIR"]=str(strict_parts)
            run("strict-pilot",args+["clean","--rerun-tasks",*graph_tasks,*tasks])
            strict=read_graph_parts(strict_parts,(":",":apps",":apps:watchface"))
            if lock_graph_index(strict)!=lock_graph_index(locked):
                raise ValueError("Strict graph drift")
            if {p.relative_to(work).as_posix():sha(p) for p in sorted(work.rglob("*.lockfile"))}!=result["locks"] or sha(metadata)!=extended_sha:
                raise ValueError("Strict replay changed frozen inputs")
            result["strictGraphExact"]=True
            result["lockBytesUnchanged"]=True
            # Existing official tools run against actual scratch artifacts, not main.
            for name,extra in [("verify_wff.py",[]),("check_apk.py",[]),("verify_memory.py",[]),("build_profiles.py",["signatures"])]:
                rc=run_logged([sys.executable,str(work/"tools"/name),*extra],work,env,out/(name+".log"))
                result["commands"][name]=rc
                if rc:raise ValueError("Official candidate check failed: "+name)
            result["apks"]=[]
            for p in sorted((work/"apps/watchface/build/outputs/apk").glob("*/*/*.apk")):
                with zipfile.ZipFile(p) as z:
                    if z.testzip():raise ValueError("APK CRC")
                    verify_resource_only(z.namelist())
                dest=out/"apks"/p.relative_to(work/"apps/watchface/build/outputs/apk")
                dest.parent.mkdir(parents=True,exist_ok=True);shutil.copy2(p,dest)
                result["apks"].append({"path":p.relative_to(work).as_posix(),"sha256":sha(p),"bytes":p.stat().st_size})
            if len(result["apks"])!=8:raise ValueError("Expected eight APKs")
            (out/"lint").mkdir()
            for p in (work/"apps/watchface/build/reports").glob("lint-results*"):
                if p.is_file():shutil.copy2(p,out/"lint"/p.name)
            result["pilot"]="PASS"
    except Exception as exc:
        result["error"]=type(exc).__name__+": "+str(exc)
    finally:
        write_json(out/"strict-summary.json",result)
        print("GPT12_R07_STRICT",json.dumps(result,sort_keys=True),flush=True)
    if result.get("error"):raise SystemExit(1)
if __name__=="__main__":main()
