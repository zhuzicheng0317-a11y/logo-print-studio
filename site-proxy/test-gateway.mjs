import assert from 'node:assert/strict';
import {createGateway} from './gateway.mjs';
const calls=[], env={BLENDER_ORIGIN:'https://cloud.example.org',BLENDER_GATEWAY_TOKEN:'mock-token-not-a-secret-123'};
const image='data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAAAEAAAAB';
const master='mock-master';
let failImage=false, flatClass="flat";
const gateway=createGateway({'/':{body:'test',type:'text/html'}},async (url,options)=>{
 calls.push({url,options});
 const path=new URL(url).pathname;
 if(path==='/assess-flat')return Response.json({assessment_version:'flat-v1',classification:flatClass,uses_paid_api:false});
 if(path==='/ai/redesign')return failImage?Response.json({error:'模拟生图失败'},{status:429}):Response.json({image,model:'mock-image'});
 if(path==='/recognize')return Response.json({master_id:master,svg:'<svg/>',preview:image});
 if(path==='/generate')return Response.json({file:'UEsDBA==',meshes:[],report:{blender:{all_manifold:true}}});
 return Response.json({version:'11.0-online',flat_assessment:true,blender_required:true,blender_available:true,token_required:true});
});
const site='https://site.example.org', user='visitor-A', session='a6d92c94-0238-4aa7-b6bb-21899b283f77';
const req=(p,method='GET',extra={},id=user,payload={})=>new Request(site+p,{method,headers:{'oai-authenticated-user-id':id,'Origin':site,'Content-Type':'application/json','X-Studio-Session':session,...extra},...(method==='POST'?{body:JSON.stringify(payload)}:{})});
const post=(p,payload={},extra={},id=user)=>gateway.fetch(req(p,'POST',extra,id,payload),env);
assert.equal((await gateway.fetch(req('/api/config'),{})).status,503);
assert.equal((await gateway.fetch(new Request(site+'/'),env)).status,200);
const config=await (await gateway.fetch(req('/api/config'),env)).json();
assert.equal(config.token_required,false);assert.equal(config.design_mode,'auto-flat-or-ai');
assert.equal((await post('/ai/check',{}, {'Origin':'https://evil.test','X-OpenAI-Key':'fake'})).status,403);
assert.equal((await post('/generate',{}, {'X-OpenAI-Key':'fake'})).status,400);
assert.equal((await post('/search',{query:'test'})).status,404);
assert.equal((await post('/recognize',{image,design_approved:false})).status,400);
assert.equal((await post('/recognize',{image,design_approved:true})).status,400);
assert.equal((await post('/generate',{master_id:master})).status,400);
failImage=true;
assert.equal((await post('/ai/redesign',{image},{'X-OpenAI-Key':'fake'})).status,429);
failImage=false;
const ai=await(await post('/ai/redesign',{image},{'X-OpenAI-Key':'fake-A'})).json();
assert.match(ai.design_proof,/^[a-f0-9]{64}$/);
const first=calls.at(-1);assert.equal(first.url,env.BLENDER_ORIGIN+'/ai/redesign');
assert.equal(first.options.headers.get('X-OpenAI-Key'),'fake-A');
assert.equal(first.options.headers.get('Authorization'),'Bearer '+env.BLENDER_GATEWAY_TOKEN);
assert.notEqual(first.options.headers.get('X-Studio-Session'),session);
const payload={image:ai.image,design_approved:true,design_proof:ai.design_proof,width:30.83,colors:3,remove:true,fill_white:'auto'};
for(const invalid of [{...payload,image:image+'A'},{...payload,design_approved:false},{...payload,asset_id:'old-asset'},{...payload,design_proof:'0'.repeat(64)}]){
 const prior=calls.length;assert.equal((await post('/recognize',invalid)).status,400);assert.equal(calls.length,prior);
}
assert.equal((await post('/recognize',payload,{},'visitor-B')).status,400);
assert.equal((await post('/recognize',payload,{'X-Studio-Session':'b6d92c94-0238-4aa7-b6bb-21899b283f77'})).status,400);
const recog=await(await post('/recognize',payload)).json();
assert.match(recog.master_proof,/^[a-f0-9]{64}$/);
const passed=JSON.parse(calls.at(-1).options.body);assert.equal(passed.design_approved,true);assert.equal(passed.image,image);assert.equal(passed.design_proof,undefined);assert.equal(passed.asset_id,undefined);
assert.equal(calls.at(-1).options.headers.get('X-OpenAI-Key'),null);
const gen={master_id:recog.master_id,master_proof:recog.master_proof,layers:6};
assert.equal((await post('/generate',gen,{},'visitor-B')).status,400);
assert.equal((await post('/generate',{...gen,master_id:'wrong'})).status,400);
const output=await(await post('/generate',gen)).json();
assert.equal(output.report.blender.all_manifold,true);assert.equal(JSON.parse(calls.at(-1).options.body).master_proof,undefined);
// Only successful server assessment confers an original-image proof.
const assessed=await(await post('/assess-flat',{image})).json();
assert.match(assessed.design_proof,/^[a-f0-9]{64}$/);
assert.equal(calls.at(-1).options.headers.get('X-OpenAI-Key'),null);
const direct={...payload,design_proof:assessed.design_proof};
assert.equal((await post('/recognize',direct)).status,200);
assert.equal((await post('/recognize',{...direct,image:image+'A'})).status,400);
assert.equal((await post('/recognize',direct,{},'visitor-B')).status,400);
for(const status of ['uncertain','ai_recommended']){
 flatClass=status;
 const r=await(await post('/assess-flat',{image})).json();
 assert.equal(r.design_proof,undefined);
}
assert.equal((await post('/assess-flat',{image,classification:'flat'})).status,400);
assert.equal((await post('/assess-flat',{image},{'X-OpenAI-Key':'fake'})).status,400);
console.log('PASS: server classified flat original, no provider key, proof-bound original, complex/uncertain/forged verdict blocked');
console.log('PASS: GPT-only route, failed-image block, original-image block, tamper/cross-user/cross-session block, authorized geometry and 3MF, secret scope');
const before = calls.length;
assert.equal((await gateway.fetch(req('/?sites_gate_view_id=test&source=chatgpt'),env)).status,200);
assert.equal(calls.length,before);
assert.equal((await gateway.fetch(new Request(site+'/?sites_gate_view_id=test'),env)).status,200);
assert.equal((await gateway.fetch(req('/api/config?utm_source=chatgpt'),env)).status,200);
assert.equal(calls.at(-1).url,env.BLENDER_ORIGIN+'/api/config');
assert.equal((await gateway.fetch(req('/generate?x=1','POST'),env)).status,400);
assert.equal((await gateway.fetch(req('/other?x=1'),env)).status,404);
const compiled = (await import('./index.mjs')).default;
for(const path of ['/', '/?sites_gate_view_id=test','/static/styles.css?source=test','/static/app.js?v=11']){
 const response=await compiled.fetch(req(path),env);assert.equal(response.status,200);
 if(path==='/'){const html=await response.text();assert.match(html,/三服务商/);for(const id of ['recognize','search9','asset9','toggleSource','svgSave','manualFallback'])assert(!html.includes('id="'+id+'"'));}
}
assert.equal((await compiled.fetch(req('/gpt-manual'),env)).status,404);
// Anonymous access: use the same public browser session throughout this chain.
const anonymous=(path,payload={},extra={})=>gateway.fetch(new Request(site+path,{method:'POST',
 headers:{'Origin':site,'Content-Type':'application/json','X-Studio-Session':session,...extra},
 body:JSON.stringify(payload)}),env);
