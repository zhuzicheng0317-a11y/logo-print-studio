import {ModelViewer} from './viewer.js';
import {validateProject, readProject} from './project-contract.mjs';

const $ = id => document.getElementById(id);
const MAX_FILE_BYTES = 12 * 1024 * 1024;
const imageTypes = new Set(['image/png', 'image/jpeg', 'image/webp']);
const secureKeyTransport = location.protocol === 'https:' || ['localhost', '127.0.0.1', '[::1]'].includes(location.hostname);

function newSessionId() {
  if (crypto.randomUUID) return crypto.randomUUID();
  const bytes = crypto.getRandomValues(new Uint8Array(16));
  bytes[6] = (bytes[6] & 15) | 64;
  bytes[8] = (bytes[8] & 63) | 128;
  const hex = [...bytes].map(value => value.toString(16).padStart(2, '0')).join('');
  return `${hex.slice(0, 8)}-${hex.slice(8, 12)}-${hex.slice(12, 16)}-${hex.slice(16, 20)}-${hex.slice(20)}`;
}

// Keys and session IDs are intentionally never written to browser storage.
const sessionId = newSessionId();
const ALI_MODELS=[{id:'qwen-image-3.0-pro',label:'千问图像 3.0 Pro（推荐）'},{id:'qwen-image-3.0',label:'千问图像 3.0'},{id:'qwen-image-2.1-pro',label:'千问图像 2.1 Pro'},{id:'qwen-image-2.1-turbo',label:'千问图像 2.1 Turbo'}];
let openAIModels=[{id:'gpt-image-2',label:'GPT Image 2'}], openAIDefault='gpt-image-2';
const isAli=()=> $('provider').value==='aliyun';
const isArk=()=> $('provider').value==='volcengine';
const ARK_MODEL={id:'doubao-seedream-5-5-261028',label:'Doubao Seedream 5.5（+ Seed 2.1 Pro）'};
function selectModels(){
  const models=isArk()?[ARK_MODEL]:isAli()?ALI_MODELS:openAIModels;
  $('model').replaceChildren();
  for(const m of models){const opt=document.createElement('option');opt.value=m.id;opt.textContent=m.label||m.id;$('model').append(opt);}
  $('model').value=isArk()?ARK_MODEL.id:isAli()?ALI_MODELS[0].id:openAIDefault;
}
function providerSettings(){
  $('aliSettings').hidden=!isAli();
  $('arkSettings').hidden=!isArk();
  $('keyLabel').textContent=isArk()?'火山方舟 API Key':isAli()?'阿里云百炼 API Key':'OpenAI API Key';
  $('apiKey').placeholder=isArk()?'填写个人 Ark API Key':isAli()?'填写个人 DashScope API Key':'填写你自己的 OpenAI API Key';
  $('costNote').textContent=isArk()?'视觉分析与图像重建分别计费；Seedream 固定 2K 输出（实际宽高由模型决定）。':isAli()?'费用由该阿里云百炼账号承担；质量选项对应 2048 / 1536 / 1024 像素。':'AI 生图费用由此 Key 所属的 OpenAI 项目承担。';
  if(isArk()) $('quality').value='high';
  selectModels();
}
const state = {
  projectId: null,
  originalImage: null,
  originalName: 'logo',
  designImage: null,
  designProof: null,
  designKind: null,
  flatAssessmentReady: false,
  revision: 0,
  master: null,
  model: null,
  busy: false,
  tokenRequired: false,
  configReady: false,
  blenderReady: false,
  arkReady: false,
  keyChecked: false,
};

const viewer = new ModelViewer($('c'), message => {
  $('viewerEmpty').hidden = false;
  $('viewerEmpty').replaceChildren();
  const heading = document.createElement('strong');
  heading.textContent = message;
  $('viewerEmpty').append(heading);
});

function setStatus(message, kind = 'idle') {
  $('status').textContent = message;
  $('statusBox').dataset.state = kind;
  $('statusSpinner').hidden = kind !== 'running';
}

function canUseSource() {
  return !!(state.originalImage && state.designImage && state.designProof && $('approved').checked);
}

function hasAccessToken() {
  return state.configReady && (!state.tokenRequired || !!$('token').value.trim());
}

