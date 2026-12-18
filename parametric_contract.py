"""Experimental visual JSON adapter, not a live API call."""
import json, math, re
import parametric_geometry as geometry
SYSTEM_PROMPT = """Analyze an approved flat logo as design geometry, not pixel contours.
Return JSON containing name, width_mm, analysis, layers in bottom-to-top order.
Normalize longest side to 100; origin upper-left; positive y downward.
Use exact #RRGGBB colors and generic polygon points, circle [cx,cy,r],
ellipse [cx,cy,rx,ry], rounded_rect [x,y,w,h,r], path M/L/C/Z commands,
or union shapes. Preserve true white, sharp corners, circles, text, shared
boundaries; repeated vertices use identical coordinates. No executable code.
Record uncertainties in analysis."""
def nums(a,n):
 if not isinstance(a,list) or len(a)!=n or not all(type(x) in (int,float) and math.isfinite(x) and abs(x)<=150 for x in a):raise ValueError('invalid coordinates')
def validate_shape(s,depth=0):
 if depth>4:raise ValueError('too deep')
 t=s['type']
 if t=='polygon':
  assert 3<=len(s['points'])<=250
  for p in s['points']:nums(p,2)
 elif t in ('ellipse','circle','rounded_rect'):
  nums(s['params'],{'circle':3,'ellipse':4,'rounded_rect':5}[t])
  assert min(s['params'][2:])>0
 elif t=='path':
  c=s['commands']; assert 3<=len(c)<=250 and c[0][0]=='M' and c[-1][0]=='Z'
  for i,cmd in enumerate(c):
   assert cmd[0] in ('M','L','C','Z') and (cmd[0]!='M' or i==0) and (cmd[0]!='Z' or i==len(c)-1)
   nums(cmd[1:],{'M':2,'L':2,'C':6,'Z':0}[cmd[0]])
 elif t=='union':
  assert 1<=len(s['shapes'])<=15
  for sub in s['shapes']:validate_shape(sub,depth+1)
 else:raise ValueError('unsupported primitive')
def candidate(payload):
 if isinstance(payload,str):
  assert len(payload)<100000;payload=json.loads(payload)
 assert 10<=float(payload['width_mm'])<=100 and 1<=len(payload['layers'])<=30
 for l in payload['layers']:
  assert re.fullmatch('#[0-9a-fA-F]{6}',l['color'])
  validate_shape(l['shape'])
 return geometry.meshes(payload)
def passes(metrics):
 return metrics['silhouette_iou']>=.94 and min(metrics['color_iou'].values())>=.85
def choose(candidate_result,metrics,legacy_callback,*,manifold=True):
 if manifold and passes(metrics):return ('parametric',candidate_result)
 return ('legacy',legacy_callback())
