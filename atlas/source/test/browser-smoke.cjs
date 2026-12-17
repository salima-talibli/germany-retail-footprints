// Optional native rendering check. Requires Playwright and its installed browser binaries.
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const { pathToFileURL } = require('node:url');
const { chromium, firefox, webkit } = require('playwright');

async function run(engine, file) {
  const browser = await engine.launch();
  try {
    const context = await browser.newContext({ offline: true });
    const page = await context.newPage();
    const errors = [];
    const requests = [];
    page.on('pageerror', err => errors.push(String(err)));
    page.on('request', request => {
      if (/^https?:/.test(request.url())) requests.push(request.url());
    });
    for (const width of [1440, 768, 390, 320]) {
      await page.setViewportSize({ width, height: width < 500 ? 800 : 900 });
      await page.goto(pathToFileURL(file).href);
      await page.waitForFunction(() => document.getElementById('kN')?.textContent === '400');
      assert.ok(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth));
      await page.locator('#search').fill('Berlin');
      assert.equal(await page.locator('#kN').innerText(), '6');
      await page.locator('#filterBtn').click();
      await page.locator('#scope').selectOption('all');
      assert.equal(await page.locator('#kN').innerText(), '12');
      await page.locator('#search').fill('no such store xqy17');
      await page.getByText('No matching records', {exact:true}).waitFor();
      await page.locator('#clearFilters').click();
      await page.locator('[data-case="garbsen"]').click();
      assert.match(await page.locator('#activeEvidence').innerText(), /0\.0999 m²/);
      await page.getByRole('button', {name:'Zoom to overlap', exact:true}).click();
      await page.locator('#layers input[value="context"]').uncheck();
      await page.locator('#shareBtn').click();
      const view = await page.locator('#viewCode').inputValue();
      await page.locator('[data-close="shareDialog"]').click();
      await page.locator('#reset').click();
      await page.locator('#shareBtn').click();
      await page.locator('#viewCode').fill(view);
      await page.locator('#openCode').click();
      assert.equal(await page.locator('#layers input[value="context"]').isChecked(), false);
      assert.equal(await page.locator('#siteHeading').innerText(), 'Garbsen');
      await page.locator('#backResults').click();
      await page.locator('#compareBtn').click();
      assert.equal(await page.locator('#comparison article').count(), 2);
      assert.equal(await page.locator('#comparison article').first().locator('svg > g').getAttribute('transform').then(t => t.split('scale(')[1]),
                   await page.locator('#comparison article').last().locator('svg > g').getAttribute('transform').then(t => t.split('scale(')[1]));
      await page.locator('#comparison article').last().getByRole('button').click();
      assert.equal(await page.locator('#siteHeading').innerText(), 'Berlin');
      const [download] = await Promise.all([
        page.waitForEvent('download'), page.locator('#exportBtn').click()
      ]);
      assert.equal(download.suggestedFilename(), 'TASK-CRE-35-filtered-stores.csv');
      await page.locator('#reset').click();
      await page.locator('#map').focus();
      await page.keyboard.press('Equal');
      await page.getByRole('button', {name:'Zoom out',exact:true}).click();
      console.log(engine.name(), width + ' px', 'passed');
    }
    assert.deepEqual(errors, []);
    assert.deepEqual(requests, []);
    await context.close();
  } finally {
    await browser.close();
  }
}

(async () => {
  const file = path.resolve(process.argv[2] || path.join(__dirname,'../../TASK-CRE-35-Footprint-Atlas.html'));
  assert.ok(fs.existsSync(file));
  const engines = {chromium, firefox, webkit};
  for (const name of (process.argv[3] || 'chromium').split(',')) {
    assert.ok(engines[name], 'Unknown Playwright engine '+name);
    await run(engines[name], file);
  }
})().catch(err => { console.error(err.message); process.exitCode = 1; });
