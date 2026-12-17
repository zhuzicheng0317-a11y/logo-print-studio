import assert from 'node:assert/strict';
import {createGateway} from './gateway.mjs';
const calls=[], env={BLENDER_ORIGIN:'https://cloud.example.org',BLENDER_GATEWAY_TOKEN:'mock-token-not-a-secret-123'};
const image='data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAAAEAAAAB';
const master='mock-master';
let failImage=false;
const gateway=createGateway({'/':{body:'test',type:'text/html'}},async (url,options)=>{
 calls.push({url,options});
 const path=new URL(url).pathname;
 if(path==='/ai/redesign')return failImage?Response.json({error:'模拟生图失败'},{status:429}):Response.json({image,model:'mock-image'});
 if(path==='/recognize')return Response.json({master_id:master,svg:'<svg/>',preview:image});
 if(path==='/generate')return Response.json({file:'UEsDBA==',meshes:[],report:{blender:{all_manifold:true}}});
 return Response.json({version:'11.0-online',blender_required:true,blender_available:true,token_required:true});
});
const site='https://site.example.org', user='visitor-A', session='a6d92c94-0238-4aa7-b6bb-21899b283f77';
const req=(p,method='GET',extra={},id=user,payload={})=>new Request(site+p,{method,headers:{'oai-authenticated-user-id':id,'Origin':site,'Content-Type':'application/json','X-Studio-Session':session,...extra},...(method==='POST'?{body:JSON.stringify(payload)}:{})});
const post=(p,payload={},extra={},id=user)=>gateway.fetch(req(p,'POST',extra,id,payload),env);
assert.equal((await gateway.fetch(req('/api/config'),{})).status,503);
assert.equal((await gateway.fetch(new Request(site+'/'),env)).status,401);
const config=await (await gateway.fetch(req('/api/config'),env)).json();
assert.equal(config.token_required,false);assert.equal(config.design_mode,'gpt-image-only');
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
console.log('PASS: GPT-only route, failed-image block, original-image block, tamper/cross-user/cross-session block, authorized geometry and 3MF, secret scope');
const before = calls.length;
assert.equal((await gateway.fetch(req('/?sites_gate_view_id=test&source=chatgpt'),env)).status,200);
assert.equal(calls.length,before);
assert.equal((await gateway.fetch(new Request(site+'/?sites_gate_view_id=test'),env)).status,401);
assert.equal((await gateway.fetch(req('/api/config?utm_source=chatgpt'),env)).status,200);
assert.equal(calls.at(-1).url,env.BLENDER_ORIGIN+'/api/config');
assert.equal((await gateway.fetch(req('/generate?x=1','POST'),env)).status,400);
assert.equal((await gateway.fetch(req('/other?x=1'),env)).status,404);
const compiled = (await import('./index.mjs')).default;
for(const path of ['/', '/?sites_gate_view_id=test','/static/styles.css?source=test','/static/app.js?v=11']){
 const response=await compiled.fetch(req(path),env);assert.equal(response.status,200);
 if(path==='/'){const html=await response.text();assert.match(html,/GPT Image 专版/);for(const id of ['recognize','search9','asset9','toggleSource','svgSave','manualFallback'])assert(!html.includes('id="'+id+'"'));}
}
assert.equal((await compiled.fetch(req('/gpt-manual'),env)).status,404);
console.log('PASS: login query, authenticated static assets, legacy route removed');
