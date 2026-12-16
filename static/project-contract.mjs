export const FORMAT = 'logo-print-project-v1';
export const PROTOCOL = 'logo-print-bridge-v1';
export const MAX_IMAGE = 12 * 1024 * 1024;
export const MAX_PROJECT = 17_000_000;
const exact = (obj, keys) => obj && typeof obj === 'object' && !Array.isArray(obj) &&
  Object.keys(obj).length === keys.length && keys.every(k => Object.hasOwn(obj,k));
export const randomChannel = () => Array.from(crypto.getRandomValues(new Uint8Array(32)), x => x.toString(16).padStart(2,'0')).join('');
export const validChannel = x => typeof x === 'string' && /^[a-f0-9]{64}$/.test(x);
export function validateProject(p) {
  const fail = () => { throw new Error('制作单格式或参数不正确，请重新导出。'); };
  if (!exact(p,['format','projectId','name','image','settings']) || p.format !== FORMAT || !validChannel(p.projectId) ||
      typeof p.name !== 'string' || !p.name.length || p.name.length > 180 || /[\x00-\x1f/\\]/.test(p.name) ||
      typeof p.image !== 'string' || p.image.length > MAX_PROJECT) fail();
  const match = /^data:image\/(png|jpeg|webp);base64,([A-Za-z0-9+/]+={0,2})$/.exec(p.image);
  if (!match || match[2].length % 4 || match[2].length / 4 * 3 - (match[2].endsWith('==')?2:match[2].endsWith('=')?1:0) > MAX_IMAGE) fail();
  const s=p.settings;
  if (!exact(s,['width','colors','layers','remove','fill_white']) ||
      !Number.isFinite(s.width) || s.width<15 || s.width>80 ||
      !Number.isInteger(s.colors) || s.colors<1 || s.colors>3 ||
      !Number.isInteger(s.layers) || s.layers<3 || s.layers>8 ||
      typeof s.remove!=='boolean' || !['auto','off','force'].includes(s.fill_white)) fail();
  return p;
}
export async function readProject(file) {
  if (!file || file.size > MAX_PROJECT) throw new Error('制作单大小超出限制。');
  return validateProject(JSON.parse(await file.text()));
}
export function validResult(p, id) {
  return exact(p,['projectId','preview','svg','model']) && p.projectId===id &&
    p.preview instanceof Blob && p.preview.type==='image/png' && p.preview.size>0 && p.preview.size<=25_000_000 &&
    p.svg instanceof Blob && p.svg.type==='image/svg+xml' && p.svg.size>0 && p.svg.size<=25_000_000 &&
    p.model instanceof Blob && p.model.type==='model/3mf' && p.model.size>0 && p.model.size<=100_000_000;
}
