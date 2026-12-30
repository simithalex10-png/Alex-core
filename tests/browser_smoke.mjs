import { chromium } from "playwright";
import assert from "node:assert/strict";

const baseURL = process.env.ALEX_TEST_BASE_URL || "http://127.0.0.1:8765";
const adminPassword = process.env.ALEX_TEST_ADMIN_PASSWORD || "ci-test-password";
const browser = await chromium.launch({ headless: true });
const mobileContext = await browser.newContext({
  viewport: { width: 390, height: 844 },
  isMobile: true,
  hasTouch: true,
  serviceWorkers: "block"
});
const page = await mobileContext.newPage();
const pageErrors = [];

page.on("pageerror", error => pageErrors.push(error.message));

try {
  const response = await page.goto(baseURL, { waitUntil: "domcontentloaded" });
  assert.equal(response?.status(), 200, "homepage must load");
  await page.locator("#chat.page.active").waitFor({ state: "visible" });
  assert.match(await page.locator("#pageTitle").innerText(), /Assistente de trabalho/);

  // The professional workspace must not expose the retired character experience.
  for (const selector of [
    '.nav button[data-page="companion"]',
    '.nav button[data-page="characters"]',
    '.nav button[data-page="adultStudio"]'
  ]) {
    assert.equal(await page.locator(selector).count(), 0, "retired character navigation must be absent: " + selector);
  }
  for (const selector of ["#companion", "#characters", "#adultStudio"]) {
    assert.equal(await page.locator(selector).isVisible(), false, "retired character page must remain hidden: " + selector);
  }

  const mobileDimensions = await page.evaluate(() => ({
    viewport: document.documentElement.clientWidth,
    content: document.documentElement.scrollWidth
  }));
  assert.ok(mobileDimensions.content <= mobileDimensions.viewport + 1, "mobile workspace must not overflow horizontally");

  await page.locator('[data-prompt]').first().click();
  assert.ok((await page.locator("#prompt").inputValue()).length > 0, "work quick prompt must populate composer");

  let chatPayload = null;
  await page.route("**/api/chat**", async route => {
    chatPayload = route.request().postDataJSON();
    await route.fulfill({
      status: 200,
      contentType: "application/json",
      body: JSON.stringify({ reply: "Resposta simulada do núcleo para o teste." })
    });
  });
  await page.locator("#prompt").fill("Teste funcional do envio de mensagem.");
  await page.locator("#chatForm button[type=submit]").click();
  try {
    await page.locator("#messages").getByText("Resposta simulada do núcleo para o teste.").waitFor({ state: "visible" });
  } catch (error) {
    const state = await page.evaluate(() => ({
      prompt: document.querySelector("#prompt")?.value,
      messages: document.querySelector("#messages")?.innerText,
      sendDisabled: document.querySelector("#send")?.disabled,
      pageTitle: document.querySelector("#pageTitle")?.textContent,
      activePage: document.querySelector(".page.active")?.id,
      chatHint: document.querySelector("#chatHint")?.textContent
    }));
    console.log("WORKSPACE_CHAT_DEBUG", JSON.stringify({ state, chatPayload, pageErrors }));
    throw error;
  }
  assert.equal(chatPayload?.message, "Teste funcional do envio de mensagem.", "chat form must send the typed message to the server");
  assert.equal(chatPayload?.character_id, "alex-core-default", "chat must use the professional ALEX CORE identity, not a retired character");
  await page.unroute("**/api/chat**");

  await page.reload({ waitUntil: "domcontentloaded" });
  await page.locator("#chat.page.active").waitFor({ state: "visible" });
  await page.locator("#messages").getByText("Teste funcional do envio de mensagem.").waitFor({ state: "visible" });
  await page.locator("#messages").getByText("Resposta simulada do núcleo para o teste.").waitFor({ state: "visible" });
  await page.locator("#clearChat").click();
  await page.locator("#messages").getByText("Teste funcional do envio de mensagem.").waitFor({ state: "detached" });

  await page.locator('.nav button[data-page="vision"]').click();
  await page.locator("#vision.page.active").waitFor({ state: "visible" });
  await page.locator("#visionClear").click();
  assert.equal(await page.locator("#visionPrompt").inputValue(), "");
  await page.locator("#visionPrompt").fill("Teste de autorização de geração.");
  await page.locator("#visionGenerate").click();
  await page.locator("#adminLogin.page.active").waitFor({ state: "visible" });

  await page.locator("#adminEntry").click();
  await page.locator("#adminLogin.page.active").waitFor({ state: "visible" });
  await page.locator("#accessPassword").fill(adminPassword);
  await page.locator("#accessForm button[type=submit]").click();
  await page.locator("#admin.page.active").waitFor({ state: "visible", timeout: 10000 });
  assert.equal(await page.locator("#adminNav").isHidden(), false, "admin navigation should unlock only after server authentication");

  for (const id of ["refreshGatewayStatus", "refreshProviderTelemetry", "refreshMemories", "refreshAgentTasks"]) {
    const control = page.locator("#" + id);
    if (await control.count() && await control.isVisible()) await control.click();
  }
  await page.locator("#logoutButton").click();
  await page.locator("#adminLogin.page.active").waitFor({ state: "visible" });
  assert.equal(await page.locator("#adminNav").isHidden(), true, "admin navigation must hide after logout");
  assert.deepEqual(pageErrors, [], "mobile browser must not emit uncaught JavaScript errors");

  const desktopContext = await browser.newContext({ viewport: { width: 1440, height: 900 }, serviceWorkers: "block" });\n  const desktop = await desktopContext.newPage();
  const desktopErrors = [];
  desktop.on("pageerror", error => desktopErrors.push(error.message));
  const desktopResponse = await desktop.goto(baseURL, { waitUntil: "domcontentloaded" });
  assert.equal(desktopResponse?.status(), 200, "desktop homepage must load");
  await desktop.locator("#chat.page.active").waitFor({ state: "visible" });
  for (const tab of ["chat", "vision"]) {
    await desktop.locator('.nav button[data-page="' + tab + '"]').click();
    await desktop.locator("#" + tab + ".page.active").waitFor({ state: "visible" });
    const dimensions = await desktop.evaluate(() => ({
      viewport: document.documentElement.clientWidth,
      content: document.documentElement.scrollWidth
    }));
    assert.ok(dimensions.content <= dimensions.viewport + 1, "desktop page " + tab + " must not overflow horizontally");
  }
  assert.deepEqual(desktopErrors, [], "desktop browser must not emit uncaught JavaScript errors");
  await desktopContext.close();

  console.log("Browser smoke passed: professional workspace entry, retired character UI removal, responsive navigation, work prompts, chat send/history, Vision authorization, admin authentication and logout.");
} finally {
  await browser.close();
}
