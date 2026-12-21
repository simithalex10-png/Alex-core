# Frieren 3D runtime integration

## Current scope

This branch adds an isolated browser runtime for loading real VRM/GLB assets. It does not claim that the current GLB prototypes are rigged or animated. The existing SVG avatar, chat, browser speech synthesis, and backend AI routes remain untouched.

## Files

- `frieren3d-runtime.js`: lazy Three.js + `@pixiv/three-vrm` runtime, renderer lifecycle, resize handling, VRM expression controls, animation mixer for clips embedded in the loaded glTF, and explicit disposal.
- `docs/FRIEREN_3D_INTEGRATION.md`: integration contract and validation requirements.

## Runtime API

Load the module with:

```html
<script type="module" src="/frieren3d-runtime.js"></script>
```

After the module loads:

```js
const runtime = window.AlexFrieren3D.create({
  mount: document.querySelector("#frieren3dMount"),
  modelUrl: "/assets/frieren/frieren.vrm",
  outfitUrls: {
    classic: "/assets/frieren/frieren.vrm",
    gothic: "/assets/frieren/outfits/gothic.vrm"
  },
  onStatus: ({ state, detail }) => console.info("[Frieren 3D]", state, detail)
});
await runtime.init();
runtime.setExpression("happy", 0.8);
runtime.setTalking(true);
runtime.setTalking(false);
await runtime.setOutfit("gothic");
runtime.dispose();
```

The example URLs are deployment paths, not files included in this commit. Do not point the runtime at the current six GLB prototypes and call them rigged outfits. They have no skeleton, clips, or morph targets according to the delivery audit.

## Important technical boundaries

- VRM loading is validated by checking the loader's `gltf.userData.vrm`.
- Generic GLB loading is supported for inspection, but it is not automatically treated as a humanoid VRM.
- Facial expressions require actual VRM expression presets/morph targets in the model.
- Animation playback requires actual clips embedded in the glTF. The runtime does not synthesize or fake animation clips.
- Outfit replacement currently loads a separate asset URL. A shared-skeleton modular outfit system requires model assets authored and validated against the same rig.
- `setTalking` is a coarse mouth-open state only. `setViseme` accepts real externally computed viseme weights; phoneme-level lip sync is not implemented by this module.
- The existing browser SpeechSynthesis API does not expose PCM/audio samples consistently. Real audio-driven lip sync requires an audio source with analyzable samples or viseme timestamps.
- Three.js and three-vrm are loaded from jsDelivr at pinned versions. A future production-hardening step should vendor/bundle dependencies and pin integrity through the project's build pipeline.

## Existing ALEX CORE integration

The existing `#companion` page and `talk(message, 'companion')` flow remain the source of conversation. The existing `speak(text)` function remains the source of browser speech. This module intentionally exposes a small API rather than creating another AI, conversation history, memory store, or speech engine.

## Required model package before enabling the viewer

- One validated humanoid VRM with humanoid skeleton and facial expression presets.
- Ten tested expression mappings (some may map to VRM standard presets; custom expressions must be present in the asset).
- Ten actual animation clips, either embedded in a supported glTF or loaded through a separately implemented VRMA pipeline.
- Six outfit assets sharing the same skeleton and proportions, or a documented separate-model fallback with identity validation.
- Preview and source project/license information.

## Validation status

Static source checks are possible in CI. Browser/WebGL rendering, iPhone performance, real VRM expression playback, animation playback, and audio-driven lip sync must be tested with the actual model files on target browsers. They are not declared passed by this branch.


## Runtime lifecycle hardening

The runtime now:
- Rejects stale model-load completions when a newer outfit/model request supersedes them.
- Disposes the previous scene graph through the three-vrm `VRMUtils.deepDispose` helper after a successful replacement.
- Disposes a newly loaded scene if the runtime was closed while the request was in flight.
- Disconnects the resize observer and cancels the animation frame during teardown.
- Makes `dispose()` idempotent and rejects non-finite expression weights.

