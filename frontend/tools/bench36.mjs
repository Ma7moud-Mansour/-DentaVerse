import { chromium } from "@playwright/test";
import { createServer } from "vite";

// Run from frontend. Serve an empty page so the live coordinator is never contacted.
const server = await createServer({
  server: { host: "127.0.0.1", port: 5188 },
});
await server.listen();
const browser = await chromium.launch({
  channel: "msedge",
  args: ["--force_high_performance_gpu", "--enable-gpu"],
});
try {
  const page = await browser.newPage();
  await page.route("http://127.0.0.1:5188/", (route) =>
    route.fulfill({ contentType: "text/html", body: "<body></body>" }),
  );
  await page.goto("http://127.0.0.1:5188/");
  page.on("console", (m) => console.log(m.text()));
  await page.evaluate(async () => {
    const T = await import("/node_modules/three/build/three.module.js");
    const { GLTFLoader } =
      await import("/node_modules/three/examples/jsm/loaders/GLTFLoader.js");
    const { prepareTissues, showTissues } = await import("/src/tissues.js");
    const { nearestSurface, visibleSurfaces } =
      await import("/src/instruments.js");
    const renderer = new T.WebGLRenderer({
      antialias: true,
      powerPreference: "high-performance",
    });
    renderer.setSize(900, 650);
    document.body.append(renderer.domElement);
    const gl = renderer.getContext();
    console.log(
      gl.getParameter(
        gl.getExtension("WEBGL_debug_renderer_info").UNMASKED_RENDERER_WEBGL,
      ),
    );
    const camera = new T.PerspectiveCamera(34, 900 / 650, 0.1, 100);
    camera.position.z = 7.6;
    const frame = () => new Promise(requestAnimationFrame);
    for (const kind of ["old", "new", "new", "old"]) {
      const scene = new T.Scene();
      const light = new T.DirectionalLight(0xfff4df, 3.2);
      light.position.set(-3, 5, 5);
      scene.add(new T.HemisphereLight(0xfffcf0, 0x4c665a, 2.6), light);
      const now = performance.now();
      const path =
        kind === "new" ? "specimens/Tooth_36" : "maxillary-first-molar-left";
      const { scene: asset } = await new GLTFLoader().loadAsync(
        "/models/" + path + ".glb?t=" + now,
      );
      const load = performance.now() - now;
      const group = new T.Group();
      if (kind === "new") {
        prepareTissues(asset, 3);
        asset.updateMatrixWorld(true);
        for (const layer of ["pulp", "enamel", "dentin", "surface"]) {
          showTissues(asset, layer);
          const meshes = visibleSurfaces(asset);
          const hit = nearestSurface(asset, new T.Vector3(0, 0, 3));
          if (
            meshes.length !== (layer === "surface" ? 2 : 1) ||
            !hit ||
            hit.signed <= 0 ||
            nearestSurface(asset, hit.point).distance > 1e-5
          )
            throw Error("Contact failed " + layer);
        }
      } else {
        const box = new T.Box3().setFromObject(asset);
        const s = 3 / box.getSize(new T.Vector3()).y;
        asset.position.copy(box.getCenter(new T.Vector3())).multiplyScalar(-s);
        asset.scale.setScalar(s);
        group.rotation.x = Math.PI;
      }
      group.add(asset);
      scene.add(group);
      const times = [];
      let last = await frame();
      for (let i = 0; i < 210; i++) {
        group.rotation.y = i * 0.025;
        renderer.render(scene, camera);
        const t = await frame();
        if (i >= 30) times.push(t - last);
        last = t;
      }
      const ms = times.reduce((x, y) => x + y) / times.length;
      console.log(
        JSON.stringify({
          kind,
          load,
          ms,
          fps: 1000 / ms,
          p95: times.sort((x, y) => x - y)[170],
          ...renderer.info.render,
        }),
      );
      asset.traverse((m) => {
        m.geometry?.dispose();
        if (m.material) {
          for (const v of Object.values(m.material))
            if (v?.isTexture) v.dispose();
          m.material.dispose();
        }
      });
    }
  });
} finally {
  await browser.close();
  await server.close();
}
