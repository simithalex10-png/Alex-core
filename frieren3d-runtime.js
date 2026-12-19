/**
 * ALEX CORE · Frieren 3D runtime
 * Loads real VRM/GLB assets only when an explicit model URL is supplied.
 * The existing 2D avatar remains the fallback; no fake rig or clips are created.
 */
const PRESETS = new Set(["neutral", "happy", "relaxed", "sad", "angry", "surprised", "aa", "ih", "ou", "ee", "oh"]);
const CDN = "https://cdn.jsdelivr.net/npm";

export class Frieren3DRuntime {
  constructor({ mount, modelUrl, outfitUrls = {}, onStatus = () => {}, pixelRatioCap = 1.5 } = {}) {
    if (!mount) throw new Error("Frieren3D: elemento mount obrigatório.");
    if (!modelUrl) throw new Error("Frieren3D: informe modelUrl para carregar um modelo real.");
    Object.assign(this, { mount, modelUrl, outfitUrls, onStatus, pixelRatioCap });
    this.renderer = this.scene = this.camera = this.clock = this.mixer = this.vrm = this.modelRoot = null;
    this.clips = [];
    this.currentOutfit = "classic";
    this.disposed = false;
    this.raf = 0;
    this.resizeObserver = null;
    this.modelLoadToken = 0;
    this.VRMUtils = null;
  }

  status(state, detail = "") { this.onStatus({ state, detail }); }

