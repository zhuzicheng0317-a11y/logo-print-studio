import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {createGateway} from './gateway.mjs';
const html=readFileSync(new URL('assets/index.html',import.meta.url),'utf8');
const elements={};
function elt() {return {value:'',checked:false,hidden:false,disabled:false,dataset:{},handlers:{},files:[],classList:{toggle(){}},addEventListener(type,fn){this.handlers[type]=fn},setAttribute(){},removeAttribute(){},replaceChildren(){},append(){},focus(){},getContext(){return null}};}
for(const [,id] of html.matchAll(/id="([^"]+)"/g)) elements[id]=elt();
for(const id of ['width','colors','layers','fillWhite','model','quality','provider','aliRegion','aliWorkspace'])elements[id].value=({width:'30.83',colors:'3',layers:'6',fillWhite:'auto',model:'gpt-image-2',quality:'high',provider:'openai',aliRegion:'cn-beijing',aliWorkspace:''})[id];
elements.remove.checked=true;
const controls=attr=>[...html.matchAll(/<[^>]+>/g)].map(x=>x[0]).filter(tag=>tag.includes(attr)).map(tag=>tag.match(/id="([^"]+)"/)?.[1]).filter(Boolean).map(id=>elements[id]);
globalThis.document={getElementById:id=>{assert(elements[id],'missing DOM '+id);return elements[id]},querySelectorAll:selector=>controls(selector.slice(1,-1)),createElement:elt,body:elt()};
globalThis.window={addEventListener(){},dispatchEvent(){}};
globalThis.location=new URL('https://site.example.org/');
globalThis.Image=class{constructor(){this.naturalWidth=32;this.naturalHeight=32;}set src(x){queueMicrotask(()=>this.onload?.())}};
const original='data:image/png;base64,AAAA', design='data:image/png;base64,BBBB';
const env={BLENDER_ORIGIN:'https://cloud.example.org',BLENDER_GATEWAY_TOKEN:'mock-token-not-a-secret-123'};
let aiFail=true, calls=[], flatClass='ai_recommended';
const gateway=createGateway({},async(url,opt)=>{
 const route=new URL(url).pathname; const payload=opt.body?JSON.parse(typeof opt.body==='string'?opt.body:new TextDecoder().decode(opt.body)):{};
 calls.push({route,payload,hasKey:['X-OpenAI-Key','X-DashScope-Key','X-Ark-Key'].some(h=>opt.headers.has(h)),arkKey:opt.headers.has('X-Ark-Key')});
 if(route==='/api/config')return Response.json({version:'11.0-online',release:'11.8',backing_mode:'symmetric_solid_outer_envelope',flat_assessment:true,blender_required:true,blender_available:true,providers:['openai','aliyun','volcengine']});
 if(route==='/assess-flat')return Response.json({assessment_version:'flat-v1',classification:flatClass,reasons:['测试']});
 if(route==='/ai/redesign')return aiFail?Response.json({error:'模拟生图失败'},{status:429}):Response.json({image:design,model:'test'});
 if(route==='/ai/aliyun/check')return Response.json({ok:true,provider:'aliyun'});
 if(route==='/ai/aliyun/redesign')return Response.json({image:design,provider:'aliyun'});
 if(route==='/ai/volcengine/check')return Response.json({ok:true,provider:'volcengine'});
 if(route==='/ai/volcengine/redesign')return Response.json({image:design,provider:'volcengine',vision_model:'doubao-seed-2-1-pro-260915'});
 if(route==='/recognize')return Response.json({master_id:'mock-master',svg:'<svg/>',preview:design,report:{}});
 if(route==='/generate')return Response.json({file:'UEsDBA==',meshes:[],width:30.83,height:20,report:{blender:{all_manifold:true},backing_reinforcement:{mode:'symmetric_solid_outer_envelope',applied:true,backing_holes:0,backing_width_mm:33,backing_height_mm:22}}});
 throw Error('unexpected '+route)

});
globalThis.fetch=(path,options={})=>{const headers=new Headers(options.headers);headers.set('oai-authenticated-user-id','ui-test');headers.set('Origin',location.origin);return gateway.fetch(new Request(new URL(path,location),{...options,headers}),env)};
const app=await import('./assets/static/app.js');await app.applicationReady;
await app.importProject({format:'logo-print-project-v1',projectId:'a'.repeat(64),name:'test.png',image:original,settings:{width:30.83,colors:3,layers:6,remove:true,fill_white:'auto'}});
assert(elements.go.disabled);assert(elements.redesign.disabled);
elements.apiKey.value='fake-key';elements.apiKey.handlers.input();assert(!elements.redesign.disabled);
await elements.redesign.handlers.click();assert(elements.go.disabled);assert.equal(calls.at(-1).route,'/ai/redesign');
aiFail=false;await elements.redesign.handlers.click();assert(!elements.design.hidden);assert(elements.go.disabled);assert(!elements.designSave.disabled);
elements.approved.checked=true;elements.approved.handlers.change();assert(!elements.go.disabled);
elements.clearKey.handlers.click();assert(!elements.go.disabled); // no extra paid API calls for geometry
await elements.go.handlers.click();assert(!elements.save.disabled);assert(!elements.previewSave.disabled);
assert.equal(calls.at(-2).route,'/recognize');assert.equal(calls.at(-2).payload.image,design);assert.equal(calls.at(-2).hasKey,false);
assert.equal(calls.at(-1).route,'/generate');assert.equal(calls.at(-1).hasKey,false);
elements.width.value='40';elements.width.handlers.input();assert(elements.save.disabled);assert(!elements.go.disabled);
await elements.go.handlers.click();assert(!elements.save.disabled);
elements.apiKey.value='fake-key';elements.apiKey.handlers.input();await elements.redesign.handlers.click();assert(elements.go.disabled);assert(elements.save.disabled);assert(!elements.approved.checked);
console.log('PASS: UI original-only disabled, failure blocks, GPT review required, model and downloads enabled after success, parameter reset, new AI design invalidates old model, key not used for geometry');

