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
  const createdIncident = await pageA.evaluate(async (title) => {
    const token = sessionStorage.getItem("alex_user_session");
    const response = await fetch("/api/incidents", {
      method: "POST",
      headers: { "Content-Type": "application/json", "X-Alex-User-Session": token },
      body: JSON.stringify({ title, description: "somente a conta A", severity: "high", status: "open" })
    });
    return { status: response.status, body: await response.json() };
  }, secret);
  assert.equal(createdIncident.status, 201, "account A must persist an open incident");
  await pageA.locator('.nav button[data-page="dashboard"]').click();
  await pageA.locator("#dashboard.page.active").waitFor({ state: "visible" });
  await pageA.locator("#dashboardRefresh").click();
  await pageA.waitForFunction(() => document.querySelector("#dashboardKpiOpenIncidents")?.textContent === "1");
  assert.equal(await pageA.locator("#dashboardIncidentList").getByText(secret).count(), 1,
    "account A dashboard must show its own open incident");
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
  await pageB.locator('.nav button[data-page="dashboard"]').click();
  await pageB.locator("#dashboard.page.active").waitFor({ state: "visible" });
  await pageB.locator("#dashboardRefresh").click();
  await pageB.waitForFunction(() => document.querySelector("#dashboardKpiOpenIncidents")?.textContent === "0");
  assert.equal(await pageB.locator("#dashboardIncidentList").getByText(secret).count(), 0,
    "account B dashboard must not show account A incidents");
  assert.equal(await pageB.locator("#dashboardIncidentList").getByText("Nenhuma ocorrência aberta").count(), 1,
    "account B dashboard must show an empty state when it has no open incidents");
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
