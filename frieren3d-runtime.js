/**
 * ALEX CORE · Frieren 3D runtime
 *
 * Loads real VRM/GLB assets only when an explicit model URL is supplied.
 * Keeps the existing 2D avatar as the fallback. No placeholder geometry,
 * CSS animation, or fabricated animation clips are presented as 3D features.
 */
const DEFAULT_PRESETS = ["neutral", "happy", "relaxed", "sad", "angry", "surprised", "aa", "ih", "ou", "ee", "oh"];
const CDN = "https://cdn.jsdelivr.net/npm";

export class Frieren3DRuntime {
  constructor({ mount, modelUrl, outfitUrls = {}, onStatus = () => {}, pixelRatioCap = 1.75 } = {}) {
    if (!mount) throw new Error("Frieren3D: elemento mount obrigatório.");
    if (!modelUrl) throw new Error("Frieren3D: informe modelUrl para carregar um modelo real.");
    this.mount = mount;
    this.modelUrl = modelUrl;
    this.outfitUrls = outfitUrls;
    this.onStatus = onStatus;
    this.pixelRatioCap = pixelRatioCap;
    this.renderer = null;
    this.scene = null;
    this.camera = null;
    this.clock = null;
    this.mixer = null;
    this.vrm = null;
    this.modelRoot = null;
    this.currentOutfit = "classic";
    this.disposed = false;
    this.raf = 0;
    this.resizeObserver = null;
    this.THREE = null;
    this.VRMUtils = null;
  }

  status(state, detail = "") {
    this.onStatus({ state, detail });
  }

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
      this.VRMUtils = vrmModule;
      this.scene = new THREE.Scene();
      this.camera = new THREE.PerspectiveCamera(28, 1, 0.1, 100);
      this.camera.position.set(0, 1.35, 3.2);
      this.renderer = new THREE.WebGLRenderer({ antialias: true, alpha: true, powerPreference: "low-power" });
      this.renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, this.pixelRatioCap));
      this.renderer.setSize(Math.max(1, this.mount.clientWidth), Math.max(1, this.mount.clientHeight));
      this.renderer.outputColorSpace = THREE.SRGBColorSpace;
      this.mount.replaceChildren(this.renderer.domElement);
      this.scene.add(new THREE.HemisphereLight(0xe8dcff, 0x24152f, 2.0));
      const key = new THREE.DirectionalLight(0xffffff, 2.1);
      key.position.set(1.5, 3, 2);
      this.scene.add(key);
      this.clock = new THREE.Clock();
      this.resizeObserver = new ResizeObserver(() => this.resize());
      this.resizeObserver.observe(this.mount);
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
    const loader = new this.GLTFLoader();
    loader.register(parser => new this.VRMUtils.VRMLoaderPlugin(parser));
    const gltf = await loader.loadAsync(url);
    const vrm = gltf.userData.vrm || null;
    if (url.toLowerCase().endsWith(".vrm") && !vrm) {
      throw new Error("O arquivo tem extensão .vrm, mas não foi reconhecido como VRM válido.");
    }
    if (this.modelRoot) this.scene.remove(this.modelRoot);
    if (this.vrm) this.VRMUtils.VRMUtils.deepDispose(this.vrm.scene);
    this.vrm = vrm;
    this.modelRoot = vrm?.scene || gltf.scene;
    this.modelRoot.position.set(0, 0, 0);
    this.scene.add(this.modelRoot);
    this.mixer = gltf.animations?.length ? new this.THREE.AnimationMixer(this.modelRoot) : null;
    this.camera.lookAt(0, 1.15, 0);
    this.status("model-loaded", vrm ? "VRM reconhecido." : "GLB carregado; rig/expressões precisam de validação independente.");
    return { vrm, animations: gltf.animations || [] };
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
    if (this.mixer) this.mixer.update(delta);
    if (this.vrm) this.VRMUtils.VRMUtils.updateVRM(this.vrm, delta);
    this.renderer.render(this.scene, this.camera);
  }

  setExpression(name, weight = 1) {
    const manager = this.vrm?.expressionManager;
    if (!manager) return false;
    const preset = String(name || "").toLowerCase();
    if (!DEFAULT_PRESETS.includes(preset)) return false;
    try { manager.setValue(preset, Math.max(0, Math.min(1, Number(weight)))); return true; }
    catch { return false; }
  }

  setViseme(name, weight = 0) {
    // Caller must supply actual viseme/audio-analysis data. This method does not
    // infer mouth movement from text or claim phoneme-level lip synchronization.
    return this.setExpression(name, weight);
  }

  setTalking(active) {
    if (!this.vrm?.expressionManager) return false;
    if (active) return this.setExpression("aa", 0.25);
    for (const key of ["aa", "ih", "ou", "ee", "oh"]) this.setExpression(key, 0);
    return true;
  }

  playAnimation(name, fadeSeconds = 0.2) {
    if (!this.mixer) return false;
    const clip = this.mixer.getRoot()?.animations?.find(item => item.name === name);
    if (!clip) return false;
    const action = this.mixer.clipAction(clip);
    action.reset().fadeIn(Math.max(0, fadeSeconds)).play();
    return true;
  }

  async setOutfit(name) {
    const url = this.outfitUrls[name];
    if (!url) return false;
    const previous = this.currentOutfit;
    try {
      await this.loadModel(url);
      this.currentOutfit = name;
      return true;
    } catch (error) {
      this.status("outfit-error", `Não foi possível carregar ${name}: ${error.message}`);
      this.currentOutfit = previous;
      return false;
    }
  }

  disposeRenderer() {
    if (this.renderer) {
      this.renderer.setAnimationLoop(null);
      this.renderer.dispose();
      this.renderer.domElement?.remove();
    }
    this.renderer = null;
  }

  dispose() {
    this.disposed = true;
    cancelAnimationFrame(this.raf);
    this.resizeObserver?.disconnect();
    this.mixer?.stopAllAction();
    if (this.modelRoot) this.scene?.remove(this.modelRoot);
    this.disposeRenderer();
    this.scene = this.camera = this.modelRoot = this.mixer = this.vrm = null;
    this.status("disposed", "Visualizador 3D descarregado.");
  }
}

export function createFrieren3D(options) {
  return new Frieren3DRuntime(options);
}

if (typeof window !== "undefined") {
  window.AlexFrieren3D = Object.freeze({ create: createFrieren3D, Runtime: Frieren3DRuntime });
}
