"""Check frozen R05 APKs and six missing metadata identities; never execute Gradle."""
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import zipfile
from frozen_inputs import read_bundle
from audit_gradle_inventory import run_logged
from delta_provenance import retrieve

ROOT=Path(__file__).resolve().parents[5]
GAPS=[
    ("org.bouncycastle:bc-jdk18on-bom:1.80.2","bc-jdk18on-bom-1.80.2.module",None),
    ("com.google.guava:guava-parent:33.8.0-jre","guava-parent-33.8.0-jre.pom",None),
    ("org.junit:junit-bom:5.10.2","junit-bom-5.10.2.module","de23b114b3e4119a8fe6eb17bed5a3852816698bace67071579d6d927ebb080a"),
    ("org.junit:junit-bom:5.11.0-M2","junit-bom-5.11.0-M2.module","86477abcf490d6ca059aa9973cb108d22a506f49d1a5569bb32cc6cbf43c2cce"),
    ("org.junit:junit-bom:5.13.1","junit-bom-5.13.1.module",None),
    ("org.jetbrains.kotlinx:kotlinx-coroutines-bom:1.8.0","kotlinx-coroutines-bom-1.8.0.pom","1239e9dbe1397cd5971342956b2511bc3ace7b641842e4372a088dcfa8b9ad55"),
]

def main():
    out=Path(os.environ["EVIDENCE"])
    out.mkdir(parents=True,exist_ok=True)
    frozen=Path(os.environ["FROZEN_INPUT"])/"r05.zip"
    result={"sourceCommit":os.environ["GITHUB_SHA"],"artifactSource":"f51612c55e6f94903eba5eded006b223c7e4d124","trust":"UNREVIEWED","commands":{},"gaps":[],"apks":[]}
    try:
        _,_,_,_,index=read_bundle(frozen)
        expected_paths={f"apps/watchface/build/outputs/apk/wff{v}/{kind}/watchface-wff{v}-{kind}{'-unsigned' if kind=='release' else ''}.apk" for v in (2,3,4,5) for kind in ("debug","release")}
        with zipfile.ZipFile(frozen) as z:
            summary=json.loads(z.read("candidate-summary.json"))
            rows=summary["apks"]
            if len(rows)!=8 or {r["path"] for r in rows}!=expected_paths:
                raise ValueError("Unexpected APK inventory")
            for row in rows:
                name=row["path"].split("/outputs/apk/",1)[1]
                data=z.read("apks/"+name)
                if hashlib.sha256(data).hexdigest()!=row["sha256"] or len(data)!=row["bytes"]:
                    raise ValueError("Frozen APK mismatch")
                path=ROOT/row["path"]
                if path.exists():raise ValueError("Existing APK")
                path.parent.mkdir(parents=True,exist_ok=True);path.write_bytes(data)
                result["apks"].append(row)
        env={k:v for k,v in os.environ.items() if k in {"PATH","JAVA_HOME","ANDROID_HOME","ANDROID_SDK_ROOT","HOME","LANG","LC_ALL","TMPDIR","USER"}}
        for name,args in [("verify_wff.py",[]),("check_apk.py",[]),("verify_memory.py",[]),("build_profiles.py",["signatures"])]:
            result["commands"][name]=run_logged([sys.executable,str(ROOT/"tools"/name),*args],ROOT,env,out/(name+".log"))
        with tempfile.TemporaryDirectory() as directory:
            temp=Path(directory)
            for i,(coordinate,artifact,prior) in enumerate(GAPS):
                if (coordinate,artifact) in index:raise ValueError("Gap already present in frozen inventory")
                g,a,v=coordinate.split(":")
                url="https://repo.maven.apache.org/maven2/"+g.replace(".","/")+"/"+a+"/"+v+"/"+artifact
                rec={"coordinate":coordinate,"artifact":artifact,"historicalSha256":prior,"trust":"UNREVIEWED"}
                data=temp/str(i);sig=temp/(str(i)+".asc")
                rec["bytesEvidence"]=retrieve(url,data,2*1024*1024)
                rec["signatureEvidence"]=retrieve(url+".asc",sig,65536)
                rec["historicalComparison"]="NO_PRIOR_HASH" if prior is None else "MATCH" if rec["bytesEvidence"].get("sha256")==prior else "MISMATCH_OR_UNAVAILABLE"
                result["gaps"].append(rec)
                print("R06_GAP",json.dumps(rec,sort_keys=True),flush=True)
        result["officialChecks"]="PASS" if len(result["commands"])==4 and not any(result["commands"].values()) else "FAIL"
    except Exception as exc:
        result["error"]=type(exc).__name__+": "+str(exc)
    finally:
        (out/"official-gap-summary.json").write_text(json.dumps(result,indent=2)+"\n")
        print("GPT12_R06_OFFICIAL",json.dumps(result,sort_keys=True),flush=True)
    if result.get("error") or result.get("officialChecks")!="PASS" or len(result["gaps"])!=6 or any(r["bytesEvidence"]["status"]!="RETRIEVED" or r["historicalComparison"]=="MISMATCH_OR_UNAVAILABLE" for r in result["gaps"]):
        raise SystemExit(1)

if __name__=="__main__":main()
