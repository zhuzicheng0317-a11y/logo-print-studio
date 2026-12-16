import run5,run4,json
from pathlib import Path
from PIL import Image,ImageDraw
import io
root=Path(__file__).parent
old=json.loads((root/'report.json').read_text()); p=next((root/'samples').glob('swirl.*')); im=Image.open(p); rec={'sample':p.stem}
for variant in ['original','lowres_jpeg']:
 inp=im.copy();inp.thumbnail((360,360))
 if variant!='original':
  inp.thumbnail((128,128));bg=Image.new('RGB',inp.size,'white');rgba=inp.convert('RGBA');bg.paste(rgba,mask=rgba.getchannel('A'));b=io.BytesIO();bg.save(b,format='JPEG',quality=35);b.seek(0);inp=Image.open(b)
 try:
  best,allr=run5.candidate(inp);r,parts,cc,shape,pitch=best;rec[variant]={'selected':r,'candidates':allr}
  if parts is not None:run5.render(parts,cc,shape,pitch).save(root/'results'/f'swirl_{variant}.png');(root/'results'/f'swirl_{variant}.json').write_text(json.dumps({'colors':cc.tolist(),'geometry':[run5.mapping(g) for g in parts]}))
 except Exception as e:rec[variant]={'error':str(e)}
old=[r for r in old if r['sample']!='swirl']+[rec];(root/'report.json').write_text(json.dumps(old,indent=2));sheet=Image.new('RGB',(1120,290*len(old)),'white');d=ImageDraw.Draw(sheet)
for i,r in enumerate(old):
 n=r['sample'];r['release']='blocked_pending_visual_review';d.text((8,i*290+5),n+' | source / R3 baseline / R5 candidate / R5 stress',fill='black')
 for j,p in enumerate([next((root/'samples').glob(n+'.*')),root/'baseline'/f'{n}.png',root/'results'/f'{n}_original.png',root/'results'/f'{n}_lowres_jpeg.png']):
  if p.exists():
   a=Image.open(p).convert('RGBA');a.thumbnail((265,260));sheet.paste(a,(j*280+(280-a.width)//2,i*290+25+(260-a.height)//2),a)
sheet.save(root/'comparison.png');(root/'report.json').write_text(json.dumps(old,indent=2))
