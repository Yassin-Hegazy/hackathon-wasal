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
        if(x===east&&s>0&&j<2){
          box(pearl,x,13,zz,.24,7.46,1.08);
          box(pearl,x,20.91,zz,.24,2.84,1.08);
        }else box(pearl,x,9.27+h/2,zz,.24,h,1.08);
        if(!(x===east&&s>0&&j<2))box(steel,x+dir*.13,9.27+h/2,zz+.54,.035,h,.035);
      }
      box(pearl,x,12,0,.3,5.5,9);
      box(pearl,x+dir*.85,deck-.18,s*6,1.7,.36,12.2);
      rail([x+dir*1.7,deck,0],[x+dir*1.7,deck,s*12.12]);
      for(let j=0;j<(x===east&&s>0?4:5);j++){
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
  // Survey profile in clip units [chainage, south, cap level].
  const profile=[[-256,10.08,11.88],[-232,5.16,12.17],[-209,1.86,12.58],[-186,-.2,13.33],
    [-159,-1.27,14.04],[-138,-.57,14.24],[-109.7,-.8,14.9]];
  function section(x,j){
    for(let k=1;k<profile.length;k++){
      const a=profile[k-1],b=profile[k];
      if(x<=b[0])return T.MathUtils.lerp(a[j],b[j],clamp((x-a[0])/(b[0]-a[0])));
    }
    return profile.at(-1)[j];
  }
  const rise=x=>section(x,2)-cap;
  const spacing=x=>2.31+1.44*T.MathUtils.smoothstep(x,-137,west);
  function axis(x){
    const X=52+x*1.2;
    const lines=S.monorail.map(l=>lineAt(l,X)).filter(Number.isFinite);
    const n=lines.length?lines.reduce((a,b)=>a+b)/lines.length:4-.014*X;
    const mapped=(3.2-n)/1.2+.014*x;
    return T.MathUtils.lerp(section(x,1),mapped,x<0?1-T.MathUtils.smoothstep(x,-312,-256):T.MathUtils.smoothstep(x,25,90));
  }
  const guide=[];
  const pierX=i=>i<=-5?-232+(i+5)*25:i<=0?profile[i+6][0]:-109.7+i*25;
  for(let i=-84;i<=96;i++){
    const x=pierX(i),z=axis(x),dy=rise(x),step=pierX(i+1)-x;
    if(x<west||x>east+8){
      pole(pearl,[x,0,z],[x,13.5+dy,z],1.81);
      box(stone,x,14.38+dy,z,2.45,1.04,2*spacing(x)+3);
      for(const s of [-1,1])bar(stone,[x,13.12+dy,z],[x,14.4+dy,z+s*(spacing(x)+1.12)],2.4,.88);
      if(x>-350&&x<210){
        pole(0x928e83,[x,0,z],[x,4.6,z],2.07);
        for(const side of [-1,1]){
          box(ink,x+side,2.86,z,.14,3.4,2.38);
          box(i%3===0?0x526a7c:0xd2cfc3,x+side*1.08,2.86,z,.035,3.21,2.19);
          if(i%3===0){
            for(let j=0;j<5;j++)box(0x7496a4,x+side*1.106,1.4+j*.24,z,.017,.19,2.16);
            box(ivory,x+side*1.12,3.62,z,.026,.07,.84);
          }
        }
      }
    }
    const n=x>-370&&x<200?10:1;
    for(let j=0;j<n;j++){
      const a=x+j*step/n,b=a+step/n,p=axis(a),q=axis(b),lo=rise(a),hi=rise(b);
      for(const t of tracks){
        const h=Math.sign(t)*spacing(a),endH=Math.sign(t)*spacing(b);
        // Sweep along X with the vertical depth held constant
        function span(color,y,offset,w,d){
          const item=new T.Matrix4().set(
            b-a+.012,0,0,(a+b)/2,
            hi-lo,d,0,y+(hi+lo)/2,
            q+endH-p-h,0,w,(p+q+h+endH)/2+offset,
            0,0,0,1);
          guide.push([item,new T.Color(color)]);
        }
        span(pearl,(beam+cap)/2,0,.89,beam-cap);
        if(n>1){
          span(steel,beam-.51,.47,.09,.12);
          span(steel,beam-.51,-.47,.09,.12);
          span(0x908a80,beam+.01,0,.74,.02);
          span(steel,15.14,-Math.sign(h)*.96,1,.09);
          box(steel,a,15.01+lo,p+h,.14,.15,2.9);
        }
      }
      if(n>1){
        box(steel,a,14.92+lo,p,.23,.18,2*spacing(a)-.34);
        if(a<west||a>east){
          for(const s of [-1,1]){
            const za=p+s*(spacing(a)-1.48),zb=q+s*(spacing(b)-1.48);
            box(steel,a,15.95+lo,za,.067,2.18,.067);
            for(const y of [15,16,17])bar(pearl,[a,y+lo,za],[b,y+hi,zb],.057);
            if(a>-156&&a<west){
              bar(steel,[a,15+lo,za],[b,17+hi,zb],.078);
              for(let j=0;j<5;j++)box(steel,a+j*.48,14.82+lo,za,.11,.09,1.12);
            }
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

  // Circular entrance marker on the pole, with the striped motif visible in F.
  for(let j=-2;j<3;j++)box(0x297381,-40.4,4.65+j*.046,20.93,.04,.025,1.1-Math.abs(j)*.085);
  bar(steel,[-40.13,2.88,20.93],[-40.13,2.88,24.52],.093);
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

  // Access link under the guideway, between station concourse and bridge.
  box(stone,1.96,8.51,-.5,7.59,1.04,8.3);
  box(ivory,1.96,12.13,-.5,7.59,.18,8.72);
  for(const z of [-4.5,3.5]){
    rail([east,9,z],[5.6,9,z]);
    for(let j=0;j<4;j++){
      const x=east+j*1.84;
      bar(steel,[x,j%2?9:12,z],[x+1.84,j%2?12:9,z],.13);
    }
  }
  // Platform finishes, lighting rails and screen doors from the cab view.
  const panes=kit(root),platform=kit(root);
  const gates=[];
  for(const side of [-1,1]){
    const edge=side>0?4.42:-6.02;
    const center=(edge+side*11.6)*.5;
    const w=11.6-Math.abs(edge);
    for(let i=0;i<70;i++){
      const x=west+(i+.5)*len/70;
      box(i%4===0?0xc4bcae:0xcac4b8,x,16.89,center,len/70-.015,.025,w);
      for(let j=0;j<3;j++)box(0xc8c6be,x,17.66+1.2*j,side*11.57,len/70-.018,1.17,.12);
      box(0x64818d,x,20.25,side*11.51,len/70-.043,.92,.11);
      box(steel,x,20.25,side*11.45,.04,1,.085);
    }
    for(let z=1;z<w;z+=1.2)box(0x978e81,mid,16.905,edge+side*z,len,.007,.016);
    for(const y of [16.99,19.43,19.8,20.77])box(steel,mid,y,side*11.4,len,.098,.18);
    box(0x21667c,mid,18.39,side*11.47,len,.27,.11);
    for(let i=0;i<12;i++){
      const x=west+(i+.5)*len/12;
      for(const z of [7.4,9.7]){
        box(steel,x,20.63,side*z,6.94,.18,.32);
        platform.box(ivory,x,20.52,side*z,6.6,.046,.23);
        for(const dx of [-2.35,2.35])pole(steel,[x+dx,20.65,side*z],[x+dx,roof(z),side*z],.033);
      }
      if(i%2===1){
        box(steel,x,17.26,side*10,2.89,.14,.54);
        box(0x758d90,x,17.59,side*10.22,2.89,.6,.096);
        for(const dx of [-1.1,0,1.1])box(steel,x+dx,17.11,side*10,.094,.39,.46);
      }
      if(i%3===1){
        const board=sign.clone();board.rotation.y=side>0?pi:0;
        board.position.set(x,18.55,side*11.32);board.scale.setScalar(.63);root.add(board);
      }
    }
    box(steel,mid,19.5,edge,len,.38,.21);
    platform.box(ivory,mid,19.27,edge,len,.047,.08);
    box(0x889298,mid,20.35,edge,len,1.34,.135);
    const stops=Array.from({length:4},(_,i)=>-44+(i-1.5)*12.6).flatMap(x=>[x-3.35,x+3.35]);
    let start=west;
    for(const x of [...stops,east+.74]){
      const end=x-.74,n=Math.ceil((end-start)/1.53),dx=(end-start)/n;
      for(let j=0;j<n;j++){
        const xx=start+j*dx;
        box(0x8b9599,xx,18.09,edge,.087,2.42,.146);
        box(ink,xx+dx/2,17.035,edge,dx,.26,.141);
        panes.box(0x81b3bd,xx+dx/2,18.2,edge,dx,2.21,.03);
        box(0xb6c8ca,xx+dx/2,18.1,edge,dx,.034,.067);
      }
      start=x+.74;
      if(x>east)break;
      box(steel,x-.74,18.09,edge,.083,2.42,.14);
      for(const s of [-1,1]){
        const leaf=group(root),k=kit(leaf);
        leaf.position.set(x+s*.37,16.9,edge+side*.14);
        for(const off of [-.341,.341])k.box(pearl,off,1.17,0,.052,2.34,.079);
        for(const y of [.11,1.21,2.29])k.box(steel,0,y,0,.72,y===1.21?.045:.16,.079);
        k.finish();if(side===1)gates.push({leaf,x,s});
      }
    }
  }
  panes.finish(new T.MeshStandardMaterial({transparent:true,opacity:.17,depthWrite:false,roughness:.19}));
  platform.finish(new T.MeshBasicMaterial({color:0xfff5da,toneMapped:false}));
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

  // Let the station read from a distance when the street lamps switch on.
  const nightOnly=kit(root),facade=new T.MeshBasicMaterial({toneMapped:false});
  for(const s of [-1,1]){
    for(let i=0;i<56;i++){
      const dx=len/56,x=west+(i+.5)*dx;
      nightOnly.box(i%5===0?0x897458:0xffdda3,x,16.84,11.99*s,dx-.1,.76,.058);
    }
    for(let j=0;j<15;j++)nightOnly.box(0xffe1a1,-13+j*2.52,12.35,s*(s===1?20.38:22.05),2.37,.09,.13);

  }
  nightOnly.finish(facade);
  finish(concrete);light.finish(glow);
  const trainTick=train(root,x=>axis(x)+spacing(x),x=>beam+rise(x)),traffic=streets(scene,road,root),service=feeder(scene,geo);
  return {root,routes:service.routes,update(t,mode,night,elapsed,overview){
    facade.color.set(0x4b5963).lerp(new T.Color(0xffefcf),night);
    glow.color.set(0x8e8b82).lerp(new T.Color(0xffdf97),clamp(night*1.7));
    const u=t%80,open=T.MathUtils.smoothstep(u,26.2,27.2)-T.MathUtils.smoothstep(u,29.35,30.5);
    for(const {leaf,x,s} of gates)leaf.position.x=x+s*(.37+.74*open);
    trainTick(t);
    service.tick(t,mode==='prop',overview);
    return traffic(t,mode,night,elapsed);
  }};
}

// Shared bevelled body panels and low-poly fabric forms.
function bevel(r){
  const g=new T.BoxGeometry(1,1,1,6,6,6),p=g.attributes.position,n=g.attributes.normal;
  for(let i=0;i<p.count;i++){
    const v=V().fromBufferAttribute(p,i);
    for(const k of ['x','y','z'])if(Math.abs(v[k])>.1)v[k]=Math.sign(v[k])*(.5-r*(1-Math.sin(Math.abs(v[k])*pi)));
    const inner=v.clone().clampScalar(-.5+r,.5-r);
    const normal=v.sub(inner).normalize();
    const q=inner.addScaledVector(normal,r);
    p.setXYZ(i,q.x,q.y,q.z);n.setXYZ(i,normal.x,normal.y,normal.z);
  }
  return g;
}
const rounded=bevel(.14),orb=new T.SphereGeometry(.5,10,7);

function softMap(){
  const canvas=document.createElement("canvas");canvas.width=canvas.height=128;
  const ctx=canvas.getContext("2d"),gradient=ctx.createRadialGradient(64,64,0,64,64,64);
  gradient.addColorStop(0,"white");gradient.addColorStop(.35,"rgba(255,255,255,.61)");gradient.addColorStop(1,"rgba(255,255,255,0)");
  ctx.fillStyle=gradient;ctx.fillRect(0,0,128,128);return new T.CanvasTexture(canvas);
}
const soft=softMap(),plane=new T.PlaneGeometry(),shadowMat=new T.MeshBasicMaterial({
  map:soft,color:0x181522,transparent:true,depthWrite:false,opacity:.79
});
function stain(parent,x,y,z,w,d,mat=shadowMat){
  const m=new T.Mesh(plane,mat);m.scale.set(w,d,1);m.position.set(x,y,z);m.rotation.x=-pi/2;parent.add(m);
}


// The vehicles share batched components within each moving assembly.
function train(root,axis,beam){
  const cars=[];
  for(let i=0;i<4;i++){
    const car=group(root),k=kit(car),doors=[];
    const white=0xf2f1e9, blue=0x12609a;
    k.box(ink,0,.26,0,11.85,.48,1.53);
    k.box(white,0,.57,0,12.25,.27,2.4);
    k.box(white,0,2.98,0,12.25,.29,2.44);
    k.box(steel,0,3.18,0,8,.18,1.77);
    if(i<3)k.box(ink,6.3,1.65,0,.45,2.65,2.19);
    for(const s of [-1,1]){
      const z=1.18*s;
      k.box(blue,0,2.81,z,12.27,.15,.12);
      for(const [x,l] of [[0,5.3],[-5.09,2.1],[5.09,2.1]]){
        k.box(white,x,1,z,l,.68,.12);
        k.box(blue,x,1.27,z,l,.17,.14);
        k.box(glass,x,2.04,z,l,1.42,.12);
        for(const off of [-1,0,1])k.box(ink,x+off*(l/2-.06),2,z,.083,1.48,.15);
        k.box(0x678698,x,2.61,z,l,.09,.136);
      }
      for(const x of [-3.35,3.35]){
        for(const side of [-1,1]){
          const door=group(car),d=kit(door);
          d.box(blue,0,1.72,z,.686,2.06,.085);
          d.box(ink,0,2,z,.57,1.14,.105);
          d.box(glass,0,2,z,.49,.99,.12);
          d.finish();doors.push({door,side,x,s});
        }
        k.pole(steel,[x,.71,s*.67],[x,2.87,s*.67],.039);
      }
      k.box(0x398995,0,.9,s*.82,4.8,.45,.4);
      k.box(0x398995,0,1.3,s*1,4.8,.61,.123);
      k.box(ink,s*5.99,1.77,0,.22,2.48,2.35);
    }
    const dir=i===3?1:i===0?-1:0;
    if(dir){
      k.put(rounded,white,[dir*6.19,.99,0],[.76,.94,2.42]);
      k.put(rounded,glass,[dir*6.13,1.97,0],[.89,1.96,2.39]);
      for(const s of [-1,1]){
        k.put(orb,0xffedc4,[dir*6.56,1.17,s*.85],[.09,.14,.42]);
        k.bar(steel,[dir*6.58,1.61,s*.81],[dir*6.58,2.31,s*.18],.035);
      }
      k.bar(glass,[dir*6.33,1.36,0],[dir*6.04,2.88,0],.21,2.32);
      k.box(blue,dir*6.42,1.03,0,.05,.19,2.23);
      for(const s of [-1,1])k.box(dir>0?0xfff3b5:0xf24432,6.43*dir,1.23,s*.86,.04,.16,.44);
    }
    k.box(0xd6d1c1,0,2.78,0,11.99,.1,2.33);
    for(const s of [-1,1]){
      k.box(0xc9d6d6,0,2.73,s*.72,11.78,.052,.17);
      for(let j=-5;j<=5;j++)k.pole(0xd7ad55,[j,2.41,s*.56],[j,2.72,s*.56],.026);
    }
    k.finish();cars.push({car,doors});
  }
  return t=>{
    const u=t%80;
    const distance=x=>x<12?.74*x*x:106.56+(x-12)*17.76;
    const center=-44+(u<26?-distance(26-u):u>31?distance(u-31):0);
    const open=T.MathUtils.smoothstep(u,26.2,27.2)-T.MathUtils.smoothstep(u,29.35,30.5);
    cars.forEach(({car,doors},i)=>{
      const x=center+(i-1.5)*12.6;
      car.position.set(x,beam(x),axis(x));
      car.rotation.z=Math.atan2(beam(x+6)-beam(x-6),12);
      car.rotation.y=-Math.atan2(axis(x+6)-axis(x-6),12);
      for(const {door,side,x,s} of doors){
        const a=s>0?open:0;
        door.position.set(x+side*(.35+.72*a),0,s*(.05+.1*Math.min(1,a*6)));
      }
    });
  };
}

const paint=[0xeae5db,0xb1b7bd,0x8c2927,0x263e54,0xd1c8b6,0x3a4045,0xfcfaf2];
function vehicle(parent,color,bus=false){
  const g=group(parent),k=kit(g),L=bus?5.8:4.36,W=bus?2.11:1.78;
  k.box(ink,0,.38,0,L-.15,.29,W-.16);
  k.put(rounded,color,[0,.69,0],[L,.62,W]);
  k.put(rounded,0x263b4c,[-.19,bus?1.58:1.17,0],[bus?5.36:2.54,bus?1.27:.59,W-.09]);
  k.put(rounded,color,[-.18,bus?2.3:1.49,0],[bus?5.51:2.18,.14,W-.14]);
  if(!bus){
    k.bar(glass,[1.56,.92,0],[.83,1.47,0],.09,W-.1);
    k.bar(glass,[-1.71,.9,0],[-1.2,1.47,0],.084,W-.12);
  }else{
    k.box(color,0,1.21,0,L-.18,.71,W);
    k.box(0xf3cc65,0,1.03,0,L,.12,W+.04);
    k.box(ink,1.34,1.31,W/2,1.12,1.96,.05);
    const door=group(g),frame=kit(door);
    frame.box(color,0,1.24,W/2+.06,1.12,1.95,.069);
    frame.box(glass,0,1.73,W/2+.099,.98,.82,.036);
    frame.box(0xf3cc65,0,1.03,W/2+.105,1.12,.12,.038);
    frame.finish();door.position.x=1.34;g.door=door;
  }
  for(const s of [-1,1]){
    for(const x of bus?[-2.8,-1.9,-.74,.76,1.92,2.49]:[-1.34,-.09,1.01])
      k.box(ink,x,bus?1.86:1.18,s*(W/2-.032),.078,bus?.78:.52,.072);
    k.box(ink,L*.26,bus?1.65:1.02,s*W*.54,.23,.12,.19);
    for(const dir of [-1,1]){
      const x=dir*L*.314,z=s*(W/2-.09),r=bus?.393:.325;
      k.pole(0x1a1d21,[x,r,z-.132],[x,r,z+.132],r*2);
      k.pole(0xa4a7a5,[x,r,z-.14],[x,r,z+.14],r*1.15);
      k.box(dir>0?0xfff5cd:0xbd251b,dir*L*.5,.78,s*W*.35,.055,.16,.45);
      k.box(ink,dir*L*.5,.53,0,.064,.15,W*.52);
      k.box(ivory,dir*L*.51,.56,0,.04,.14,.41);
    }
  }
  stain(g,0,.027,0,L*1.5,W*1.59);k.finish();return g;
}
function person(parent,i){
  const g=group(parent),k=kit(g),legs=[],arms=[],skin=[0x925e42,0xb48260,0x7b4c36][i%3];
  const shirt=[0x195c72,0xd89946,0xced6dc,0x893a39,0x344054,0x388783,0xf4efe2][i%7];
  k.put(rounded,shirt,[0,1.13,0],[.302,.622,.43]);
  k.put(orb,skin,[.02,1.556,0],[.235,.314,.218]);
  k.put(orb,0x352e2a,[-.013,1.646,0],[.276,.204,.248]);
  stain(g,0,.019,0,1,.8);
  for(const s of [-1,1]){
    const l=group(g),p=kit(l);
    p.put(rounded,ink,[0,-.408,.109*s],[.155,.8,.16]);
    p.box(0x312d2a,.057,-.816,.109*s,.26,.096,.16);
    p.finish();l.position.y=.86;legs.push(l);
    const arm=group(g),a=kit(arm);
    arm.position.set(0,1.36,s*.224);
    a.bar(shirt,[0,0,0],[-.04,-.32,s*.025],.12);
    a.bar(skin,[-.04,-.32,s*.025],[.085,-.55,s*.02],.097);
    a.finish();arms.push(arm);
  }
  k.finish();g.scale.setScalar(.91+(i%5)*.031);
  g.walk=t=>{legs[0].rotation.z=.41*Math.sin(t*6.8+i);legs[1].rotation.z=-legs[0].rotation.z;arms[0].rotation.z=legs[1].rotation.z*.82;arms[1].rotation.z=-arms[0].rotation.z};
  return g;
}
function feeder(scene,geo){
  const actors=group(scene);
  let runs=[];
  function routes(features){
    runs.forEach(({pin})=>{pin.geometry.dispose();pin.material.dispose()});
    actors.traverse(o=>{if(o.isInstancedMesh){o.dispose();o.material.dispose()}});
    actors.clear();runs=[];
    for(const f of features){
      const pts=f.geometry.coordinates.map(([lon,lat])=>{
        const [x,n]=geo(lon,lat);return V(x,.17,-n);
      });
      if(pts.length<2)continue;
      const path=new T.CurvePath();
      for(let j=1;j<pts.length;j++)if(pts[j].distanceTo(pts[j-1])>.01)
        path.add(new T.LineCurve3(pts[j-1],pts[j]));
      const length=path.getLength();if(!length)continue;
      const shuttle=/shuttle/i.test(f.properties.mode);
      const g=shuttle?vehicle(actors,0x00867f,true):group(actors);
      let rider;
      if(!shuttle){
        const k=kit(g);
        k.box(0x9357ce,0,.16,0,1.19,.09,.16);
        for(const x of [-.5,.5])k.pole(ink,[x,.13,-.05],[x,.13,.05],.26);
        k.pole(0x9357ce,[.5,.18,0],[.39,1.24,0],.07);
        k.pole(ink,[.39,1.24,-.29],[.39,1.24,.29],.034);k.finish();
        person(g,runs.length).position.y=.187;
      }else rider=person(actors,runs.length+1);
      const pin=new T.Mesh(new T.SphereGeometry(1,16,10),new T.MeshBasicMaterial({
        color:shuttle?0x02b6a5:0xb688fb,depthTest:false,fog:false,toneMapped:false}));
      pin.renderOrder=5;actors.add(pin);
      runs.push({path,length,g,rider,shuttle,pin});
    }
  }
  function tick(t,show,overview){
    actors.visible=Boolean(show||overview);
    if(!actors.visible)return;
    runs.forEach(({path,length,g,rider,shuttle,pin},i)=>{
      const speed=shuttle?8:4.5,trip=length/speed,hold=shuttle?6:2;
      const period=2*(trip+hold);
      const age=(t+period-8-i*9)%period;
      const reverse=age<trip+hold;
      // Keep the body on the street side of the stop point.
      const limit=1-Math.min(.12,(shuttle?4.1:1.15)/length);
      const u=limit*(reverse?1-clamp((age-hold)/trip):clamp((age-trip-2*hold)/trip));
      const p=path.getPoint(u),q=path.getPoint(clamp(u-2/length)),r=path.getPoint(clamp(u+2/length));
      const turn=T.MathUtils.smoothstep(age,hold-.95,hold)-T.MathUtils.smoothstep(age,trip+hold,trip+2*hold);
      g.position.copy(p);g.rotation.y=Math.atan2(q.z-r.z,r.x-q.x)+pi*turn;
      g.visible=show;pin.visible=!!overview;
      pin.position.copy(p);pin.position.y=5;pin.scale.setScalar(Math.max(1.7,overview*.005));
      if(rider){
        const open=T.MathUtils.smoothstep(age,0,.8)-T.MathUtils.smoothstep(age,4,4.85);
        g.door.position.x=1.34-open*1.14;
        rider.visible=show&&age<4;
        rider.position.copy(V(1.34,.28*T.MathUtils.smoothstep(age,3.4,4),5.34-age*1.1).applyQuaternion(g.quaternion)).add(p);
        rider.rotation.y=g.rotation.y+pi/2;rider.walk(t);
      }
    });
  }
  return {routes,tick};
}

function streets(scene,road,root){
  const {line,xr,xl}=road;
  function at(x,d){
    let j=1;
    while(j<line.length-1&&line[j][0]<x)j++;
    const [a,b]=line[j-1],[c,e]=line[j];
    const yaw=Math.atan2(e-b,c-a);
    return [x+Math.sin(yaw)*d,-b-(x-a)*(e-b)/(c-a)+d*Math.cos(yaw),yaw];
  }
  const furniture=kit(scene),lamps=kit(scene);
  const bulbs=new T.MeshBasicMaterial({toneMapped:false});
  const pool=new T.MeshBasicMaterial({map:soft,transparent:true,depthWrite:false,blending:T.AdditiveBlending,color:0xffb556});
  const movers=[],walkers=[];
  for(let x=-295;x<290;x+=28){
    for(const side of [1,-1]){
      const [a,b]=at(x,side===1?xr+.55:xl-27.5);
      if(a>-4&&a<106)continue;
      furniture.pole(steel,[a,0,b],[a,9.2,b],.135);
      furniture.pole(steel,[a,9.2,b],[a,9.68,b-side*1.47],.088);
      furniture.box(ink,a,9.68,b-side*1.66,.39,.18,1.01);
      stain(scene,a,.19,b-side*3,19,12,pool);
      lamps.box(0xffffff,a,9.57,b-side*1.66,.34,.066,.92);
    }
  }
  furniture.finish();lamps.finish(bulbs);
  for(let i=0;i<24;i++){
    const x=-164+i*11.2+Math.sin(i)*2;
    const [a,b,y]=at(x,xr+10.13);
    const car=vehicle(scene,paint[(i*3)%7]);car.position.set(a,.055,b);car.rotation.y=y;
  }
  for(let lane=0;lane<8;lane++){
    const dir=lane<4?1:-1;
    for(let j=0;j<8;j++){
      const i=8*lane+j;
      const g=vehicle(scene,paint[i%7],i%17===0);
      const d=dir>0?xl+2.15+lane*3.76:xl-12.4-(lane-4)*3.85;
      movers.push({g,d,dir,offset:j*78+lane*32+Math.sin(i*31)*11,speed:16-1.36*(lane%4)});
    }
  }
  for(let i=0;i<18;i++){
    const p=person(scene,i);
    walkers.push(t=>{
      const dir=i%2?1:-1;
      const x=-170+((19*i+(t*dir*1.25)%320+320)%320);
      const [a,b,y]=at(x,xr+1+(i%3)*.59);
      p.position.set(a,.164,b);p.rotation.y=y+(dir<0?pi:0);p.walk(t);
    });
  }
  for(let i=0;i<10;i++){
    const p=person(root,i+3);p.scale.multiplyScalar(.83);
    walkers.push(t=>{
      const u=(t*.054+i*.1)%1,dir=i%2?1:-1,k=dir>0?u:1-u;
      p.position.set(-38.9+18*k,Math.ceil(54*k)/6,dir>0?21.6:24.11);
      p.rotation.y=dir>0?0:pi;p.walk(t);
    });
  }
  for(let i=0;i<16;i++){
    const p=person(root,i);p.scale.multiplyScalar(.83);
    walkers.push(t=>{
      const x=-79+(i*9+t*.95)%66;
      p.position.set(x,16.91,i%3?8.1+(i%3)*.7:-7.6);p.walk(t);
    });
  }
  for(const [i,x] of [-21.75,-28.45,-34.35,-47.05].entries()){
    const p=person(root,2+i);p.scale.multiplyScalar(.84);
    walkers.push(t=>{
      const u=t%80-i*.09;
      const a=T.MathUtils.smoothstep(u,26.65,29.15);
      p.visible=u>=20&&u<29.15;
      p.position.set(x,16.91+.36*T.MathUtils.smoothstep(a,.66,.9),6.52-3.45*a);
      p.rotation.y=pi/2;p.walk(a>0?t:0);
    });
  }
  // Four independently eased stages. Beacon times are illustrative.
  const build=group(scene),layers=[];
  for(let i=0;i<4;i++){
    const g=group(build);g.position.set(-101,0,13);layers.push(g);
  }
  const lane=kit(layers[0]),posts=kit(layers[1]),zebra=kit(layers[2]),mast=kit(layers[3]);
  lane.box(0x167c76,-5,.06,8.9,94,.05,1.96);
  for(const z of [7.93,9.87])lane.box(ivory,-5,.092,z,94,.03,.1);
  for(let x=-51;x<42;x+=2.5){
    if(Math.abs(x)<3)continue;
    posts.pole(0xd6762d,[x,0,7.9],[x,1,7.9],.117);
    posts.pole(ivory,[x,.7,7.9],[x,.87,7.9],.128);
    posts.box(ink,x,.102,7.9,.32,.1,.32);
  }
  zebra.box(stone,0,.195,-11,8,.24,3);
  for(const [a,b] of [[-9.5,9.4],[-36,-17.5]]){
    for(let z=a;z<b;z+=.97)zebra.box(ivory,0,.142,z,4,.045,.51);
    zebra.box(ivory,a<-10?6:-6,.11,(a+b)/2,.46,.04,b-a);
  }
  // Opposing walk and clearance pictograms, drawn locally for offline use.
  function signalFace(walk){
    const c=document.createElement('canvas');c.width=c.height=128;
    const ctx=c.getContext('2d');ctx.fillStyle='white';ctx.strokeStyle='white';
    ctx.lineCap='round';ctx.lineWidth=11;
    const line=(a,b,d,e)=>{ctx.beginPath();ctx.moveTo(a,b);ctx.lineTo(d,e);ctx.stroke()};
    if(walk){
      ctx.beginPath();ctx.arc(72,22,12,0,pi*2);ctx.fill();
      line(68,43,60,73);line(60,73,86,109);line(60,73,36,110);
      line(66,44,38,61);line(66,44,91,65);
    }else{
      ctx.fillRect(39,51,54,51);
      for(let i=0;i<4;i++)line(45+i*14,58,45+i*14,19+Math.abs(i-1)*7);
      line(47,85,23,59);
    }
    return new T.CanvasTexture(c);
  }
  const hand=signalFace(false),man=signalFace(true);
  const heads=[];
  for(const side of [1,-1]){
    const z=side===1?9.42:-36.25,x=-3.5*side;
    mast.pole(steel,[x,0,z],[x,6.47,z],.18);
    mast.pole(steel,[x,6.42,z],[x,6.42,z-side*7.4],.147);
    mast.box(ink,x,5.9,z-side*7,.36,1.34,1.34);
    mast.box(ink,x,2.56,z,.59,1.01,.42);
    for(let i=0;i<4;i++){
      const m=new T.Mesh(i===3?new T.PlaneGeometry(.57,.62):new T.CircleGeometry(.248,24),new T.MeshBasicMaterial({toneMapped:false,map:i===3?hand:null,transparent:i===3}));
      if(i<3){
        m.rotation.y=-side*pi/2;
        m.position.set(x-side*.2,i===2?5.59:6.18,z-side*7+(i===2?0:i===1?.32:-.32));
      }else{
        m.rotation.y=side===1?pi:0;
        m.position.set(x,2.56,z-side*.23);
      }
      layers[3].add(m);heads.push({m,i});
    }
  }
  lane.finish();posts.finish();zebra.finish();mast.finish();
  const walker=person(build,8);
  let start=null;
  return (t,mode,night,elapsed)=>{
    pool.opacity=.57*night;
    bulbs.color.set(0x99918c).lerp(new T.Color(0xffe4a5),night);
    for(const f of walkers)f(t);
    if(mode==='today')start=null;
    else if(start===null)start=t;
    const age=elapsed??(start===null?-1:t-start);
    build.visible=age>=0;
    layers.forEach((g,i)=>{
      const k=T.MathUtils.smoothstep(age-i*.8,0,1);
      g.visible=k>.001;g.scale.set(i===0?k:1,i===1||i===3?k:1,i===2?k:1);
    });
    const phase=age<4?-1:(age-4)%42,flash=Math.floor(phase*2)%2===0;
    const walk=phase>=7&&phase<14,clear=phase>=14&&phase<30;
    for(const {m,i} of heads){
      if(i===3)m.material.map=walk?man:hand;
      const on=i===2?phase>=0&&phase<7&&(phase>=4||flash):walk||(clear&&(i===0)===flash);
      m.material.color.set(i===3?(walk?0x7fffd7:clear&&flash?ink:0xff5426):on?(i===2?0xffbc00:0xff2610):0x302e2e);
    }
    walker.visible=phase>=7&&phase<=27;
    walker.position.set(-101,.18,22-(phase-7)*1.04);walker.rotation.y=pi/2;walker.walk(t);
    for(const {g,d,dir,offset,speed} of movers){
      // Advance to the stop bar, then queue in order. Integrate only the
      // approach, so vehicles already beyond the junction keep moving.
      const wrap=v=>(v%624+624)%624-312;
      let pos=wrap(offset+speed*t);
      if(age>=0){
        const stop=-101*dir-10;
        const u=(age-4)%42;
        const base=wrap(offset+speed*(t-u));
        const gap=(stop-base+624)%624;
        const rank=Math.floor(gap/78);
        const dist=gap-rank*8;
        if(gap>speed*5 && u>3 && dist<speed*28){
          const brakeStart=dist/speed-1.5;
          const dt=u-brakeStart,release=Math.max(0,u-30-rank*.33);
          if(dt>0){
            const decel=Math.min(3,dt);
            const advance=speed*(brakeStart+decel-decel*decel/6+
              (release<3?release*release/6:release-1.5));
            const mix=T.MathUtils.smoothstep(u,34,42);
            pos=wrap(base+312+advance+(speed*u-advance)*mix);
          }
        }
      }
      const x=dir*pos;
      const [a,b,y]=at(x,d);
      g.position.set(a,.032,b);g.rotation.y=y+(dir<0?pi:0);
    }
    return age<.8?"Protected scooter lane":age<1.6?"Delineator posts":age<2.4?"Crossing and refuge":
      phase<0||phase>=30?"Beacon idle":phase<4?"Flashing amber":phase<7?"Steady amber":
      walk?"Walk · steady red":"Clearance · alternating red";
  };
}

