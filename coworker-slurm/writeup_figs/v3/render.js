// node render.js <html> <out.png> : screenshot the .fig element at 2x
const { chromium } = require('playwright');
(async () => {
  const [html, out] = process.argv.slice(2);
  const b = await chromium.launch(); const p = await b.newPage({ deviceScaleFactor: 2, viewport: { width: 1600, height: 1200 } });
  const [f, q] = html.split('?'); await p.goto('file://' + require('path').resolve(f) + (q ? '?' + q : '')); await p.evaluate(() => document.fonts.ready);
  await p.locator('.fig').screenshot({ path: out }); await b.close();
})();
