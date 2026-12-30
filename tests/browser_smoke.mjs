import { chromium } from "playwright";
import assert from "node:assert/strict";

function makeExternalGltfFiles() {
  const positions = Buffer.alloc(36);
  [0, 0, 0, 1, 0, 0, 0, 1, 0].forEach((value, index) => positions.writeFloatLE(value, index * 4));
  const indices = Buffer.alloc(6);
  [0, 1, 2].forEach((value, index) => indices.writeUInt16LE(value, index * 2));
  const binary = Buffer.concat([positions, indices]);
  const document = {
    asset: { version: "2.0", generator: "ALEX CORE external GLTF smoke" },
    scene: 0,
    scenes: [{ nodes: [0] }],
    nodes: [{ mesh: 0, name: "FrierenExternalSmokeMesh" }],
    meshes: [{ name: "FrierenExternalSmokeMesh", primitives: [{ attributes: { POSITION: 0 }, indices: 1, material: 0 }] }],
    materials: [{ pbrMetallicRoughness: { baseColorFactor: [0.65, 0.8, 1, 1] } }],
    buffers: [{ uri: "smoke.bin", byteLength: 42 }],
    bufferViews: [
      { buffer: 0, byteOffset: 0, byteLength: 36, target: 34962 },
      { buffer: 0, byteOffset: 36, byteLength: 6, target: 34963 }
    ],
    accessors: [
      { bufferView: 0, componentType: 5126, count: 3, type: "VEC3", min: [0, 0, 0], max: [1, 1, 0] },
      { bufferView: 1, componentType: 5123, count: 3, type: "SCALAR", min: [0], max: [2] }
    ]
  };
  return [
    { name: "frieren-external.gltf", mimeType: "model/gltf+json", buffer: Buffer.from(JSON.stringify(document)) },
    { name: "smoke.bin", mimeType: "application/octet-stream", buffer: binary }
  ];
}

function makeMinimalGlb() {
  const positions = Buffer.alloc(36);
  const vertices = [0, 0, 0, 1, 0, 0, 0, 1, 0];
  vertices.forEach((value, index) => positions.writeFloatLE(value, index * 4));
  const indices = Buffer.alloc(6);
  [0, 1, 2].forEach((value, index) => indices.writeUInt16LE(value, index * 2));
  const binary = Buffer.concat([positions, indices, Buffer.alloc(2)]);
  const document = {
    asset: { version: "2.0", generator: "ALEX CORE browser smoke" },
    scene: 0,
    scenes: [{ nodes: [0] }],
    nodes: [{ mesh: 0, name: "FrierenSmokeMesh" }],
    meshes: [{ name: "FrierenSmokeMesh", primitives: [{ attributes: { POSITION: 0 }, indices: 1, material: 0 }] }],
    materials: [{ pbrMetallicRoughness: { baseColorFactor: [0.75, 0.65, 1, 1], metallicFactor: 0.1, roughnessFactor: 0.7 } }],
    buffers: [{ byteLength: 42 }],
    bufferViews: [
      { buffer: 0, byteOffset: 0, byteLength: 36, target: 34962 },
      { buffer: 0, byteOffset: 36, byteLength: 6, target: 34963 }
    ],
    accessors: [
      { bufferView: 0, componentType: 5126, count: 3, type: "VEC3", min: [0, 0, 0], max: [1, 1, 0] },
      { bufferView: 1, componentType: 5123, count: 3, type: "SCALAR", min: [0], max: [2] }
    ]
  };
  let json = Buffer.from(JSON.stringify(document));
  json = Buffer.concat([json, Buffer.alloc((4 - json.length % 4) % 4, 0x20)]);
  const header = Buffer.alloc(12);
  header.write("glTF", 0); header.writeUInt32LE(2, 4);
  header.writeUInt32LE(12 + 8 + json.length + 8 + binary.length, 8);
  const jsonHeader = Buffer.alloc(8);
  jsonHeader.writeUInt32LE(json.length, 0); jsonHeader.writeUInt32LE(0x4E4F534A, 4);
  const binHeader = Buffer.alloc(8);
  binHeader.writeUInt32LE(binary.length, 0); binHeader.writeUInt32LE(0x004E4942, 4);
  return Buffer.concat([header, jsonHeader, json, binHeader, binary]);
}