function updateControls() {
  for (const control of document.querySelectorAll('[data-lock]')) control.disabled = state.busy;
  if (!secureKeyTransport) $('apiKey').disabled = true;
  $('arkOption').disabled = !state.arkReady;
  if(isArk()) $('quality').disabled=true;
  if ($('forceFill').checked) $('fillWhite').disabled = true;
  const keyAvailable = !!$('apiKey').value.trim() && secureKeyTransport;
  const access = hasAccessToken() && (!isArk() || state.arkReady);
  $('checkKey').disabled = state.busy || !keyAvailable || !access;
  $('clearKey').disabled = !$('apiKey').value;
  $('showKey').disabled = !$('apiKey').value;
  $('redesign').disabled = state.busy || !keyAvailable || !state.originalImage || !access;
  $('assessFlat').disabled = state.busy || !state.originalImage || !hasAccessToken() || !state.flatAssessmentReady;
  $('go').disabled = state.busy || !canUseSource() || !hasAccessToken() || !state.blenderReady;
  $('approved').disabled = state.busy || !state.designImage;
  $('designSave').disabled = state.busy || !state.designImage;
  $('previewSave').disabled = state.busy || !state.master;
  $('save').disabled = state.busy || !state.model;
  $('keyBadge').textContent = keyAvailable ? (state.keyChecked ? '连接已检查' : '已填写') : '未填写';
  $('keyBadge').dataset.state = keyAvailable ? 'ready' : 'empty';
  document.body.setAttribute('aria-busy', String(state.busy));
}

function updateSource() {
  $('designSource').hidden = !state.designImage;
  $('designCard').classList.toggle('active', !!state.designImage);
  $('designReview').hidden = !state.designImage;
  if (!state.originalImage) {
    $('sourceBadge').textContent = '等待上传';
    $('sourceHint').textContent = '上传原图后自动判断是否已扁平化；仅复杂或不确定的 Logo 需要 AI 重建。';
  } else if (!state.designImage) {
    $('sourceBadge').textContent = '等待平面设计';
    $('sourceHint').textContent = '若自动判断未确认平面图，请填写个人 API Key 生成 AI 平面设计。';
  } else {
    const kind=state.designKind==='original'?'原图':'AI 设计';
    $('sourceBadge').textContent = $('approved').checked ? '已确认'+kind : kind+'待确认';
    $('sourceHint').textContent = $('approved').checked
      ? '已经确认设计，可以直接生成 3MF。'
      : '请对照原图检查文字、外形与关键色块；不满意可修改要求并重新生图。';
  }
  $('designTitle').textContent = state.designKind==='original'?'原图直用 · 无需生图':'AI 平面设计';
  $('designSave').textContent = state.designKind==='original'?'下载确认原图':'下载 AI 平面设计';
  updateControls();
}

function setImage(id, source) {
  const element = $(id);
  element.hidden = !source;
  if (source) element.src = source;
  else element.removeAttribute('src');
  const empty = $(`${id}Empty`);
  if (empty) empty.hidden = !!source;
}

function resetViewer() {
  viewer.clear();
  $('viewerEmpty').hidden = false;
  $('viewerEmpty').replaceChildren();
  const heading = document.createElement('strong');
  heading.textContent = '模型将在这里显示';
  const hint = document.createElement('span');
  hint.textContent = '点击「Blender 建模 · 生成 3MF」查看本次结果。';
  $('viewerEmpty').append(heading, hint);
  $('modelMeta').textContent = '拖动旋转 · 装配和双盘视图为位置示意';
}

function invalidateGeometry() {
  state.revision++;
  state.master = null;
  state.model = null;
  setImage('flat', null);
  $('masterBadge').hidden = true;
  $('vectorMeta').textContent = '与 3MF 使用同一份几何分色';
  $('vectorCard').hidden = true;
  $('reportPanel').hidden = true;
  $('report').textContent = '';
  resetViewer();
  updateControls();
}