These safeguards reduce GPU/resource leaks and race conditions during repeated outfit changes or page teardown. They do not replace browser testing with a real VRM asset.

## Companion page integration

The companion page now contains an opt-in local model importer:
- The user can select a `.vrm`, `.glb`, or `.gltf` file from the device. The selected file is loaded through a browser object URL and is not uploaded to the ALEX CORE server.
- VRM and self-contained GLB are recommended. A standalone GLTF may fail if its external buffers or textures are not selected alongside it.
- The existing SVG remains the fallback and can be restored without deleting the imported model.
- The viewer supports pointer drag camera orbit, wheel/pinch-style zoom where the browser exposes wheel input, a lighting intensity slider, and automatic resize.
- Rendering pauses when the companion page is inactive or the document is hidden.
- Existing browser speech synthesis triggers the runtime's coarse `aa` mouth-open preset while speech is active. This is not phoneme-level lip sync.
- Existing expression buttons map to VRM standard presets when present. Unsupported expressions are reported rather than simulated.
- The waving action requests an actual clip named `waving`; if the asset has no such clip, the UI reports that limitation.

## iPhone-first handoff

The local file picker allows a VRM/GLB delivered to the iPhone Files app to be tested without desktop software or server upload. It does not create a humanoid model. The 3D asset still must be authored/exported by a compatible creation pipeline, then imported from Files. For a GLTF with external resources, package it as GLB first.

## Not yet delivered by the current asset package

The supplied six GLB prototypes were audited as having no humanoid skeleton, no animation clips, and no facial morph targets. They are not suitable as the final Frieren avatar or as interchangeable outfits. A production-ready character still requires a properly authored humanoid VRM/GLB, six coordinated fully clothed outfits, expression morphs, and actual animation clips. The viewer is now wired to accept those assets, but those assets are not fabricated by the web runtime.


## Delivery boundary and asset handoff

The web integration is an importer/viewer, not a character-authoring tool. It cannot infer a production-quality humanoid from the supplied prototype GLBs. The final asset must be supplied as a valid VRM (preferred) or self-contained GLB with a humanoid skeleton, facial expressions, and authored animation clips. Outfit variants must share a compatible rig or be authored as modular skinned meshes on that rig.

The local importer intentionally does not upload private character files. A user must choose the final asset from the device. The six prototype GLBs remain excluded from production outfit selection because the audit found no skeleton, animation clips, or facial morph targets in them.

A real production acceptance run must verify: iPhone Safari WebGL startup, portrait/landscape resizing, touch orbit/zoom, model load failure fallback, all required expressions, all authored clips, repeated outfit swaps without GPU leaks, speech start/end state, and server-side isolation of the character's chat/memory. Phoneme lip sync requires a separate audio/viseme source and is not accepted as complete based on the browser speech synthesis event alone.


## Temporary Frieren preview (Sketchfab)

The companion page includes an optional embedded 3D preview for a temporary stopgap:
- Model: [VRchat Frieren](https://sketchfab.com/3d-models/vrchat-frieren-7a8121c761644ab6b88b95a45351253e), uploaded by VRChat Preview.
- Listing license: Creative Commons Attribution (CC BY). The companion UI shows the creator/source credit and identifies it as fan art, not official.
- The model is embedded from Sketchfab; the ALEX CORE repository does not download, rehost, or redistribute the model files.
- This is a viewer-only fallback. It does not expose the mesh to the local clothing/material editor, and the listing metadata alone does not establish that humanoid rigging, facial expressions, or animation clips are present.
- The original local VRM/GLB importer remains available. Use the fallback control to return to the 2D avatar, or import a local model to replace the preview.
- The underlying Frieren character remains third-party intellectual property. The uploader's model license does not grant rights to the underlying franchise.

The embed is an interim convenience, not acceptance of the final character asset. A final asset still needs a verified license/permission, humanoid rig, expressions, animation clips, and a compatible modular outfit package.