  async init() {
    this.status("loading", "Carregando dependências 3D…");
    try {
      const [THREE, loaderModule, vrmModule] = await Promise.all([
        import(`${CDN}/three@0.170.0/build/three.module.js`),
        import(`${CDN}/three@0.170.0/examples/jsm/loaders/GLTFLoader.js`),
        import(`${CDN}/@pixiv/three-vrm@3.4.2/lib/three-vrm.module.js`)
      ]);
      if (this.disposed) return false;
      this.THREE = THREE;
      this.GLTFLoader = loaderModule.GLTFLoader;
      this.VRMLoaderPlugin = vrmModule.VRMLoaderPlugin;
      this.VRMUtils = vrmModule.VRMUtils;
      this.scene = new THREE.Scene();
      this.camera = new THREE.PerspectiveCamera(28, 1, 0.1, 100);
      this.camera.position.set(0, 1.35, 3.2);
      this.renderer = new THREE.WebGLRenderer({ antialias: true, alpha: true, powerPreference: "low-power" });
      this.renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, this.pixelRatioCap));
      this.renderer.outputColorSpace = THREE.SRGBColorSpace;
      this.mount.replaceChildren(this.renderer.domElement);
      this.scene.add(new THREE.HemisphereLight(0xe8dcff, 0x24152f, 2));
      const key = new THREE.DirectionalLight(0xffffff, 2.1);
      key.position.set(1.5, 3, 2);
      this.scene.add(key);
      this.clock = new THREE.Clock();
      this.resizeObserver = new ResizeObserver(() => this.resize());
      this.resizeObserver.observe(this.mount);
      this.resize();
      await this.loadModel(this.modelUrl);
      if (this.disposed) return false;
      this.animate();
      this.status("ready", "Modelo 3D carregado.");
      return true;
    } catch (error) {
      this.status("error", error?.message || "Falha ao carregar o modelo 3D.");
      this.disposeRenderer();
      throw error;
    }
  }

  async loadModel(url) {
    const token = ++this.modelLoadToken;
    const loader = new this.GLTFLoader();
    loader.register(parser => new this.VRMLoaderPlugin(parser));
    const gltf = await loader.loadAsync(url);
    const vrm = gltf.userData.vrm || null;
    if (url.toLowerCase().split("?")[0].endsWith(".vrm") && !vrm) {
      this.VRMUtils?.deepDispose?.(gltf.scene);
      throw new Error("O arquivo tem extensão .vrm, mas não foi reconhecido como VRM válido.");
    }
    if (this.disposed || token !== this.modelLoadToken) {
      this.VRMUtils?.deepDispose?.(gltf.scene);
      return false;
    }
    const nextRoot = vrm?.scene || gltf.scene;
    const previousRoot = this.modelRoot;
    this.mixer?.stopAllAction();
    this.scene.add(nextRoot);
    this.modelRoot = nextRoot;
    this.vrm = vrm;
    this.modelRoot.position.set(0, 0, 0);
    this.clips = gltf.animations || [];
    this.mixer = this.clips.length ? new this.THREE.AnimationMixer(this.modelRoot) : null;
    this.camera.lookAt(0, 1.15, 0);
    if (previousRoot && previousRoot !== nextRoot) {
      this.scene.remove(previousRoot);
      this.VRMUtils?.deepDispose?.(previousRoot);
    }
    this.status("model-loaded", vrm ? "VRM reconhecido." : "GLB carregado; rig e expressões ainda precisam de validação.");
    return { vrm, animations: this.clips };
  }

  resize() {
    if (!this.renderer || !this.camera || this.disposed) return;
    const width = Math.max(1, this.mount.clientWidth);
    const height = Math.max(1, this.mount.clientHeight);
    this.camera.aspect = width / height;
    this.camera.updateProjectionMatrix();
    this.renderer.setSize(width, height, false);
  }

  animate() {
    if (this.disposed) return;
    this.raf = requestAnimationFrame(() => this.animate());
    const delta = Math.min(this.clock.getDelta(), 0.05);
    this.mixer?.update(delta);
    this.vrm?.update(delta);
    this.renderer.render(this.scene, this.camera);
  }

  setExpression(name, weight = 1) {
    const manager = this.vrm?.expressionManager;
    const preset = String(name || "").toLowerCase();
    if (!manager || !PRESETS.has(preset)) return false;
    const numericWeight = Number(weight);
    if (!Number.isFinite(numericWeight)) return false;
    try { manager.setValue(preset, Math.max(0, Math.min(1, numericWeight))); return true; }
    catch { return false; }
  }

  setViseme(name, weight = 0) {
    // Requires real externally computed audio/viseme data; this method does not infer phonemes.
    return this.setExpression(name, weight);
  }

  setTalking(active) {
    if (!this.vrm?.expressionManager) return false;
    if (active) return this.setExpression("aa", 0.25);
    for (const key of ["aa", "ih", "ou", "ee", "oh"]) this.setExpression(key, 0);
    return true;
  }

  playAnimation(name, fadeSeconds = 0.2) {
    const clip = this.clips.find(item => item.name === name);
    if (!this.mixer || !clip) return false;
    this.mixer.clipAction(clip).reset().fadeIn(Math.max(0, fadeSeconds)).play();
    return true;
  }

  async setOutfit(name) {
    const url = this.outfitUrls[name];
    if (!url) return false;
    try {
      const loaded = await this.loadModel(url);
      if (!loaded) return false;
      this.currentOutfit = name;
      return true;
    } catch (error) {
      this.status("outfit-error", `Não foi possível carregar ${name}: ${error.message}`);
      return false;
    }
  }

  cancelAnimation() {
    if (this.raf) cancelAnimationFrame(this.raf);
    this.raf = 0;
  }

  disposeRenderer() {
    this.resizeObserver?.disconnect();
    this.resizeObserver = null;
    if (!this.renderer) return;
    this.renderer.dispose();
    this.renderer.domElement?.remove();
    this.renderer = null;
  }

  dispose() {
    if (this.disposed) return;
    this.disposed = true;
    this.modelLoadToken += 1;
    this.cancelAnimation();
    this.mixer?.stopAllAction();
    if (this.modelRoot) {
      this.scene?.remove(this.modelRoot);
      this.VRMUtils?.deepDispose?.(this.modelRoot);
    }
    this.disposeRenderer();
    this.scene = this.camera = this.modelRoot = this.mixer = this.vrm = null;
    this.clips = [];
    this.status("disposed", "Visualizador 3D descarregado.");
  }
}

export function createFrieren3D(options) { return new Frieren3DRuntime(options); }
if (typeof window !== "undefined") window.AlexFrieren3D = Object.freeze({ create: createFrieren3D, Runtime: Frieren3DRuntime });
