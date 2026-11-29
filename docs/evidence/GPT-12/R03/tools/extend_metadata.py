"""Use only the six reviewed R06 observations in a disposable replay."""
import hashlib
import json
from pathlib import Path
import subprocess
import tempfile
import xml.etree.ElementTree as ET
import zipfile
from frozen_inputs import artifact_map,METADATA_SHA
from delta_provenance import retrieve,signature_status,BC,KEYS
from audit_upstream_candidate import scan

GAPS={
 ("org.bouncycastle:bc-jdk18on-bom:1.80.2","bc-jdk18on-bom-1.80.2.module"):"dd652f7a3141dd8ad81406ae5efc9ebeb47c99c0ab136931d1cd087bccd80474",
 ("com.google.guava:guava-parent:33.8.0-jre","guava-parent-33.8.0-jre.pom"):"31b614120ff2858dd84fded11a96b8c00cb75abc8bfcdd14b6551050e27bcdc1",
 ("org.junit:junit-bom:5.10.2","junit-bom-5.10.2.module"):"de23b114b3e4119a8fe6eb17bed5a3852816698bace67071579d6d927ebb080a",
 ("org.junit:junit-bom:5.11.0-M2","junit-bom-5.11.0-M2.module"):"86477abcf490d6ca059aa9973cb108d22a506f49d1a5569bb32cc6cbf43c2cce",
 ("org.junit:junit-bom:5.13.1","junit-bom-5.13.1.module"):"33c07ab9724790a6e5859ba07d69117ac530439724545a81c4179e3272c75de8",
 ("org.jetbrains.kotlinx:kotlinx-coroutines-bom:1.8.0","kotlinx-coroutines-bom-1.8.0.pom"):"1239e9dbe1397cd5971342956b2511bc3ace7b641842e4372a088dcfa8b9ad55",
}
GAP_ZIP="69afc006508c726b19e3949700f0fa947586e05dc10474ef7a6c86f2850616f0"
SOURCE="54700b0e56250061aa13c8221e986d7788f3be36"
NS="https://schema.gradle.org/dependency-verification"
def tag(name):return "{"+NS+"}"+name
def digest(raw):return hashlib.sha256(raw).hexdigest()
def read_receipts(path):
    if digest(path.read_bytes())!=GAP_ZIP:raise ValueError("R06 gap ZIP digest mismatch")
    with zipfile.ZipFile(path) as z:
        if z.testzip() or len(z.namelist())!=len(set(z.namelist())):raise ValueError("R06 gap ZIP invalid")
        data=json.loads(z.read("official-gap-summary.json"))
    if data["sourceCommit"]!=SOURCE or data["trust"]!="UNREVIEWED" or data["officialChecks"]!="PASS":
        raise ValueError("Wrong R06 receipt source")
    return data["gaps"]
def check_receipts(rows):
    found={}
    for row in rows:
        key=(row["coordinate"],row["artifact"])
        if key in found or key not in GAPS or row["trust"]!="UNREVIEWED":raise ValueError("Unexpected gap identity")
        g,a,v=key[0].split(":")
        url="https://repo.maven.apache.org/maven2/"+g.replace(".","/")+"/"+a+"/"+v+"/"+key[1]
        b=row["bytesEvidence"];s=row["signatureEvidence"]
        if b["status"]!="RETRIEVED" or b["url"]!=url or b["sha256"]!=GAPS[key] or b["bytes"]<=0:
            raise ValueError("Gap bytes receipt mismatch")
        if s["status"]!="RETRIEVED" or s["url"]!=url+".asc" or s["bytes"]<=0 or len(s["sha256"])!=64 or any(c not in "0123456789abcdef" for c in s["sha256"]):
            raise ValueError("Gap signature receipt mismatch")
        if row["historicalComparison"] not in {"MATCH","NO_PRIOR_HASH"} or (row["historicalSha256"] is not None and row["historicalSha256"]!=GAPS[key]):
            raise ValueError("Historical hash mismatch")
        found[key]=b["sha256"]
    if found!=GAPS:raise ValueError("Missing gap receipts")
    return found
def xml_index(root):
    components=root.find(tag("components"))
    if components is None:raise ValueError("Missing components")
    result={}
    seen=set()
    for c in components:
        coord=":".join(c.attrib[k] for k in ("group","name","version"))
        if coord in seen or c.tag!=tag("component"):raise ValueError("Duplicate component")
        seen.add(coord)
        for a in c:
            key=(coord,a.attrib["name"])
            if key in result or a.tag!=tag("artifact") or len(a)!=1 or a[0].tag!=tag("sha256"):raise ValueError("Unexpected artifact metadata")
            result[key]=a[0].attrib["value"]
    return result
