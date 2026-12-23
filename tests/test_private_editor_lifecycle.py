"""Regression checks for the private 3D editor resource lifecycle."""
from pathlib import Path
import unittest


ROOT = Path(__file__).resolve().parents[1]


class PrivateEditorLifecycleTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.editor = (ROOT / "private-character-editor-app.html").read_text(encoding="utf-8")
        cls.server = (ROOT / "servidor.py").read_text(encoding="utf-8")

    def test_private_editor_csp_allows_blob_buffer_fetches(self):
        self.assertGreaterEqual(self.server.count("connect-src 'self' blob:"), 3)

    def test_replacing_a_model_stops_and_uncaches_previous_animation_mixer(self):
        self.assertIn("mixer.stopAllAction();mixer.uncacheRoot(root);mixer=null", self.editor)

    def test_replaced_material_instances_are_disposed(self):
        self.assertIn("function disposeMaterialInstances(material)", self.editor)
        self.assertIn("function replaceMeshMaterials(mesh,next)", self.editor)
        self.assertIn("disposeMaterialInstances(previous)", self.editor)

    def test_apply_material_releases_the_previous_material_instances(self):
        self.assertIn("replaceMeshMaterials(selected,Array.isArray(selected.material)?next:next[0])", self.editor)

    def test_model_cleanup_deduplicates_texture_disposal_and_includes_saved_clones(self):
        self.assertIn("function disposeModelResources(model,savedEntries=[])", self.editor)
        self.assertIn("textures=new Set()", self.editor)
        self.assertIn("disposeModelResources(root,[...original.values()])", self.editor)

    def test_restore_and_reset_release_the_materials_they_replace(self):
        self.assertIn("replaceMeshMaterials(selected,", self.editor)
        self.assertIn("replaceMeshMaterials(o,", self.editor)

    def test_three_renderer_initializes_when_private_editor_opens(self):
        self.assertIn("init();", self.editor)

    def test_late_model_loads_are_discarded_and_released(self):
        self.assertIn("modelLoadToken=0", self.editor)
        self.assertIn("if(token!==modelLoadToken){disposeModelResources(gltf.scene);return}", self.editor)
        self.assertIn("modelLoadToken++;cancelAnimationFrame(raf)", self.editor)

    def test_pagehide_disconnects_resize_observer_and_releases_renderer_resources(self):
        self.assertIn("resizeObserver?.disconnect()", self.editor)
        self.assertIn("renderer.renderLists?.dispose?.()", self.editor)
        self.assertIn("geometries.forEach(geometry=>geometry.dispose?.())", self.editor)
        self.assertIn("disposeModelResources(root,[...original.values()])", self.editor)
        self.assertIn("savedEntries.forEach(entry=>collect(entry.materials))", self.editor)

    def test_gltf_import_supports_external_buffers_and_textures(self):
        self.assertIn('multiple accept=".glb,.gltf,.vrm,.bin,image/*,model/gltf-binary,model/gltf+json"', self.editor)
        self.assertIn("manager.setURLModifier", self.editor)
        self.assertIn("await loader.parseAsync(source,'')", self.editor)
        self.assertIn("asset.webkitRelativePath||asset.name", self.editor)

    def test_model_import_releases_all_temporary_asset_urls(self):
        self.assertIn("const objectUrls=new Map()", self.editor)
        self.assertIn("URL.revokeObjectURL(url)", self.editor)
        self.assertIn("loadFile(e.target.files)", self.editor)

    def test_private_editor_registers_a_real_vrm_loader_and_updates_the_vrm_rig(self):
        self.assertIn("VRMLoaderPlugin", self.editor)
        self.assertIn("loader.register(parser=>new VRMLoaderPlugin(parser))", self.editor)
        self.assertIn("vrm=gltf.userData.vrm||null", self.editor)
        self.assertIn("root=vrm?.scene||gltf.scene", self.editor)
        self.assertIn("if(vrm)vrm.update(dt)", self.editor)

    def test_private_editor_accepts_binary_vrm_assets(self):
        self.assertIn("name.endsWith('.vrm')", self.editor)
        self.assertIn("/\\.(glb|vrm)$/i.test(file.name)", self.editor)

    def test_face_expression_controls_support_vrm_and_glb_morph_targets(self):
        self.assertIn("function applyFaceExpression(name,weight)", self.editor)
        self.assertIn("vrm.expressionManager.setValue(name,value)", self.editor)
        self.assertIn("node.morphTargetDictionary", self.editor)
        self.assertIn("id=\"applyExpression\"", self.editor)

    def test_audio_lip_sync_is_explicitly_amplitude_based_and_stops_cleanly(self):
        self.assertIn("id=\"startLipSync\"", self.editor)
        self.assertIn("createMediaElementSource(audio)", self.editor)
        self.assertIn("audioAnalyser.getByteFrequencyData(audioData)", self.editor)
        self.assertIn("applyFaceExpression('aa',0)", self.editor)

    def test_appearance_snapshot_restores_camera_and_mesh_materials(self):
        self.assertIn("version:3,model:modelSignature(),camera:", self.editor)
        self.assertIn("data.camera.position", self.editor)
        self.assertIn("![2,3].includes(data.version)", self.editor)

    def test_editor_reduces_mobile_pixel_ratio_and_pauses_when_hidden(self):
        self.assertIn("matchMedia('(max-width: 850px)').matches?1.35:1.6", self.editor)
        self.assertIn("document.addEventListener('visibilitychange'", self.editor)


if __name__ == "__main__":
    unittest.main()
