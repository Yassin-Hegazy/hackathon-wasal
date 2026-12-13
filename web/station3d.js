import * as T from "three";

// Coordinates in the clip F reconstruction, right-handed X east, Y up, Z south.
// Only this group converts them to the map. See tools/station3d/NOTES.md.
const V=(...p)=>new T.Vector3(...p), up=V(0,1,0), pi=Math.PI;
const cube=new T.BoxGeometry(), cylinder=new T.CylinderGeometry(.5,.5,1,24);
const ivory=0xe4dfd3, pearl=0xd4d5d2, stone=0xc4bfb7, steel=0x65737b, ink=0x25333c, glass=0x304959;
const clamp=x=>Math.min(1,Math.max(0,x));
function group(parent){
  const g=new T.Group(); parent.add(g); return g;
}
// One draw per primitive per moving assembly. Colours are linear in the GPU buffers.
function kit(parent){
  const parts=new Map(), obj=new T.Object3D();
  function put(shape,color,p,size,axis){
    if(!parts.has(shape))parts.set(shape,[]);
    obj.position.set(...p);obj.scale.set(...size);obj.quaternion.identity();
    if(axis)obj.quaternion.setFromUnitVectors(up,axis);
    obj.updateMatrix();parts.get(shape).push([obj.matrix.clone(),new T.Color(color)]);
  }
  const box=(c,x,y,z,w,h,d)=>put(cube,c,[x,y,z],[w,h,d]);
  function bar(c,a,b,w,d=w,shape=cube){
    const diff=V(...b).sub(V(...a)), mid=V(...a).lerp(V(...b),.5);
    put(shape,c,mid.toArray(),[w,diff.length(),d],diff.normalize());
  }
  const pole=(c,a,b,r)=>bar(c,a,b,r,r,cylinder);
  function finish(material=new T.MeshStandardMaterial({roughness:.76})){
    for(const [shape,items] of parts){
      const m=new T.InstancedMesh(shape,material,items.length);
      items.forEach(([mat,c],i)=>{m.setMatrixAt(i,mat);m.setColorAt(i,c)});
      m.castShadow=m.receiveShadow=true; parent.add(m);
    }
    parts.clear();
  }
  return {box,bar,pole,put,finish};
}

