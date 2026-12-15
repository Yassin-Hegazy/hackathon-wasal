// Capture the existing application at exact animation times, independent of GPU load.
// Start the web server on 8770, set FFMPEG if needed, then node tools/gala.cjs proof | film.
const {chromium} = require("playwright");
const {spawn} = require("node:child_process");
const {once} = require("node:events");
const fs = require("node:fs");
const proof = process.argv[2] !== "film";
const fps = 60, duration = 46;
const dir = "reference/gala";
fs.mkdirSync(dir,{recursive:true});
const markers = [0,5,10,17,22,25,30,35,40,46];
(async()=>{
  const browser = await chromium.launch({channel:"chrome",args:["--force_high_performance_gpu","--use-angle=d3d11"]});
  let ff;
  try {
    const page = await browser.newPage({viewport:{width:1536,height:864},deviceScaleFactor:1.25});
    const errors=[];
    page.on("pageerror",e=>errors.push(e.message));
    // The 3D chapter uses the existing frame-perfect offline master, never a second active WebGL context.
    await page.route("**/scene.html?*", r=>r.fulfill({contentType:"text/html",body:"<!doctype html>"}));
    await page.addInitScript(()=>{
      let now = 10000, callbacks = new Map(), id=0;
      performance.now = ()=>now;
      window.requestAnimationFrame = fn=>{callbacks.set(++id,fn);return id};
      window.cancelAnimationFrame = key=>callbacks.delete(key);
      window.advance = (t,action)=>{
        now=10000+t*1000;
        const app=window.WASL;
        const click=s=>document.querySelector(s).click();
        switch(action){
          case 0: app.story();break;
          case 5: app.go(1);break;
          case 10: app.go(3);break;
          case 17: app.go(4);break;
          case 22: app.story(false);app.setTier(2000000);break;
          case 25: app.setTier(5000000);break;
          case 30: click("#open-queues");break;
          case 35: click('[data-case="irregular"]');break;
          case 40: click(".q-close");app.setView("line");break;
          case 43: click(".rank button");break;
        }
        // Drive CSS transitions from the same clock as the canvas.
        for (const a of document.getAnimations()) {
          if (a.startedAt === undefined) { a.pause(); a.startedAt=now; }
          a.currentTime=now-a.startedAt;
        }
        const queue=callbacks; callbacks=new Map();
        queue.forEach(fn=>fn(now));
      };
    });
    await page.goto("http://127.0.0.1:8770/index.html");
    await page.waitForFunction(()=>window.WASL && document.getElementById("open-queues"),null,{polling:50});
    await page.evaluate(async()=>{
      await document.fonts.ready;
      advance(-4,0);advance(-3,5);
    });
    await page.waitForFunction(()=>window.WASL.city.shade?.length,null,{polling:50});
    await page.evaluate(()=>{advance(-2,0);advance(-.1,-1);});
    const cdp=await page.context().newCDPSession(page);
    if(!proof){
      ff=spawn(process.env.FFMPEG||"ffmpeg",["-hide_banner","-loglevel","error","-y","-f","image2pipe","-framerate",String(fps),"-c:v","mjpeg","-threads","2","-i","-","-an","-c:v","libx264","-threads","3","-preset","veryfast","-crf","15","-pix_fmt","yuv420p","-movflags","+faststart",dir+"/app.mp4"],{stdio:["pipe","inherit","inherit"]});
    }
    const done=ff && once(ff,"exit");
    for(let i=0;i<duration*fps;i+=proof?15:1){
      const t=i/fps;
      await page.evaluate(t=>advance(t,t),t);
      const sample = markers.includes(t-1.75) || t===45.75 || t===0;
      if(proof && !sample) continue;
      const jpg=Buffer.from((await cdp.send("Page.captureScreenshot",{format:"jpeg",quality:96,fromSurface:true,clip:{x:0,y:0,width:1536,height:864,scale:1.25}})).data,"base64");
      if(sample) fs.writeFileSync(dir+"/app-"+t+".jpg",jpg);
      if(ff && !ff.stdin.write(jpg)) await once(ff.stdin,"drain");
      if(i%300===0) console.log("app seconds",t);
      if(errors.length)throw Error(errors.join("\n"));
    }
    if(ff){ff.stdin.end();if((await done)[0])throw Error("encode failed");}
    console.log("done",proof?"proof":"film");
  }finally{if(ff&&!ff.stdin.writableEnded)ff.stdin.end();await browser.close();}
})().catch(e=>{console.error(e);process.exitCode=1});
