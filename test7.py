from pathlib import Path
from PIL import Image
from flatten import flatten
from run171 import run
from unified import svg
from run import render
import json,traceback,shapely,time
out=Path('results7');out.mkdir(exist_ok=True);report=json.loads((out/'report.json').read_text()) if (out/'report.json').exists() else []
import sys
for p in sorted(Path('sources').glob(sys.argv[1] if len(sys.argv)>1 else '*')):
 t=time.time();rec={'sample':p.stem}
 if any(q['sample']==p.stem and q['status']=='generated' for q in report):continue
 report=[q for q in report if q['sample']!=p.stem]
 try:
  im,route=flatten(Image.open(p));data,meshes,r,g,regions,c=run(im);master=svg(g,regions,c);(out/(p.stem+'.svg')).write_text(master);x,y,X,Y=g.bounds;s=2048/max(X-x,Y-y);render(master,round((X-x)*s),round((Y-y)*s)).save(out/(p.stem+'.png'));(out/(p.stem+'.3mf')).write_bytes(data);rec.update(r,status='generated',route=route,overlap_mm2=sum(q.area for q in regions.values())-shapely.union_all(list(regions.values())).area)
 except Exception as e:rec.update(status='failed',error=str(e));traceback.print_exc()
 rec['seconds']=round(time.time()-t,2);report.append(rec);(out/'report.json').write_text(json.dumps(report,indent=2));print(rec,flush=True)
