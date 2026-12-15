// Compare city-map CPU submission times at a fixed zoom and verify rendered pixels.
// Run from the repository root with Playwright + Chrome and localhost:8770.
const {chromium} = require("playwright");
const {execFileSync} = require("node:child_process");
const assert = require("node:assert/strict");
(async()=>{
  const browser=await chromium.launch({channel:"chrome",args:["--force_high_performance_gpu"]});
  try {
    const page=await browser.newPage({viewport:{width:1920,height:1080}});
    const earlier=execFileSync("git",["show",(process.env.BASELINE||"65af3fc")+":web/map.js"]);
    await page.route("**/map-before.js",r=>r.fulfill({body:earlier,contentType:"text/javascript"}));
    await page.goto("http://127.0.0.1:8770/index.html");
    await page.waitForFunction(()=>window.WASL);
    await page.click("#b-shade");
    await page.waitForFunction(()=>WASL.city.shade?.length);
    console.log("Story RAF at 1920 x 1080",await page.evaluate(async()=>{
      const fps = [];
      WASL.story();
      for (const step of [1,3,4]){
        WASL.go(step);
        const frames = await new Promise(resolve=>{
          const ticks=[];
          function tick(t) {
            ticks.push(t);
            if(t - ticks[0] < 1500) requestAnimationFrame(tick); else resolve(ticks);
          }
          requestAnimationFrame(tick);
        });
        fps.push(1000*(frames.length-1)/(frames.at(-1)-frames[0]));
      }
      WASL.story(false);
      return fps;
    }));
    const result=await page.evaluate(async()=>{
      const {CityMap}=await import("/map-before.js");
      const m=WASL.city, before=CityMap.prototype;
      // Use the same data and raster surface. Flush the canvas before each timed series.
      const after=Object.getPrototypeOf(m);
      const times=[[],[]], equal=[];
      m.anim=null;
      for(const lens of ["heat","reach"]){
        m.lens=lens;
        const images=[];
        for(const cls of [before,after]){
          m.path=cls.path;
          cls.drawStill.call(m,10000);
          images.push(m.still.toDataURL());
        }
        equal.push(images[0]===images[1]);
        for(let i=0;i<16;i++){
          for(const j of i%2?[1,0]:[0,1]){
            const cls=j?after:before;
            m.path=cls.path;
            const t=performance.now();
            cls.drawStill.call(m,10000);
            times[j].push(performance.now()-t);
          }
        }
      }
      delete m.path;
      return {equal,medians:times.map(v=>v.sort((a,b)=>a-b)[16])};
    });
    console.log(result);
    assert.deepEqual(result.equal,[true,true]);
    await page.click('[data-view="3d"]');
    const frame = page.frameLocator("#scene");
    await frame.locator("#film").waitFor({state:"attached"});
    await page.waitForFunction(()=>document.getElementById("scene").contentWindow.__scene);
    await page.evaluate(()=>WASL.story());
    await page.evaluate(()=>WASL.go(5));
    await page.waitForFunction(()=>document.getElementById("scene").contentDocument.body.classList.contains("cinema"));
    await page.evaluate(()=>WASL.go(6));
    await page.waitForFunction(()=>!document.getElementById("scene").contentDocument.body.classList.contains("cinema"));
    assert.equal(await page.locator("#line").isVisible(),true);
    console.log("3D flight and whole-line handoff passed");
  }finally{await browser.close();}
})().catch(e=>{console.error(e);process.exitCode=1});
