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
    viewport: { width: 390, height: 844 }, isMobile: true, hasTouch: true, acceptDownloads: true
  });
  mobile.on("pageerror", error => errors.push("mobile: " + error.message));
  const response = await mobile.goto(baseURL, { waitUntil: "domcontentloaded" });
  assert.equal(response?.status(), 200, "mobile homepage must load");
  await mobile.locator("#dashboard.page.active").waitFor({ state: "visible" });
  await checkResponsive(mobile, "mobile dashboard");
  for (const tab of ["dashboard", "chat", "projects", "agents"]) {
    assert.equal(await mobile.locator('.nav button[data-page="' + tab + '"]').isVisible(), true,
      "mobile bottom navigation must keep " + tab + " visible");
  }
  assert.equal(await mobile.locator("#mobileMenuToggle").isVisible(), true,
    "mobile bottom navigation must expose the More control");
  assert.equal(await mobile.locator(".mobile-brand").isVisible(), true,
    "compact iPhone header brand must stay visible");
  assert.equal(await mobile.locator(".top-heading").isVisible(), false,
    "compact iPhone header must keep the page heading collapsed");
  for (const hiddenTab of ["memory", "files", "knowledge", "tools", "agenda", "settings", "diagnostics", "training", "incidents", "indicators", "reports", "sectors", "admin"]) {
    assert.equal(await mobile.locator('.nav button[data-page="' + hiddenTab + '"]').isVisible(), false,
      "collapsed mobile menu must hide " + hiddenTab);
  }

  const expectedTabs = ["dashboard", "chat", "projects", "memory", "files", "knowledge", "tools", "agents", "agenda", "settings", "diagnostics", "training", "incidents", "indicators", "reports", "sectors"];
  for (const tab of expectedTabs) {
    const nav = mobile.locator('.nav button[data-page="' + tab + '"]');
    assert.equal(await nav.count(), 1, "main navigation must expose " + tab);
    if (tab !== "dashboard") {
      if (!(await nav.isVisible())) await mobile.locator("#mobileMenuToggle").click();
      await nav.click();
      if (tab === "agents" || tab === "memory" || tab === "projects" || tab === "files" || tab === "knowledge" || tab === "agenda" || tab === "training" || tab === "incidents" || tab === "sectors") {
        await mobile.locator("#adminLogin.page.active").waitFor({ state: "visible" });
        assert.equal(await mobile.locator("#" + tab + ".page.active").count(), 0,
          tab + " workspace must require administrative authentication");
      } else {
        await mobile.locator("#" + tab + ".page.active").waitFor({ state: "visible" });
        if (tab === "diagnostics") {
          await mobile.locator("#diagnosticsSteps .diagnostics-step").first().waitFor({ state: "visible" });
          assert.equal(await mobile.locator("#diagnosticsSteps .diagnostics-step").count(), 10,
            "diagnostics must render the 10 operational steps");
          assert.equal(await mobile.getByText("1.846").count(), 0,
            "diagnostics must not invent mockup figures");
        }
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
  const sendBox = await mobile.locator("#chatForm button[type=submit]").boundingBox();
  const chatNavBox = await mobile.locator(".nav").boundingBox();
  assert.ok(sendBox && chatNavBox && sendBox.y + sendBox.height <= chatNavBox.y + 1,
    "chat send control must stay visible above the iPhone tab bar");
  await mobile.locator("#chatForm button[type=submit]").click();
  await mobile.locator("#messages").getByText("Resposta simulada do núcleo para o teste.").waitFor({ state: "visible" });
  assert.equal(chatPayload?.message, "Teste funcional do envio de mensagem.",
    "chat form must send the typed message to the server");
  assert.equal(await mobile.getByRole("button", { name: "Copiar resposta" }).count() > 0, true,
    "assistant reply must keep the copy control");
  assert.equal(await mobile.locator("#chatAttachButton").isVisible(), true,
    "chat composer must expose the attach control");
  await mobile.locator("#chatHistoryToggle").click();
  assert.match(await mobile.locator("#chatHistoryList").innerText(), /Entre na sua conta|Nenhuma conversa persistida|Histórico indisponível/,
    "chat history must show a real empty or auth state, never demo conversations");
  await mobile.locator("#chatHistoryToggle").click();
  await mobile.unroute("**/api/chat");
  await mobile.route("**/api/chat", async route => {
    await route.fulfill({
      status: 200,
      contentType: "application/json",
      body: JSON.stringify({
        reply: "Informação de documento: use o POP recuperado.",
        citations: [{ id: "doc-smoke-1", title: "POP Smoke", excerpt: "Trecho real recuperado do documento de teste." }]
      })
    });
  });
  await prompt.fill("Qual o procedimento citado?");
  await mobile.locator("#chatForm button[type=submit]").click();
  await mobile.locator("#messages").getByText("Informação de documento: use o POP recuperado.").waitFor({ state: "visible" });
  await mobile.locator("[data-citation-id='doc-smoke-1']").click();
  await mobile.locator("#chatSourcePanel").waitFor({ state: "visible" });
  assert.match(await mobile.locator("#chatSourceExcerpt").innerText(), /Trecho real recuperado do documento de teste/,
    "clicking a citation must open the recovered excerpt");
  await mobile.locator("#chatSourceClose").click();
  await mobile.unroute("**/api/chat");

  await mobile.locator("#adminEntry").click();
  await mobile.locator("#adminLogin.page.active").waitFor({ state: "visible" });
  assert.equal(await mobile.locator("#admin.page.active").count(), 0,
    "admin dashboard must remain locked before authentication");
  const passwordBox = await mobile.locator("#accessPassword").boundingBox();
  const navBox = await mobile.locator(".nav").boundingBox();
  assert.ok(passwordBox && navBox && passwordBox.y + passwordBox.height <= navBox.y + 1,
    "admin password field must stay visible above the iPhone tab bar");

  const json = value => ({status:200,contentType:"application/json",body:JSON.stringify(value)});
  await mobile.route("**/api/admin/database/backup", route => route.fulfill({
    status:200,contentType:"application/zip",
    headers:{"Content-Disposition":'attachment; filename="alex-core-backup-test.zip"',"X-Backup-Verified":"true","X-Backup-SHA256":"abc123"},
    body:Buffer.from("test-zip-content")
  }));
  await mobile.route("**/api/status", route => route.fulfill(json({
    session_token:"ci-dashboard-session",database:true,database_configured:true,ollama:false,models:[],
    providers:[{id:"gemini",label:"Google Gemini",configured:true}]
  })));
  await mobile.route("**/api/characters", async route => {
    if (route.request().method() === "POST") return route.fulfill(json({id:"alex-core-default"}));
    return route.fulfill(json({characters:[]}));
  });
  await mobile.route("**/api/conversations**", async route => {
    const url = new URL(route.request().url());
    if (url.searchParams.has("id")) return route.fulfill(json({conversation:{
      id:"conv-1",character_id:"alex-core-default",title:"Conversa de teste",
      messages:[{role:"user",content:"Pergunta anterior."},{role:"assistant",content:"Resposta do histórico simulado."}]
    }}));
    if (route.request().method() === "POST") return route.fulfill(json({id:"conv-1"}));
    return route.fulfill(json({conversations:[{id:"conv-1",title:"Conversa de teste",updated_at:"2026-12-30T12:00:00Z"}]}));
  });
  await mobile.route("**/api/projects**", route => route.fulfill(json({projects:[{id:"project-1",name:"Projeto teste",status:"active"}]})));
  await mobile.route("**/api/memory**", route => route.fulfill(json({memories:[
    {id:"m1",character_id:"alex-core-default",content:"Memória um",category:"notes",importance:3,is_permanent:true,updated_at:"2026-12-30T12:00:00Z"},
    {id:"m2",character_id:"alex-core-default",content:"Memória dois",category:"notes",importance:4,is_permanent:true,updated_at:"2026-12-30T12:00:00Z"}
  ]})));
  await mobile.route("**/api/agents/tasks**", route => route.fulfill(json({tasks:[
    {id:"task-1",agent_id:"developer",title:"Tarefa real de teste",status:"running",progress:55,updated_at:"2026-12-30T12:00:00Z",steps_total:2,steps_done:1}
  ]})));
  await mobile.route("**/api/agents/worker", route => route.fulfill(json({running:true,paused:false,worker_count:1,workers:[],max_concurrency:1})));
  await mobile.route("**/api/agents/tools", route => route.fulfill(json({tools:[]})));
  await mobile.route("**/api/agents/messages", route => route.fulfill(json({messages:[]})));
  await mobile.route("**/api/agents", route => route.fulfill(json({agents:[]})));
  await mobile.route("**/api/provider-telemetry**", route => route.fulfill(json({items:[
    {provider:"Gemini",model:"gemini-3.8-flash",input_tokens:300,output_tokens:200,result:"success"},
    {provider:"OpenAI",model:"gpt-6",input_tokens:500,output_tokens:200,result:"success"}
  ]})));
  await mobile.route("**/api/provider-routing", route => route.fulfill(json({providers:[]})));

  await mobile.locator("#accessPassword").fill("ci-test-password");
  await mobile.locator("#accessForm button[type=submit]").click();
  await mobile.locator("#admin.page.active").waitFor({state:"visible"});
  const [backupDownload] = await Promise.all([
    mobile.waitForEvent("download"),
    mobile.locator("#downloadDatabaseBackup").click()
  ]);
  assert.equal(backupDownload.suggestedFilename(), "alex-core-backup-test.zip",
    "admin backup control must download the verified archive");
  assert.match(await mobile.locator("#databaseBackupStatus").textContent(), /SHA-256: abc123/,
    "admin backup control must display the archive checksum");
  await mobile.locator('.nav button[data-page="dashboard"]').click();
  await mobile.waitForFunction(() => document.querySelector("#dashboardKpiConversations")?.textContent === "1");
  assert.equal(await mobile.locator("#dashboardKpiProjects").textContent(), "1",
    "dashboard must display project count from the authenticated API");
  assert.equal(await mobile.locator("#dashboardKpiMemories").textContent(), "2",
    "dashboard must display memory count from the authenticated API");
  assert.equal(await mobile.locator("#dashboardKpiAgents").textContent(), "1",
    "dashboard must display the real worker count");
  assert.notEqual(await mobile.locator("#dashboardKpiUsage").textContent(), "—",
    "dashboard must calculate token usage from provider telemetry");
  assert.equal(await mobile.locator("#dashboardServiceSummary").textContent(), "5/5 serviços disponíveis",
    "dashboard must derive service health from API responses");
  await mobile.locator("#notificationsButton").click();
  await mobile.locator("#notificationsPanel").getByText("Tudo em ordem. Nenhum alerta ativo.").waitFor();
  await mobile.locator("#notificationsClose").click();
  await mobile.locator("#globalSearchFocus").click();
  await mobile.locator("#globalSearch").fill("projeto teste");
  await mobile.locator("#globalSearch").press("Enter");
  await mobile.locator("#globalSearchResults").getByText("Projeto teste").waitFor();
  await mobile.locator('[data-search-kind="project"]').click();
  await mobile.locator("#projects.page.active").waitFor({state:"visible"});
  await mobile.locator('.nav button[data-page="dashboard"]').click();
  await mobile.locator("#dashboard.page.active").waitFor({state:"visible"});
  assert.equal(await mobile.locator("#dashboardConversationList").getByText("Conversa de teste").count(), 1,
    "dashboard must render recent persisted conversations");
  assert.equal(await mobile.locator("#dashboardAgentList").getByText("Tarefa real de teste").count(), 1,
    "dashboard must render real agent tasks");
  assert.equal(await mobile.locator("#dashboardModelList").getByText(/gemini-3.8-flash/).count(), 1,
    "dashboard must render provider model telemetry");
  await mobile.locator('[data-dashboard-conversation="conv-1"]').click();
  await mobile.locator("#chat.page.active").waitFor({state:"visible"});
  await mobile.locator("#messages").getByText("Resposta do histórico simulado.").waitFor({state:"visible"});
  await mobile.locator("#adminEntry").click();
  await mobile.locator("#admin.page.active").waitFor({state:"visible"});
  await mobile.locator("#logoutButton").click();
  await mobile.locator("#adminLogin.page.active").waitFor({state:"visible"});
  assert.equal(await mobile.locator("#dashboardKpiConversations").textContent(), "Privado",
    "ending the admin session must clear private dashboard metrics");
  assert.equal(await mobile.locator("#notificationsPanel").isHidden(), true,
    "ending the admin session must close notifications");

  await mobile.locator('.nav button[data-page="chat"]').click();
  await mobile.locator("#chat.page.active").waitFor({ state: "visible" });
  await mobile.locator("#memoryNotes").fill("nota persistida pelo teste");
  await mobile.locator("#saveSettings").click();
  assert.equal(await mobile.evaluate(() => localStorage.getItem("alex_memory")), JSON.stringify("nota persistida pelo teste"),
    "save settings must persist the notes field");
  await mobile.locator("#notificationsButton").click();
  const notificationsBox = await mobile.locator("#notificationsPanel").boundingBox();
  assert.ok(notificationsBox && notificationsBox.x >= 0 && notificationsBox.x + notificationsBox.width <= 391,
    "notifications panel must stay inside the mobile viewport");
  await mobile.locator("#notificationsClose").click();
  await mobile.locator('.nav button[data-page="tools"]').click({ trial: true }).catch(() => {});
  if (!(await mobile.locator('.nav button[data-page="tools"]').isVisible())) await mobile.locator("#mobileMenuToggle").click();
  await mobile.locator('.nav button[data-page="tools"]').click();
  await mobile.locator("#tools.page.active").waitFor({ state: "visible" });
  await mobile.locator("#toolsSearchFocus").click();
  assert.equal(await mobile.locator("#globalSearch").isVisible(), true, "tools search shortcut must expand workspace search");

  for (const width of [320, 375, 430]) {
    await mobile.setViewportSize({ width, height: 844 });
    await mobile.locator('.nav button[data-page="dashboard"]').click();
    await mobile.locator("#dashboard.page.active").waitFor({ state: "visible" });
    await checkResponsive(mobile, "mobile dashboard " + width);
    assert.equal(await mobile.locator(".mobile-brand").isVisible(), true, "compact brand must stay visible at " + width);
    assert.equal(await mobile.locator('.nav button[data-page="settings"]').isVisible(), false,
      "collapsed menu must hide settings at " + width);
  }

  assert.deepEqual(errors, [], "mobile browser must not emit uncaught JavaScript errors");

  const desktop = await browser.newPage({ viewport: { width: 1440, height: 900 } });
  desktop.on("pageerror", error => errors.push("desktop: " + error.message));
  const desktopResponse = await desktop.goto(baseURL, { waitUntil: "domcontentloaded" });
  assert.equal(desktopResponse?.status(), 200, "desktop homepage must load");
  await desktop.locator("#dashboard.page.active").waitFor({ state: "visible" });
  await checkResponsive(desktop, "desktop dashboard");
  for (const tab of expectedTabs.slice(1)) {
    await desktop.locator('.nav button[data-page="' + tab + '"]').click();
    if (tab === "agents" || tab === "memory" || tab === "projects" || tab === "files" || tab === "knowledge" || tab === "agenda" || tab === "training" || tab === "incidents" || tab === "sectors") {
      await desktop.locator("#adminLogin.page.active").waitFor({ state: "visible" });
      assert.equal(await desktop.locator("#" + tab + ".page.active").count(), 0,
        tab + " workspace must require administrative authentication");
    } else {
      await desktop.locator("#" + tab + ".page.active").waitFor({ state: "visible" });
    }
    await checkResponsive(desktop, "desktop page " + tab);
  }
  await desktop.locator('.nav button[data-page="chat"]').click();
  await desktop.locator("#chat.page.active").waitFor({ state: "visible" });
  assert.equal(await desktop.locator("#chatHistoryPanel").isVisible(), true,
    "desktop chat must show the conversation history panel");
  assert.equal(await desktop.locator("#chatAttachButton").isVisible(), true,
    "desktop chat must expose the attach control");
  assert.match(await desktop.locator("#chatHistoryList").innerText(), /Entre na sua conta|Nenhuma conversa persistida|Histórico indisponível/,
    "desktop chat history must stay empty or authenticated, without demo conversations");
  assert.deepEqual(errors, [], "desktop browser must not emit uncaught JavaScript errors");

  console.log("Browser smoke passed: current main navigation, mobile and desktop responsive layout, quick prompt, chat request, and server-gated admin entry.");
} finally {
  await browser.close();
}
