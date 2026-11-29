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

def main():
    out = Path(os.environ["EVIDENCE"]).resolve()
    signed = Path(os.environ["SIGNED_INPUT"]).resolve()
    distribution = signed / "gradle-9.9.3-bin.zip"
    receipt = json.loads((out/"result.json").read_text())
    if receipt.get("distribution_signature") != "VALID_PINNED_SIGNER" or receipt.get("negative_signature") != "REJECTED" or sha(distribution) != ZIP_SHA:
        raise ValueError("Signed input gate missing")
    source = subprocess.check_output(["git","rev-parse","HEAD"], cwd=ROOT,text=True).strip()
    result = {"sourceCommit":source,"agp":"9.5.3","gradle":"9.9.3","kgp":"2.4.21","wffKotlin":False,"trust":"UNREVIEWED","commands":{},"strictAdoption":"NOT RUN","device":"NOT RUN","detachedCompleteness":"UNPROVEN"}
    try:
        preflight = scan(list(TARGETS))
        write_json(out/"target-osv.json",preflight)
        result["targetOSV"] = preflight
        require_clean_target_scan(preflight)
        write_json(out/"published-target-metadata.UNREVIEWED.json",published_metadata())
        result["constraints"]={"root":ROOT_TARGETS,"lint":LINT_TARGETS}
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
            run("version",["--version"])
            parts=out/"graph-parts"
            parts.mkdir()
            env["AURA_INVENTORY_GRAPH_DIR"]=str(parts)
            run("graph",["--no-parallel","-I",str(TOOLS/"gradle_inventory.init.gradle"),":auraAuditDependencyGraph",":apps:auraAuditDependencyGraph",":apps:watchface:auraAuditDependencyGraph"])
            index=graph_index([json.loads(p.read_text()) for p in sorted(parts.glob("*.json"))])
            require_named_coverage(index)
            rows=list(index.values())
            modules={m for row in rows for m in row["modules"]}
            if "com.android.tools.build:gradle:9.5.3" not in modules:
                raise ValueError("Candidate AGP missing")
            require_kgp(modules)
            write_json(out/"graph.json",rows)
            result["graph"]={"configurations":len(rows),"modules":len(modules)}
            require_exact_targets(index)
            result["constraintScopes"]="EXACT_NO_RUNTIME"
            tasks=candidate_tasks()
            result["requestedTasks"]=tasks
            run("metadata-build",["--write-verification-metadata","sha256",*tasks])
            metadata=work/"gradle/verification-metadata.xml"
            artifacts=summarize_metadata(metadata)
            shutil.copy2(metadata,out/"verification-metadata.UNREVIEWED.xml")
            metadata.unlink()
            write_json(out/"artifacts.json",artifacts)
            coords=modules|{r["coordinate"] for r in artifacts}
            result["metadata"]={"artifacts":len(artifacts),"coordinates":len(coords)}
            # POM declaration evidence from exact observed cache bytes only.
            licenses={}
            cache=Path(env["GRADLE_USER_HOME"])/"caches/modules-2/files-2.1"
            for coord in sorted(coords):
                g,a,v=coord.split(":")
                filename=a+"-"+v+".pom"
                pins={h for row in artifacts if row["coordinate"]==coord and row["artifact"]==filename for h in row["sha256"]}
                matches=[p for p in (cache/g/a/v).glob("*/"+filename) if sha(p) in pins]
                if len(pins)==1 and matches:
                    try:
                        raw=matches[0].read_bytes()
                        declarations=parse_pom(raw)
                        licenses[coord]={"status":"DECLARED" if declarations else "NO_DIRECT_DECLARATION","declarations":declarations,"sha256":sha(matches[0])}
                    except (ValueError, OSError, Exception) as exc:
                        licenses[coord]={"status":"UNKNOWN","error":type(exc).__name__}
                else:
                    licenses[coord]={"status":"NO_EXACT_CACHED_POM"}
            write_json(out/"licenses.UNREVIEWED.json",licenses)
            result["licenseCounts"]=dict(Counter(r["status"] for r in licenses.values()))
            results=scan(sorted(coords))
            write_json(out/"osv-results.json",results)
            result["osv"]={"counts":dict(Counter(r["status"] for r in results.values())),"ids":sorted({i for r in results.values() for i in r.get("ids",[])})}
            apks=list((work/"apps/watchface/build/outputs/apk").glob("*/*/*.apk"))
            reports=list((work/"apps/watchface/build/reports").glob("lint-results*"))
            result["apks"]=[]
            for p in sorted(apks):
                with zipfile.ZipFile(p) as z:
                    names=z.namelist()
                    if z.testzip():
                        raise ValueError("Invalid WFF APK CRC")
                    verify_resource_only(names)
                result["apks"].append({"path":p.relative_to(work).as_posix(),"bytes":p.stat().st_size,"sha256":sha(p)})
                dest=out/"apks"/p.relative_to(work/"apps/watchface/build/outputs/apk")
                dest.parent.mkdir(parents=True,exist_ok=True)
                shutil.copy2(p,dest)
            if len(apks)!=8:
                raise ValueError("Expected eight APKs")
            (out/"lint").mkdir()
            for p in reports:
                if p.is_file(): shutil.copy2(p,out/"lint"/p.name)
            result["lintReports"]=len([p for p in reports if p.is_file()])
            print("WFF_RESOURCE_ONLY 8 APKs; no DEX or Kotlin runtime resources", flush=True)
            # Preserve actual adverse outcomes. No release trust or promotion.
            if result["osv"]["counts"].get("MATCH") or result["osv"]["counts"].get("UNKNOWN"):
                raise ValueError("Dependency advisory or unknown scan; no promotion")
    except Exception as exc:
        result["error"]=type(exc).__name__+": "+str(exc)
    finally:
        write_json(out/"candidate-summary.json",result)
        print("GPT12_R05",json.dumps(result,sort_keys=True),flush=True)
    if result.get("error"):
        raise SystemExit(1)

if __name__=="__main__":
    main()