async function apiFetch(path, body, {ai = false} = {}) {
  const headers = {'Content-Type': 'application/json', 'X-Studio-Session': sessionId};
  const token = $('token').value.trim();
  if (token) headers.Authorization = `Bearer ${token}`;
  if (ai) {
    if (!secureKeyTransport) throw new Error('请通过 HTTPS 或本机地址使用 API Key。');
    const key = $('apiKey').value.trim();
    if (!key) throw new Error('请填写所选服务商的个人 API Key。');
    if(isArk()){
      path=path.replace('/ai/','/ai/volcengine/');
      headers['X-Ark-Key']=key;
    }else if(isAli()){
      path=path.replace('/ai/','/ai/aliyun/');
      headers['X-DashScope-Key']=key;
      body={...body,region:$('aliRegion').value,workspace:$('aliWorkspace').value.trim()};
    }else headers['X-OpenAI-Key']=key;
  }
  let response;
  try {
    response = await fetch(path, {
      method: 'POST', headers, body: JSON.stringify(body),
      cache: 'no-store', credentials: 'same-origin', redirect: 'error',
    });
  } catch (_) {
    throw new Error(ai
      ? '无法连接工作站。若刚才已提交生图，请先确认请求结果，再决定是否重试。'
      : '无法连接云端建模服务，请稍后重试。');
  }
  let data;
  try { data = await response.json(); }
  catch (_) { throw new Error('云端服务未返回有效结果，请检查服务状态。'); }
  if (!response.ok || data.error) {
    const error = new Error(typeof data.error === 'string' ? data.error : `请求失败（${response.status}）。`);
    error.code = data.code;
    error.status = response.status;
    throw error;
  }
  return data;
}

async function runTask(message, action) {
  if (state.busy) return;
  state.busy = true;
  updateControls();
  setStatus(message, 'running');
  try { await action(); }
  catch (error) {
    if (error.code === 'master_expired') {
      invalidateGeometry();
      setStatus('建模会话已过期，请再次点击「生成 3MF」，系统会使用已经确认的平面设计重新建立模型。', 'error');
    } else setStatus(error.message || '操作未完成，请检查输入后重试。', 'error');
  }
  finally { state.busy = false; updateControls(); }
}

function readFile(file) {
  return new Promise((resolve, reject) => {
    const reader = new FileReader();
    reader.onload = () => resolve(reader.result);
    reader.onerror = () => reject(new Error('图片读取失败，请重新选择。'));
    reader.readAsDataURL(file);
  });
}

function imageDimensions(source) {
  return new Promise((resolve, reject) => {
    const image = new Image();
    image.onload = () => resolve({width: image.naturalWidth, height: image.naturalHeight});
    image.onerror = () => reject(new Error('无法读取这张图片，请使用 PNG、JPG 或 WebP。'));
    image.src = source;
  });
}

function numberValue(id, minimum, maximum, integer = false) {
  const value = Number($(id).value);
  if (!Number.isFinite(value) || value < minimum || value > maximum || (integer && !Number.isInteger(value))) {
    $(id).focus();
    throw new Error(id === 'width' ? 'Logo 最大边长需在 15–80 mm 之间。' : '请检查颜色数或表层层数。');
  }
  return value;
}

function recognitionInput() {
  if (!state.originalImage) throw new Error('请先上传 Logo 图片。');
  if (!canUseSource()) throw new Error('请先确认自动判断通过的原图或 AI 平面设计。');
  return {
    image: state.designImage,
    design_approved: true,
    design_proof: state.designProof,
    width: numberValue('width', 15, 80),
    colors: numberValue('colors', 1, 3, true),
    remove: $('remove').checked,
    fill_white: $('forceFill').checked ? 'force' : $('fillWhite').value,
  };
}

function setReport(report) {
  $('report').textContent = JSON.stringify(report || {}, null, 2);
  $('reportPanel').hidden = false;
}

async function buildMaster() {
  const revision = state.revision;
  const result = await apiFetch('/recognize', recognitionInput());
  if (revision !== state.revision) throw new Error('图片或参数已变化，请重新生成模型。');
  if (!result.master_id || !/^[a-f0-9]{64}$/.test(result.master_proof || '') || !result.svg || !result.preview) throw new Error('工作站未建立完整的建模几何，请调整设计后重试。');
  state.master = {id: result.master_id, proof: result.master_proof, svg: result.svg, preview: result.preview, report: result.report, revision};
  setImage('flat', result.preview);
  $('masterBadge').hidden = false;
  $('vectorMeta').textContent = '2048 px 预览 · 3MF 使用此几何分区';
  $('vectorCard').hidden = false;
  setReport(result.report);
  updateControls();
  return state.master;
}

