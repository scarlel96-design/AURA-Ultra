"""Read only exact previous candidate evidence, never approve trust."""
import hashlib
import json
import zipfile
from pathlib import Path
from audit_gradle_inventory import summarize_metadata
from audit_gradle_lock_pilot import graph_index

INPUTS = {
    "r05.zip": ("4a55b7091ef98250a0d5cfc1fecb415e10221d81f840bbc4a582ac3ba3eb9598","f51612c55e6f94903eba5eded006b223c7e4d124",351),
    "r03.zip": ("1010dde2d1032ae41271031e855407dba162c87eaf8e2f64261350d5fc1296c7","e96ea609656ff5aeff63c78a336b10b23a02a1ee",346),
}
METADATA_SHA = "f4f85fc49887c56926848fae2bb0a8698cfbfbd9b6f26b9bf030295883e8a52b"

def digest(data):
    return hashlib.sha256(data).hexdigest()

def artifact_map(rows):
    result={}
    for r in rows:
        key=(r["coordinate"],r["artifact"])
        if key in result or r["trust"]!="UNREVIEWED" or len(r["sha256"])!=1:
            raise ValueError("Invalid provisional identity")
        value=r["sha256"][0]
        if len(value)!=64 or any(c not in "0123456789abcdef" for c in value):
            raise ValueError("Invalid digest")
        result[key]=value
    return result

def read_bundle(path):
    expected,source,count=INPUTS[path.name]
    raw=path.read_bytes()
    if digest(raw)!=expected:
        raise ValueError("Frozen archive digest mismatch")
    with zipfile.ZipFile(path) as z:
        if z.testzip() or len(z.namelist())!=len(set(z.namelist())):
            raise ValueError("Frozen ZIP corruption or duplicates")
        summary=json.loads(z.read("candidate-summary.json"))
        rows=json.loads(z.read("artifacts.json"))
        graph=json.loads(z.read("graph.json"))
        osv=json.loads(z.read("osv-results.json"))
        metadata=z.read("verification-metadata.UNREVIEWED.xml")
        index=artifact_map(rows)
        if summary["sourceCommit"]!=source or summary["trust"]!="UNREVIEWED" or len(index)!=count:
            raise ValueError("Frozen source or inventory mismatch")
        keys={m for row in graph for m in row["modules"]}|{c for c,a in index}
        graph_index(graph)
        if set(osv)!=keys:
            raise ValueError("Frozen OSV coverage mismatch")
        if path.name=="r05.zip" and (digest(metadata)!=METADATA_SHA or len(graph)!=86 or len(keys)!=202 or any(r["status"]!="NO_KNOWN_MATCH" for r in osv.values())):
            raise ValueError("Frozen R05 policy mismatch")
        return metadata,rows,graph,osv,index

def delta(old,new):
    if any(old[k]!=new[k] for k in old.keys()&new.keys()):
        raise ValueError("Overlap digest drift")
    result=[{"coordinate":c,"artifact":a,"sha256":new[(c,a)]} for c,a in sorted(new.keys()-old.keys())]
    if len(result)!=30:
        raise ValueError("Expected exact 30 additions")
    return result
