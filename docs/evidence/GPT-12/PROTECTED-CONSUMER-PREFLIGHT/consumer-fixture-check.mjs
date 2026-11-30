// Test-only fixed synthetic fixture oracle, not a runtime consumer or contract approval.
function vectors(){
 const absent={value:null,cache:null,pending:null,derived:null};
 const live={value:7,cache:7,pending:7,derived:7};
 const other={value:9,cache:9,pending:9,derived:9};
 const fresh={value:8,cache:8,pending:8,derived:8};
 const all={aod:true,motionReduction:true,graphicsLimited:true};
 const off={aod:false,motionReduction:false,graphicsLimited:false};
 const snapshot=(target,unrelated,protection,epoch,sequence)=>({target,unrelated,protection,epoch:String(epoch),sequence:String(sequence),timeKept:true});
 const v=(id,event,stepResult,before,after)=>({id,event,stepResult,before,after});
 const max="9223372036854775807";
 return [
 v("PC-01","authority-invalidated","Advanced",snapshot(live,other,all,1,4),snapshot(absent,other,all,1,5)),
 v("PC-02","authority-invalidated","LimitReached",snapshot(live,other,all,1,4),snapshot(absent,other,all,1,5)),
 v("PC-03","authority-invalidated","PolicyRejected",snapshot(live,other,all,1,4),snapshot(absent,other,all,1,5)),
 v("PC-04","expired","LimitReached",snapshot(live,other,all,1,4),snapshot(absent,other,all,1,5)),
 v("PC-05","late-old-generation","Advanced",snapshot(absent,other,all,1,5),snapshot(absent,other,all,1,6)),
 v("PC-06","post-fault-new-generation","Advanced",snapshot(absent,other,all,1,5),snapshot(fresh,other,all,1,6)),
 v("PC-07","stale-fault-after-publication","Advanced",snapshot(fresh,other,all,1,6),snapshot(fresh,other,all,1,7)),
 v("PC-08","out-of-order-release","Advanced",snapshot(live,other,all,1,6),snapshot(live,other,all,1,6)),
 v("PC-09","duplicate-release","Advanced",snapshot(live,other,all,1,6),snapshot(live,other,all,1,6)),
 v("PC-10","ceiling-release","Advanced",snapshot(live,other,all,1,max),snapshot(live,other,all,1,max)),
 v("PC-11","unopened-new-epoch","Advanced",snapshot(live,other,all,1,max),snapshot(live,other,all,1,max)),
 v("PC-12","trusted-new-session-release","Advanced",snapshot(live,other,all,1,max),snapshot(live,other,off,2,1)),
 v("PC-13","restart-unknown-authority","LimitReached",snapshot(live,other,all,1,6),snapshot(absent,other,all,1,6)),
 v("PC-14","policy-rejection-raises-only","PolicyRejected",snapshot(live,other,{aod:false,motionReduction:false,graphicsLimited:true},1,6),snapshot(live,other,all,1,7))
 ];
}
function verifyTrace(trace){
 const fail=[];
 const expected=vectors();
 const canonical=(v)=>Array.isArray(v)?v.map(canonical):v!==null&&typeof v==="object"?Object.fromEntries(Object.keys(v).sort().map(k=>[k,canonical(v[k])])):v;
 const exact=(a,b)=>JSON.stringify(canonical(a))===JSON.stringify(canonical(b));
 if(!Array.isArray(trace))return {status:"REJECTED",fail:["Not an array"]};
 const indexed=new Map();
 for(const row of trace){
  if(!row||typeof row.id!=="string"||indexed.has(row.id)){fail.push("Invalid/duplicate ID");continue}
  indexed.set(row.id,row);
 }
 for(const e of expected){
  if(!indexed.has(e.id)){fail.push(e.id+": missing");continue}
  const a=indexed.get(e.id);
  if(!exact(a,e))fail.push(e.id+": fixture snapshot or event mismatch");
  indexed.delete(e.id);
 }
 for(const id of indexed.keys())fail.push(id+": unexpected");
 return {status:fail.length?"REJECTED":"FIXTURE_MATCH_ONLY",fail,expected:expected.length,observed:trace.length};
}
function selfTest(){
 const out=[];
 const clone=()=>JSON.parse(JSON.stringify(vectors()));
 function run(name,change,expect){const x=clone();change(x);const r=verifyTrace(x);if(r.status!==expect)throw Error(name+" "+JSON.stringify(r));out.push(name)}
 run("complete fixtures",()=>{},"FIXTURE_MATCH_ONLY");
 run("missing scenario",x=>x.pop(),"REJECTED");
 run("duplicate scenario",x=>x.push(x[0]),"REJECTED");
 run("unexpected scenario",x=>x.push({...x[0],id:"PC-99"}),"REJECTED");
 run("null-intent leaves visible data",x=>{x[1].after.target.value=7},"REJECTED");
 run("policy rejection leaves cache",x=>{x[2].after.target.cache=7},"REJECTED");
 run("expired derived value retained",x=>{x[3].after.target.derived=7},"REJECTED");
 run("old generation replay",x=>{x[4].after.target.pending=7},"REJECTED");
 run("new generation over-cleared",x=>{x[5].after.target.value=null},"REJECTED");
 run("late fault deletes fresh result",x=>{x[6].after.target.value=null},"REJECTED");
 run("unrelated stream erased",x=>{x[0].after.unrelated.value=null},"REJECTED");
 run("stale release removes AOD",x=>{x[7].after.protection.aod=false},"REJECTED");
 run("duplicate release removes motion reduction",x=>{x[8].after.protection.motionReduction=false},"REJECTED");
 run("ceiling wrap",x=>{x[9].after.sequence="0"},"REJECTED");
 run("unopened epoch accepted",x=>{x[10].after.epoch="2"},"REJECTED");
 run("trusted release never applied",x=>{x[11].after.protection.graphicsLimited=true},"REJECTED");
 run("restart exposes persisted value",x=>{x[12].after.target.cache=7},"REJECTED");
 run("invalid policy releases protection",x=>{x[13].after.protection.graphicsLimited=false},"REJECTED");
 run("withdrawal disables time",x=>{x[0].after.timeKept=false},"REJECTED");
 run("wrong producer result label",x=>{x[1].stepResult="Advanced"},"REJECTED");
 return out;
}
export {vectors,verifyTrace,selfTest};
import {readFileSync} from 'node:fs';
import {pathToFileURL} from 'node:url';
if(process.argv[1] && import.meta.url===pathToFileURL(process.argv[1]).href){
if(process.argv[2]==='--self-test'){console.log(JSON.stringify(selfTest()));}
else if(process.argv[2]==='--fixtures'){console.log(JSON.stringify(vectors(),null,2));}
else if(process.argv.length===3){const result=verifyTrace(JSON.parse(readFileSync(process.argv[2],'utf8')));console.log(JSON.stringify(result,null,2));process.exitCode=result.status==='FIXTURE_MATCH_ONLY'?0:1;}
else {console.error('Usage: node consumer-fixture-check.mjs --self-test | --fixtures | trace.json');process.exitCode=2;}
}
