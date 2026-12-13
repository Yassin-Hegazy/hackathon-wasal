"""Render comparisons are local because the reference frames are third-party."""
import sys
from PIL import Image, ImageDraw
from fit import labels, project, np
run=sys.argv[1]
points=dict(deck=(-87.7,-12.12,9.23),eave=(-86,-12,21),peak=(-86,0,25.1),
 base=(-82.7,.2,.81),cap=(-109.7,.8,14.9),tower=(-20.9,-20.31,12.91),
 bridge=(5.55,-20.31,7.97),end=(-1.75,-13.15,6.64),sign=(-40.26,-20.93,4.65))
if run=='blind':
 from blind import labels
ids=sorted(set().union(*(set(a) for a in labels.values())))
errors=[]
for start in range(0,len(ids),4):
 batch=ids[start:start+4]
 sheet=Image.new('RGB',(1920,len(batch)*400),'#142630')
 d=ImageDraw.Draw(sheet)
 for row,i in enumerate(batch):
    a=Image.open(f'reference/frames_F/{i:03}.jpg').resize((640,360))
    b=Image.open(f'reference/{run}{i}.jpg').resize((640,360))
    y=row*400
    for j,p in enumerate([a,b,Image.blend(a,b,.5)]):sheet.paste(p,(640*j,y))
    e=[]
    for k,obs in labels.items():
        if i not in obs:continue
        p=project(i,points[k]);q=np.array(obs[i]);err=np.linalg.norm(p-q)/6.4
        e.append(err);errors.append(err)
        for j,xy,c in [(0,q,'#ffbb22'),(1,p,'cyan'),(2,q,'#ffbb22'),(2,p,'cyan')]:
            u,v=xy+[640*j,y];d.ellipse((u-4,v-4,u+4,v+4),outline=c,width=2)
    msg=f'F{i:03}  /  5roga on YouTube   |   Render   |   50% overlay     Landmark errors (% width) '+', '.join(f'{k} {r:.2f}' for k,r in zip([k for k in labels if i in labels[k]],e))
    d.text((14,y+370),msg,fill='white')
    print(i,len(e),round(np.mean(e),3),round(max(e),3))
 sheet.save(f'reference/{run}-sheet-{start//4}.jpg',quality=94)
print(len(errors),np.mean(errors),np.percentile(errors,95),max(errors))
