import { chromium } from "playwright";
import assert from "node:assert/strict";

const baseURL = process.env.ALEX_TEST_BASE_URL || "http://127.0.0.1:8766";
const registrationCode = process.env.ALEX_TEST_REGISTRATION_CODE || "";
assert.ok(registrationCode, "ALEX_TEST_REGISTRATION_CODE is required");

const browser = await chromium.launch({ headless: true });
const secret = "segredo-conta-a-" + Date.now();

async function openSettings(page) {
  await page.goto(baseURL, { waitUntil: "domcontentloaded" });
  const settings = page.locator('.nav button[data-page="settings"]');
  if (!(await settings.isVisible())) await page.locator("#mobileMenuToggle").click();
  await settings.click();
  await page.locator("#accountPanel").waitFor({ state: "visible" });
}

async function registerAndLogin(page, username, password) {
  await openSettings(page);
  await page.locator("#accountRegisterUsername").fill(username);
  await page.locator("#accountRegisterPassword").fill(password);
  await page.locator("#accountRegisterCode").fill(registrationCode);
  await page.locator("#accountRegisterButton").click();
  await page.locator("#accountStatus").filter({ hasText: "Conta criada" }).waitFor();
  await page.locator("#accountUsername").fill(username);
  await page.locator("#accountPassword").fill(password);
  await page.locator("#accountLoginButton").click();
  await page.locator("#accountStatus").filter({ hasText: "Conta conectada: " + username }).waitFor();
}

async function saveMemory(page, content) {
  const memory = page.locator('.nav button[data-page="memory"]');
  if (!(await memory.isVisible())) await page.locator("#mobileMenuToggle").click();
  await memory.click();
  await page.locator("#memoryNewButton").click();
  await page.locator("#memoryContent").fill(content);
  await page.locator("#memorySaveButton").click();
  await page.locator("#memoryList").filter({ hasText: content }).waitFor();
}

try {
  const password = "correct-horse-battery";
  const userA = "alice" + Date.now().toString(36);
  const userB = "bob" + Date.now().toString(36);

  const pageA = await browser.newPage({ viewport: { width: 1280, height: 800 } });
  await registerAndLogin(pageA, userA, password);
  await saveMemory(pageA, secret);
  const conversation = await pageA.evaluate(async (text) => {
    const token = sessionStorage.getItem("alex_user_session");
    const response = await fetch("/api/conversations", {
      method: "POST",
      headers: { "Content-Type": "application/json", "X-Alex-User-Session": token },
      body: JSON.stringify({
        character_id: "alex-core-default",
        title: "Privada A",
        messages: [{ role: "user", content: text }]
      })
    });
    return response.json();
  }, secret);
  assert.ok(conversation.id, "account A must save a conversation");

  const pageB = await browser.newPage({ viewport: { width: 390, height: 844 }, isMobile: true, hasTouch: true });
  await registerAndLogin(pageB, userB, password);
  const memory = pageB.locator('.nav button[data-page="memory"]');
  if (!(await memory.isVisible())) await pageB.locator("#mobileMenuToggle").click();
  await memory.click();
  await pageB.locator("#memoryStatus").waitFor();
  const memoryText = await pageB.locator("#memoryList").innerText();
  assert.equal(memoryText.includes(secret), false, "account B must not see account A memory in the UI");

  const crossed = await pageB.evaluate(async (conversationId) => {
    const token = sessionStorage.getItem("alex_user_session");
    const headers = { "X-Alex-User-Session": token, Accept: "application/json" };
    const conversation = await fetch("/api/conversations?id=" + encodeURIComponent(conversationId), { headers });
    const history = await fetch("/api/memory/history?character_id=alex-core-default", { headers });
    return {
      conversationStatus: conversation.status,
      conversationBody: await conversation.text(),
      historyStatus: history.status,
      historyBody: await history.text()
    };
  }, conversation.id);
  assert.equal(crossed.conversationStatus, 404);
  assert.equal(crossed.conversationBody.includes(secret), false);
  assert.equal(crossed.historyStatus, 200);
  assert.equal(crossed.historyBody.includes(secret), false);

  await pageA.locator('.nav button[data-page="settings"]').click();
  await pageA.locator("#accountLogoutButton").click();
  await pageA.locator("#accountStatus").filter({ hasText: "Nenhuma conta conectada" }).waitFor();
  console.log("Account isolation browser flow passed.");
} finally {
  await browser.close();
}
