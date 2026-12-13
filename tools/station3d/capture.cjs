// Run from repo root, with Playwright available via NODE_PATH
const {chromium}=require('playwright'), fs=require('fs');
(async()=>{
const browser=await chromium.launch({channel:'chrome',headless:true,args:['--use-angle=d3d11','--force_high_performance_gpu','--disable-background-timer-throttling']})
try {
const page=await browser.newPage({viewport:{width:1920,height:1080}});
page.on('pageerror',console.error); page.on('console',m=>{if(m.type()==='error') console.error(m.text())})
await page.route('http://127.0.0.1:8770/**', r=>r.fulfill({path:'web'+new URL(r.request().url()).pathname}));
await page.goto('http://127.0.0.1:8770/scene.html?embed=1&ch=street')
await page.waitForFunction(()=>window.__scene);
console.log(await page.evaluate(()=>{const g=__scene.renderer.getContext();return [performance.now(),g.getParameter(g.getExtension('WEBGL_debug_renderer_info').UNMASKED_RENDERER_WEBGL)]}))
await page.waitForTimeout(2100)
await page.screenshot({path:'reference/before.jpg'})
}finally{await browser.close()}
})()

