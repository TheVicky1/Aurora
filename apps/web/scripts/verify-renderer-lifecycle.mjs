/* global window, document */
import assert from "node:assert/strict";
import fs from "node:fs";
const { chromium } = await import(process.env.AURORA_PLAYWRIGHT_MODULE || "playwright");
const origin = process.env.AURORA_WEB_ORIGIN || "http://127.0.0.1:3100";
if (!["localhost", "127.0.0.1"].includes(new URL(origin).hostname)) throw new Error("Local verification only");
const output = process.env.AURORA_BROWSER_OUTPUT || "/private/tmp/aurora-integration-verification";
fs.mkdirSync(output, { recursive: true });
const browser = await chromium.launch({ executablePath: process.env.AURORA_CHROME_PATH, headless: true });
const context = await browser.newContext();
await context.addInitScript(() => {
  const audit = window.auroraAudit = { renderers: [], scenes: [], frames: new Set(), listeners: new Set() };
  const request = window.requestAnimationFrame.bind(window), cancel = window.cancelAnimationFrame.bind(window);
  window.requestAnimationFrame = callback => {
    const id = request(time => { audit.frames.delete(id); callback(time); }); audit.frames.add(id); return id;
  };
  window.cancelAnimationFrame = id => { audit.frames.delete(id); return cancel(id); };
  const add = window.addEventListener.bind(window), remove = window.removeEventListener.bind(window);
  window.addEventListener = (type, callback, options) => { if (type === "resize") audit.listeners.add(callback); return add(type, callback, options); };
  window.removeEventListener = (type, callback, options) => { if (type === "resize") audit.listeners.delete(callback); return remove(type, callback, options); };
  window.__THREE_DEVTOOLS__ = new EventTarget();
  window.__THREE_DEVTOOLS__.addEventListener("observe", event => {
    const object = event.detail;
    if (object.isScene) audit.scenes.push({ object, resources: new Set(), disposed: new Set() });
    if (!object.isWebGLRenderer) return;
    const entry = { object, disposed: false, released: false, renders: 0 }; audit.renderers.push(entry);
    const render = object.render.bind(object), dispose = object.dispose.bind(object), release = object.forceContextLoss.bind(object);
    object.dispose = () => { entry.disposed = true; return dispose(); };
    object.forceContextLoss = () => { entry.released = true; return release(); };
    object.render = (scene, camera) => {
      entry.renders++;
      const record = audit.scenes.find(item => item.object === scene);
      function watch(resource) {
        if (!resource || record.resources.has(resource.uuid)) return;
        record.resources.add(resource.uuid); resource.addEventListener("dispose", () => record.disposed.add(resource.uuid));
      }
      scene.traverse(node => { watch(node.geometry); for (const material of [].concat(node.material || [])) { watch(material); watch(material.map); watch(material.displacementMap); } });
      return render(scene, camera);
    };
  });
  window.rendererSnapshot = () => ({
    frames: audit.frames.size, listeners: audit.listeners.size,
    renderers: audit.renderers.map(record => ({ disposed: record.disposed, released: record.released, lost: record.object.getContext().isContextLost(), connected: record.object.domElement.isConnected, renders: record.renders, memory: { ...record.object.info.memory }, programs: record.object.info.programs?.length })),
    scenes: audit.scenes.map(record => ({ children: record.object.children.length, resources: record.resources.size, disposed: record.disposed.size }))
  });
});
const page = await context.newPage(); page.setDefaultTimeout(10000);
const errors = [], checks = [], lifecycle = [];
page.on("pageerror", error => errors.push(error.message));
const check = (label, value) => { assert(value, label); checks.push(label); };
try {
  for (const [width, height] of [[1440, 900], [390, 844]]) {
    await page.setViewportSize({ width, height }); await page.goto(`${origin}/explorer`, { waitUntil: "domcontentloaded" });
    await page.waitForFunction(() => window.auroraAudit.renderers.some(record => record.renders > 1));
    await page.getByText("LOLA visual relief", { exact: true }).waitFor();
    const canvas = await page.locator("canvas").elementHandle();
    for (let index = 0; index < 24; index++) await page.getByRole("button", { name: ["Globe", "Terrain Cutout", "2D Projection"][index % 3], exact: true }).click();
    check(`${width} one active renderer through rapid transitions`, await page.evaluate(() => window.auroraAudit.renderers.filter(record => !record.disposed).length === 1));
    check(`${width} same canvas through transitions`, await canvas.evaluate(element => element === document.querySelector("canvas")));
    for (let cycle = 0; cycle < 3; cycle++) {
      await page.evaluate(() => window.next.router.push("/planner")); await page.waitForURL("**/planner", { waitUntil: "domcontentloaded" });
      await page.waitForFunction(() => window.auroraAudit.renderers.every(record => record.disposed));
      const snapshot = await page.evaluate(() => window.rendererSnapshot()); lifecycle.push({ width, cycle, snapshot });
      check(`${width} unmount ${cycle} removes canvas`, await page.locator("canvas").count() === 0);
      check(`${width} unmount ${cycle} cancels frames/listeners`, snapshot.frames === 0 && snapshot.listeners === 0);
      check(`${width} unmount ${cycle} releases renderer`, snapshot.renderers.every(record => record.disposed && record.released && record.lost && !record.connected && record.memory.geometries === 0 && record.memory.textures === 0 && record.programs === 0));
      check(`${width} unmount ${cycle} disposes observed resources`, snapshot.scenes.every(record => record.children === 0 && record.resources > 0 && record.resources === record.disposed));
      await page.waitForTimeout(100);
      check(`${width} unmount ${cycle} stops rendering`, JSON.stringify(snapshot.renderers.map(record => record.renders)) === JSON.stringify((await page.evaluate(() => window.rendererSnapshot())).renderers.map(record => record.renders)));
      await page.evaluate(() => window.next.router.push("/explorer")); await page.waitForURL("**/explorer", { waitUntil: "domcontentloaded" });
      await page.waitForFunction(() => window.auroraAudit.renderers.filter(record => !record.disposed).length === 1 && document.querySelectorAll("canvas").length === 1);
      for (const name of ["Terrain Cutout", "2D Projection", "Globe"]) await page.getByRole("button", { name, exact: true }).click();
      check(`${width} remount ${cycle} controls restored`, await page.getByTitle("Zoom In", { exact: true }).isVisible());
    }
  }
  check("no renderer exceptions", errors.length === 0);
} finally {
  fs.writeFileSync(`${output}/lifecycle.json`, JSON.stringify({ checks, errors, lifecycle }, null, 2));
  await browser.close();
}
console.log(JSON.stringify({ assertions: checks.length, errors, output }, null, 2));
