# Frieren 3D model creation: iPhone-first route

## Verified tool constraints

- **ISD Studio 3D** is listed by Apple's App Store as compatible with iPhone and iPad and advertises glTF animation, skeleton rigging, motion creation and VRM export. The listing currently shows a small review sample and a low rating, so test the free workflow and confirm export works before buying anything: https://apps.apple.com/us/app/isd-studio-3d/id6504453776
- **VRoid Studio** is the stronger established character-creation route and exports VRM, but the official site lists Windows/macOS and an iPad app, not an iPhone app: https://vroid.com/en/studio
- **Ekza Studio** supports GLB/VRM rigging and animation in a browser, but its own page says Chrome/Edge are supported today, desktop is best, Auto-Rig also works on a tablet, and a touch-first phone UI is still planned. Do not assume it works on iPhone Safari: https://www.ekza.io/studio

## Recommended sequence with only an iPhone

1. Try the free/basic features in ISD Studio 3D. First verify that the app opens on the iPhone, lets you save a project, and exports a VRM or GLB file to Files. Do not pay until this export is confirmed.
2. Build an original fully clothed elf-mage character: long silver hair with two side ties, green eyes, pointed ears, delicate face, and a white-and-gold mage outfit. Keep proportions humanoid and use a neutral A-pose or T-pose for rigging.
3. Add a humanoid skeleton and skin weights. Verify the model deforms at shoulders, elbows, hips, knees and neck. A static mesh is not enough.
4. Add facial expressions/blend shapes or VRM expression presets: neutral/relaxed, happy, soft smile, sad, surprised, curious, thinking and blink.
5. Add real animation clips and name them consistently: idle, blink, talking, waving, walking, greeting, thinking, turn and happy. The site only plays clips that exist in the imported file.
6. Create the six fully clothed outfits: classic, gothic, winter, academic, casual and fantasy/adventurer. Prefer interchangeable meshes on the same rig. If exporting separate models, keep the face, hair, scale and skeleton consistent and test them individually.
7. Export VRM 1.0 if available. Save the editable source project and record the licenses/permissions for any templates, textures or accessories. Keep the final VRM in the iPhone Files app.
8. Open the ALEX CORE Frieren page, choose **Carregar modelo 3D**, select the VRM/GLB from Files, and review the asset report. The file is loaded locally in the browser and is not uploaded to the server.

## If the iPhone app cannot produce the required quality

That is a real tool limitation, not something to paper over with a fake avatar. The next practical step is an iPad running VRoid Studio or a desktop running VRoid Studio/Blender, or an external 3D artist who can deliver the editable source plus a rigged VRM. The ALEX CORE viewer is prepared to import the finished asset.

## Acceptance checks before calling the character complete

- VRM humanoid skeleton is recognized.
- Skinned meshes are present and deform correctly.
- Facial expression presets/morph targets are present and work.
- Actual animation clips appear in the viewer's animation selector and play without competing clips.
- All six outfits preserve the same character identity and proportions.
- Chat, browser voice, 2D fallback and iPhone responsiveness continue working.
- No administrator area, authentication or credentials are changed.