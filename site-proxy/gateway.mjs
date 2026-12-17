// Fixed destinations, authenticated visitor isolation and no persisted credentials.
const API_POST = new Set(['/ai/check','/ai/redesign','/recognize','/generate','/search']);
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
export function createGateway(assets, upstreamFetch=fetch) {
  return {async fetch(req,env={}) {
    const url=new URL(req.url), path=url.pathname, method=req.method, user=req.headers.get('oai-authenticated-user-id');
    if (!user) return json(401,{error:'请使用获授权的 ChatGPT 账号登录。'});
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
    let body;
    if (method==='POST') {
      if (req.headers.get('Origin')!==url.origin || req.headers.get('Sec-Fetch-Site')==='cross-site') return json(403,{error:'跨站请求已拒绝。'});
      if (!/^application\/json(?:;|$)/i.test(req.headers.get('Content-Type')||'')) return json(415,{error:'只接受 JSON 请求。'});
      const session=req.headers.get('X-Studio-Session')||'';
      if (!/^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i.test(session)) return json(400,{error:'会话无效，请刷新页面。'});
      const incomingKey=req.headers.get('X-OpenAI-Key');
      if (incomingKey && !path.startsWith('/ai/')) return json(400,{error:'建模请求不需要 API Key。'});
      if (Number(req.headers.get('Content-Length'))>MAX_REQUEST) return json(413,{error:'文件过大。'});
      body=await req.arrayBuffer();
      if (!body.byteLength || body.byteLength>MAX_REQUEST) return json(413,{error:'文件过大或为空。'});
      headers.set('Origin',origin);headers.set('Content-Type','application/json');
      headers.set('X-Studio-Session',await scopedSession(user,session));
      if (incomingKey) headers.set('X-OpenAI-Key',incomingKey);
    }
    try {
      const res=await upstreamFetch(origin+path,{method,headers,body,redirect:'manual'});
      if (res.status>=300&&res.status<400) return json(502,{error:'后端异常重定向，已拒绝转发。'});
      if (!(res.headers.get('Content-Type')||'').startsWith('application/json')) return json(502,{error:'云端服务响应格式错误。'});
      if(path==='/api/config'&&res.ok) {
        const config=await res.json();
        if(config.version!=='11.0-online'||config.blender_required!==true) return json(503,{error:'云端版本或 Blender 配置不匹配。'});
        // Gateway owns the real service token; colleagues need only their own image key.
        return json(200,{...config,token_required:false,mode:'chatgpt-team'});
      }
      return new Response(res.body,{status:res.status,headers:{...SEC,'Content-Type':'application/json; charset=utf-8'}});
    } catch {return json(502,{error:'无法连接云端建模服务，请联系管理员。',code:'backend_unavailable'});}
  }};
}
