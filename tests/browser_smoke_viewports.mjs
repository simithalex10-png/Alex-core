import { chromium } from "playwright";
import assert from "node:assert/strict";

const baseURL = process.env.ALEX_TEST_BASE_URL || "http://127.0.0.1:8765";
const browser = await chromium.launch({
  headless: true,
  args: ["--use-gl=angle", "--use-angle=swiftshader", "--enable-webgl", "--ignore-gpu-blocklist", "--enable-unsafe-swiftshader"]
});
const errors = [];

const viewports = [
  { name: "small-phone", width: 320, height: 568, isMobile: true, hasTouch: true, mobileLayout: true },
  { name: "phone", width: 390, height: 844, isMobile: true, hasTouch: true, mobileLayout: true },
  { name: "phone-landscape", width: 844, height: 390, isMobile: true, hasTouch: true, mobileLayout: false },
  { name: "tablet-portrait", width: 768, height: 1024, isMobile: true, hasTouch: true, mobileLayout: false },
  { name: "tablet-landscape", width: 1024, height: 768, isMobile: false, hasTouch: true, mobileLayout: false }
];

async function checkResponsive(page, label) {
  const dimensions = await page.evaluate(() => ({
    viewport: document.documentElement.clientWidth,
    content: document.documentElement.scrollWidth
  }));
  assert.ok(
    dimensions.content <= dimensions.viewport + 1,
    label + " must not introduce horizontal overflow (" + dimensions.content + " > " + dimensions.viewport + ")"
  );
}

async function openPublicPage(page, tab) {
  const nav = page.locator('.nav button[data-page="' + tab + '"]');
  assert.equal(await nav.count(), 1, "navigation must expose " + tab);
  if (!(await nav.isVisible())) {
    const more = page.locator("#mobileMenuToggle");
    assert.equal(await more.isVisible(), true, "hidden " + tab + " must be reachable from the mobile More control");
    await more.click();
  }
  await nav.click();
  await page.locator("#" + tab + ".page.active").waitFor({ state: "visible" });
}

try {
  for (const viewport of viewports) {
    const page = await browser.newPage({
      viewport: { width: viewport.width, height: viewport.height },
      isMobile: viewport.isMobile,
      hasTouch: viewport.hasTouch
    });
    page.on("pageerror", error => errors.push(viewport.name + ": " + error.message));
    const response = await page.goto(baseURL, { waitUntil: "domcontentloaded" });
    assert.equal(response?.status(), 200, viewport.name + " homepage must load");
    await page.locator("#dashboard.page.active").waitFor({ state: "visible" });
    await checkResponsive(page, viewport.name + " dashboard");

    const more = page.locator("#mobileMenuToggle");
    if (viewport.mobileLayout) {
      assert.equal(await more.isVisible(), true, viewport.name + " must expose the More control");
      for (const tab of ["dashboard", "chat", "projects", "agents"]) {
        assert.equal(
          await page.locator('.nav button[data-page="' + tab + '"]').isVisible(),
          true,
          viewport.name + " bottom navigation must keep " + tab + " visible"
        );
      }
    } else {
      assert.equal(await more.isVisible(), false, viewport.name + " must hide the mobile More control");
      for (const tab of ["dashboard", "chat", "projects", "memory", "files", "tools", "agents", "agenda", "settings"]) {
        assert.equal(
          await page.locator('.nav button[data-page="' + tab + '"]').isVisible(),
          true,
          viewport.name + " desktop navigation must keep " + tab + " visible"
        );
      }
    }

    for (const tab of ["chat", "tools", "settings"]) {
      await openPublicPage(page, tab);
      await checkResponsive(page, viewport.name + " " + tab);
    }

    await page.locator("#adminEntry").click();
    await page.locator("#adminLogin.page.active").waitFor({ state: "visible" });
    await checkResponsive(page, viewport.name + " admin login");
    assert.equal(await page.locator("#admin.page.active").count(), 0, viewport.name + " admin must stay locked");

    const editor = await page.goto(baseURL + "/private-character-editor.html", { waitUntil: "domcontentloaded" });
    assert.equal(editor?.status(), 200, viewport.name + " private editor gate must load");
    await page.locator("#login").waitFor({ state: "visible" });
    await checkResponsive(page, viewport.name + " private editor gate");
    await page.close();
  }

  assert.deepEqual(errors, [], "viewport smoke must not emit uncaught JavaScript errors");
  console.log("Viewport smoke passed: 320px phone, 390px phone, phone landscape, tablet portrait and tablet landscape.");
} finally {
  await browser.close();
}
