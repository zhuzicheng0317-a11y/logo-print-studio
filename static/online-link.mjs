import {SITE_ORIGIN} from './site-config.mjs';
import {PROTOCOL, validChannel, validateProject, validResult} from './project-contract.mjs';
import {importProject, applicationReady} from './app.js';

const channel = new URLSearchParams(location.hash.slice(1)).get('from-studio');
const parent = window.opener;
if (validChannel(channel) && parent && ['127.0.0.1','localhost'].includes(location.hostname)) {
  history.replaceState(null,'',location.pathname+location.search);
  let accepted = false, disconnected = false, projectId = null;
  const send = (type, data) => {
    if (disconnected || parent.closed) return;
    parent.postMessage({protocol:PROTOCOL, channel, type, ...data},SITE_ORIGIN);
  };
  window.addEventListener('message',async e => {
    const m=e.data;
    if (e.origin!==SITE_ORIGIN || e.source!==parent || m?.protocol!==PROTOCOL || m.channel!==channel || disconnected) return;
    if (m.type==='disconnect') {disconnected=true; return;}
    if (m.type!=='project' || accepted) return;
    accepted=true;
    try {
      const p=validateProject(m.project);
      await importProject(p);
      projectId=p.projectId;
      send('loaded',{projectId});
    } catch (_) {
      send('failed',{message:'本机未能导入制作单，请使用手动导入。'});
    }
  });
  window.addEventListener('logo-exported',e=>{
    if (projectId && validResult(e.detail,projectId)) send('result',{result:e.detail});
  });
  applicationReady.then(()=>send('ready',{}));
}
