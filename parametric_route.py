"""Opt-in GPT visual analysis + guarded P1 geometry; old recognizer remains intact."""
import base64,io,json,os,subprocess,sys,zipfile
from pathlib import Path
from threading import BoundedSemaphore
from image_input import decode_image,encode_png
from master_store import Master
ROOT=Path(__file__).resolve().parent
SLOTS=BoundedSemaphore(1)
VISION_MODEL=os.getenv('STUDIO_VISION_MODEL','gpt-6.2-sol')
PROMPT="""Use the approved flat Logo as a geometric design reference, not a pixel contour.
Return ONLY a JSON object {"name":"logo","width_mm":30.83,"analysis":"short","layers":[{"color":"#112233","shape":{"type":"circle","params":[50,50,50]}}]}.
The picture is tightly cropped to the foreground; use top-left origin (0,0), y downward, longest design side normalized to 100, shorter side proportional to aspect ratio. Layers are painter order bottom to top. Exact solid hex RGB colors, white is real material, do not include exterior background. Supported primitives only:
polygon {"type":"polygon","points":[[x,y],...]}; circle params [cx,cy,r]; ellipse params [cx,cy,rx,ry]; rounded_rect params [x,y,w,h,r]; path commands [["M",x,y],["L",x,y],["C",x1,y1,x2,y2,x,y],["Z"]]; union shapes [shape,...].
Prefer exact primitive parameters and shared coordinates. Preserve typography, all major and small intended colors, sharp corners and negative spaces. Do not simplify away a logo's distinctive features. No code, SVG, markdown, or external references.
If unsupported or uncertain return {"unsupported":true}. No invented coordinates."""

def analyze(im,width,key,client_factory=None):
 from ai_image import _validate_key,_new_client,_close,_request_headers
 from parametric_reference import crop_reference
 cropped,_=crop_reference(im)
 raw=encode_png(cropped)
 client=None;transport=None
 try:
  client,transport=_new_client(_validate_key(key),client_factory,timeout=75)
  resp=client.responses.create(model=VISION_MODEL,store=False,max_output_tokens=9000,
     input=[{"role":"user","content":[{"type":"input_text","text":PROMPT+f"\nRequested width_mm={width}. Aspect ratio: {cropped.width}:{cropped.height}."},{"type":"input_image","image_url":"data:image/png;base64,"+base64.b64encode(raw).decode(),"detail":"high"}]}],
     extra_headers=_request_headers())
  text=resp.output_text
  if not isinstance(text,str) or len(text)>50000:raise ValueError('invalid_response')
  spec=json.loads(text)
  if not isinstance(spec,dict) or spec.get('unsupported'):raise ValueError('unsupported_geometry')
  spec['width_mm']=width  # caller, not model, owns dimensions
  return spec
 finally:_close(client,transport)

def worker(spec,im,colors):
 payload=json.dumps({"spec":spec,"image":base64.b64encode(encode_png(im)).decode(),"colors":colors},allow_nan=False)
 # ctypes GEOS lifetime is bounded by this separate process; never execute model-generated code.
 p=subprocess.run([sys.executable,str(ROOT/'parametric_worker.py')],input=payload,text=True,capture_output=True,timeout=25,cwd=ROOT,
                  env={**os.environ,'OPENBLAS_NUM_THREADS':'1','OMP_NUM_THREADS':'1'})
 if p.returncode or len(p.stdout)>12_000_000:raise ValueError('worker_failed')
 return json.loads(p.stdout)

def recognize(d,owner,store,key,client_factory=None,*,legacy=None,analyzer=analyze):
 if legacy is None:
  from route9 import recognize_master as legacy
 def fallback(reason,metrics=None):
  result=legacy(d,owner,store)
  extra={'parametric_route':'heritage_fallback','parametric_fallback_reason':reason}
  if metrics:extra['parametric_metrics']=metrics
  result['report'].update(extra)
  # The returned report is the same object referenced by legacy store output.
  return result
 if d.get('design_approved') is not True or not key or d.get('remove',True) is not True or d.get('fill_white','auto')!='auto':
  return fallback('not_eligible')
 # Validate before billing and preserve legacy constraints.
 try:
  width=float(d.get('width',30.83)); colors=int(d.get('colors',3))
  if not 15<=width<=80 or colors not in (1,2,3):raise ValueError('invalid_settings')
  im=decode_image(d.get('image'))
 except Exception:return fallback('invalid_input')
 if not SLOTS.acquire(blocking=False):return fallback('parametric_busy')
 try:
  try:
   spec=analyzer(im,width,key,client_factory)
  except Exception:
   return fallback('vision_unavailable_or_unsupported')
  try:
   result=worker(spec,im,colors)
   if result.get('accepted'):
    meshes=result.pop('meshes');result.pop('accepted')
    result['report'].update({'parametric_route':'accepted','vision_model':VISION_MODEL})
    master=Master(owner,('parametric',meshes),{},result,width)
    mid=store.put(master)
    return {**result,'master_id':mid}
  except Exception:
   result={'reason':'geometry_validation'}
  return fallback(result.get('reason','quality_gate'),result.get('metrics'))
 finally:SLOTS.release()

def is_parametric(master):
 return isinstance(master.geometry,tuple) and isinstance(master.geometry[0],str) and master.geometry[0]=='parametric'

def generate(master,mid,layers,mesh_inspector):
 import numpy as np
 import trimesh
 from run171 import standard
 from native import export
 meshes=[]
 for p in master.geometry[1]:
  v=np.array(p['vertices'],dtype=float)
  if p['name']!='Logo backing':v[:,2]=3.6+(v[:,2]-3.6)*layers/6
  m=trimesh.Trimesh(v,p['faces'],process=False)
  if not m.is_volume:raise ValueError('参数化模型未通过水密检查，请重新选择传统引擎。')
  meshes.append((p['name'],p['color'],m))
 meshes+=list(standard())
 if not all(m.is_volume for _,_,m in meshes): raise ValueError('标准件或色块未通过正体积检查。')
 report={**master.output['report'],'all_meshes_watertight':True,'all_meshes_positive_volume':True,'mesh_count':len(meshes),'master_sha256':master.output['master_sha256']}
 if mesh_inspector:report['blender']=mesh_inspector(meshes)
 preview=[dict(name=n,color=c,vertices=m.vertices.tolist(),faces=m.faces.tolist()) for n,c,m in meshes]
 model=io.BytesIO(export(preview))
 with zipfile.ZipFile(model,'a',zipfile.ZIP_DEFLATED) as z:
  z.writestr('Metadata/logo_print_studio.json',json.dumps({'version':'12.0-p1','geometry_source':'parametric_primitives','master_sha256':master.output['master_sha256'],'surface_layers':layers,'surface_thickness_mm':layers*.1,'blender':report.get('blender')},ensure_ascii=False))
 return {**master.output,'master_id':mid,'report':report,'file':base64.b64encode(model.getvalue()).decode(),'meshes':preview,'colors':report['colors']}
