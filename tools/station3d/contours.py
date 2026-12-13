"""Fixed held-out geometry. Score edge profiles in addition to discrete marks."""
from PIL import Image,ImageDraw
import numpy as np

# Each tuple defines a clear-sky scan, axis, start, end and ray origin.
profiles={59:[('roof','y',196,306,0),('eave','-x',128,217,360)],
          96:[('bridge roof','y',340,400,0),('tower','x',35,132,370),
              ('station edge','-x',38,143,366)]}
sheet=Image.new('RGB',(1920,800),'#142630')
draw=ImageDraw.Draw(sheet)
errors=[]
for j,(i,sections) in enumerate(profiles.items()):
    real=Image.open(f'reference/frames_F/{i:03}.jpg')
    render=Image.open(f'reference/blind{i}.jpg')
    y0=j*400
    for k,p in enumerate([real,render,Image.blend(real,render,.5)]):
        sheet.paste(p.resize((640,360)),(k*640,y0))
    summary=[]
    for name,axis,a,b,origin in sections:
        u=np.arange(3*a,3*b,9)
        edges=[]
        for k,im in enumerate([real,render]):
            rgb=np.asarray(im,dtype=np.int16)
            sky=(rgb[:,:,2]-rgb[:,:,0]>=16)&(rgb[:,:,2]>=162)
            step=-1 if '-' in axis else 1
            if axis=='y':sky=sky.T
            rays=sky[u,origin*3::step]
            assert rays[:,0].all() and (~rays).any(axis=1).all()
            v=origin*3+step*np.argmax(~rays,axis=1)
            edges.append(v)
            for column in [k,2]:
                x,y=(u,v) if axis=='y' else (v,u)
                draw.line([(column*640+a/3,y0+b/3) for a,b in zip(x,y)],['orange','cyan'][k],2)
        err=abs(edges[0]-edges[1])/19.2
        errors.extend(err)
        summary.append(f'{name} {err.mean():.2f}% / {err.max():.2f}%')
    msg=f'F{i:03}  /  5roga on YouTube   |   mean / maximum absolute difference as % of width   |   ' + '     '.join(summary)
    draw.text((14,y0+370),msg,fill='white')
    print(msg)
sheet.save('reference/blind-contours.jpg',quality=94)
print(len(errors),np.mean(errors),np.percentile(errors,95),max(errors),sum(e<=2 for e in errors))
