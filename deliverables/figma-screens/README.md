# DentaVerse screens for Figma

Twelve screens rendered from the running React app, each placed in one context scenario (morning/night, Bluetooth
welcome, identity panel, presentation mode, fatigue, locked, quiz, air-drawing guide, teaching shapes). Names, devices
and scores are sample data.

- `NN-name.html`: a self-contained snapshot (styles inlined, the 3D tooth captured as an image). Importing it gives
  editable Figma layers: text, vectors and auto-sized frames.
- `NN-name.png`: what the screen looks like, for quick reference.

Figma file: <https://www.figma.com/design/5ZXEIdJmy5PgaRRs4icpdr>

## Import the remaining screens

The file already contains the header, the Studio and the presentation-mode Workbench. To add the others:

1. In Figma: **Plugins → Find more plugins →** install **html.to.design** (free).
2. Run it, choose **Import from file / HTML**, and select one of the `.html` files here.
3. Repeat for each screen and arrange the frames in a grid.

An earlier import of all twelve screens is also kept in the file's **version history** (File → Show version history).

Regenerate the snapshots after UI changes with the coordinator running:

```powershell
node tools/export_figma_screens.mjs
```
