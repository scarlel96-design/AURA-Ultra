// Audit-only R07 receipt consistency checker. Never grant trust or product GO.
function readReceipt(log) {
  const matches=log.split(/\r?\n/).map(line=>line.match(/^(?:\S+Z )?GPT12_R07_STRICT (\{.*\})$/)).filter(Boolean);
  if(matches.length!==1)throw Error("Expected exactly one R07 summary marker");
  return JSON.parse(matches[0][1]);
}
function canonical(x) {
  if(Array.isArray(x))return x.map(canonical);
  if(x!==null&&typeof x==="object")return Object.fromEntries(Object.keys(x).sort().map(k=>[k,canonical(x[k])]));
  return x;
}
function reviewReceipt(summary,log,expected) {
  const problems=[];
  const require=(ok,label)=>{if(!ok)problems.push(label)};
  const sha=x=>typeof x==="string"&&/^[a-f0-9]{64}$/.test(x);
  const obj=x=>x!==null&&typeof x==="object"&&!Array.isArray(x);
  try {
    require(obj(summary)&&obj(expected)&&typeof log==="string","Invalid input");
    if(problems.length)return {status:"REJECTED",problems};
    require(/^[a-f0-9]{40}$/.test(expected.sourceCommit)&&sha(expected.metadataSha256)&&Number.isSafeInteger(expected.extendedArtifacts)&&expected.extendedArtifacts>=351,"Invalid external pins");
    require(summary.sourceCommit===expected.sourceCommit&&summary.metadataSha256===expected.metadataSha256&&summary.extendedArtifacts===expected.extendedArtifacts&&summary.frozenArtifacts===351&&summary.frozenCoordinates===202,"Pinned identity mismatch");
    require(summary.trust==="UNREVIEWED"&&summary.strictAdoption==="NOT AUTHORIZED","Trust boundary violated");
    require(summary.wrapperSignature==="VALID_PINNED_SIGNER","Wrapper signature receipt absent");
    require(JSON.stringify(canonical(readReceipt(log)))===JSON.stringify(canonical(summary)),"Transcript/receipt mismatch");
    const observed=new Map();
    for(const line of log.split(/\r?\n/)){
      const m=line.match(/^(?:\S+Z )?INVENTORY_COMMAND (\S+) exit=(-?\d+)$/);
      if(m){require(!observed.has(m[1]),"Duplicate marker: "+m[1]);observed.set(m[1],Number(m[2]));}
    }
    const fixture={generate:0,positive:0,tamperExit:1,restored:0,missingLockExit:1};
    const f=summary.fixture;
    require(obj(f)&&f.knownBytesInMetadata===true&&sha(f.knownBytesHash)&&f.tamperRejected===true&&f.missingLockRejected===true,"Fixture evidence incomplete");
    const names={generate:"generate",positive:"positive",tamperExit:"tamper",restored:"restored",missingLockExit:"missing-lock"};
    for(const [k,v] of Object.entries(fixture))require(f?.[k]===v&&observed.get("fixture-"+names[k]+".log")===v,"Fixture command mismatch: "+k);
    const required=["wrapper","write-locks","strict-pilot","verify_wff.py","check_apk.py","verify_memory.py","build_profiles.py"];
    const commands=summary.commands;
    require(obj(commands)&&commands.wrapper===0&&Number.isSafeInteger(commands["write-locks"]),"Missing candidate commands");
    if(!obj(commands))return {status:"REJECTED",problems};
    for(const [k,v] of Object.entries(commands)){
      require(required.includes(k)&&Number.isSafeInteger(v)&&observed.get(k+".log")===v,"Candidate command mismatch: "+k);
    }
    for(const k of required)if(observed.has(k+".log"))require(Object.prototype.hasOwnProperty.call(commands,k),"Unreported command: "+k);
    const failures=Object.entries(commands).filter(([,v])=>v!==0);
    if(failures.length||summary.error){
      require(failures.length>0&&typeof summary.error==="string"&&summary.error.length>0&&summary.pilot!=="PASS","Contradictory failure receipt");
      return {status:problems.length?"REJECTED":"BLOCKED",problems,failedCommands:failures.map(([k])=>k)};
    }
    require(required.every(k=>commands[k]===0),"Required commands missing");
    require(summary.pilot==="PASS"&&summary.strictGraphExact===true&&summary.lockGraphExact===true&&summary.lockBytesUnchanged===true,"Strict replay proof fields absent");
    require(obj(summary.locks)&&Object.keys(summary.locks).length>0&&Object.entries(summary.locks).every(([k,v])=>k.endsWith(".lockfile")&&!k.startsWith("/")&&!k.split("/").includes("..")&&sha(v)),"Invalid lock receipts");
    const apks=summary.apks;
    const profiles=new Set();
    if(Array.isArray(apks))for(const a of apks){
      const m=typeof a?.path==="string"&&a.path.match(/^apps\/watchface\/build\/outputs\/apk\/(wff[2-5])\/(debug|release)\/[^/]+\.apk$/);
      require(!!m&&sha(a?.sha256)&&Number.isSafeInteger(a?.bytes)&&a.bytes>0,"Invalid APK receipt");
      if(m)profiles.add(m[1]+"/"+m[2]);
    }
    require(Array.isArray(apks)&&apks.length===8&&profiles.size===8,"Incomplete APK profile coverage");
    return {status:problems.length?"REJECTED":"REVIEWABLE",problems};
  }catch(e){return {status:"REJECTED",problems:[...problems,String(e.message??e)]};}
}
function selfTest() {
  const h="a".repeat(64), expected={sourceCommit:"b".repeat(40),metadataSha256:h,extendedArtifacts:357};
  const fixture={generate:0,positive:0,tamperExit:1,restored:0,missingLockExit:1,knownBytesInMetadata:true,knownBytesHash:h,tamperRejected:true,missingLockRejected:true};
  const all={wrapper:0,"write-locks":0,"strict-pilot":0,"verify_wff.py":0,"check_apk.py":0,"verify_memory.py":0,"build_profiles.py":0};
  const valid={...expected,frozenArtifacts:351,frozenCoordinates:202,trust:"UNREVIEWED",strictAdoption:"NOT AUTHORIZED",wrapperSignature:"VALID_PINNED_SIGNER",fixture,commands:all,pilot:"PASS",strictGraphExact:true,lockGraphExact:true,lockBytesUnchanged:true,locks:{"gradle.lockfile":h},apks:[2,3,4,5].flatMap(n=>["debug","release"].map(k=>({path:`apps/watchface/build/outputs/apk/wff${n}/${k}/a.apk`,sha256:h,bytes:1})))};
  const clone=x=>JSON.parse(JSON.stringify(x));
  const transcript=x=>[...Object.entries(x.commands).map(([k,v])=>`INVENTORY_COMMAND ${k}.log exit=${v}`),...["generate:0","positive:0","tamper:1","restored:0","missing-lock:1"].map(s=>`INVENTORY_COMMAND fixture-${s.split(":")[0]}.log exit=${s.split(":")[1]}`),"GPT12_R07_STRICT "+JSON.stringify(x)].join("\n");
  const cases=[];
  function test(name,modify,status,alterLog=x=>x){const a=clone(valid);modify(a);const r=reviewReceipt(a,alterLog(transcript(a)),expected);if(r.status!==status)throw Error(name+" expected "+status+" got "+JSON.stringify(r));cases.push(name);}
  test("complete synthetic receipt",()=>{},"REVIEWABLE");
  test("failed write-locks",a=>{a.commands={wrapper:0,"write-locks":1};delete a.pilot;a.error="write-locks failed";},"BLOCKED");
  test("fixture-only false success",a=>{a.commands={wrapper:0,"write-locks":0};},"REJECTED");
  test("missing official command",a=>{delete a.commands["verify_memory.py"]},"REJECTED");
  test("wrong source SHA",a=>{a.sourceCommit="c".repeat(40)},"REJECTED");
  test("wrong metadata SHA",a=>{a.metadataSha256="c".repeat(64)},"REJECTED");
  test("wrong count",a=>{a.extendedArtifacts=358},"REJECTED");
  test("trust escalation",a=>{a.trust="APPROVED"},"REJECTED");
  test("tamper false positive",a=>{a.fixture.tamperExit=0},"REJECTED");
  test("missing marker",()=>{},"REJECTED",s=>s.replace("INVENTORY_COMMAND wrapper.log exit=0\n",""));
  test("duplicate marker",()=>{},"REJECTED",s=>"INVENTORY_COMMAND wrapper.log exit=0\n"+s);
  test("contradictory command exit",()=>{},"REJECTED",s=>s.replace("strict-pilot.log exit=0","strict-pilot.log exit=1"));
  test("missing lock proof",a=>{a.locks={}},"REJECTED");
  test("duplicate APK profile",a=>{a.apks[7]=a.apks[0]},"REJECTED");
  test("summary mismatch",()=>{},"REJECTED",s=>s.replace('"pilot":"PASS"','"pilot":"FAIL"'));
  test("failure claims PASS",a=>{a.commands["write-locks"]=1;a.error="failed"},"REJECTED");
  return cases;
}
export {readReceipt, reviewReceipt, selfTest};
import {readFileSync} from 'node:fs';
import {pathToFileURL} from 'node:url';
if(process.argv[1] && import.meta.url===pathToFileURL(process.argv[1]).href){
  if(process.argv[2]==='--self-test'){console.log(JSON.stringify(selfTest()));}
  else if(process.argv.length===5){const result=reviewReceipt(JSON.parse(readFileSync(process.argv[2],'utf8')),readFileSync(process.argv[3],'utf8'),JSON.parse(readFileSync(process.argv[4],'utf8')));console.log(JSON.stringify(result,null,2));process.exitCode=result.status==='REVIEWABLE'?0:1;}
  else{console.error('Usage: node receipt-review.mjs summary.json job.log expected.json | --self-test');process.exitCode=2;}
}
