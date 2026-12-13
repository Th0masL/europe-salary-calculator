// Run from the repository root with playwright-core and Chrome installed.
const {chromium} = require("playwright-core");
const assert = require("node:assert/strict");
const http = require("node:http");
const fs = require("node:fs");
const path = require("node:path");

const server = http.createServer((req, res) => {
  const name = new URL(req.url, "http://localhost").pathname.slice(1) || "index.html";
  if (!/^(index\.html|app\.js|styles\.css|tokens\.css|data\/(formula|cost_of_living)\.js)$/.test(name)) {
    res.writeHead(404).end();
    return;
  }
  res.setHeader("Content-Type", {".js":"application/javascript",".css":"text/css",".html":"text/html"}[path.extname(name)]);
  res.end(fs.readFileSync(name));
});

async function check(browser, url, width, colorScheme) {
  const page = await browser.newPage({viewport:{width, height:850}, colorScheme});
  page.setDefaultTimeout(4000);
  const errors = [];
  page.on("pageerror", e => errors.push(e.message));
  let release;
  const delayed = new Promise(resolve => { release = resolve; });
  let calls = 0;
  await page.route("https://data-api.ecb.europa.eu/**", async route => {
    calls++;
    await delayed;
    await route.fulfill({body:"TIME_PERIOD,OBS_VALUE\n2026-12-11,1.15",
      headers:{"access-control-allow-origin":"*"}});
  });
  await page.goto(url);
  const count = async n => assert.equal(await page.locator(".cname").count(), n);
  await count(37);
  await page.fill("#eurUsdRate", "1.25");
  await page.locator("#eurUsdRate").blur();
  release();
  await page.waitForSelector("#useLatestFx:enabled");
  assert.equal(await page.inputValue("#eurUsdRate"), "1.2500");
  await page.check("#showCities");
  await count(54);
  await page.fill("#search","Barc|Paris|Chica");
  await count(3);
  await page.check("#euOnly");
  await count(2);
  await page.uncheck("#euOnly");
  await page.selectOption("#reference","Estonia");
  await page.check("#showLivingCosts");
  assert.deepEqual(await page.locator("th.comparison-col").allTextContents(),
    ["Net vs Tallinn", "After costs vs Tallinn"]);
  const after = 'th[data-sort="surplusDifference"]';
  const deltas = page.locator("td.comparison-col:last-child");
  if (width <= 520) {
    await page.selectOption("#sortField","surplusDifference");
    await page.click("#sortDirection");
  } else {
    await page.click(after);
    await page.click(after);
  }
  const before = await deltas.allTextContents();
  assert.equal(before.length, 3);
  assert(!before.includes("—"));
  await page.reload();
  await count(3);
  assert.equal(await page.inputValue("#sortField"),"surplusDifference");
  assert.equal(await page.getAttribute(after,"aria-sort"),"ascending");
  assert.deepEqual(await deltas.allTextContents(),before);
  assert.equal(calls,1);
  assert(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth));
  await page.click(".cname");
  assert.match(await page.innerText("#breakdown"),/Employee contributions/);
  await page.keyboard.press("Escape");
  await page.fill("#search","[");
  await count(0);
  await page.fill("#search","^Tallinn$");
  assert.deepEqual(await page.locator("td.comparison-col").allTextContents(), ["€0", "€0"]);
  await page.click("[data-mode=gross]");
  await page.fill("#search","^Paris$");
  const living = require("../data/cost_of_living.json").costOfLiving;
  const netAt100k = name => require("../data/formula.json").countries.find(c => c.name === name)
    .points.find(p => p.gross === 100000).net;
  const gap = netAt100k("France") - netAt100k("Estonia");
  const signed = n => (n < 0 ? "−" : n > 0 ? "+" : "") + "€" + Math.abs(n).toLocaleString("en-IE");
  assert.deepEqual(await page.locator("td.comparison-col").allTextContents(),
    [signed(gap), signed(gap - living.France + living.Estonia)]);
  assert.match(await page.innerText("td.surplus"), /^€/);
  await page.click("[data-mode=net]");
  await page.fill("#amount", String(living.France - 1000));
  assert.equal(await page.innerText("td.surplus"), "−€1,000");
  await page.fill("#amount", "100000");
  await page.click("[data-mode=gross]");
  await page.fill("#search","^Tallinn$");
  await page.uncheck("#showLivingCosts");
  assert.equal(await page.locator("td.comparison-col").count(), 1);
  assert.equal(await page.innerText("td.comparison-col"),"€0");
  await page.click("[data-mode=gross]");
  await page.fill("#amount","10000");
  assert.match(await page.innerText("#rangeNotice"),/outside/);
  await page.click(".cname");
  assert.match(await page.innerText("#breakdown"),/20,000/);
  await page.keyboard.press("Escape");
  await page.fill("#amount","100000");
  await page.click("[data-currency=USD]");
  await page.check("#showMonthly");
  assert.match(await page.innerText(".val-net"),/\$/);
  await page.click("#useLatestFx");
  await page.waitForSelector("#useLatestFx:enabled");
  assert.equal(await page.inputValue("#eurUsdRate"),"1.1500");
  await page.reload();
  assert.equal(calls,2);
  assert.deepEqual(errors,[]);
  await page.close();
  console.log(width,colorScheme,"passed");
}

server.listen(0,"127.0.0.1",async () => {
  let browser;
  try {
    browser = await chromium.launch({channel:"chrome"});
    for (const width of [375,1440]) for (const theme of ["light","dark"])
      await check(browser,"http://127.0.0.1:" + server.address().port,width,theme);
  } finally {
    if (browser) await browser.close();
    server.close();
  }
});