const baseURL = process.env.ALEX_TEST_BASE_URL || "http://127.0.0.1:8765";
const browser = await chromium.launch({ headless: true, args: ["--use-gl=angle", "--use-angle=swiftshader", "--enable-webgl", "--ignore-gpu-blocklist", "--enable-unsafe-swiftshader"] });
const page = await browser.newPage({ viewport: { width: 390, height: 844 }, isMobile: true, hasTouch: true });
const pageErrors = [];
const assetEvents = [];
page.on("pageerror", error => pageErrors.push(error.message));
page.on("console", message => { if (message.type() === "error") assetEvents.push("console: " + message.text()); });
page.on("response", response => { if (response.url().includes("/assets/frieren-")) assetEvents.push("asset " + response.status() + " " + response.url()); });
page.on("requestfailed", request => { if (request.url().includes("/assets/frieren-")) assetEvents.push("failed " + request.url() + " " + request.failure()?.errorText); });

try {
  const response = await page.goto(baseURL, { waitUntil: "domcontentloaded" });
  assert.equal(response?.status(), 200, "homepage must load");
  await page.locator(".page.active").first().waitFor({ state: "visible" });

  for (const tab of ["chat", "companion", "characters", "vision"]) {
    await page.locator('.nav button[data-page="' + tab + '"]').click();
    await page.locator("#" + tab + ".page.active").waitFor({ state: "visible" });
    const mobileDimensions = await page.evaluate(() => ({
      viewport: document.documentElement.clientWidth,
      content: document.documentElement.scrollWidth
    }));
    assert.ok(mobileDimensions.content <= mobileDimensions.viewport + 1,
      "mobile page " + tab + " must not introduce horizontal overflow");
  }

  await page.locator('.nav button[data-page="adultStudio"]').click();
  await page.locator("#adminLogin.page.active").waitFor({ state: "visible" });
  assert.equal(await page.locator("#adultStudio.page.active").count(), 0,
    "private Character Studio must not open before server authentication");

  await page.locator('.nav button[data-page="chat"]').click();
  await page.locator("#chat.page.active").waitFor({ state: "visible" });
  await page.locator('[data-prompt]').first().click();
  assert.ok((await page.locator("#prompt").inputValue()).length > 0, "quick prompt must populate composer");

  let chatPayload = null;
  await page.route("**/api/chat", async route => {
    chatPayload = route.request().postDataJSON();
    await route.fulfill({
      status: 200,
      contentType: "application/json",
      body: JSON.stringify({ reply: "Resposta simulada do núcleo para o teste." })
    });
  });
  await page.locator("#prompt").fill("Teste funcional do envio de mensagem.");
  await page.locator("#chatForm button[type=submit]").click();
  await page.locator("#messages").getByText("Resposta simulada do núcleo para o teste.").waitFor({ state: "visible" });
  assert.equal(chatPayload?.message, "Teste funcional do envio de mensagem.",
    "chat form must send the typed message to the server");
  await page.unroute("**/api/chat");
  await page.reload({ waitUntil: "domcontentloaded" });
  await page.locator('.nav button[data-page="chat"]').click();
  await page.locator("#chat.page.active").waitFor({ state: "visible" });
  await page.locator("#messages").getByText("Teste funcional do envio de mensagem.").waitFor({ state: "visible" });
  await page.locator("#messages").getByText("Resposta simulada do núcleo para o teste.").waitFor({ state: "visible" });
  await page.locator("#clearChat").click();
  await page.locator("#messages").getByText("Teste funcional do envio de mensagem.").waitFor({ state: "detached" });
  await page.locator("#refreshStatus").click();

  await page.locator('.nav button[data-page="characters"]').click();
  await page.locator("#characters.page.active").waitFor({ state: "visible" });
  await page.locator("#newCharacter").click();
  await page.locator("#characterName").fill("Smoke QA");
  await page.locator("#characterDescription").fill("Personagem criado pelo teste automatizado.");
  await page.locator("#characterPersonality").fill("Responda de forma clara e objetiva.");
  await page.locator("#characterGreeting").fill("Olá do teste.");
  await page.locator("#saveCharacter").click();
  const smokeCard = page.locator(".character-card").filter({ hasText: "Smoke QA" });
  await smokeCard.waitFor({ state: "visible" });
  await smokeCard.getByRole("button", { name: "Usar" }).click();
  assert.equal(await page.locator("#speech").innerText(), "Olá do teste.");
  await smokeCard.getByRole("button", { name: "Editar" }).click();
  await page.locator("#characterDescription").fill("Descrição atualizada pelo teste.");
  await page.locator("#saveCharacter").click();
  await page.reload({ waitUntil: "domcontentloaded" });
  await page.locator('.nav button[data-page="characters"]').click();
  await page.locator("#characters.page.active").waitFor({ state: "visible" });
  await page.locator(".character-card").filter({ hasText: "Descrição atualizada pelo teste." }).waitFor({ state: "visible" });

  await page.locator('.nav button[data-page="companion"]').click();
  await page.locator("#companion.page.active").waitFor({ state: "visible" });
  try {
    await page.waitForFunction(() => { const image = document.querySelector("#avatarMount img"); return !!image && image.complete && image.naturalWidth > 0; }, null, { timeout: 10000 });
  } catch (error) {
    const state = await page.locator("#avatarMount").evaluate(node => ({ html: node.innerHTML, text: node.textContent }));
    console.log("FRIEREN_AVATAR_DEBUG", JSON.stringify({ state, assetEvents, pageErrors }));
    throw error;
  }
  assert.ok(await page.locator("#avatarMount img").getAttribute("src"), "Frieren portrait must load an actual image asset");
  await page.locator('[data-expression="curious"]').click();
  assert.match(await page.locator("#mood").innerText(), /Curiosa/);
  await page.locator("#wave").click();
  assert.ok((await page.locator("#speech").innerText()).length > 0);

  await page.locator('.nav button[data-page="vision"]').click();
  await page.locator("#vision.page.active").waitFor({ state: "visible" });
  await page.locator("#visionCharacter").click();
  assert.match(await page.locator("#visionPrompt").inputValue(), /Smoke QA/);
  await page.locator("#visionClear").click();
  assert.equal(await page.locator("#visionPrompt").inputValue(), "");
  await page.locator("#visionPrompt").fill("Teste de autorização de geração.");
  await page.locator("#visionGenerate").click();
  await page.locator("#adminLogin.page.active").waitFor({ state: "visible" });

  await page.locator("#adminEntry").click();
  await page.locator("#adminLogin.page.active").waitFor({ state: "visible" });
  await page.locator("#accessPassword").fill(process.env.ALEX_TEST_ADMIN_PASSWORD || "ci-test-password");
  await page.locator("#accessForm button[type=submit]").click();
  await page.locator("#admin.page.active").waitFor({ state: "visible", timeout: 10000 });
  assert.equal(await page.locator("#adminNav").isHidden(), false, "admin navigation should unlock only after server authentication");

  await page.locator('.nav button[data-page="adultStudio"]').click();
  await page.locator("#adultStudio.page.active").waitFor({ state: "visible" });
  await page.locator("#adminNav").click();
  await page.locator("#admin.page.active").waitFor({ state: "visible" });

  await page.locator('.nav button[data-page="companion"]').click();
  await page.locator("#companion.page.active").waitFor({ state: "visible" });
  assert.equal(await page.locator("#voiceToggle").innerText(), "Desativar voz da Frieren",
    "Frieren neural voice must be enabled by default");
  await page.locator("#voiceToggle").click();
  assert.equal(await page.locator("#voiceToggle").innerText(), "Ativar voz da Frieren",
    "voice toggle must disable speech output");
  await page.reload({ waitUntil: "domcontentloaded" });
  await page.locator('.nav button[data-page="companion"]').click();
  await page.locator("#companion.page.active").waitFor({ state: "visible" });
  assert.equal(await page.locator("#voiceToggle").innerText(), "Ativar voz da Frieren",
    "voice preference must persist across a full reload");
  await page.locator("#voiceToggle").click();
  assert.equal(await page.locator("#voiceToggle").innerText(), "Desativar voz da Frieren",
    "voice toggle must restore speech output");
  // Exercise the neural TTS UI contract with a tiny valid silent WAV.
  const wav = Buffer.alloc(44 + 480);
  wav.write("RIFF", 0); wav.writeUInt32LE(wav.length - 8, 4); wav.write("WAVE", 8);
  wav.write("fmt ", 12); wav.writeUInt32LE(16, 16); wav.writeUInt16LE(1, 20);
  wav.writeUInt16LE(1, 22); wav.writeUInt32LE(24000, 24);
  wav.writeUInt32LE(48000, 28); wav.writeUInt16LE(2, 32); wav.writeUInt16LE(16, 34);
  wav.write("data", 36); wav.writeUInt32LE(480, 40);
  // Stub Web Audio so the iOS playback path is exercised deterministically in CI.
  await page.evaluate(() => {
    window.__alexWebAudio = { contexts: 0, starts: 0, decoded: 0, stopped: 0 };
    class TestAudioContext {
      constructor() {
        this.state = "suspended";
        this.sampleRate = 48000;
        this.destination = {};
        window.__alexWebAudio.contexts += 1;
      }
      resume() { this.state = "running"; return Promise.resolve(); }
      createBuffer() { return {}; }
      createBufferSource() {
        const source = {
          buffer: null,
          connect() {},
          start() { window.__alexWebAudio.starts += 1; },
          stop() { window.__alexWebAudio.stopped += 1; }
        };
        return source;
      }
      decodeAudioData() {
        window.__alexWebAudio.decoded += 1;
        return Promise.resolve({ duration: 0.01 });
      }
    }
    Object.defineProperty(window, "AudioContext", { configurable: true, value: TestAudioContext });
  });
  let ttsRequested = false;
  await page.route("**/api/voice/synthesize", async route => {
    ttsRequested = true;
    await route.fulfill({ status: 200, contentType: "audio/wav", body: wav });
  });
  const ttsRequest = page.waitForRequest(request => request.url().endsWith("/api/voice/synthesize"));
  await page.locator("#voiceTest").click();
  await ttsRequest;
  await page.waitForFunction(() => /Gerando áudio da Frieren|Voz neural Gemini|Voz neural indisponível|Voz alternativa pt-BR|Áudio gerado\. Toque em|O navegador bloqueou a reprodução automática/.test(document.querySelector("#voiceStatus")?.textContent || ""), null, { timeout: 10000 });
  assert.equal(ttsRequested, true, "voice test must call the neural TTS endpoint");

  await page.waitForFunction(() => window.__alexWebAudio?.decoded === 1 &&
    window.__alexWebAudio?.starts >= 2, null, { timeout: 10000 });
  const webAudioPlayback = await page.evaluate(() => ({ ...window.__alexWebAudio }));
  assert.equal(webAudioPlayback.contexts, 1, "voice test must create one reusable Web Audio context");
  assert.ok(webAudioPlayback.decoded >= 1, "neural WAV must be decoded through Web Audio");
  assert.ok(webAudioPlayback.starts >= 2, "audio context must unlock on the gesture and start the neural audio buffer");
  await page.locator("#voiceToggle").click();
  await page.waitForFunction(() => window.__alexWebAudio?.stopped >= 1);
  assert.ok((await page.evaluate(() => window.__alexWebAudio.stopped)) >= 1,
    "disabling Frieren voice must stop active Web Audio playback");
  await page.locator("#voiceToggle").click();

  // Verify neural TTS failure falls back to the device speech API with a deterministic browser stub.
  await page.evaluate(() => {
    window.__alexSpeechFallbackCalls = [];
    class TestSpeechUtterance {
      constructor(text) { this.text = text; this.lang = ""; }
    }
    Object.defineProperty(window, "SpeechSynthesisUtterance", {
      configurable: true, value: TestSpeechUtterance
    });
    Object.defineProperty(window, "speechSynthesis", {
      configurable: true,
      value: {
        cancel() {},
        getVoices() { return [{ name: "Google português do Brasil", lang: "pt-BR" }]; },
        speak(utterance) {
          window.__alexSpeechFallbackCalls.push(utterance.text);
          utterance.onstart?.();
          queueMicrotask(() => utterance.onend?.());
        }
      }
    });
  });
  await page.unroute("**/api/voice/synthesize");
  await page.route("**/api/voice/synthesize", route => route.fulfill({
    status: 503, contentType: "application/json",
    body: JSON.stringify({ error: "Neural TTS unavailable in this test." })
  }));
  const fallbackResponse = page.waitForResponse(response =>
    response.url().endsWith("/api/voice/synthesize") && response.status() === 503
  );
  await page.evaluate(() => {
    if (typeof window.speak !== "function") throw new Error("Frieren speak() function is not exposed to the browser test");
    return window.speak("Olá. Sou a Frieren. Esta é a minha voz no ALEX CORE.");
  });
  await fallbackResponse;
  try {
    await page.waitForFunction(() =>
      (window.__alexSpeechFallbackCalls || []).length > 0 &&
      /voz neural indisponível|voz alternativa pt-BR|voz pt-BR/i.test(document.querySelector("#voiceStatus")?.textContent || ""),
      null, { timeout: 10000 }
    );
  } catch (error) {
    const state = await page.evaluate(() => ({
      calls: window.__alexSpeechFallbackCalls,
      status: document.querySelector("#voiceStatus")?.textContent,
      speechApi: typeof window.speechSynthesis,
      utteranceApi: typeof window.SpeechSynthesisUtterance
    }));
    console.log("FRIEREN_TTS_FALLBACK_DEBUG", JSON.stringify({ state, pageErrors }));
    throw error;
  }
  const fallbackCalls = await page.evaluate(() => window.__alexSpeechFallbackCalls);
  assert.ok(fallbackCalls.some(text => text.includes("Sou a Frieren")),
    "neural TTS failure must speak the response using the device's pt-BR voice");
  await page.unroute("**/api/voice/synthesize");
  page.once("dialog", dialog => dialog.dismiss());
  await page.locator("#voiceModeButton").click();
  await page.locator("#voiceModeButton").waitFor({ state: "visible" });

  const editorPage = await browser.newPage({ viewport: { width: 1280, height: 800 } });
  const editorGateErrors = [];
  const editorGateResponses = [];
  const editorErrors = [];
  const editorConsole = [];
  editorPage.on("pageerror", error => editorErrors.push(error.message));
  editorPage.on("console", message => { if (message.type() === "error") editorConsole.push(message.text()); });
  editorPage.on("pageerror", error => editorGateErrors.push(error.message));
  editorPage.on("response", response => {
    if (response.url().includes("/api/private-character-editor")) editorGateResponses.push({ status: response.status(), method: response.request().method(), url: response.url() });
    if (response.url().includes("cdn.jsdelivr.net")) editorGateResponses.push({ status: response.status(), url: response.url() });
  });
  editorPage.on("requestfailed", request => { if (request.url().includes("cdn.jsdelivr.net")) editorGateResponses.push({ failed: request.failure()?.errorText, url: request.url() }); });
  await editorPage.goto(baseURL, { waitUntil: "domcontentloaded" });
  const unauthEditorStatus = await editorPage.evaluate(async () => {
    const response = await fetch("/api/private-character-editor", { cache: "no-store" });
    return response.status;
  });
  assert.equal(unauthEditorStatus, 401, "private editor content must require server authentication");
  const editorGate = await editorPage.goto(baseURL + "/private-character-editor.html", { waitUntil: "domcontentloaded" });
  assert.equal(editorGate?.status(), 200, "private editor login gate must load");
  await editorPage.locator("#password").fill(process.env.ALEX_TEST_ADMIN_PASSWORD || "ci-test-password");
  await editorPage.locator("#login button[type=submit]").click();
  try {
    await editorPage.locator("#stage").waitFor({ state: "visible", timeout: 10000 });
  } catch (error) {
    const state = await editorPage.evaluate(() => ({ url: location.href, title: document.title, body: document.body.innerText.slice(0, 800) }));
    console.log("PRIVATE_EDITOR_AUTH_DEBUG", JSON.stringify({ state, editorGateErrors, editorGateResponses }));
    throw error;
  }
  try {
    await editorPage.locator("#stage canvas").waitFor({ state: "visible", timeout: 15000 });
  } catch (error) {
    const state = await editorPage.evaluate(() => ({
      url: location.href,
      stage: document.querySelector("#stage")?.innerHTML.slice(0, 400),
      editorStatus: document.querySelector("#editorStatus")?.textContent,
      scripts: [...document.scripts].map(script => ({ type: script.type, src: script.src, prefix: script.textContent.slice(0, 100) })),
      importMap: document.querySelector('script[type="importmap"]')?.textContent.slice(0, 300),
      readyState: document.readyState
    }));
    console.log("PRIVATE_EDITOR_CANVAS_DEBUG", JSON.stringify({ state, editorErrors, editorConsole, editorGateErrors, editorGateResponses }));
    throw error;
  }
  assert.ok(await editorPage.locator("#modelFile").count(), "authenticated editor must expose model import");
  assert.match(await editorPage.locator("#editorStatus").innerText(), /Importe um modelo|Autenticação concluída/);
  await editorPage.locator("#modelFile").setInputFiles({
    name: "frieren-smoke.glb",
    mimeType: "model/gltf-binary",
    buffer: makeMinimalGlb()
  });
  try {
    await editorPage.waitForFunction(() => /Modelo carregado/.test(document.querySelector("#modelState")?.textContent || ""), null, { timeout: 15000 });
  } catch (error) {
    const state = await editorPage.evaluate(() => ({
      modelState: document.querySelector("#modelState")?.textContent,
      editorStatus: document.querySelector("#editorStatus")?.textContent,
      canvasCount: document.querySelectorAll("#stage canvas").length
    }));
    console.log("PRIVATE_EDITOR_GLb_DEBUG", JSON.stringify({ state, editorErrors, editorConsole }));
    throw error;
  }
  assert.match(await editorPage.locator("#modelState").innerText(), /1 malhas/);
  await editorPage.locator("#meshList .item").first().click();
  await editorPage.locator("#materialColor").fill("#ff66cc");
  await editorPage.locator("#applyMaterial").click();
  assert.match(await editorPage.locator("#editorStatus").innerText(), /Material aplicado/);
  await editorPage.locator("#lookName").fill("Smoke preset");
  await editorPage.locator("#savePreset").click();
  assert.match(await editorPage.locator("#editorStatus").innerText(), /salvo neste aparelho/);
  await editorPage.locator("#modelFile").setInputFiles(makeExternalGltfFiles());
  try {
    await editorPage.waitForFunction(() => /Modelo carregado/.test(document.querySelector("#modelState")?.textContent || ""), null, { timeout: 15000 });
  } catch (error) {
    const state = await editorPage.evaluate(() => ({
      modelState: document.querySelector("#modelState")?.textContent,
      editorStatus: document.querySelector("#editorStatus")?.textContent,
      meshList: document.querySelector("#meshList")?.innerText
    }));
    console.log("PRIVATE_EDITOR_GLTF_DEBUG", JSON.stringify({ state, editorErrors, editorConsole, editorGateResponses }));
    throw error;
  }
  assert.match(await editorPage.locator("#modelState").innerText(), /1 malhas/);
  assert.match(await editorPage.locator("#meshList").innerText(), /FrierenExternalSmokeMesh/);
  await editorPage.close();

  // Exercise the Character Studio's honest GPU readiness state without requiring a real GPU worker.
  await page.route("**/api/creative/characters", route => route.fulfill({
    status: 200, contentType: "application/json", body: JSON.stringify({ characters: [] })
  }));
  await page.route("**/api/creative/gpu/pool", route => route.fulfill({
    status: 200, contentType: "application/json",
    body: JSON.stringify({ pool: { status: "offline", workers_online: 0, queue: { queued: 0, running: 0 } } })
  }));
  await page.route("**/api/agents/worker", route => route.fulfill({
    status: 200, contentType: "application/json",
    body: JSON.stringify({ gpu_worker_token_configured: false })
  }));
  await page.locator('.nav button[data-page="adultStudio"]').click();
  await page.locator("#adultStudio.page.active").waitFor({ state: "visible" });
  await page.waitForFunction(() => /ALEX_GPU_WORKER_TOKEN/.test(document.querySelector("#studioProviderStatus")?.textContent || ""));
  assert.deepEqual(
    await page.locator("#studioDuration option").evaluateAll(options => options.map(option => option.value)),
    ["4", "6"],
    "Character Studio must expose only durations supported by the free GPU queue"
  );

  await page.locator("#adminNav").click();
  await page.locator("#admin.page.active").waitFor({ state: "visible" });

  for (const id of ["refreshGatewayStatus", "refreshProviderTelemetry", "refreshMemories", "refreshAgentTasks"]) {
    const control = page.locator("#" + id);
    if (await control.count() && await control.isVisible()) await control.click();
  }

  await page.locator("#logoutButton").click();
  await page.locator("#adminLogin.page.active").waitFor({ state: "visible" });
  assert.equal(await page.locator("#adminNav").isHidden(), true, "admin navigation must hide after logout");

  assert.deepEqual(pageErrors, [], "mobile browser must not emit uncaught JavaScript errors");

  // Desktop regression pass: verify navigation and prevent horizontal overflow.
  const desktop = await browser.newPage({ viewport: { width: 1440, height: 900 } });
  const desktopErrors = [];
  desktop.on("pageerror", error => desktopErrors.push(error.message));
  const desktopResponse = await desktop.goto(baseURL, { waitUntil: "domcontentloaded" });
  assert.equal(desktopResponse?.status(), 200, "desktop homepage must load");
  for (const tab of ["chat", "companion", "characters", "vision"]) {
    await desktop.locator('.nav button[data-page="' + tab + '"]').click();
    await desktop.locator("#" + tab + ".page.active").waitFor({ state: "visible" });
    const dimensions = await desktop.evaluate(() => ({
      viewport: document.documentElement.clientWidth,
      content: document.documentElement.scrollWidth
    }));
    assert.ok(dimensions.content <= dimensions.viewport + 1,
      "desktop page " + tab + " must not introduce horizontal overflow");
  }
  await desktop.locator('.nav button[data-page="companion"]').click();
  await desktop.locator("#companion.page.active").waitFor({ state: "visible" });
  await desktop.locator("#wave").click();
  assert.ok((await desktop.locator("#speech").innerText()).length > 0,
    "desktop Companion action must produce speech text");
  assert.deepEqual(desktopErrors, [], "desktop browser must not emit uncaught JavaScript errors");
  await desktop.close();

  console.log("Browser smoke passed: mobile and desktop navigation, responsive overflow, quick prompt, companion actions, neural voice endpoint UI, admin authentication and logout.");
} finally {
  await browser.close();
}
