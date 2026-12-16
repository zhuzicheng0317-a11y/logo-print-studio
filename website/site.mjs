import {FORMAT,PROTOCOL,MAX_IMAGE,randomChannel,validateProject,validResult} from './static/project-contract.mjs';
const $=id=>document.getElementById(id);
let img=null,name='',active=null,readRevision=0,urls=[];
const status=s=>$('status').textContent=s;
function clearResults(){
  for(const u of urls)URL.revokeObjectURL(u);urls=[];
  $('preview').hidden=true;$('preview').removeAttribute('src');$('emptyPreview').hidden=false;
  for(const id of ['model','svg','png']){const el=$(id);el.removeAttribute('href');el.classList.add('disabled');el.setAttribute('aria-disabled','true');}
}
function reset(){
  if(active){try{active.popup.postMessage({protocol:PROTOCOL,channel:active.channel,type:'disconnect'},active.origin)}catch(_){}clearTimeout(active.timer);}
  active=null;clearResults();
}
function enable(on){$('send').disabled=!on;$('saveProject').disabled=!on;}
$('file').addEventListener('change',async()=>{
  reset();img=null;enable(false);const revision=++readRevision;
  $('original').hidden=true;$('emptyOriginal').hidden=false;
  const f=$('file').files[0];if(!f){$('filename').textContent='尚未选择图片';return;}
  try{
    if(!['image/png','image/jpeg','image/webp'].includes(f.type)||!f.size||f.size>MAX_IMAGE)throw Error('请选择 12 MB 内的 PNG、JPG 或 WebP。');
    const data=await new Promise((ok,no)=>{const reader=new FileReader();reader.onload=()=>ok(reader.result);reader.onerror=no;reader.readAsDataURL(f);});
    if(revision!==readRevision)return;
    const test=new Image();test.src=data;await test.decode();
    if(revision!==readRevision)return;
    if(test.naturalWidth*test.naturalHeight>20_000_000||Math.max(test.naturalWidth,test.naturalHeight)>8192)throw Error('图片尺寸过大。');
    img=data;name=f.name.replace(/[\x00-\x1f/\\]/g,'_').slice(0,180);
    $('original').src=img;$('original').hidden=false;$('emptyOriginal').hidden=true;$('filename').textContent=name;
    enable(true);status('图片已准备好。请确认设置并发送到本机。');
  }catch(e){if(revision===readRevision)status(e.message||'图片读取失败。');}
});
for(const id of ['width','colors','layers','fill','remove','port'])$(id).addEventListener('input',()=>{reset();if(img)status('设置已更新，请重新发送制作单。');});
function project(){
  return validateProject({format:FORMAT,projectId:randomChannel(),name,image:img,settings:{width:Number($('width').value),colors:Number($('colors').value),layers:Number($('layers').value),remove:$('remove').checked,fill_white:$('fill').value}});
}
$('saveProject').onclick=()=>{
  try{const p=project(),url=URL.createObjectURL(new Blob([JSON.stringify(p)],{type:'application/json'})),a=document.createElement('a');a.href=url;a.download='logo-print-project.json';a.click();setTimeout(()=>URL.revokeObjectURL(url),1000);status('制作单已下载，请在本机网页导入。');}catch(e){status(e.message);}
};
$('send').onclick=()=>{
  try{
    const p=project(),port=Number($('port').value);
    if(!Number.isInteger(port)||port<1024||port>65535)throw Error('请输入正确的本机端口。');
    reset();const channel=randomChannel(),origin='http://127.0.0.1:'+port;
    const popup=window.open(origin+'/#from-studio='+channel,'_blank');
    if(!popup)throw Error('浏览器拦截了弹窗。请允许弹窗，或下载制作单手动导入。');
    active={popup,origin,channel,p,sent:false,loaded:false};
    status('等待本机工作站连接，请保持本页面打开。');
    const current=active;current.timer=setTimeout(()=>{if(active===current&&!current.loaded)status('暂未收到连接确认。请确认本机程序已启动，或下载制作单手动导入。');},18000);
  }catch(e){status(e.message||'无法连接本机。');}
};
window.addEventListener('message',e=>{
  const a=active,m=e.data;
  if(!a||e.source!==a.popup||e.origin!==a.origin||m?.protocol!==PROTOCOL||m.channel!==a.channel)return;
  if(m.type==='ready'&&!a.sent){a.sent=true;a.popup.postMessage({protocol:PROTOCOL,channel:a.channel,type:'project',project:a.p},a.origin);status('制作单已发送，等待本机载入。');}
  if(m.type==='loaded'&&a.sent&&m.projectId===a.p.projectId){a.loaded=true;clearTimeout(a.timer);status('本机已载入。请在本机确认设计、生成 3MF，然后回到此页。');}
  if(m.type==='failed'){clearTimeout(a.timer);status('本机未能导入。请使用手动制作单。');}
  if(m.type==='result'&&a.loaded&&validResult(m.result,a.p.projectId)){
    clearResults();const r=m.result;
    const base=a.p.name.replace(/\.[^.]*$/,'').replace(/[<>:"|?*]/g,'_')||'logo';
    for(const [id,blob,ext] of [['model',r.model,'3mf'],['svg',r.svg,'svg'],['png',r.preview,'png']]){
      const u=URL.createObjectURL(blob);urls.push(u);const el=$(id);el.href=u;el.download=base+'.'+ext;el.classList.remove('disabled');el.setAttribute('aria-disabled','false');
      if(id==='png'){$('preview').src=u;$('preview').hidden=false;$('emptyPreview').hidden=true;}
    }
    status('本机 3MF 与统一矢量预览已回传，可以下载。');
  }
});
window.addEventListener('pagehide',reset);
