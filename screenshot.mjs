import { chromium } from 'playwright';

const browser = await chromium.launch();
const ctx = await browser.newContext({ viewport: { width: 1920, height: 1080 } });
const page = await ctx.newPage();

await page.goto('http://localhost:3000');
await page.waitForTimeout(1000);
const loginForm = await page.$('form');
if (loginForm) {
  const inputs = await page.$$('input');
  if (inputs.length >= 2) {
    await inputs[0].fill('admin');
    await inputs[1].fill('admin');
    const btn = await page.$('button');
    if (btn) await btn.click();
    await page.waitForTimeout(2000);
  }
}

const target = process.argv[2] || '/conflicts';
const outfile = process.argv[3] || 'conflict-map.png';
await page.goto(`http://localhost:3000${target}`);
await page.waitForTimeout(6000);

await page.screenshot({ path: outfile, fullPage: false });
console.log('Screenshot saved to conflict-map.png');

await browser.close();