export function station(scene,S,geo,road){
  const root=group(scene);
  root.scale.setScalar(1.2); root.position.set(52,0,-3.2);root.rotation.y=-.014;
  root.updateMatrixWorld();
  const {box,bar,pole,finish}=kit(root);
  const light=kit(root), glow=new T.MeshBasicMaterial({color:0xffe1af,toneMapped:false});
  const deck=9.23, west=-86, east=-1.75, len=east-west, mid=(west+east)/2;
  const beam=16.55, cap=14.9, tracks=[-4.55,2.95];
  const rail=(a,b,h=1.04)=>{
    const p=V(...a),q=V(...b),n=Math.ceil(p.distanceTo(q)/.38);
    for(let i=0;i<=n;i++){
      const [x,y,z]=p.clone().lerp(q,i/n).toArray();
      box(steel,x,y+h/2,z,.036,h,.036);
    }
    for(const dy of [.13,h])bar(pearl,[a[0],a[1]+dy,a[2]],[b[0],b[1]+dy,b[2]],.055);
  };
  // Slab, downstands, crossheads, utility cores and exposed services
  box(stone,mid,8.93,-.45,len,.6,25.4);
  for(const z of [-11.7,-6,-2,2,6,11.4])box(stone,mid,7.64,z,len,2,.62);
  for(let i=0;i<6;i++){
    const x=-82.7+i*15.5;
    box(stone,x,3.85,-.2,3.55,6.1,4.6);
    box(0x918d87,x,.405,-.2,3.78,.81,4.87);
    box(stone,x,7.62,-.35,2.5,2.1,24.6);
    for(const s of [-1,1]){
      bar(stone,[x,5.9,s*1.8],[x,8,s*9],1.3);
      box(steel,x,8.33,s*10.2,.1,.51,2);
    }
    if(i===1||i===3||i===4){
      box(0xbfbab0,x+7,3.5,-.25,10,7,5.6);
      for(let j=0;j<18;j++)box(steel,x+7,2+j*.14,2.58,6,.075,.09);
    }
  }
  for(const z of [5,5.23,10.2,-9]){
    pole(steel,[west,6.54,z],[east,6.54,z],.12);
    for(let x=west;x<east;x+=5)box(steel,x,7.6,z,.06,2.2,.06);
  }
  // Platform openings flank a raised central barrel. The aerial photograph
  // shows two ribbed sections and a recessed equipment well in the middle.
  const roof=z=>23.68-.0177*z*z;
  for(const s of [-1,1]){
    const z=s*12;
    box(ink,mid,15.2,z-.23*s,len,11.9,.18);
    for(let i=0;i<56;i++){
      const dx=len/56,x=west+(i+.5)*dx;
      for(const [lo,hi] of [[9.25,11.4],[11.43,13.6],[17.4,19.25],[19.28,20.99]]){
        box(i%4===0?0xc8cbc9:pearl,x,(lo+hi)/2,z,dx-.022,hi-lo,.16);
      }
      box(glass,x,15.5,z-.09*s,dx-.035,3.74,.13);
      box(steel,x,15.4,z,.058,3.95,.18);
      if(i%7===0){
        box(ivory,x,15.2,z+.08*s,.28,11.8,.34);
        bar(steel,[x,7.6,z-s*1.4],[x,9,z+s*.42],.14);
      }
    }
    for(const y of [9.26,13.64,17.42,20.9])box(ivory,mid,y,z,len,.16,.45);
    const lip=s<0?-5.87:4.27;
    box(0x928878,mid,16.63,(s*11.6+lip)/2,len,.5,11.6-Math.abs(lip));
    box(0xf3ba48,mid,16.92,lip+s*.2,len,.046,.23);
    for(let i=0;i<=12;i++){
      const x=west+i*len/12;
      box(steel,x,15,s*10.4,.23,12,.24);
      bar(steel,[x,19.5,s*10.4],[x,23.45,0],.19);
      bar(steel,[x,19.5,s*10.4],[x,21,s*12],.19);
      light.box(0xffffff,x,20.28,s*8,5,.08,.16);
    }
    for(let j=0;j<14;j++){
      const a=s*j*.95,b=a+s*.95;
      // Sweep a rectangular roof strip along X.
      bar(ivory,[mid,roof(a),a],[mid,roof(b),b],len+.75,.23);
      for(let i=0;i<=12;i++){
        const x=west+i*len/12;
        bar(steel,[x,roof(a)-.27,a],[x,roof(b)-.27,b],.16,.22);
        bar(pearl,[x,roof(a)+.14,a],[x,roof(b)+.14,b],.083,.085);
      }
    }
    for(const x of [west,east]){
      const dir=x===west?-1:1;
      for(let j=0;j<7;j++){
        const zz=s*(4.85+j*1.1),h=roof(zz)-9.32;
        box(pearl,x,9.27+h/2,zz,.24,h,1.08);
        box(steel,x+dir*.13,9.27+h/2,zz+.54,.035,h,.035);
      }
      box(pearl,x,12,0,.3,5.5,9);
      box(pearl,x+dir*.85,deck-.18,s*6,1.7,.36,12.2);
      rail([x+dir*1.7,deck,0],[x+dir*1.7,deck,s*12.12]);
      for(let j=0;j<5;j++){
        const y=deck+j*2.01, z0=s*(j%2?10.85:6.5),z1=s*(j%2?6.5:10.85);
        const xx=x+dir*(j%2?1.95:.79);
        box(steel,x+dir*1.4,y-.09,z0,2.68,.18,1.42);
        for(let k=0;k<12;k++)box(steel,xx,y+k*.1675,z0+(z1-z0)*(k+.5)/12,1.11,.12,.39);
        for(const side of [-.56,.56]){
          bar(ink,[xx+side,y-.13,z0],[xx+side,y+1.88,z1],.12);
          rail([xx+side,y,z0],[xx+side,y+2.01,z1]);
        }
        rail([x+dir*2.7,y,z0-.7],[x+dir*2.7,y,z0+.7]);
        bar(steel,[x,y-1.3,z0],[x+dir*2.6,y-.2,z0],.12);
      }
    }
  }
  for(const x of [west+17,east-17]){
    for(let z=-5;z<5;z++)bar(0xd6c6a9,[x,25.1-.038*z*z,z],[x,25.1-.038*(z+1)**2,z+1],34,.25);
    for(let xx=x-17;xx<=x+17;xx+=2){
      for(const s of [-1,1]){
        bar(steel,[xx,23.1,5*s],[xx,24.15,s*5],.12);
        bar(ivory,[xx,24.24,s*5],[xx,25.25,0],.08);
      }
    }
  }
  for(let x=west;x<east;x+=4){
    bar(steel,[x,22,-6],[x,22,6],.17);
    for(let j=-6;j<6;j+=2)bar(steel,[x,22,j],[x,23.45,j+1],.1);
  }

  // Guideway axis interpolated from both mapped tracks outside the station.
  function lineAt(line,x){
    for(let i=1;i<line.length;i++){
      const [a,b]=line[i-1],[c,d]=line[i];
      if((x-a)*(x-c)<=0)return b+(d-b)*(x-a)/(c-a);
    }
  }
  function axis(x){
    const X=52+x*1.2;
    const lines=S.monorail.map(l=>lineAt(l,X)).filter(Number.isFinite);
    const n=lines.length?lines.reduce((a,b)=>a+b)/lines.length:4-.014*X;
    return -.8+clamp((Math.abs(x+44)-70)/45)*((3.2-n)/1.2+.014*x+.8);
  }
  const guide=[];
  for(let i=-84;i<=96;i++){
    const x=-109.7+i*25,z=axis(x);
    if(x<west||x>east){
      pole(pearl,[x,0,z],[x,13.5,z],1.81);
      box(stone,x,14.38,z,2.45,1.04,10.5);
      for(const s of [-1,1])bar(stone,[x,13.12,z],[x,14.4,z+s*4.88],2.4,.88);
      if(x>-350&&x<210){
        pole(0x928e83,[x,0,z],[x,4.6,z],2.07);
        for(const side of [-1,1]){
          box(ink,x+side,2.86,z,.14,3.4,2.38);
          box(0x435964,x+side*1.08,2.86,z,.035,3.21,2.19);
        }
      }
    }
    const n=x>-370&&x<200?10:1;
    for(let j=0;j<n;j++){
      const a=x+j*25/n,b=a+25/n,p=axis(a),q=axis(b);
      for(const t of tracks){
        const h=t+.8;
        // Sweep along X with the vertical depth held constant
        const angle=Math.atan2(q-p,b-a),L=Math.hypot(b-a,q-p);
        function span(color,y,offset,w,d){
          const item=new T.Object3D();
          item.position.set((a+b)/2,y,(p+q)/2+h+offset);
          item.rotation.y=-angle;item.scale.set(L+.012,d,w);item.updateMatrix();
          guide.push([item.matrix,new T.Color(color)]);
        }
        span(pearl,(beam+cap)/2,0,.89,beam-cap);
        if(n>1){
          span(steel,beam-.51,.47,.09,.12);
          span(steel,beam-.51,-.47,.09,.12);
          span(0x908a80,beam+.01,0,.74,.02);
          span(steel,15.14,-Math.sign(h)*.96,1,.09);
          box(steel,a,15.01,p+h,.14,.15,2.9);
        }
      }
      if(n>1){
        box(steel,a,14.92,p,.23,.18,6.65);
        if(a<west||a>east){
          for(const s of [-1,1]){
            bar(steel,[a,15,p+2.3*s],[b,15,q+2.3*s],.084);
            box(steel,a,15.95,p+2.3*s,.067,2.18,.067);
            for(const y of [16,17])bar(pearl,[a,y,p+s*2.3],[b,y,q+s*2.3],.057);
          }
        }
      }
    }
  }
  const trackMesh=new T.InstancedMesh(cube,new T.MeshStandardMaterial(),guide.length);
  guide.forEach(([m,c],i)=>{trackMesh.setMatrixAt(i,m);trackMesh.setColorAt(i,c)});
  trackMesh.castShadow=trackMesh.receiveShadow=true;root.add(trackMesh);

  for(const s of [-1,1]){
    // Covered Warren truss to the stair landing
    const edge=s===1?20.31:22;
    const x=7.8;
    box(stone,x,8.49,s*(edge+1)/2,4.5,1.04,edge+1);
    box(ivory,x,12.17,s*(edge+1)/2,5.05,.19,edge+1);
    for(const side of [-1,1]){
      const xx=x+side*2.19;
      rail([xx,9,0],[xx,9,s*edge]);
      for(let i=0;i<10;i++){
        const a=i*edge/10,b=(i+1)*edge/10;
        bar(steel,[xx,i%2?12:9,s*a],[xx,i%2?9:12,s*b],.18);
        box(steel,xx,10.6,s*a,.115,3.19,.115);
        box(steel,x,7.99,s*a,4.56,.16,.12);
      }
      bar(steel,[xx,11.98,0],[xx,11.98,s*edge],.19);
      bar(steel,[xx,9,0],[xx,9,s*edge],.2);
    }
    box(stone,5,8.48,s*(edge+2.55),40,1.1,5.1);
    box(ivory,5,12.81,s*(edge+2.55),40,.23,5.5);
    for(let i=0;i<16;i++){
      const a=-14.9+i*2.65;
      for(const off of [0,5]){
        box(steel,a,10.8,s*(edge+off),.12,3.8,.12);
        if(a<4||a>10)rail([a,9,s*(edge+off)],[a+2.65,9,s*(edge+off)]);
      }
      if(i%3===0)for(const off of [.65,4.45])box(stone,a,4,s*(edge+off),.84,8,.84);
    }
    box(stone,-18,8.47,s*(edge+2.55),6,1.14,5.1);
    box(ivory,-18,12.81,s*(edge+2.55),6,.23,5.5);
    for(const dir of [-1,1]){
      const top=dir<0?-20.9:24.9, foot=top+dir*18;
      for(let k=0;k<54;k++){
        const u=(k+.5)/54,xx=top+dir*u*18,y=9*(1-u);
        box(stone,xx,y,s*(edge+2.6),.35,.19,4.93);
        box(0xb8afa2,xx,y+3.94,s*(edge+2.6),.043,.085,5.32);
        for(const off of [0,5.1]){
          box(k%3?pearl:0xc6c5bf,xx,y+1.6,s*(edge+off),.326,4.35,.145);
        }
      }
      bar(ivory,[foot,3.84,s*(edge+2.6)],[top,12.84,s*(edge+2.6)],.23,5.36);
      for(const off of [0,2.58,5.1]){
        const z=s*(edge+off);
        bar(steel,[foot,.88,z],[top,9.88,z],.103);
        bar(stone,[foot,-.33,z],[top,8.67,z],.56,.38);
      }
      box(stone,top+dir*9,2,s*(edge+2.5),1,4,4);
    }
  }
  const panel=document.createElement('canvas');panel.width=768;panel.height=256;
  const ctx=panel.getContext('2d');
  ctx.fillStyle='#f5f2e8';ctx.fillRect(0,0,768,256);ctx.textAlign='center';ctx.fillStyle='#183e52';
  ctx.font='bold 94px Arial';ctx.fillText('النرجس',384,101);ctx.fillText('El-Narges',384,217);
  const tex=new T.CanvasTexture(panel);tex.colorSpace=T.SRGBColorSpace;
  const sign=new T.Mesh(new T.PlaneGeometry(4.1,1.36),new T.MeshBasicMaterial({map:tex}));
  sign.position.set(-40.3,3.32,22.75);sign.rotation.y=-pi/2;root.add(sign);
  pole(steel,[-40.26,0,20.93],[-40.26,4.65,20.93],.116);
  pole(0x245971,[-40.36,4.65,20.93],[-40.2,4.65,20.93],1.26);
  pole(0xf0d794,[-40.38,4.65,20.93],[-40.36,4.65,20.93],1.11);

  // Walkway grids, maintenance gantry, cabling and fascia
  for(let x=-156;x<-86;x+=2.5){
    for(const z of [-2.85,1.25]){
      bar(steel,[x,15,z],[x+2.5,17,z],.085);
      for(const dy of [15.45,16.45])bar(steel,[x,dy,z],[x+2.5,dy,z],.07);
      for(let j=0;j<5;j++)box(steel,x+j*.5,14.82,z,.11,.09,1.12);
    }
    box(steel,x,14.57,-.8,.12,.16,7.8);
    for(const z of [-4,2.4])bar(steel,[x,14.57,z],[x+1.23,15.15,z],.078);
  }
  for(const s of [-1,1]){
    for(let x=-85;x<-2;x+=2.95){
      box(steel,x,8.78,12*s,.11,.12,1.8);
      bar(steel,[x,7.53,s*11.3],[x,8.8,s*12.85],.11);
      box(0x515a5c,x,8.34,8*s,.2,.6,.34);
      light.box(0xffffff,x,8.01,8*s,.18,.045,.32);
    }
    for(let x=-85;x<-2;x+=7.5){
      box(0x616b70,x,8.4,s*7.5,.19,.4,9);
      box(0x7f8888,x,6.53,s*8,.11,.085,6);
    }
    for(const y of [10.92,13.1,15.48,17.55,19.6])
      box(steel,-86.16,y,s*8.3,.045,.027,7.1);
  }
  const concrete=new T.MeshStandardMaterial({roughness:.72});
  concrete.onBeforeCompile=shader=>{
    shader.vertexShader='varying vec3 localP;\n'+shader.vertexShader.replace('#include <begin_vertex>',
      '#include <begin_vertex>\nlocalP=(instanceMatrix*vec4(position,1.)).xyz;');
    shader.fragmentShader='varying vec3 localP;\n'+shader.fragmentShader.replace('#include <color_fragment>',`
      #include <color_fragment>
      float cover=smoothstep(-89.,-83.,localP.x)*(1.-smoothstep(-4.,2.,localP.x))
        *(1.-smoothstep(7.,13.,abs(localP.z)))*(1.-smoothstep(8.7,9.6,localP.y));
      float grain=fract(sin(dot(floor(localP*38.),vec3(41.2,11.5,21.8)))*5413.27);
      diffuseColor.rgb*=mix(vec3(1.),vec3(.29,.33,.39),cover)*(.96+grain*.08)
        *mix(.63,1.,smoothstep(0.,1.2,localP.y));
    `);
  };
  finish(concrete);light.finish(glow);
  return {root,update(){},routes(){}};
}

