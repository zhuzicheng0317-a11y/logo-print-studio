import assert from 'node:assert/strict';
import {createGateway} from './gateway.mjs';
const calls=[], env={BLENDER_ORIGIN:'https://cloud.example.org',BLENDER_GATEWAY_TOKEN:'mock-token-not-a-secret-123'};
const gateway=createGateway({'/':{body:'test',type:'text/html'}},async (url,options)=>{
 calls.push({url,options});return Response.json({version:'11.0-online',blender_required:true,blender_available:true,token_required:true});
});
const site='https://site.example.org', user='visitor-A', session='a6d92c94-0238-4aa7-b6bb-21899b283f77';
const req=(p,method='GET',extra={},id=user)=>new Request(site+p,{method,headers:{'oai-authenticated-user-id':id,'Origin':site,'Content-Type':'application/json','X-Studio-Session':session,...extra},...(method==='POST'?{body:'{}'}:{})});
assert.equal((await gateway.fetch(req('/api/config'),{})).status,503);
assert.equal((await gateway.fetch(new Request(site+'/'),env)).status,401);
assert.equal((await gateway.fetch(req('/api/config'),env)).status,200);
const config=await (await gateway.fetch(req('/api/config'),env)).json();assert.equal(config.token_required,false);
assert.equal((await gateway.fetch(req('/ai/check','POST',{'Origin':'https://evil.test','X-OpenAI-Key':'fake'}),env)).status,403);
assert.equal((await gateway.fetch(req('/generate','POST',{'X-OpenAI-Key':'fake'}),env)).status,400);
await gateway.fetch(req('/ai/check','POST',{'X-OpenAI-Key':'fake-A'}),env);
const first=calls.at(-1);assert.equal(first.url,env.BLENDER_ORIGIN+'/ai/check');assert.equal(first.options.headers.get('X-OpenAI-Key'),'fake-A');assert.equal(first.options.headers.get('Authorization'),'Bearer '+env.BLENDER_GATEWAY_TOKEN);assert.notEqual(first.options.headers.get('X-Studio-Session'),session);
await gateway.fetch(req('/generate','POST',{},'visitor-B'),env);
assert.equal(calls.at(-1).options.headers.get('X-OpenAI-Key'),null);assert.notEqual(calls.at(-1).options.headers.get('X-Studio-Session'),first.options.headers.get('X-Studio-Session'));assert.equal((await gateway.fetch(req('/other'),env)).status,404);
console.log('PASS: unconfigured, auth, config, origin, API key scope, visitor isolation, endpoint allowlist');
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
 const response=await compiled.fetch(req(path),env);
 console.log(path,response.status,response.headers.get('content-type'));
 assert.equal(response.status,200);
}
console.log('PASS: login query, auth with query, fixed upstream URL, POST query rejection, unknown route, compiled assets');
