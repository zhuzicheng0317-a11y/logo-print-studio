from core import *
import vector,mixed,io
from raster import raster
from shapely.geometry import mapping
cv2.setNumThreads(1)
legacy=vector.ring_curve

def process(im):
 a,m,rs=recognize(im); rgb=a[:,:,:3]; lab=cv2.cvtColor(rgb,cv2.COLOR_RGB2LAB).astype(float); hsv=cv2.cvtColor(rgb,cv2.COLOR_RGB2HSV).astype(float); h,s,v=hsv.transpose(2,0,1); ang=h*np.pi/90
 pool=[(r[1],r[2],r[3],r[4]) for r in rs if r[2].shape==m.shape]
 for mode,f in [('lab',lab),('chroma',np.stack([lab[:,:,0]*.45,np.cos(ang)*s*.6,np.sin(ang)*s*.6],2))]:
  for k in range(2,7):
   cv2.setRNGSeed(42); _,l,c=cv2.kmeans(f[m].astype('float32'),k,None,(3,20,.3),1,cv2.KMEANS_PP_CENTERS); ll=np.full(m.shape,-1,int);ll[m]=l.ravel();cc=np.array([np.median(rgb[m][l.ravel()==i],axis=0) for i in range(k)]);pool.append((mode+str(k),m,ll,cc))
 def score(q):
  name,mm,ll,cc=q; valid=mm&(ll>=0); pal=cv2.cvtColor(np.clip(cc,0,255).astype('uint8')[None],cv2.COLOR_RGB2LAB)[0].astype(float);err=np.linalg.norm(lab[valid]-pal[ll[valid]],axis=1).mean(); fragments=0
  for i in np.unique(ll[valid]):
   n,_,st,_=cv2.connectedComponentsWithStats((valid&(ll==i)).astype('uint8'));fragments+=sum(st[1:,4]<max(5,m.sum()*.0005))
  return float(100-err*.65-fragments*.18-len(np.unique(ll[valid]))*1.8)
 ranked=sorted(pool,key=score,reverse=True); results=[]
 for name,mm,ll,cc in ranked[:1]:
  for route,fit in [('legacy',legacy),('mixed',mixed.fit_ring)]:
   vector.ring_curve=fit;pitch=30.83/max(mm.shape)
   try:
    g,parts=vector.partition(mm,ll,cc,pitch);pred=raster(parts,mm.shape,pitch);fg=pred>=0;ov=fg&mm;iou=float((fg&mm).sum()/max(1,(fg|mm).sum()));agree=float((pred[ov]==ll[ov]).mean());recall=[float(((pred==i)&(ll==i)).sum()/(ll==i).sum()) for i in np.unique(ll[mm]) if i>=0];gap=float(g.symmetric_difference(unary_union(parts)).area);quality=score((name,mm,ll,cc))-100*(1-iou)-80*(1-agree)-20*(1-min(recall));rec=dict(route=name+'_'+route,iou=iou,agreement=agree,min_recall=min(recall),gap=gap,score=quality,gate=bool(iou>=.95 and agree>=.94 and min(recall)>=.80 and gap<1e-5));results.append((rec,parts,cc,mm.shape,pitch))
   except Exception as e:results.append((dict(route=name+'_'+route,error=str(e),gate=False,score=-1e9),None,None,None,None))
 good=[r for r in results if r[0]['gate']];return max(good or results,key=lambda r:r[0]['score']),[r[0] for r in results]
def main():
 report=[];cards=[]
 for p in sorted((root/'samples').glob('*')):
  im=Image.open(p);rec={'sample':p.stem};imgs=[im,Image.open(root/'baseline'/f'{p.stem}.png')]
  for variant in ['original','lowres_jpeg']:
   try:
    inp=im.copy();inp.thumbnail((360,360))
    if variant!='original':
     inp.thumbnail((128,128));bg=Image.new('RGB',inp.size,'white');rgba=inp.convert('RGBA');bg.paste(rgba,mask=rgba.getchannel('A'));b=io.BytesIO();bg.save(b,format='JPEG',quality=35);b.seek(0);inp=Image.open(b)
    best,allr=process(inp);r,parts,cc,shape,pitch=best;rec[variant]={'selected':r,'candidates':allr}
    if parts is not None:
     preview=render(parts,cc,shape,pitch);preview.save(out/f'{p.stem}_{variant}.png');(out/f'{p.stem}_{variant}.json').write_text(json.dumps({'colors':np.asarray(cc).tolist(),'geometry':[mapping(g) for g in parts]}));imgs.append(preview)
    else:imgs.append(Image.new('RGB',(100,100),'white'))
   except Exception as e:rec[variant]={'error':str(e)};imgs.append(Image.new('RGB',(100,100),'white'))
  report.append(rec);print(p.stem,[(k,v.get('selected',v)) for k,v in rec.items() if isinstance(v,dict)],flush=True)
  card=Image.new('RGB',(1120,290),'white');d=ImageDraw.Draw(card);d.text((8,5),p.stem+' | original / R3 baseline / R4 candidate / R4 128px JPEG',fill='black')
  for j,img in enumerate(imgs):
   img=img.convert('RGBA');img.thumbnail((265,260));card.paste(img,(j*280+(280-img.width)//2,25+(260-img.height)//2),img)
  cards.append(card);sheet=Image.new('RGB',(1120,290*len(cards)),'white')
  for i,c in enumerate(cards):sheet.paste(c,(0,i*290))
  sheet.save(root/'comparison.png');(root/'report.json').write_text(json.dumps(report,indent=2))
if __name__=='__main__':main()
