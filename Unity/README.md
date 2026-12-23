# DentaVerse in Unity

## Desktop preview

1. Start the [web workbench](../START_HERE.md) with its API on 127.0.0.1 port 8000. Choose a tooth and isolate it.
2. Open this folder in Unity 2022.3.62f3. Allow Package Manager to resolve glTFast. Run **DentaVerse > Sync dental assets**, then **Verify imported specimens**. Repeat the sync after changing the web models. The seven GLB copies are local and ignored.
3. Open **Assets/DentaVerse.unity** and press Play. Switch teeth, rotate and zoom from the browser. Pause or lock the session to hide the mesh. This is a read-only display. It requests only the geometry projection at /api/unity/specimen.

External surfaces by University of Dundee, School of Dentistry, [CC BY 4.0 and adaptations](../frontend/public/models/ATTRIBUTION.md). The preview centers, rotates, normalizes and optionally mirrors each mesh. Anatomy review is pending. The web tissue illustrations are separate from these meshes.

## Reproduce the automated check

Close the editor for this project. From the repository root in PowerShell, run

~~~powershell
.venv/Scripts/python.exe tools/check_unity.py "C:/Program Files/Unity 2022.3.62f3/Editor/Unity.exe"
~~~

The test starts a temporary loopback session on port 8029, checks imported geometry and materials, selects a canine via WebSocket and checks its renderer, mirror and zoom in headless Play Mode. Synthetic target events exercise visibility only. See .review/unity-check.log for diagnostics. This does not test a webcam or visual quality.

## Optional Vuforia path (pending SDK and live validation)

The checked-in scene runs without Vuforia. The [download portal](https://developer.vuforia.com/downloads/sdk) offered 11.4.4, which requires Unity 6 according to the [release notes](https://developer.vuforia.com/library/vuforia-engine/release-notes/vuforia-engine-release-notes/). Do not import that build into this 2022 project.

1. Obtain an official Unity 2022.3-compatible Vuforia Engine package with the ObserverFactory API. Import it locally. Keep the license in the local Vuforia configuration only. Do not commit license keys or SDK archives.
2. Duplicate the preview scene locally, disable Dental Camera in the copy, add the Vuforia ARCamera and configure the webcam. Enable DENTAVERSE_VUFORIA in Player Settings under Scripting Define Symbols for the desktop target. The conditional DentalMarker adapter has not been compiled with the SDK.
3. Print [DentaTarget](Assets/Resources/DentaTarget.png) as a 15 cm square. Release the webcam from the web or desktop capture worker first. Enter Play in the copied scene. The adapter requests a runtime [instant image target](https://developer.vuforia.com/library/vuforia-engine/images-and-objects/image-targets/instant-image-targets/) of width 0.15 m.
4. Confirm the tooth is hidden until tracking, follows translation and rotation of the printed sheet, holds scale at different distances and hides on loss. Check reacquisition, tooth changes, pause and lock. Record failures separately from the browser's 2D AR overlay.
