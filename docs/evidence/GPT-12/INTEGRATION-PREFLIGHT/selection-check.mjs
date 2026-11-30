// Audit-only exact tree guard. No merge or trust authorization.
function indexTree(tree){
 if(!tree||tree.truncated!==false||!Array.isArray(tree.tree))throw Error("Non-complete tree");
 const map=new Map(),fold=new Set();
 for(const e of tree.tree.filter(x=>x.type==="blob"||x.type==="commit")){
  if(typeof e.path!=="string"||!e.path||e.path.startsWith("/")||e.path.includes("\\")||e.path.split("/").some(p=>!p||p==="."||p==="..")||!(/^[0-9a-f]{40}$/).test(e.sha)||!["100644","100755","120000","160000"].includes(e.mode))throw Error("Invalid entry");
  const f=e.path.toLowerCase();if(fold.has(f))throw Error("Duplicate or case collision: "+e.path);fold.add(f);map.set(e.path,e);
 }
 return map;
}
function equal(a,b){return !!a&&!!b&&a.sha===b.sha&&a.mode===b.mode&&a.type===b.type}
function selectModules(inv,baseline,sources){
 const allowed=["domain","intelligence","cache","weather","complications","health","sensors","configuration"];
 const expected=new Map(indexTree(baseline));const selected=new Map();const scope=new Set();const counts={identical:0,different:0,absent:0};
 for(const g of inv.groups){
  if(["theme-tools","ag-compatibility"].includes(g.group))continue;
  if(!sources[g.ref])throw Error("Missing pinned source");
  const source=indexTree(sources[g.ref]);
  for(const e of g.entries){
   const mod=e.path.split("/")[1];if(!e.path.startsWith("modules/")||!allowed.includes(mod)||!g.prefix.some(p=>e.path.startsWith(p)))throw Error("Outside module scope");
   if(selected.has(e.path.toLowerCase()))throw Error("Duplicate selected path");
   const row=source.get(e.path);if(!row||row.sha!==e.blob||row.mode!==e.mode||row.type!=="blob"||!["100644","100755"].includes(row.mode))throw Error("Selected source mismatch: "+e.path);
   selected.set(e.path.toLowerCase(),e.path);scope.add(mod);const old=expected.get(e.path);
   counts[!old?"absent":equal(old,row)?"identical":"different"]++;
   expected.set(e.path,row);
  }
 }
 if(scope.size!==8||selected.size!==99)throw Error("Incomplete selection");
 const result={truncated:false,tree:[...expected.values()]};indexTree(result);
 return {target:result,counts,paths:[...selected.values()].sort()};
}
function checkTree(expected,target){
 const a=indexTree(expected),b=indexTree(target),missing=[],changed=[],extra=[];
 for(const [path,e] of a){if(!b.has(path))missing.push(path);else if(!equal(e,b.get(path)))changed.push(path)}
 for(const p of b.keys())if(!a.has(p))extra.push(p);
 return {status:missing.length||changed.length||extra.length?"REJECTED":"EXACT_SELECTION_ONLY",missing,changed,extra};
}
function tests(inv,baseline,sources){
 const plan=selectModules(inv,baseline,sources);const clone=x=>JSON.parse(JSON.stringify(x));const cases=[];
 function test(name,fn){if(!fn())throw Error(name);cases.push(name)}
 test("exact staged selection",()=>checkTree(plan.target,plan.target).status==="EXACT_SELECTION_ONLY");
 test("unmodified baseline rejected",()=>checkTree(plan.target,baseline).status==="REJECTED");
 test("wrong selected blob",()=>{const t=clone(plan.target);t.tree.find(e=>e.path===plan.paths[0]).sha="0".repeat(40);return checkTree(plan.target,t).changed.length===1});
 test("wrong selected mode",()=>{const t=clone(plan.target);const e=t.tree.find(e=>e.path===plan.paths[0]);e.mode=e.mode==="100644"?"100755":"100644";return checkTree(plan.target,t).changed.length===1});
 test("missing module file",()=>{const t=clone(plan.target);t.tree=t.tree.filter(e=>e.path!==plan.paths[0]);return checkTree(plan.target,t).missing.length===1});
 test("unapproved WFF change",()=>{const t=clone(plan.target);t.tree.find(e=>e.path==="apps/watchface/build.gradle.kts").sha="0".repeat(40);return checkTree(plan.target,t).changed.length===1});
 test("unapproved extra file",()=>{const t=clone(plan.target);t.tree.push({path:"apps/wear-services/build.gradle.kts",sha:"1".repeat(40),mode:"100644",type:"blob"});return checkTree(plan.target,t).extra.length===1});
 test("truncated tree rejected",()=>{try{checkTree(plan.target,{...plan.target,truncated:true});return false}catch{return true}});
 test("case collision rejected",()=>{const t=clone(plan.target);const e=t.tree.find(e=>e.path===plan.paths[0]);t.tree.push({...e,path:e.path.toUpperCase()});try{checkTree(plan.target,t);return false}catch{return true}});
 test("source drift rejected",()=>{const t=clone(sources);const g=inv.groups[0];t[g.ref].tree.find(e=>e.path===g.entries[0].path).sha="0".repeat(40);try{selectModules(inv,baseline,t);return false}catch{return true}});
 return cases;
}
export {selectModules,checkTree,tests};
import {readFileSync} from 'node:fs';
import {pathToFileURL} from 'node:url';
if(process.argv[1] && import.meta.url===pathToFileURL(process.argv[1]).href){
const read=p=>JSON.parse(readFileSync(p,'utf8'));
if(process.argv.length!==6){console.error('Usage: node selection-check.mjs inventory.json baseline.json sources.json target.json');process.exitCode=2;}
else {const plan=selectModules(read(process.argv[2]),read(process.argv[3]),read(process.argv[4]));const result=checkTree(plan.target,read(process.argv[5]));console.log(JSON.stringify(result,null,2));process.exitCode=result.status==='EXACT_SELECTION_ONLY'?0:1;}
}