def extend_xml(raw,original,additions):
    if additions!=GAPS or set(original)&set(additions):raise ValueError("Unexpected delta")
    if b"<!DOCTYPE" in raw or b"<!ENTITY" in raw:raise ValueError("Forbidden XML declaration")
    root=ET.fromstring(raw)
    config=root.find(tag("configuration"))
    if root.tag!=tag("verification-metadata") or config is None or [(c.tag,c.text) for c in config]!=[(tag("verify-metadata"),"true"),(tag("verify-signatures"),"false")]:
        raise ValueError("Unexpected verification policy")
    if xml_index(root)!=original:raise ValueError("Original inventory mismatch")
    components=root.find(tag("components"))
    by={":".join(c.attrib[k] for k in ("group","name","version")):c for c in components}
    for (coord,name),value in sorted(additions.items()):
        if coord not in by:
            g,a,v=coord.split(":")
            by[coord]=ET.SubElement(components,tag("component"),group=g,name=a,version=v)
        artifact=ET.SubElement(by[coord],tag("artifact"),name=name)
        ET.SubElement(artifact,tag("sha256"),value=value,origin="R06 exact observed bytes; UNREVIEWED audit only")
    for c in components:c[:]=sorted(c,key=lambda a:a.attrib["name"])
    components[:]=sorted(components,key=lambda c:tuple(c.attrib[k] for k in ("group","name","version")))
    if xml_index(root)!=(original|additions):raise ValueError("Extended metadata drift")
    ET.register_namespace("",NS)
    ET.register_namespace("xsi","http://www.w3.org/2001/XMLSchema-instance")
    return ET.tostring(root,encoding="utf-8",xml_declaration=True)
def prepare(raw,rows,osv,receipt_path,out):
    if digest(raw)!=METADATA_SHA:raise ValueError("Original XML hash drift")
    receipts=read_receipts(receipt_path)
    additions=check_receipts(receipts)
    original=artifact_map(rows)
    new_coords=sorted({c for c,a in additions}-set(osv))
    if new_coords!=["com.google.guava:guava-parent:33.8.0-jre","org.jetbrains.kotlinx:kotlinx-coroutines-bom:1.8.0"]:
        raise ValueError("Unexpected delta coordinates")
    scanned=scan(new_coords)
    (out/"delta-osv.json").write_text(json.dumps(scanned,indent=2)+"\n")
    if set(scanned)!=set(new_coords) or any(r["status"]!="NO_KNOWN_MATCH" for r in scanned.values()):
        raise ValueError("New metadata coordinates matched or unknown")
    # Retrieve only one newly relevant signature using prior pinned official key.
    bc=next(r for r in receipts if r["coordinate"].startswith("org.bouncycastle:"))
    outcome={"trust":"UNREVIEWED","signatures":{r["coordinate"]:"NOT_VALIDATED" for r in receipts}}
    with tempfile.TemporaryDirectory() as folder:
        temp=Path(folder);home=temp/"gnupg";home.mkdir(mode=0o700)
        gpg=["gpg","--homedir",str(home),"--batch","--no-auto-key-retrieve"]
        key=temp/"key.asc";data=temp/"bom.module";sig=temp/"bom.asc"
        try:
            k=retrieve(dict(KEYS)[BC],key,8*1024*1024)
            b=retrieve(bc["bytesEvidence"]["url"],data,2*1024*1024)
            s=retrieve(bc["signatureEvidence"]["url"],sig,65536)
            outcome["bcReceipts"]=[k,b,s]
            if b.get("sha256")!=bc["bytesEvidence"]["sha256"] or s.get("sha256")!=bc["signatureEvidence"]["sha256"]:
                if b.get("status")=="RETRIEVED" and b.get("sha256")!=bc["bytesEvidence"]["sha256"] or s.get("status")=="RETRIEVED" and s.get("sha256")!=bc["signatureEvidence"]["sha256"]:
                    raise ValueError("BC receipt mismatch")
                raise OSError("BC bytes unavailable")
            if k["status"]!="RETRIEVED":raise OSError("Key unavailable")
            subprocess.run(gpg+["--import",str(key)],check=True,capture_output=True,timeout=45)
            listing=subprocess.check_output(gpg+["--with-colons","--fingerprint","--fingerprint","--list-keys",BC],text=True,timeout=20)
            fprs=[l.split(":")[9] for l in listing.splitlines() if l.startswith("fpr:")]
            if not fprs or fprs[0]!=BC:raise ValueError("Unexpected BC key")
            p=subprocess.run(gpg+["--status-fd","1","--verify",str(sig),str(data)],capture_output=True,text=True,timeout=45)
            (out/"bc-bom.gpg.log").write_text(p.stdout)
            if p.returncode or not signature_status(p.stdout,BC,set(fprs)):
                raise ValueError("BC signature rejected")
            outcome["signatures"][bc["coordinate"]]="VALID_PINNED_PUBLISHER"
        except (OSError,subprocess.SubprocessError) as exc:
            outcome["bcError"]=type(exc).__name__
        finally:
            (out/"gap-signatures.json").write_text(json.dumps(outcome,indent=2)+"\n")
    extended=extend_xml(raw,original,additions)
    (out/"verification-metadata.UNREVIEWED.xml").write_bytes(extended)
    return extended
