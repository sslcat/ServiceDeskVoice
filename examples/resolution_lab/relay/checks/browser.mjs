import { chromium } from "playwright";
import assert from "node:assert/strict";
import { pathToFileURL } from "node:url";
import { resolve } from "node:path";
const browser = await chromium.launch({ channel: "chrome" });
const errors = [];
try {
  const page = await browser.newPage({
    viewport: { width: 1240, height: 870 },
  });
  page.on("pageerror", (err) => errors.push(String(err)));
  page.setDefaultTimeout(3600);
  await page.goto(pathToFileURL(resolve("local/report.html")).href);
  const cells = page.locator("#matrix button");
  assert.equal(await cells.count(), 48);
  const readable = () =>
    page.evaluate(() => document.body.scrollWidth <= innerWidth);
  assert.equal(await readable(), true);
  await page.getByText(/Blocked · suggestion/).waitFor();
  await page.screenshot({ path: "local/report.png", fullPage: true });
  const tally = { pending: 0, clarify: 0, unsupported: 0 };
  for (const cell of await cells.all()) {
    await cell.click();
    assert.equal(await cell.getAttribute("aria-pressed"), "true");
    const state = await page.locator("#decision").getAttribute("class");
    assert.equal(state, await cell.getAttribute("class"));
    tally[state]++;
  }
  assert.deepEqual(tally, { pending: 12, clarify: 12, unsupported: 24 });
  await page.getByLabel("Next case").click();
  assert.equal(
    await page.locator("#code").innerText(),
    "CASE 01 / Unrelated edit",
  );
  await page.getByLabel("Previous case").click();
  assert.equal(
    await page.locator("#code").innerText(),
    "CASE 12 / Conflicting rules",
  );
  await page.setViewportSize({ width: 390, height: 850 });
  await page.mouse.move(0, 0);
  assert.equal(await readable(), true);
  await page.screenshot({ path: "local/phone.png", fullPage: true });
  assert.deepEqual(errors, []);
  console.log({
    chrome: browser.version(),
    widths: [1240, 390],
    tally,
    errors,
  });
} finally {
  await browser.close();
}