elements.provider.value='aliyun';elements.provider.handlers.change();
assert.equal(elements.apiKey.value,'');assert.equal(elements.aliSettings.hidden,false);assert.equal(elements.model.value,'qwen-image-3.0-pro');assert(elements.redesign.disabled);
elements.apiKey.value='fake-ali';elements.apiKey.handlers.input();
await elements.checkKey.handlers.click();assert.equal(calls.at(-1).route,'/ai/aliyun/check');
await elements.redesign.handlers.click();assert.equal(calls.at(-1).route,'/ai/aliyun/redesign');assert(elements.go.disabled);
elements.approved.checked=true;elements.approved.handlers.change();assert(!elements.go.disabled);
elements.clearKey.handlers.click();await elements.go.handlers.click();assert(!elements.save.disabled);assert.equal(calls.at(-1).route,'/generate');assert(!calls.at(-1).hasKey);
elements.apiKey.value='fake-ali-2';elements.provider.value='openai';elements.provider.handlers.change();
assert.equal(elements.apiKey.value,'');assert(elements.aliSettings.hidden);assert.equal(elements.model.value,'gpt-image-2');
console.log('PASS: Alibaba provider switch, clear cross-provider key, check, design review, mock 3MF generation, switch back');

elements.apiKey.value='fake-old';elements.provider.value='volcengine';elements.provider.handlers.change();
assert.equal(elements.apiKey.value,'');assert.equal(elements.arkSettings.hidden,false);assert.equal(elements.aliSettings.hidden,true);
assert.equal(elements.model.value,'doubao-seedream-5-5-261028');assert(elements.quality.disabled);
elements.apiKey.value='fake-ark';elements.apiKey.handlers.input();await elements.checkKey.handlers.click();
assert.equal(calls.at(-1).route,'/ai/volcengine/check');assert(calls.at(-1).arkKey);
await elements.redesign.handlers.click();assert.equal(calls.at(-1).route,'/ai/volcengine/redesign');assert(calls.at(-1).arkKey);assert(elements.go.disabled);
elements.approved.checked=true;elements.approved.handlers.change();elements.clearKey.handlers.click();await elements.go.handlers.click();
assert(!elements.save.disabled);assert.equal(calls.at(-1).route,'/generate');assert(!calls.at(-1).hasKey);assert(!calls.at(-2).hasKey);
elements.provider.value='openai';elements.provider.handlers.change();assert(elements.arkSettings.hidden);assert(!elements.quality.disabled);
console.log('PASS: Ark UI selects fixed dual models, clears previous key, check and redesign use Ark header, review before mock 3MF, no key for geometry');

// import flat original, explicitly approve, generate without any provider key.
flatClass='flat';
await app.importProject({format:'logo-print-project-v1',projectId:'b'.repeat(64),name:'flat.png',image:original,settings:{width:30.83,colors:1,layers:6,remove:true,fill_white:'auto'}});
assert(elements.go.disabled);assert.match(elements.flatResult.textContent,/无需 API Key/);
elements.approved.checked=true;elements.approved.handlers.change();assert(!elements.go.disabled);
const start=calls.length;await elements.go.handlers.click();assert(!elements.save.disabled);
assert.equal(calls[start].route,'/recognize');assert.equal(calls[start].payload.image,original);
assert(calls.slice(start).every(c=>!c.hasKey&&!c.route.startsWith('/ai/')));
assert.match(elements.status.textContent,/左右对称实心白板/);
assert.match(elements.modelMeta.textContent,/白板 33.00 × 22.00 mm/);
console.log('PASS: direct original: user confirmation, no paid provider, unchanged original bytes, 3MF');
