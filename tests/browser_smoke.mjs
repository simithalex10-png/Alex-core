import { chromium } from "playwright";
import assert from "node:assert/strict";

const baseURL = process.env.ALEX_TEST_BASE_URL || "http://127.0.0.1:8765";
const browser = await chromium.launch({ headless: true, args: ["--use-gl=angle", "--use-angle=swiftshader", "--enable-webgl", "--ignore-gpu-blocklist", "--enable-unsafe-swiftshader"] });
const errors = [];

async function checkResponsive(page, label) {
  const dimensions = await page.evaluate(() => ({
    viewport: document.documentElement.clientWidth,
    content: document.documentElement.scrollWidth
  }));
  assert.ok(dimensions.content <= dimensions.viewport + 1,
    label + " must not introduce horizontal overflow");
}

try {
  const mobile = await browser.newPage({
    viewport: { width: 390, height: 844 }, isMobile: true, hasTouch: true
  });
  mobile.on("pageerror", error => errors.push("mobile: " + error.message));
  const response = await mobile.goto(baseURL, { waitUntil: "domcontentloaded" });
  assert.equal(response?.status(), 200, "mobile homepage must load");
  await mobile.locator("#dashboard.page.active").waitFor({ state: "visible" });
  await checkResponsive(mobile, "mobile dashboard");
  for (const tab of ["dashboard", "chat", "agents", "agenda"]) {
    assert.equal(await mobile.locator('.nav button[data-page="' + tab + '"]').isVisible(), true,
      "mobile bottom navigation must keep " + tab + " visible");
  }
  assert.equal(await mobile.locator("#mobileMenuToggle").isVisible(), true,
    "mobile bottom navigation must expose the More control");

  const expectedTabs = ["dashboard", "chat", "projects", "memory", "files", "tools", "agents", "agenda", "settings"];
  for (const tab of expectedTabs) {
    const nav = mobile.locator('.nav button[data-page="' + tab + '"]');
    assert.equal(await nav.count(), 1, "main navigation must expose " + tab);
    if (tab !== "dashboard") {
      if (!(await nav.isVisible())) await mobile.locator("#mobileMenuToggle").click();
      await nav.click();
      if (tab === "agents" || tab === "memory" || tab === "projects" || tab === "files" || tab === "agenda") {
        await mobile.locator("#adminLogin.page.active").waitFor({ state: "visible" });
        assert.equal(await mobile.locator("#" + tab + ".page.active").count(), 0,
          tab + " workspace must require administrative authentication");
      } else {
        await mobile.locator("#" + tab + ".page.active").waitFor({ state: "visible" });
      }
    }
    await checkResponsive(mobile, "mobile page " + tab);
  }

  for (const retiredTab of ["companion", "characters", "vision", "adultStudio"]) {
    assert.equal(await mobile.locator('.nav button[data-page="' + retiredTab + '"]').count(), 0,
      retiredTab + " must not appear in the primary navigation");
  }

  await mobile.locator('.nav button[data-page="chat"]').click();
  await mobile.locator("#chat.page.active").waitFor({ state: "visible" });
  const prompt = mobile.locator("#prompt");
  if (await mobile.locator("[data-prompt]").count()) {
    await mobile.locator("[data-prompt]").first().click();
    assert.ok((await prompt.inputValue()).length > 0, "quick prompt must populate the composer");
  }

  let chatPayload = null;
  await mobile.route("**/api/chat", async route => {
    chatPayload = route.request().postDataJSON();
    await route.fulfill({
      status: 200,
      contentType: "application/json",
      body: JSON.stringify({ reply: "Resposta simulada do núcleo para o teste." })
    });
  });
  await prompt.fill("Teste funcional do envio de mensagem.");
  await mobile.locator("#chatForm button[type=submit]").click();
  await mobile.locator("#messages").getByText("Resposta simulada do núcleo para o teste.").waitFor({ state: "visible" });
  assert.equal(chatPayload?.message, "Teste funcional do envio de mensagem.",
    "chat form must send the typed message to the server");
  await mobile.unroute("**/api/chat");

  await mobile.locator("#adminEntry").click();
  await mobile.locator("#adminLogin.page.active").waitFor({ state: "visible" });
  assert.equal(await mobile.locator("#admin.page.active").count(), 0,
    "admin dashboard must remain locked before authentication");

  assert.deepEqual(errors, [], "mobile browser must not emit uncaught JavaScript errors");

  const desktop = await browser.newPage({ viewport: { width: 1440, height: 900 } });
  desktop.on("pageerror", error => errors.push("desktop: " + error.message));
  const desktopResponse = await desktop.goto(baseURL, { waitUntil: "domcontentloaded" });
  assert.equal(desktopResponse?.status(), 200, "desktop homepage must load");
  await desktop.locator("#dashboard.page.active").waitFor({ state: "visible" });
  await checkResponsive(desktop, "desktop dashboard");
  for (const tab of expectedTabs.slice(1)) {
    await desktop.locator('.nav button[data-page="' + tab + '"]').click();
    if (tab === "agents" || tab === "memory" || tab === "projects" || tab === "files" || tab === "agenda") {
      await desktop.locator("#adminLogin.page.active").waitFor({ state: "visible" });
      assert.equal(await desktop.locator("#" + tab + ".page.active").count(), 0,
        tab + " workspace must require administrative authentication");
    } else {
      await desktop.locator("#" + tab + ".page.active").waitFor({ state: "visible" });
    }
    await checkResponsive(desktop, "desktop page " + tab);
  }
  assert.deepEqual(errors, [], "desktop browser must not emit uncaught JavaScript errors");

  console.log("Browser smoke passed: current main navigation, mobile and desktop responsive layout, quick prompt, chat request, and server-gated admin entry.");
} finally {
  await browser.close();
}
