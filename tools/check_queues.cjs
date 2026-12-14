// Use a local server on port 8770. Set NODE_PATH to a Playwright installation.
const { chromium } = require("playwright");
const assert = require("node:assert/strict");
const results = require("../web/data/wasl_results.json");
const report = require("../web/data/shuttle_replay.json");
require("node:fs").mkdirSync("reference", {recursive:true});

(async () => {
  const browser = await chromium.launch({channel:"chrome",args:["--force_high_performance_gpu"]});
  try {
    const page = await browser.newPage({viewport:{width:1440,height:900}});
    const errors = [];
    page.on("pageerror", e => errors.push(e.message));
    page.on("response", r => { if(r.status() >= 400) errors.push(r.url()); });
    await page.goto("http://127.0.0.1:8770/index.html?queues=1");
    await page.waitForSelector("#queues[open]");
    const open = () => page.click("#open-queues");
    const close = () => page.keyboard.press("Escape");
    await close();
    for (const [key, tier] of Object.entries(results.design.tiers)) {
      await page.evaluate(t => window.WASL.setTier(+t), key);
      if (!tier.lines.length) {
        assert.equal(await page.locator("#open-queues").count(),0);
        continue;
      }
      await open();
      for (const [i,line] of tier.lines.entries()) {
        if(i) await page.selectOption("#queues select",String(i));
        for (const [name, value] of Object.entries(report.tiers[key][line.id].scenarios)) {
          await page.locator('[data-case="'+name+'"]').evaluate(el=>el.click());
          const text = await page.locator(".q-a strong").innerText();
          assert.ok(Math.abs(parseFloat(text.replace("<",""))-value.ordinary.over10_pct) <= .1);
          const test = await page.locator(".q-b strong").innerText();
          assert.ok(Math.abs(parseFloat(test.replace("<",""))-value.protected.over10_pct) <= .1);
          assert.equal(await page.locator("button.q-row").count(),line.stops.length);
          await page.locator("button.q-row").first().click();
          assert.equal(await page.locator(".q-pin.current").getAttribute("data-pin"), "0");
        }
      }
      await close();
      assert.equal(await page.locator("dialog[open]").count(),0);
    }
    await page.evaluate(t=>window.WASL.setTier(t), results.meta.headline_budget_egp);
    await open();
    for(const [width,height] of [[1440,900],[1280,720],[390,844]]) {
      await page.setViewportSize({width,height});
      await page.waitForTimeout(300);
      await page.screenshot({path:"reference/queues-"+width+".jpg",quality:92});
      const sizes = await page.locator("#queues").evaluate(d=>[d.scrollWidth,d.clientWidth,d.scrollHeight,d.clientHeight]);
      console.log(width,sizes);
      assert.ok(sizes[0]<=sizes[1]+1);
      if(width>=1280) assert.ok(sizes[2]<=sizes[3]+1);
    }
    await close();
    await page.route("**/shuttle_replay.json",r=>r.fulfill({json:{generated_at:"old"}}));
    await page.reload();
    await page.waitForSelector("body[data-ready='1']");
    assert.equal(await page.locator("#open-queues").count(),0);
    assert.deepEqual(errors,[]);
    console.log("Budgets, loops, scenarios, stop selection, modal controls, layout and stale results passed.");
  } finally { await browser.close(); }
})();
