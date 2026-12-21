/**
 * ALEX CORE · Frieren 3D runtime
 * Loads real VRM/GLB assets only when an explicit model URL is supplied.
 * The existing 2D avatar remains the fallback; no fake rig or clips are created.
 */
const PRESETS = new Set(["happy", "relaxed", "sad", "angry", "surprised", "blink", "aa", "ih", "ou", "ee", "oh"]);
const CDN = "https://cdn.jsdelivr.net/npm";

export class Frieren3DRuntime {
  constructor({ mount, modelUrl, modelFormat = "", outfitUrls = {}, onStatus = () => {}, pixelRatioCap = 1.5 } = {}) {
    if (!mount) throw new Error("Frieren3D: elemento mount obrigatório.");
    if (!modelUrl) throw new Error("Frieren3D: informe modelUrl para carregar um modelo real.");
    Object.assign(this, { mount, modelUrl, modelFormat, outfitUrls, onStatus, pixelRatioCap });
    this.renderer = this.scene = this.camera = this.clock = this.mixer = this.vrm = this.modelRoot = null;
    this.clips = [];
    this.assetReport = null;
    this.currentOutfit = "classic";
    this.disposed = false;
    this.raf = 0;
    this.resizeObserver = null;
    this.modelLoadToken = 0;
    this.VRMUtils = null;
    this.keyLight = null;
    this.hemisphereLight = null;
    this.active = true;
    this.cameraControls = null;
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
      this.hemisphereLight = new THREE.HemisphereLight(0xe8dcff, 0x24152f, 1.4);
      this.scene.add(this.hemisphereLight);
      this.keyLight = new THREE.DirectionalLight(0xffffff, 1.8);
      this.keyLight.position.set(1.5, 3, 2);
      this.scene.add(this.keyLight);
      this.enableCameraControls();
      this.clock = new THREE.Clock();
      this.resizeObserver = new ResizeObserver(() => this.resize());
      this.resizeObserver.observe(this.mount);
      this.resize();
      await this.loadModel(this.modelUrl, { format: this.modelFormat });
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

  async loadModel(url, { format = "" } = {}) {
    const token = ++this.modelLoadToken;
    const loader = new this.GLTFLoader();
    loader.register(parser => new this.VRMLoaderPlugin(parser));
    const gltf = await loader.loadAsync(url);
    const vrm = gltf.userData.vrm || null;
    if ((format === "vrm" || url.toLowerCase().split("?")[0].endsWith(".vrm")) && !vrm) {
      this.VRMUtils?.deepDispose?.(gltf.scene);
      throw new Error("O arquivo tem extensão .vrm, mas não foi reconhecido como VRM válido.");
    }
    if (this.disposed || token !== this.modelLoadToken) {
      this.VRMUtils?.deepDispose?.(gltf.scene);
      return false;
    }
    const nextRoot = vrm?.scene || gltf.scene;
    const previousRoot = this.modelRoot;
    if (this.mixer && previousRoot) {
      this.mixer.stopAllAction();
      this.mixer.uncacheRoot(previousRoot);
    }
    this.mixer = null;
    this.activeAction = null;
    this.scene.add(nextRoot);
    this.modelRoot = nextRoot;
    this.vrm = vrm;
    this.modelRoot.position.set(0, 0, 0);
    this.clips = gltf.animations || [];
    this.mixer = this.clips.length ? new this.THREE.AnimationMixer(this.modelRoot) : null;
    this.assetReport = this.inspectAsset(gltf, vrm);
    this.camera.lookAt(0, 1.15, 0);
    if (previousRoot && previousRoot !== nextRoot) {
      this.scene.remove(previousRoot);
      this.VRMUtils?.deepDispose?.(previousRoot);
    }
    this.status("model-loaded", vrm ? "VRM reconhecido." : "GLB carregado; rig e expressões ainda precisam de validação.");
    return { vrm, animations: this.clips };
  }

  enableCameraControls() {
    const canvas = this.renderer?.domElement;
    if (!canvas || this.cameraControls) return;
    let pointer = null;
    let theta = 0;
    let phi = Math.acos(Math.max(-1, Math.min(1, (this.camera.position.y - 1.15) / this.camera.position.distanceTo(new this.THREE.Vector3(0, 1.15, 0)))));
    let radius = this.camera.position.distanceTo(new this.THREE.Vector3(0, 1.15, 0));
    const update = () => {
      const target = new this.THREE.Vector3(0, 1.15, 0);
      this.camera.position.set(
        target.x + radius * Math.sin(phi) * Math.sin(theta),
        target.y + radius * Math.cos(phi),
        target.z + radius * Math.sin(phi) * Math.cos(theta)
      );
      this.camera.lookAt(target);
    };
    const down = event => { pointer = { x: event.clientX, y: event.clientY }; canvas.setPointerCapture?.(event.pointerId); };
    const move = event => {
      if (!pointer) return;
      theta -= (event.clientX - pointer.x) * 0.008;
      phi = Math.max(0.25, Math.min(2.65, phi + (event.clientY - pointer.y) * 0.008));
      pointer = { x: event.clientX, y: event.clientY };
      update();
    };
    const up = () => { pointer = null; };
    const wheel = event => { event.preventDefault(); radius = Math.max(2.0, Math.min(6.5, radius + event.deltaY * 0.004)); update(); };
    canvas.style.touchAction = "none";
    canvas.addEventListener("pointerdown", down);
    canvas.addEventListener("pointermove", move);
    canvas.addEventListener("pointerup", up);
    canvas.addEventListener("pointercancel", up);
    canvas.addEventListener("wheel", wheel, { passive: false });
    this.cameraControls = () => {
      canvas.removeEventListener("pointerdown", down);
      canvas.removeEventListener("pointermove", move);
      canvas.removeEventListener("pointerup", up);
      canvas.removeEventListener("pointercancel", up);
      canvas.removeEventListener("wheel", wheel);
      this.cameraControls = null;
    };
  }

  setLightIntensity(value) {
    const intensity = Number(value);
    if (!Number.isFinite(intensity)) return false;
    const level = Math.max(0.2, Math.min(2.5, intensity));
    if (this.keyLight) this.keyLight.intensity = level * 1.25;
    if (this.hemisphereLight) this.hemisphereLight.intensity = level;
    return true;
  }

  setActive(active) {
    this.active = Boolean(active);
    if (!this.active) {
      if (this.raf) cancelAnimationFrame(this.raf);
      this.raf = 0;
    } else if (this.renderer && !this.raf && !this.disposed) {
      this.clock?.start();
      this.animate();
    }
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
    if (!this.active) return;
    this.raf = requestAnimationFrame(() => this.animate());
    const delta = Math.min(this.clock.getDelta(), 0.05);
    this.mixer?.update(delta);
    this.vrm?.update(delta);
    this.renderer.render(this.scene, this.camera);
  }

  inspectAsset(gltf, vrm) {
    let meshCount = 0;
    let skinnedMeshCount = 0;
    let morphTargetCount = 0;
    (vrm?.scene || gltf.scene)?.traverse?.(node => {
      if (node.isMesh) {
        meshCount += 1;
        morphTargetCount += Object.keys(node.morphTargetDictionary || {}).length;
      }
      if (node.isSkinnedMesh && node.skeleton?.bones?.length) skinnedMeshCount += 1;
    });
    const expressionNames = vrm?.expressionManager?.expressionMap ? Object.keys(vrm.expressionManager.expressionMap) : [];
    const animationNames = (gltf.animations || []).map(clip => clip.name);
    return { format: vrm ? "VRM" : "GLB/GLTF", humanoid: Boolean(vrm?.humanoid), meshCount, skinnedMeshCount, morphTargetCount, expressionNames, animationNames };
  }

  getAssetReport() {
    return this.assetReport ? { ...this.assetReport } : null;
  }
  setExpression(name, weight = 1) {
    const manager = this.vrm?.expressionManager;
    const requested = String(name || "").toLowerCase();
    const aliases = { neutral: "relaxed", calm: "relaxed", smile: "happy", curious: "surprised", sleepy: "blink" };
    const preset = aliases[requested] || requested;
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
    const clip = this.clips.find(item => item.name.toLowerCase() === String(name).toLowerCase()) || this.clips.find(item => item.name.toLowerCase().includes(String(name).toLowerCase()));
    if (!this.mixer || !clip) return false;
    const fade = Math.max(0, Math.min(2, Number(fadeSeconds) || 0));
    if (this.activeAction && this.activeAction !== this.mixer.clipAction(clip)) this.activeAction.fadeOut(fade);
    const action = this.mixer.clipAction(clip);
    action.reset().fadeIn(fade).play();
    this.activeAction = action;
    return true;
  }

  stopAnimation(fadeSeconds = 0.2) {
    if (!this.activeAction) return false;
    this.activeAction.fadeOut(Math.max(0, Math.min(2, Number(fadeSeconds) || 0)));
    this.activeAction = null;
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
    this.renderer.renderLists?.dispose?.();
    this.renderer.dispose();
    this.renderer.domElement?.remove();
    this.renderer = null;
  }

  dispose() {
    if (this.disposed) return;
    this.disposed = true;
    this.modelLoadToken += 1;
    this.cancelAnimation();
    this.cameraControls?.();
    if (this.mixer && this.modelRoot) {
      this.mixer.stopAllAction();
      this.mixer.uncacheRoot(this.modelRoot);
    }
    this.activeAction = null;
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