assert.equal((await gateway.fetch(new Request(site+'/api/config'),env)).status,200);
assert.equal((await anonymous('/ai/redesign',{image})).status,400);
assert.equal((await anonymous('/generate',gen)).status,400); // authenticated proof cannot transfer
const guestDesign=await(await anonymous('/ai/redesign',{image},{'X-OpenAI-Key':'fake-guest'})).json();
const guestPayload={...payload,image:guestDesign.image,design_proof:guestDesign.design_proof};
const guestWrongSession=await anonymous('/recognize',guestPayload,{'X-Studio-Session':'b6d92c94-0238-4aa7-b6bb-21899b283f77'});
assert.equal(guestWrongSession.status,400);
assert.equal((await post('/recognize',guestPayload)).status,400);
const guestMaster=await(await anonymous('/recognize',guestPayload)).json();
const guestGen={master_id:guestMaster.master_id,master_proof:guestMaster.master_proof,layers:6};
assert.equal((await anonymous('/generate',guestGen,{'X-Studio-Session':'b6d92c94-0238-4aa7-b6bb-21899b283f77'})).status,400);
assert.equal((await anonymous('/generate',guestGen)).status,200);
assert.equal((await compiled.fetch(new Request(site+'/'),env)).status,200);
console.log('PASS: public page, personal key required, anonymous isolated proof chain, authenticated and anonymous scopes separate, legacy route removed');

