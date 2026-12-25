// Fixed destinations, visitor/session isolation and no persisted credentials.
const API_POST = new Set(['/ai/check','/ai/redesign','/ai/aliyun/check','/ai/aliyun/redesign','/ai/volcengine/check','/ai/volcengine/redesign','/recognize','/generate','/assess-flat']);
const API_GET = new Set(['/api/config','/health']);
const MAX_REQUEST = 20_000_000;
const SEC = {'Cache-Control':'no-store','Pragma':'no-cache','X-Content-Type-Options':'nosniff','Referrer-Policy':'no-referrer','X-Frame-Options':'DENY','Content-Security-Policy':"default-src 'self'; script-src 'self'; style-src 'self'; img-src 'self' data: blob:; connect-src 'self'; object-src 'none'; base-uri 'none'; frame-ancestors 'none'; form-action 'self'"};
function json(status, data) {return new Response(JSON.stringify(data),{status,headers:{...SEC,'Content-Type':'application/json; charset=utf-8'}})}
function target(env) {
  if (!env.BLENDER_ORIGIN || typeof env.BLENDER_GATEWAY_TOKEN!=='string' || env.BLENDER_GATEWAY_TOKEN.length<16) return null;
  try {
    const url=new URL(env.BLENDER_ORIGIN);
    return url.protocol==='https:' && url.pathname==='/' && !url.search && !url.hash && !url.username && !url.password ? url.origin:null;
  } catch {return null}
}
async function scopedSession(user, session) {
  const digest=new Uint8Array(await crypto.subtle.digest('SHA-256',new TextEncoder().encode(JSON.stringify([user,session])))).slice(0,16);
  digest[6]=(digest[6]&15)|64;digest[8]=(digest[8]&63)|128;
  const hex=[...digest].map(x=>x.toString(16).padStart(2,'0')).join('');
  return hex.slice(0,8)+'-'+hex.slice(8,12)+'-'+hex.slice(12,16)+'-'+hex.slice(16,20)+'-'+hex.slice(20);
}
// Attest AI results or original images verified by the server flatness assessment.
const encoder = new TextEncoder();
const toHex = bytes => [...new Uint8Array(bytes)].map(x=>x.toString(16).padStart(2,'0')).join('');
async function proofInput(scope,kind,value) {
  const digest=toHex(await crypto.subtle.digest('SHA-256',encoder.encode(value)));
  return encoder.encode(JSON.stringify(['logo-gpt-only-v1',scope,kind,digest]));
}
async function proofKey(env) {
  return crypto.subtle.importKey('raw',encoder.encode(env.BLENDER_GATEWAY_TOKEN),{name:'HMAC',hash:'SHA-256'},false,['sign','verify']);
}
async function signProof(env,scope,kind,value) {
  return toHex(await crypto.subtle.sign('HMAC',await proofKey(env),await proofInput(scope,kind,value)));
}
async function verifyProof(env,scope,kind,value,proof) {
  if (typeof value!=='string'||!value||typeof proof!=='string'||!/^[a-f0-9]{64}$/.test(proof)) return false;
  const bytes=Uint8Array.from(proof.match(/../g),x=>parseInt(x,16));
  return crypto.subtle.verify('HMAC',await proofKey(env),bytes,await proofInput(scope,kind,value));
}
export function createGateway(assets, upstreamFetch=fetch) {
  return {async fetch(req,env={}) {
    const url=new URL(req.url), path=url.pathname, method=req.method, identity=req.headers.get('oai-authenticated-user-id');
    // Anonymous pages use a fresh browser-generated session UUID; signed-in visitors remain separately scoped.
    const user=identity ? 'authenticated:'+identity : 'anonymous';
    if (method==='GET' && Object.hasOwn(assets,path)) {
      const asset=assets[path];return new Response(asset.body,{headers:{...SEC,'Content-Type':asset.type}});
    }
    if (!(method==='GET'&&API_GET.has(path)) && !(method==='POST'&&API_POST.has(path))) return json(404,{error:'未知接口。'});
    // Platform login/tracking parameters on GET are harmless; never forward them upstream.
    if (method==='POST' && url.search) return json(400,{error:'请求参数无效。'});
    const origin=target(env);
    if (!origin) return json(503,{error:'云端 Blender 后端尚未接通。',code:'backend_unconfigured'});
    if (origin===url.origin) return json(503,{error:'后端配置无效。'});
    const headers=new Headers({'Authorization':'Bearer '+env.BLENDER_GATEWAY_TOKEN,'Accept':'application/json'});
    let body, scope;
    if (method==='POST') {
      if (req.headers.get('Origin')!==url.origin || req.headers.get('Sec-Fetch-Site')==='cross-site') return json(403,{error:'跨站请求已拒绝。'});
      if (!/^application\/json(?:;|$)/i.test(req.headers.get('Content-Type')||'')) return json(415,{error:'只接受 JSON 请求。'});
      const session=req.headers.get('X-Studio-Session')||'';
      if (!/^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i.test(session)) return json(400,{error:'会话无效，请刷新页面。'});
      const keyNames=['X-OpenAI-Key','X-DashScope-Key','X-Ark-Key'];
      const isAI=path.startsWith('/ai/');
      const selectedKey=path.startsWith('/ai/volcengine/')?'X-Ark-Key':path.startsWith('/ai/aliyun/')?'X-DashScope-Key':'X-OpenAI-Key';
      if (keyNames.some(h=>req.headers.has(h)&&(!isAI||h!==selectedKey))) return json(400,{error:'API Key 与所选服务不匹配，或建模请求不需要 Key。'});
      if (isAI && !req.headers.get(selectedKey)?.trim()) return json(400,{error:'请输入所选供应商的个人 API Key。',code:'personal_api_key_required'});
      if (Number(req.headers.get('Content-Length'))>MAX_REQUEST) return json(413,{error:'文件过大。'});
      body=await req.arrayBuffer();
      if (!body.byteLength || body.byteLength>MAX_REQUEST) return json(413,{error:'文件过大或为空。'});
      headers.set('Origin',origin);headers.set('Content-Type','application/json');
      scope=await scopedSession(user,session);
      headers.set('X-Studio-Session',scope);
      if(isAI)headers.set(selectedKey,req.headers.get(selectedKey).trim());
      // Reject legacy/original-image paths, including calls made outside the UI.
      if (path==='/recognize'||path==='/generate') {
        let payload;
        try {payload=JSON.parse(new TextDecoder().decode(body));} catch {return json(400,{error:'请求格式无效。'});}
        if (!payload||typeof payload!=='object'||Array.isArray(payload)) return json(400,{error:'请求格式无效。'});
        if (path==='/recognize') {
          if (payload.design_approved!==true||payload.asset_id||
              !await verifyProof(env,scope,'design',payload.image,payload.design_proof))
            return json(400,{error:'请先自动判断原图或生成并确认 AI 平面设计。',code:'gpt_design_required'});
          delete payload.design_proof;
          delete payload.asset_id;
        } else {
          if (!await verifyProof(env,scope,'master',payload.master_id,payload.master_proof))
            return json(400,{error:'请先使用本次已确认的平面设计建立建模几何。',code:'gpt_master_required'});
          delete payload.master_proof;
        }
        body=JSON.stringify(payload);
      }
    }
    let assessedImage;
    if(path==='/assess-flat') {
      let payload;
      try {payload=JSON.parse(new TextDecoder().decode(body));} catch {return json(400,{error:'请求格式无效。'});}
      if(!payload||Object.keys(payload).length!==1||typeof payload.image!=='string'||!payload.image.startsWith('data:image/'))
        return json(400,{error:'请选择原始图片。'});
      assessedImage=payload.image;
    }
    try {
      const res=await upstreamFetch(origin+path,{method,headers,body,redirect:'manual'});
      if (res.status>=300&&res.status<400) return json(502,{error:'后端异常重定向，已拒绝转发。'});
      if (!(res.headers.get('Content-Type')||'').startsWith('application/json')) return json(502,{error:'云端服务响应格式错误。'});
      if(path==='/api/config'&&res.ok) {
        const config=await res.json();
        if(config.version!=='11.0-online'||config.blender_required!==true) return json(503,{error:'云端版本或 Blender 配置不匹配。'});
        // Gateway owns the real service token; colleagues need only their own image key.
        return json(200,{...config,token_required:false,mode:'public-byok',design_mode:config.flat_assessment===true?'auto-flat-or-ai':'ai-image-only',providers:config.providers||['openai']});
      }
      if(path==='/assess-flat'&&res.ok) {
        const result=await res.json();
        if(!['flat','uncertain','ai_recommended'].includes(result.classification)||result.assessment_version!=='flat-v1')
          return json(502,{error:'自动判断接口响应无效。'});
        // Never accept a client verdict or sign an uncertain/complex result.
        const {design_proof:ignored,...safe}=result;
        return json(200,{...safe,...(result.classification==='flat'?{design_proof:await signProof(env,scope,'design',assessedImage)}:{})});
      }
      if((path==='/ai/redesign'||path==='/ai/aliyun/redesign'||path==='/ai/volcengine/redesign')&&res.ok) {
        const result=await res.json();
        if (typeof result.image!=='string'||!result.image.startsWith('data:image/png;base64,')||result.image.length>MAX_REQUEST-4096)
          return json(502,{error:'生图服务未返回可用于建模的图片。'});
        return json(200,{...result,design_proof:await signProof(env,scope,'design',result.image)});
      }
      if(path==='/recognize'&&res.ok) {
        const result=await res.json();
        if (typeof result.master_id!=='string'||!result.master_id)
          return json(502,{error:'云端服务未返回完整建模几何。'});
        return json(200,{...result,master_proof:await signProof(env,scope,'master',result.master_id)});
      }
      return new Response(res.body,{status:res.status,headers:{...SEC,'Content-Type':'application/json; charset=utf-8'}});
    } catch {return json(502,{error:'无法连接云端建模服务，请联系管理员。',code:'backend_unavailable'});}
  }};
}
