// Run from repo root, with Playwright available via NODE_PATH
const {chromium}=require('playwright'), fs=require('fs');
(async()=>{
const run=process.argv[2]||'test'
const browser=await chromium.launch({channel:'chrome',headless:true,args:['--use-angle=d3d11','--force_high_performance_gpu','--disable-background-timer-throttling']})
try {
const page=await browser.newPage({viewport:{width:1920,height:1080}});
page.on('response',r=>{if(r.status()>=400)console.error(r.status(),r.url())});page.on('pageerror',console.error); page.on('console',m=>{if(m.type()==='error') console.error(m.text())})
if(run==='before-match'){
 const src=require('child_process').execFileSync('git',['show','9e5adee:web/scene.js'],{encoding:'utf8'})
 await page.route(/\/scene\.js\?/,route=>route.fulfill({body:src,contentType:'text/javascript'}))
}
if(process.env.INTERCEPT)await page.route('http://127.0.0.1:8770/**', r=>r.fulfill({path:'web'+new URL(r.request().url()).pathname}));
if(process.env.AO)await page.goto("http://127.0.0.1:8770/scene.html?embed=1&ch=street&ao=1");else await page.goto('http://127.0.0.1:8770/scene.html?embed=1&ch=street')
await page.waitForFunction(()=>window.__scene);
console.log(await page.evaluate(()=>{const g=__scene.renderer.getContext();return [performance.now(),g.getParameter(g.getExtension('WEBGL_debug_renderer_info').UNMASKED_RENDERER_WEBGL)]}))
await page.waitForTimeout(2100)
if(run==='before-match'||run==='after-match'){
 await page.evaluate(()=>{
   const s=__scene;
   s.flyTo(...s.streetView(72,{lift:1.6,back:9,pitch:-6}),1)
 })
 await page.addStyleTag({content:'main > :not(canvas) {display:none!important}'})
 await page.waitForTimeout(450)
 await page.screenshot({path:'tools/station3d/'+run+'.jpg',quality:95})
 return
}
await page.screenshot({path:'reference/'+run+'.jpg'})
if(run==='movie'||run==='proof'){
 const count=run==='movie'?2400:120;
 const target='reference/'+run+'.264'
 const file=fs.openSync(target,'w');
 await page.exposeFunction('writePacket',chunk=>{fs.writeSync(file,Buffer.from(chunk,'base64'))})
 try{
  await page.evaluate(async count=>{
    const config={codec:'avc1.64002a',width:1920,height:1080,framerate:60,bitrate:16500000,
      hardwareAcceleration:'prefer-hardware',latencyMode:'realtime',avc:{format:'annexb'}};
    if(!(await VideoEncoder.isConfigSupported(config)).supported)config.hardwareAcceleration='no-preference';
    let error,chain=Promise.resolve();
    const encoder=new VideoEncoder({error:e=>error=e,output:chunk=>{
      const bytes=new Uint8Array(chunk.byteLength);chunk.copyTo(bytes);
      let s='';for(let k=0;k<bytes.length;k+=32768)s+=String.fromCharCode(...bytes.subarray(k,k+32768))
      const data=btoa(s);chain=chain.then(()=>window.writePacket(data))
    }});
    encoder.configure(config);
    const canvas=__scene.renderer.domElement;
    for(let i=0;i<count;i++){
      if(error)throw error;
      while(encoder.encodeQueueSize>3)await new Promise(r=>setTimeout(r,2));
      __scene.capture(i/60);
      const frame=new VideoFrame(canvas,{timestamp:Math.round(i*1e6/60),duration:16667});
      encoder.encode(frame,{keyFrame:i%120===0});frame.close();
      if(i%60===59){await encoder.flush();await chain}
    }
    await encoder.flush();await chain;encoder.close();
    if(error)throw error;
  },count)
 }finally{fs.closeSync(file)}
 console.log('Encoded',count,fs.statSync(target).size)
 return
}
if(run.startsWith('inspect')){
 for(const t of [18,18.5,19,19.25,19.5,19.75,20,20.25,20.5,21,22,23,23.5,23.75,24,32.5,32.75,33,33.25,33.5]){
   const data=await page.evaluate(t=>{__scene.capture(t);return __scene.renderer.domElement.toDataURL('image/jpeg',.91).split(',')[1]},t)
   fs.writeFileSync('reference/'+run+'-'+t+'.jpg',Buffer.from(data,'base64'))
 }
 return
}
if(run.startsWith('tour')){
 console.log('webcodecs',await page.evaluate(()=>typeof VideoEncoder))
 for(const t of [0,3,6,8,10,11,12,13,14,15,16,17,18,19,20,21,22,23,24,25,26,27,28,29,30,31,32,33,34,35,36,37,38,39,40]){
   const data=await page.evaluate(t=>{
     __scene.capture(t);
     return __scene.renderer.domElement.toDataURL('image/jpeg',.95).split(',')[1]
   },t)
   fs.writeFileSync('reference/'+run+'-'+t+'.jpg',Buffer.from(data,'base64'))
 }
 return
}
if(run==='smoke'){
 const check=require('node:assert/strict')
 for(const [i,id] of ['catch','buy','street','prop','bus'].entries()){
   const tier=await page.locator('#tiers button').nth(i).getAttribute('data-t')
   const msg={wasl_tier:+tier,wasl_scenario:i%2?'hub':'monorail',wasl_chapter:id,wasl_time:i%2?'19:30':'08:00'}
   await page.evaluate(data=>window.postMessage(data,location.origin),msg)
   await page.waitForTimeout(id==='prop'?5700:1850)
   check.equal(await page.locator('.ch.on').getAttribute('data-id'),id)
   check.equal(await page.locator('#tiers .on').getAttribute('data-t'),tier)
   check.equal(await page.locator('#scene-time').textContent(),msg.wasl_time)
   await page.screenshot({path:'reference/smoke-'+id+'.jpg'})
 }
 await page.keyboard.press('c')
 await page.waitForTimeout(420)
 check(await page.locator('body.cinema').count())
 await page.keyboard.press('Escape')
 check.equal(await page.locator('body.cinema').count(),0)
 await page.goto('http://127.0.0.1:8770/scene.html?ch=street')
 await page.waitForFunction(()=>window.__scene)
 await page.waitForTimeout(1950)
 await page.screenshot({path:'reference/standalone.jpg'})
 await page.locator('#film').click()
 await page.waitForTimeout(400)
 check.equal(await page.locator('canvas').evaluate(c=>c.width),1920)
 await page.keyboard.press('c')
 check.equal(await page.locator('body.cinema').count(),0)
 console.log('Embed messages, chapters, tiers, time, standalone, Escape and C passed')
 return
}
if(run==='gpu'){
 const result=await page.evaluate(async()=>{
   const s=__scene,r=s.renderer,g=r.getContext(),p=new Uint8Array(4),fps=[];
   for(const t of [0,6,11,17,21,26,31,38]){
     s.capture(t);g.readPixels(960,540,1,1,g.RGBA,g.UNSIGNED_BYTE,p);
     const a=performance.now();
     for(let i=0;i<60;i++){
       s.capture(t+i/60);
       g.readPixels(960,540,1,1,g.RGBA,g.UNSIGNED_BYTE,p);
     }
     fps.push(60000/(performance.now()-a))
   }
   return {fps,pixels:[...p],calls:r.info.render.calls,triangles:r.info.render.triangles};
 })
 console.log(result);return
}
if(run==='bench'){
 await page.keyboard.press('c');
 console.log(await page.evaluate(async()=>{
   const times=[],r=__scene.renderer;
   const start=performance.now();
   while(performance.now()-start<41000)times.push(await new Promise(requestAnimationFrame));
   const fps=(a,b)=>times.filter(t=>t-start>=a*1000&&t-start<b*1000).length/(b-a)
   return {size:[r.domElement.width,r.domElement.height],fps:fps(0,40),segments:Array.from({length:8},(_,i)=>fps(i*5,i*5+5)),calls:r.info.render.calls,triangles:r.info.render.triangles,restored:!document.body.classList.contains('cinema')}
 }))
 return
}
const cams=JSON.parse(fs.readFileSync('reference/cameras_F.json')).cameras
const ids=run==='blind'?[59,96]:[25,32,36,46,56,62,66,71,76,82,88,94,98,102]
for(const id of ids){
 const png=await page.evaluate(c=>{
  const {THREE:T,model,renderer,scene,camera}=__scene;
  const cam=camera.clone(),r=c.R_cam_to_enu;
  const p=new T.Vector3(c.position_enu[0],c.position_enu[2],-c.position_enu[1]);
  cam.position.copy(model.root.localToWorld(p));
  const axis=(j,s)=>new T.Vector3(r[0][j],r[2][j],-r[1][j]).multiplyScalar(s).applyQuaternion(model.root.quaternion);
  cam.quaternion.setFromRotationMatrix(new T.Matrix4().makeBasis(axis(0,1),axis(1,-1),axis(2,-1)));
  cam.fov=2*Math.atan(540/c.fy)*180/Math.PI; cam.aspect=1920/1080*c.fy/c.fx;cam.updateProjectionMatrix();
  renderer.render(scene,cam);
  return renderer.domElement.toDataURL('image/jpeg',.95).split(',')[1];
 },cams[id])
 fs.writeFileSync('reference/'+run+id+'.jpg',Buffer.from(png,'base64'))
}
}finally{await browser.close()}
})()