// Simulated cloud backend; Alibaba credentials never reach geometry or OpenAI.
const aliCalls=[];
let aliResponse='success';
const aliGateway=createGateway({},async(u,opt)=>{
 const path=new URL(u).pathname;
 aliCalls.push({u,opt,path});
 if(path==='/ai/aliyun/check')return Response.json({ok:true,provider:'aliyun'});
 if(path==='/ai/aliyun/redesign'){
   if(aliResponse==='auth')return Response.json({error:'阿里云认证失败'},{status:401});
   if(aliResponse==='bad')return Response.json({image:'INVALID'});
   return Response.json({image,provider:'aliyun'});
 }
 if(path==='/recognize')return Response.json({master_id:master,svg:'<svg/>',preview:image});
 return Response.json({file:'UEsDBA==',meshes:[],report:{blender:{all_manifold:true}}});
});
const aliPost=(path,p,headers={},id=user)=>aliGateway.fetch(req(path,'POST',headers,id,p),env);
const aliInput={model:'qwen-image-3.0-pro',region:'cn-beijing',workspace:'ws-123',image,quality:'high',instructions:'保留文字'};
const key={'X-DashScope-Key':'mock-ali-key'};
assert.equal((await aliPost('/ai/aliyun/check',aliInput)).status,400);
assert.equal((await aliPost('/ai/aliyun/check',aliInput,{'X-OpenAI-Key':'wrong'})).status,400);
assert.equal((await aliPost('/ai/aliyun/check',aliInput,{...key,'X-OpenAI-Key':'wrong'})).status,400);
assert.equal((await aliPost('/ai/redesign',aliInput,key)).status,400);
assert.equal(aliCalls.length,0);
assert.equal((await aliPost('/ai/aliyun/check',aliInput,key)).status,200);
assert.equal(aliCalls.at(-1).u,env.BLENDER_ORIGIN+'/ai/aliyun/check');
assert.equal(aliCalls.at(-1).opt.headers.get('X-DashScope-Key'),'mock-ali-key');
assert.equal(aliCalls.at(-1).opt.headers.get('Authorization'),'Bearer '+env.BLENDER_GATEWAY_TOKEN);
assert.equal(aliCalls.at(-1).opt.headers.get('X-OpenAI-Key'),null);
aliResponse='auth';assert.equal((await aliPost('/ai/aliyun/redesign',aliInput,key)).status,401);
aliResponse='bad';assert.equal((await aliPost('/ai/aliyun/redesign',aliInput,key)).status,502);
aliResponse='success';const ad=await(await aliPost('/ai/aliyun/redesign',aliInput,key)).json();
assert.match(ad.design_proof,/^[a-f0-9]{64}$/);assert.equal(ad.provider,'aliyun');
const aPayload={...payload,image:ad.image,design_proof:ad.design_proof};
assert.equal((await aliPost('/recognize',aPayload,{},'another-user')).status,400);
assert.equal((await aliPost('/recognize',aPayload,key)).status,400);
const ar=await(await aliPost('/recognize',aPayload)).json();assert.match(ar.master_proof,/^[a-f0-9]{64}$/);
assert.equal((await aliPost('/generate',{master_id:ar.master_id,master_proof:ar.master_proof,layers:6})).status,200);
assert(aliCalls.filter(x=>!x.path.startsWith('/ai/')).every(x=>!x.opt.headers.has('X-DashScope-Key')&&!x.opt.headers.has('X-OpenAI-Key')));
console.log('PASS: Alibaba proxy, provider key isolation, PNG gate, session proof and mock 3MF export');

const arkCalls=[];
let arkFail=false;
const ark=createGateway({},async(u,opt)=>{
 const route=new URL(u).pathname;arkCalls.push({route,headers:opt.headers});
 if(route==='/ai/volcengine/check')return Response.json({ok:true,provider:'volcengine'});
 if(route==='/ai/volcengine/redesign')return arkFail?Response.json({error:'分析未通过'},{status:502}):Response.json({image,provider:'volcengine'});
 if(route==='/recognize')return Response.json({master_id:master});
 return Response.json({file:'UEsDBA=='});
});
const arkPost=(route,payload={},extra={})=>ark.fetch(req(route,'POST',extra,user,payload),env);
const arkKey={'X-Ark-Key':'fake-ark'};
for(const [route,headers] of [['/ai/volcengine/check',{}],['/ai/volcengine/redesign',{'X-OpenAI-Key':'fake'}],['/ai/volcengine/redesign',{...arkKey,'X-DashScope-Key':'fake'}],['/ai/redesign',arkKey],['/generate',arkKey]]){
 const count=arkCalls.length; assert.equal((await arkPost(route,{},headers)).status,400);assert.equal(arkCalls.length,count);
}
assert.equal((await arkPost('/ai/volcengine/check',{},arkKey)).status,200);
arkFail=true;const failed=await arkPost('/ai/volcengine/redesign',{image},arkKey);
assert.equal(failed.status,502);assert.equal((await failed.json()).design_proof,undefined);
arkFail=false;const rebuilt=await(await arkPost('/ai/volcengine/redesign',{image},arkKey)).json();
assert.match(rebuilt.design_proof,/^[a-f0-9]{64}$/);
assert.equal(arkCalls.at(-1).headers.get('X-Ark-Key'),'fake-ark');
assert.equal(arkCalls.at(-1).headers.get('X-OpenAI-Key'),null);
const recognized=await(await arkPost('/recognize',{image:rebuilt.image,design_proof:rebuilt.design_proof,design_approved:true})).json();
assert.match(recognized.master_proof,/^[a-f0-9]{64}$/);
assert.equal((await arkPost('/generate',{master_id:recognized.master_id,master_proof:recognized.master_proof})).status,200);
assert.equal(arkCalls.at(-1).headers.get('X-Ark-Key'),null);
assert.equal(arkCalls.at(-2).headers.get('X-Ark-Key'),null);
console.log('PASS: Ark provider arkKey isolation, failed analysis cannot approve, signed design, original geometry chain');
