"""Measure the upper guideway against clear sky in four approach shots.
Run with a capture prefix. All columns are specified in 640-wide preview units.
"""
import sys
from pathlib import Path
from PIL import Image,ImageDraw
import numpy as np
run=sys.argv[1]
ranges={25:(66,325),32:(92,275),36:(96,284),46:(110,200)}
def edge(frame,x):
    rgb=np.asarray(frame,dtype=np.int16)[:,x,:]
    sky=(rgb[:,:,2]-rgb[:,:,0]>=16)&(rgb[:,:,2]>=162)
    return np.argmax(~sky,axis=0)
sheet=Image.new('RGB',(1920,1600),'#142630')
draw=ImageDraw.Draw(sheet)
errors=[]
for j,(i,(a,b)) in enumerate(ranges.items()):
    path=Path(f'reference/{run}{i}.jpg')
    if not path.exists():continue
    real=Image.open(f'reference/frames_F/{i:03}.jpg')
    render=Image.open(path)
    x=np.arange(3*a,3*b,9)
    u,v=edge(real,x),edge(render,x)
    err=abs(u-v)/19.2
    errors.extend(err)
    y=400*j
    for k,p in enumerate([real,render,Image.blend(real,render,.5)]):
        sheet.paste(p.resize((640,360)),(k*640,y))
    for k,curve,color in [(0,u,'orange'),(1,v,'cyan'),(2,u,'orange'),(2,v,'cyan')]:
        draw.line([(k*640+a/3,y+b/3) for a,b in zip(x,curve)],color,2)
    msg=f'F{i:03}  /  5roga on YouTube   |   upper edge of guideway   |   {len(x)} columns   mean {err.mean():.2f}% of width   worst {err.max():.2f}%'
    print(msg);draw.text((15,y+371),msg,fill='white')
sheet.save(f'reference/{run}-guide.jpg',quality=94)
print(len(errors),np.mean(errors),np.percentile(errors,95),max(errors))