function outputName(extension, suffix = '') {
  const name = state.originalName.replace(/\.[^.]*$/, '').replace(/[<>:"/\\|?*\u0000-\u001f]/g, '_').slice(0, 80) || 'logo';
  return `${name}${suffix}.${extension}`;
}

function downloadBlob(blob, filename) {
  const url = URL.createObjectURL(blob);
  const anchor = document.createElement('a');
  anchor.href = url;
  anchor.download = filename;
  document.body.append(anchor);
  anchor.click();
  anchor.remove();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}

function base64Blob(payload, mime) {
  const binary = atob(payload);
  const bytes = new Uint8Array(binary.length);
  for (let i = 0; i < binary.length; i++) bytes[i] = binary.charCodeAt(i);
  return new Blob([bytes], {type: mime});
}

$('upload').addEventListener('change', () => {
  const file = $('upload').files[0];
  if (!file || state.busy) return;
  runTask('正在读取图片…', async () => {
    invalidateGeometry();
    state.projectId = null;
    state.originalImage = null;
    state.designImage = null;
    state.designProof = null;
    state.designKind = null;
    $('approved').checked = false;
    setImage('original', null);
    setImage('design', null);
    $('designMeta').textContent = '生成后请检查文字、造型和颜色';
    $('originalMeta').textContent = '原始造型参考';
    $('fileInfo').textContent = '正在读取…';
    updateSource();
    if (!imageTypes.has(file.type)) {
      $('fileInfo').textContent = '图片格式不支持，请重新选择。';
      throw new Error('请选择 PNG、JPG 或 WebP 图片。');
    }
    if (!file.size || file.size > MAX_FILE_BYTES) {
      $('fileInfo').textContent = '文件太大或为空，请重新选择。';
      throw new Error('图片大小需在 12 MB 以内。');
    }
    const image = await readFile(file);
    const dimensions = await imageDimensions(image);
    state.originalImage = image;
    state.originalName = file.name;
    setImage('original', image);
    $('originalMeta').textContent = `${dimensions.width} × ${dimensions.height} 像素`;
    $('fileInfo').textContent = `${file.name} · ${(file.size / 1024 / 1024).toFixed(2)} MB`;
    updateSource();
    await applicationReady;
    await assessOriginal();
  });
});

async function assessOriginal() {
  if (!state.originalImage) return;
  if (!state.flatAssessmentReady) {
    $('flatResult').textContent='当前云端自动判断尚未就绪，可继续使用 AI 生图。';
    setStatus('原图已载入，自动判断暂不可用。');
    return;
  }
  $('flatResult').textContent='正在分析纯色色块、渐变、纹理与透明度…';
  setStatus('正在免费判断是否为扁平 Logo…','running');
  try {
    const result=await apiFetch('/assess-flat',{image:state.originalImage});
    if(result.classification==='flat' && /^[a-f0-9]{64}$/.test(result.design_proof||'')){
      invalidateGeometry();
      state.designImage=state.originalImage;
      state.designProof=result.design_proof;
      state.designKind='original';
      $('approved').checked=false;
      setImage('design',state.designImage);
      $('designMeta').textContent='保留原始分辨率 · 0 次 AI 生图';
      $('flatResult').textContent='已识别为扁平化 Logo，直接使用原图，无需 API Key。';
      $('apiSettings').open=false;
      setStatus('原图通过平面判断。请确认造型、文字与颜色，再生成 3MF。');
    }else{
      $('flatResult').textContent=(result.classification==='uncertain'?'判断不确定：':'建议 AI 平面化：')+(result.reasons?.[0]||'请检查图像。');
      $('apiSettings').open=true;
      setStatus('当前原图未通过自动直用判断，可选择生图服务。不会自动调用付费 API。');
    }
  }catch(e){
    $('flatResult').textContent='自动判断未完成：'+e.message;
    setStatus('可重试自动判断，或继续使用 AI 生图。','error');
  }
  updateSource();
}
$('assessFlat').addEventListener('click',()=>runTask('正在判断原图…',assessOriginal));

$('apiKey').addEventListener('input', () => {
  state.keyChecked = false;
  $('connectionStatus').textContent = '连接检查不会生成图片。';
  updateControls();
});

$('showKey').addEventListener('click', () => {
  const show = $('apiKey').type === 'password';
  $('apiKey').type = show ? 'text' : 'password';
  $('showKey').textContent = show ? '隐藏' : '显示';
  $('showKey').setAttribute('aria-pressed', String(show));
  $('showKey').setAttribute('aria-label', show ? '隐藏 API Key' : '显示 API Key');
});

function clearKey() {
  $('apiKey').value = '';
  $('apiKey').type = 'password';
  $('showKey').textContent = '显示';
  $('showKey').setAttribute('aria-pressed', 'false');
  $('showKey').setAttribute('aria-label', '显示 API Key');
  state.keyChecked = false;
  $('connectionStatus').textContent = 'Key 已从当前页面清除。';
  updateControls();
}

$('clearKey').addEventListener('click', clearKey);
$('provider').addEventListener('change',()=>{
  clearKey(); // never accidentally send a previous provider's key to the other provider.
  providerSettings();
  $('connectionStatus').textContent='已切换 API 服务商，请填写对应的个人 Key。';
  updateControls();
});
for(const id of ['aliRegion','aliWorkspace']) $(''+id).addEventListener('change',()=>{
  clearKey();$('connectionStatus').textContent='地域或业务空间已更改，请重新填写对应 Key。';
});
window.addEventListener('pagehide', () => {
  clearKey();
  $('token').value = '';
});

$('token').addEventListener('input', () => {
  state.keyChecked = false;
  $('connectionStatus').textContent = '访问令牌已更新，可重新检查 API 连接。';
  updateControls();
});

$('model').addEventListener('change', () => {
  state.keyChecked = false;
  $('connectionStatus').textContent = '模型已切换，可重新检查连接。';
  updateControls();
});

$('checkKey').addEventListener('click', () => runTask('正在检查 API 连接，不会生成图片…', async () => {
  try {
    const keyAtRequest = $('apiKey').value;
    await apiFetch('/ai/check', {model: $('model').value}, {ai: true});
    if (keyAtRequest === $('apiKey').value && keyAtRequest) {
      state.keyChecked = true;
      $('connectionStatus').textContent = isArk()?'火山方舟模型列表已检查；实际推理权限与额度需生图验证。':isAli()?'阿里云 Key 与地域连接已检查；模型访问和额度以实际生图为准。':'Key 与模型访问已检查；生图额度和权限以实际调用为准。';
      setStatus('API 连接检查完成。检查没有生成图片，也不会自动开始生图。');
    } else setStatus('连接检查已结束，当前页面的 Key 已清除。');
  } catch (error) {
    state.keyChecked = false;
    $('connectionStatus').textContent = error.message;
    throw error;
  }
}));

$('redesign').addEventListener('click', () => runTask(isArk()?'豆包正在分析 Logo 并重绘 2K 平面设计，请稍候…':'AI 正在重建平面设计，请稍候…', async () => {
  if (!state.originalImage) throw new Error('请先上传图片。');
  const revision = state.revision;
  const result = await apiFetch('/ai/redesign', {
    image: state.originalImage,
    instructions: $('instructions').value.trim(),
    model: $('model').value,
    quality: $('quality').value,
  }, {ai: true});
  if (revision !== state.revision) throw new Error('原图或参数已变化，请重新检查设计。');
  if (typeof result.design_proof !== 'string' || !/^[a-f0-9]{64}$/.test(result.design_proof)) throw new Error('AI 设计校验失败，请联系管理员。');
  if (typeof result.image !== 'string' || !result.image.startsWith('data:image/png;base64,')) throw new Error('API 未返回可预览的 PNG 图片。');
  const dimensions = await imageDimensions(result.image);
  invalidateGeometry();
  state.designImage = result.image;
  state.designProof = result.design_proof;
  state.designKind = 'ai';
  $('approved').checked = false;
  setImage('design', result.image);
  $('designMeta').textContent = `${result.vision_model ? 'Seed 2.1 Pro + Seedream 5.5' : (result.model || $('model').value)} · ${dimensions.width} × ${dimensions.height} 像素`;
  updateSource();
  setStatus('AI 平面设计已生成。请对照原图检查文字、外形和颜色，勾选确认后即可生成 3MF。');
}));

$('approved').addEventListener('change', () => {
  invalidateGeometry();
  updateSource();
  setStatus($('approved').checked ? '平面设计已确认，可以生成 3MF。' : '设计尚未确认，请先检查。');
});


for (const control of document.querySelectorAll('[data-geometry]')) {
  control.addEventListener('input', () => {
    invalidateGeometry();
    if (state.originalImage) setStatus('打印参数已更新，请确认设计并重新生成 3MF。旧模型下载已清除。');
    $('fillHelp').textContent = $('forceFill').checked
      ? '当前已启用高级设置中的强制填充，请核对外部凹口。'
      : ($('fillWhite').value === 'auto'
        ? '自动模式识别正面封闭白色区；白色背板始终为左右对称的实心整体。'
        : '保留正面负空间，不额外识别白色面层；实心白色背板仍填满内部，不形成贯穿孔。');
  });
}


$('go').addEventListener('click', () => runTask('正在从已确认的平面设计建立制造几何…', async () => {
  if (!canUseSource()) throw new Error('请先确认自动判断通过的原图或 AI 平面设计。');
  const layers = numberValue('layers', 3, 8, true);
  if (!state.master || state.master.revision !== state.revision) await buildMaster();
  const master = state.master;
  state.model = null;
  resetViewer();
  setStatus('正在调用云端 Blender 生成 3MF…', 'running');
  const result = await apiFetch('/generate', {master_id: master.id, master_proof: master.proof, layers});
  if (master !== state.master || master.revision !== state.revision) throw new Error('建模几何已变化，请重新生成模型。');
  if (result.report?.blender?.all_manifold !== true) throw new Error('Blender 未通过网格检查，已阻止下载。');
  if (!result.file || !Array.isArray(result.meshes)) throw new Error('工作站未返回完整的 3MF，请重试生成模型。');
  state.model = result;
  $('viewerEmpty').hidden = true;
  viewer.setData(result.meshes);
  const width = Number(result.width);
  const height = Number(result.height);
  const size = Number.isFinite(width) && Number.isFinite(height) ? `${width.toFixed(2)} × ${height.toFixed(2)} mm` : '模型已生成';
  const backing = result.report?.backing_reinforcement;
  const bw = Number(backing?.backing_width_mm), bh = Number(backing?.backing_height_mm);
  const boardSize = backing?.mode === 'symmetric_solid_outer_envelope' && bw > 0 && bh > 0
    ? ` · 白板 ${bw.toFixed(2)} × ${bh.toFixed(2)} mm` : '';
  $('modelMeta').textContent = `正面 ${size}${boardSize} · 色层 ${(layers * .1).toFixed(1)} mm · 拖动旋转`;
  setReport({...master.report, ...result.report});
  setStatus(backing?.warning
    ? backing.warning + ' 3MF 已生成，请在切片软件中检查连接强度。'
    : backing?.mode === 'symmetric_solid_outer_envelope'
      ? 'Blender 检查通过：左右对称实心白板、内部无贯穿孔，3MF 可下载。请核对正面颜色及成品外尺寸。'
      : backing?.applied
      ? 'Blender 检查通过，已生成加固背板，3MF 可下载。请核对连接处及颜色。'
      : 'Blender 网格检查通过，3MF 已生成，可下载。请在切片软件中核对模型细节和颜色。');
  if (state.projectId) {
    window.dispatchEvent(new CustomEvent('logo-exported',{detail:{
      projectId:state.projectId,
      preview:base64Blob(master.preview.split(',')[1],'image/png'),
      svg:new Blob([master.svg],{type:'image/svg+xml'}),
      model:base64Blob(result.file,'model/3mf')
    }}));
  }
}));


$('designSave').addEventListener('click', () => {
  if (state.designImage && !state.busy) {
    const mime=state.designImage.split(';')[0].slice(5);
    const ext=mime==='image/jpeg'?'jpg':mime==='image/webp'?'webp':'png';
    downloadBlob(base64Blob(state.designImage.split(',')[1], mime), outputName(ext, state.designKind==='original'?'-original':'-ai-design'));
  }
});
$('previewSave').addEventListener('click', () => {
  if (state.master && !state.busy) downloadBlob(base64Blob(state.master.preview.split(',')[1], 'image/png'), outputName('png', '-preview-2048'));
});
$('save').addEventListener('click', () => {
  if (state.model && !state.busy) downloadBlob(base64Blob(state.model.file, 'model/3mf'), outputName('3mf', '-logo-plant'));
});

for (const mode of ['assembly', 'plates']) {
  $(mode).addEventListener('click', () => {
    viewer.setMode(mode);
    $('assembly').setAttribute('aria-pressed', String(mode === 'assembly'));
    $('plates').setAttribute('aria-pressed', String(mode === 'plates'));
  });
}

async function loadConfig() {
  try {
    const response = await fetch('/api/config', {cache: 'no-store', credentials: 'same-origin', redirect: 'error'});
    if (!response.ok) throw new Error('Configuration unavailable');
    const config = await response.json();
    if (Array.isArray(config.models) && config.models.length) {
      openAIModels=config.models;
      openAIDefault=config.models.some(m=>m.id===config.default_model)?config.default_model:config.models[0].id;
      if(!isAli()&&!isArk())selectModels();
    }
    state.arkReady=Array.isArray(config.providers)&&config.providers.includes('volcengine');
    if(isArk()&&!state.arkReady){$('provider').value='openai';clearKey();providerSettings();}
    state.tokenRequired = !!config.token_required;
    state.configReady = true;
    state.flatAssessmentReady = config.flat_assessment===true;
    state.blenderReady = config.blender_available === true && config.blender_required === true;
    $('backendStatus').textContent = state.blenderReady ? '云端 Blender 服务已连接' : 'Blender 服务未就绪，暂不可导出 3MF。';
    $('accessSettings').hidden = !state.tokenRequired;
    if (!state.blenderReady) setStatus('Blender 服务未就绪，暂不可导出 3MF。', 'error');
    if (state.tokenRequired) {
      $('accessSettings').open = true;
      $('accessSettings').closest('.advanced').open = true;
      setStatus('此工作站已开启访问令牌，请先在高级设置中填写管理员提供的令牌。');
    }
  } catch (_) {
    state.configReady = false;
    state.blenderReady = false;
    $('backendStatus').textContent = '云端建模服务尚未接通；管理员需完成服务器部署。';
    $('accessSettings').hidden = true;
    setStatus('云端建模服务尚未接通，AI 和 3MF 功能暂不可用。', 'error');
  }
  updateControls();
}

$('secureWarning').hidden = secureKeyTransport;
updateSource();
export const applicationReady = loadConfig();
export async function importProject(input) {
  await applicationReady;
  const p=validateProject(input);
  if (state.busy) throw new Error('云端任务正在运行，请稍后导入。');
  state.busy=true; updateControls();
  try {
    const dimensions=await imageDimensions(p.image);
    if (dimensions.width*dimensions.height>20_000_000 || Math.max(dimensions.width,dimensions.height)>8192)
      throw new Error('图片尺寸过大。');
    invalidateGeometry();
    state.projectId=p.projectId;
    state.originalImage=p.image;
    state.originalName=p.name;
    state.designImage=null;
    state.designProof=null;
    state.designKind=null;
    $('approved').checked=false;
    $('upload').value='';
    $('instructions').value='';
    $('designMeta').textContent='生成后请检查文字、造型和颜色';
    $('fileInfo').textContent=p.name+' · 制作单已导入';
    $('originalMeta').textContent=dimensions.width+' × '+dimensions.height+' 像素';
    setImage('original',p.image); setImage('design',null);
    const s=p.settings;
    for (const id of ['width','colors','layers']) $(id).value=String(s[id]);
    $('remove').checked=s.remove;
    $('forceFill').checked=s.fill_white==='force';
    $('fillWhite').value=s.fill_white==='off'?'off':'auto';
    updateSource();
    await assessOriginal();
  } finally {state.busy=false;updateControls();}
}
$('projectFile').addEventListener('change',async()=>{
  const f=$('projectFile').files[0];
  if (!f) return;
  try {await importProject(await readProject(f));}
  catch(e){setStatus(e.message||'制作单导入失败。','error');}
  finally {$('projectFile').value='';}
});
