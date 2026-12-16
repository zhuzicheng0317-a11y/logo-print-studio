from assets9 import register,search
from route9 import response
from pathlib import Path
from PIL import Image
import base64,json,io
P=Path('/mnt/data/flat_v7'); O=Path('tests'); names=['Century','超感觉','Chrome','Burger King','BMW','Scania','黑灰几何','WeChat','绿色支付','蓝色火焰','水果','四色旋转','Twitch','Instagram']
for i,name in enumerate(names,1):
 n=f'{i:02}'; s=P/'results7'/f'{n}.svg'; p=P/'sources'/f'{n}.webp'
 if s.exists() and p.exists():register(n,name,'Flat V7 experimental','local historical output; not official',Image.open(p),s.read_text())
report=[]
for n in ['05','08','10']:
 p=P/'sources'/f'{n}.webp'; d={'image':base64.b64encode(p.read_bytes()).decode(),'asset_id':n,'colors':3}
 try:
  a=response(d);b=response(d,True);assert a['svg']==b['svg'];(O/f'{n}.3mf').write_bytes(base64.b64decode(b['file']));(O/f'{n}.png').write_bytes(base64.b64decode(a['preview'].split(',')[1]));(O/f'{n}.svg').write_text(a['svg']);report.append({'id':n,'status':'generated','same_svg':True,**b['report']})
 except Exception as e:report.append({'id':n,'error':str(e)})
 (O/'report.json').write_text(json.dumps(report,ensure_ascii=False,indent=2))
print([(r['id'],r.get('status'),r.get('error')) for r in report]);print(search('BMW'))
