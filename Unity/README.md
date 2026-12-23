# DentaVerse in Unity

## Desktop preview

1. Start the [web workbench](../START_HERE.md) with its API on 127.0.0.1 port 8000. Choose a tooth and isolate it.
2. Open this folder in Unity 2022.3.62f3. Allow Package Manager to resolve glTFast. Run **DentaVerse > Sync dental assets**, then **Verify imported specimens**. Repeat the sync after changing the web models. The eight GLB copies are local and ignored.
3. Open **Assets/DentaVerse.unity** and press Play. Switch teeth, rotate and zoom from the browser. Pause or lock the session to hide the mesh. This is a read-only display. It requests only the geometry projection at /api/unity/specimen.

FDI 36 uses DentaVerse modeled enamel and cementum for the surface. Select enamel, dentin or pulp in the browser to isolate it in Unity. The remaining specimens use external surfaces by University of Dundee, School of Dentistry, [CC BY 4.0 and adaptations](../frontend/public/models/ATTRIBUTION.md). The preview centers, rotates, normalizes and optionally mirrors each mesh. Anatomy review is pending. The web tissue illustrations are separate from these meshes.

## Reproduce the automated check

Close the editor for this project. From the repository root in PowerShell, run

~~~powershell
.venv/Scripts/python.exe tools/check_unity.py "C:/Program Files/Unity 2022.3.62f3/Editor/Unity.exe"
~~~

The test starts a temporary loopback session on port 8029, checks imported geometry and materials, selects FDI 36 via WebSocket and checks the two exterior renderers, left orientation and zoom in headless Play Mode. Synthetic target events exercise visibility only. See .review/unity-check.log for diagnostics. This does not test a webcam or visual quality.

## Optional Vuforia path

The desktop preview runs without Vuforia. The local installation has Vuforia 10.19.3, an ARCamera in DentaVerse_AR.unity and the DENTAVERSE_VUFORIA symbol. These local files, license and SDK archive are outside this change. Package Manager warns about editor support. The local webcam initialized and the target was created, but physical tracking remains unverified.

1. If the local scene is available, use it directly. Keep the license private.
2. On a clean checkout, obtain a compatible SDK first. In a duplicate scene disable Dental Camera, add the Vuforia ARCamera, configure the webcam and enable DENTAVERSE_VUFORIA in desktop Scripting Define Symbols.
3. Print [DentaTarget](Assets/Resources/DentaTarget.png) as a 15 cm square. Release the webcam from the web or desktop capture worker first. Enter Play in the copied scene. The adapter requests a runtime [instant image target](https://developer.vuforia.com/library/vuforia-engine/images-and-objects/image-targets/instant-image-targets/) of width 0.15 m.
4. Confirm the tooth is hidden until tracking, follows translation and rotation of the printed sheet, holds scale at different distances and hides on loss. Check reacquisition, tooth changes, pause and lock. Record failures separately from the browser's 2D AR overlay.
