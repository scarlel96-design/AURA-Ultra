"""Bounded changed-byte evidence only. No publisher trust adoption."""
import json
import os
from pathlib import Path
import tempfile
import hashlib
import subprocess
import urllib.request
import urllib.error
import urllib.parse
from frozen_inputs import read_bundle,delta

BC="7B121B76A7ED6CE6E60AD51784E913A8E3A748C0"
COMMONS="2DB4F1EF0FA761ECC4EA935C86FDC7E2A11262CB"
KEYS=((BC,"https://downloads.bouncycastle.org/java/bc_maven_public_key.asc"),(COMMONS,"https://downloads.apache.org/commons/KEYS"))
DENIED={"BADSIG","ERRSIG","EXPSIG","EXPKEYSIG","REVKEYSIG","KEYEXPIRED","SIGEXPIRED","NO_PUBKEY","NODATA","FAILURE","KEYREVOKED"}
class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self,req,fp,code,msg,headers,newurl):
        raise ValueError("Redirect refused: "+str(urllib.parse.urlsplit(newurl).hostname))
def retrieve(url,path,cap):
    h=hashlib.sha256();n=0
    try:
        with urllib.request.build_opener(NoRedirect()).open(urllib.request.Request(url,headers={"Accept-Encoding":"identity","User-Agent":"AURA-audit/1"}),timeout=20) as response, path.open("xb") as out:
            if response.status!=200 or response.headers.get("Content-Encoding","identity").lower()!="identity":
                raise ValueError("Unexpected response")
            while True:
                chunk=response.read(65536)
                if not chunk:break
                n+=len(chunk)
                if n>cap:raise ValueError("Size cap")
                h.update(chunk);out.write(chunk)
        if not n:raise ValueError("Empty response")
        return {"status":"RETRIEVED","url":url,"bytes":n,"sha256":h.hexdigest()}
    except urllib.error.HTTPError as e:
        return {"status":"UNAVAILABLE","url":url,"httpStatus":e.code}
    except (OSError,ValueError) as e:
        return {"status":"UNAVAILABLE","url":url,"error":type(e).__name__}
def signature_status(raw,primary,allowed):
    rows=[line.split() for line in raw.splitlines() if line.startswith("[GNUPG:] ")]
    valid=[r for r in rows if len(r)>1 and r[1]=="VALIDSIG"]
    if any(len(r)>1 and r[1] in DENIED for r in rows) or len(valid)!=1 or len(valid[0])!=12:return False
    r=valid[0]
    return r[2] in allowed and r[11]==primary and r[9] in {"8","9","10"}
def main():
    out=Path(os.environ["EVIDENCE"])
    root=Path(os.environ["FROZEN_INPUT"])
    old=read_bundle(root/"r03.zip")[-1];new=read_bundle(root/"r05.zip")[-1]
    entries=delta(old,new)
    results=[]
    key_receipts={}
    with tempfile.TemporaryDirectory() as folder:
        temp=Path(folder);home=temp/"gnupg";home.mkdir(mode=0o700)
        gpg=["gpg","--homedir",str(home),"--batch","--no-auto-key-retrieve"]
        allowed={}
        for fingerprint,url in KEYS:
            key=temp/(fingerprint+".asc")
            receipt=retrieve(url,key,8*1024*1024)
            key_receipts[fingerprint]=receipt
            if receipt["status"]=="RETRIEVED":
                try:
                    subprocess.run(gpg+["--import",str(key)],check=True,timeout=45,capture_output=True)
                    listing=subprocess.check_output(gpg+["--with-colons","--fingerprint","--fingerprint","--list-keys",fingerprint],text=True,timeout=20)
                    fprs=[l.split(":")[9] for l in listing.splitlines() if l.startswith("fpr:")]
                    if fprs and fprs[0]==fingerprint:
                        allowed[fingerprint]=set(fprs)
                        receipt["fingerprints"]=fprs
                except subprocess.SubprocessError:
                    receipt["keyError"]="IMPORT_OR_LIST_FAILED"
        for i,row in enumerate(entries):
            g,a,v=row["coordinate"].split(":")
            url="https://repo.maven.apache.org/maven2/"+g.replace(".","/")+"/"+a+"/"+v+"/"+row["artifact"]
            data=temp/str(i);sig=temp/(str(i)+".asc")
            rec=dict(row,trust="UNREVIEWED")
            rec["bytesEvidence"]=retrieve(url,data,128*1024*1024)
            rec["byteResult"]="MATCH" if rec["bytesEvidence"].get("sha256")==row["sha256"] else "MISMATCH" if rec["bytesEvidence"]["status"]=="RETRIEVED" else "UNAVAILABLE"
            rec["signatureEvidence"]=retrieve(url+".asc",sig,65536)
            rec["signature"]="NOT_VALIDATED"
            primary=BC if g=="org.bouncycastle" else COMMONS if g=="org.apache.commons" else None
            if rec["byteResult"]=="MATCH" and rec["signatureEvidence"]["status"]=="RETRIEVED" and primary in allowed:
                p=subprocess.run(gpg+["--status-fd","1","--verify",str(sig),str(data)],capture_output=True,text=True,timeout=45)
                (out/("delta-"+str(i)+".gpg.log")).write_text(p.stdout)
                if p.returncode==0 and signature_status(p.stdout,primary,allowed[primary]):
                    rec["signature"]="VALID_PINNED_PUBLISHER"
                else:rec["signature"]="REJECTED_OR_UNVALIDATED"
            results.append(rec)
            print("R06_DELTA",json.dumps(rec,sort_keys=True),flush=True)
            data.unlink(missing_ok=True);sig.unlink(missing_ok=True)
    (out/"delta-provenance.json").write_text(json.dumps({"sourceCommit":os.environ["GITHUB_SHA"],"keys":key_receipts,"rows":results,"trust":"UNREVIEWED"},indent=2)+"\n")
    if len(results)!=30 or any(r["byteResult"]!="MATCH" or r["signature"]!="VALID_PINNED_PUBLISHER" for r in results):
        raise SystemExit("Delta provenance incomplete; no adoption")

if __name__=="__main__":main()
