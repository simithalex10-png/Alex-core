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
        self.assertIn('multiple accept=".glb,.gltf,.bin,image/*,model/gltf-binary,model/gltf+json"', self.editor)
        self.assertIn("manager.setURLModifier", self.editor)
        self.assertIn("await loader.parseAsync(source,'')", self.editor)
        self.assertIn("asset.webkitRelativePath||asset.name", self.editor)

    def test_model_import_releases_all_temporary_asset_urls(self):
        self.assertIn("const objectUrls=new Map()", self.editor)
        self.assertIn("URL.revokeObjectURL(url)", self.editor)
        self.assertIn("loadFile(e.target.files)", self.editor)


if __name__ == "__main__":
    unittest.main()
