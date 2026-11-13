#!/usr/bin/env node
// Builds the Aurora marketing site (read-only source) into an isolated output directory.
//
// Usage:
//   node scripts/build-marketing-assets.mjs [--source <dir>] [--out <dir>] [--check]
//
// The source directory is REQUIRED: --source <dir> or env AURORA_MARKETING_SOURCE (no default).
// Default output: apps/web/public/marketing. Four debug images are excluded (EXCLUDED_PUBLIC_FILES).
// Output layout mirrors the source preview server's URL layout:
//   <out>/{index,about,pricing,contact,privacy-policy}.html
//   <out>/styles.css
//   <out>/<module>.js            (TypeScript types stripped, ./x.ts -> ./x.js)
//   <out>/public/**              (byte-for-byte copy of source public/)
//   <out>/public/models/nasa_lro_mesh.bin   (gunzipped mesh, browser-readable)
//   <out>/marketing-manifest.json
// The source directory is only ever read. Any missing/invalid input is a hard failure.

import { createHash } from "node:crypto";
import fs from "node:fs";
import module from "node:module";
import path from "node:path";
import { fileURLToPath } from "node:url";
import zlib from "node:zlib";

const SCRIPT_DIR = path.dirname(fileURLToPath(import.meta.url));
const WEB_ROOT = path.resolve(SCRIPT_DIR, "..");

// No machine-specific default source: it must be supplied via --source or AURORA_MARKETING_SOURCE.
const DEFAULT_OUT = path.join(WEB_ROOT, "public", "marketing");

// Exact public/-relative files that are intentionally NOT emitted (confirmed debug artifacts).
// This is not a pattern list: every other source asset is copied unchanged.
const EXCLUDED_PUBLIC_FILES = Object.freeze([
  "images/debug_diff.png",
  "images/debug_old_contours.jpg",
  "images/debug_slice_alignment.png",
  "images/debug_warped_to_old.png"
]);

const PAGES = ["index", "about", "pricing", "contact", "privacy-policy"];
const STYLES = "src/styles.css";
// Module list mirrors JS_MODULE_ROUTES in the source scripts/dev-server.ts.
const MODULES = [
  "loader",
  "navigation",
  "camera-rig",
  "starfield",
  "lunar-lod-shader",
  "lunar-orbiter",
  "tagline-overlay",
  "moon-scene",
  "contact-scene"
];
const MESH_GZ = "public/models/nasa_lro_mesh.bin.gz";
const MESH_BIN = "public/models/nasa_lro_mesh.bin";
// The source preview server serves these URL prefixes from public/.
const URL_ALIASES = [
  ["/images/", "public/images/"],
  ["/fonts/", "public/fonts/"]
];
const ROUTES = new Set([
  "/",
  "/about",
  "/pricing",
  "/contact",
  "/privacy-policy",
  "/privacy",
  "/explorer",
  "/planner"
]);

class BuildError extends Error {}

function fail(message) {
  throw new BuildError(message);
}

function parseArgs(argv) {
  const args = { source: process.env.AURORA_MARKETING_SOURCE || undefined, out: DEFAULT_OUT, check: false };
  for (let i = 0; i < argv.length; i++) {
    const arg = argv[i];
    if (arg === "--source") args.source = argv[++i] ?? fail("--source requires a value");
    else if (arg === "--out") args.out = argv[++i] ?? fail("--out requires a value");
    else if (arg === "--check") args.check = true;
    else fail(`Unknown argument: ${arg}`);
  }
  if (!args.source || !args.source.trim()) {
    fail(
      "No marketing source directory supplied. Pass --source <dir> or set AURORA_MARKETING_SOURCE " +
        "to the aurora-ui-lab checkout (it is read-only input; this script never writes to it)."
    );
  }
  args.source = path.resolve(args.source);
  args.out = path.resolve(args.out);
  return args;
}

function requireFile(root, rel) {
  const full = path.join(root, rel);
  let stat;
  try {
    stat = fs.statSync(full);
  } catch (error) {
    fail(`Required source file missing or unreadable: ${rel} (${full}): ${error.message}`);
  }
  if (!stat.isFile() || stat.size === 0) fail(`Required source file is not a non-empty file: ${rel}`);
  return full;
}

function walk(dir) {
  const files = [];
  for (const entry of fs.readdirSync(dir, { withFileTypes: true })) {
    const full = path.join(dir, entry.name);
    if (entry.isDirectory()) files.push(...walk(full));
    else if (entry.isFile()) files.push(full);
    else fail(`Unsupported entry type in source public/: ${full}`);
  }
  return files.sort();
}

function sha256(buffer) {
  return createHash("sha256").update(buffer).digest("hex");
}

// Same transformation as compileBrowserModule() in the source dev-server.
function compileModule(source) {
  if (typeof module.stripTypeScriptTypes !== "function") {
    fail("This Node.js version lacks module.stripTypeScriptTypes (need Node >= 22.13).");
  }
  const stripped = module.stripTypeScriptTypes(source);
  return stripped.replace(/from\s+["']\.\/([a-z0-9-]+)\.ts["']/g, 'from "./$1.js"');
}

function write(outRoot, rel, data, written) {
  const dest = path.join(outRoot, rel);
  fs.mkdirSync(path.dirname(dest), { recursive: true });
  fs.writeFileSync(dest, data);
  written.push({ path: rel.split(path.sep).join("/"), bytes: data.length, sha256: sha256(data) });
}

function resolveLocalRef(outRoot, ref, fromRel) {
  let clean = ref.split("#")[0].split("?")[0];
  if (!clean) return { skip: true };
  if (/^(?:[a-z][a-z0-9+.-]*:|\/\/)/i.test(clean)) return { skip: true };
  if (ROUTES.has(clean.replace(/\/$/, "") || "/") || clean.startsWith("/api/")) return { skip: true };
  if (!clean.startsWith("/")) {
    clean = path.posix.join("/", path.posix.dirname(fromRel), clean);
  }
  const candidates = [clean];
  let aliasUsed = null;
  for (const [prefix, target] of URL_ALIASES) {
    if (clean.startsWith(prefix)) {
      candidates.push(`/${target}${clean.slice(prefix.length)}`);
      aliasUsed = prefix;
    }
  }
  for (const candidate of candidates) {
    if (fs.existsSync(path.join(outRoot, candidate)) && fs.statSync(path.join(outRoot, candidate)).isFile()) {
      return { ok: true, resolved: candidate, alias: candidate === clean ? null : aliasUsed };
    }
  }
  return { ok: false, clean };
}

// CSS url() token: must be a standalone function name. The lookbehind rejects identifier
// characters and member access, so JavaScript such as `new URL(document.referrer)` or
// `foo.url(x)` is not mistaken for a CSS reference.
const CSS_URL = /(?<![\w$.-])url\(\s*(?:"([^"]*)"|'([^']*)'|([^"')\s][^)\s]*))\s*\)/gi;

function collectRefs(text, kind) {
  const refs = new Set();
  const add = (value) => {
    if (value && value.trim()) refs.add(value.trim());
  };
  const addCssUrls = (css) => {
    for (const m of css.matchAll(CSS_URL)) add(m[1] ?? m[2] ?? m[3]);
  };
  const addJsLiterals = (js) => {
    for (const m of js.matchAll(/["'`](\/(?:public|images|fonts)\/[^"'`\s]+)["'`]/g)) add(m[1]);
  };
  if (kind === "html") {
    // Inline <script> bodies are JavaScript, not markup: scan them only for explicit
    // asset-path string literals. Comments are dropped; the <script> tags themselves
    // stay in the markup so their src attributes are still validated.
    const scriptBodies = [];
    const markup = text
      .replace(/<!--[\s\S]*?-->/g, "")
      .replace(/<script\b([^>]*)>([\s\S]*?)<\/script\s*>/gi, (_match, attrs, body) => {
        scriptBodies.push(body);
        return `<script${attrs}></script>`;
      });
    for (const m of markup.matchAll(/(?<![\w:-])(?:src|href|poster)\s*=\s*["']([^"']+)["']/gi)) add(m[1]);
    for (const m of markup.matchAll(/(?<![\w:-])srcset\s*=\s*["']([^"']+)["']/gi)) {
      for (const part of m[1].split(",")) add(part.trim().split(/\s+/)[0]);
    }
    addCssUrls(markup);
    for (const body of scriptBodies) addJsLiterals(body);
  } else if (kind === "css") {
    addCssUrls(text);
  } else if (kind === "js") {
    addJsLiterals(text);
  }
  return [...refs];
}

// Connects marketing Explorer CTAs to the /explorer application route, preserving styling
// and animations while enabling standard full-page browser navigation.
function connectExplorerCtas(html) {
  // 1. Transform nav explorer buttons: <button ... aurora-nav-explorer ...> ... </button> -> <a href="/explorer" ...> ... </a>
  let out = html.replace(
    /<button\b([^>]*\baurora-nav-explorer\b[^>]*)>([\s\S]*?)<\/button>/gi,
    (_match, attrs, content) => {
      const cleanAttrs = attrs
        .replace(/\btype=["']button["']/gi, "")
        .replace(/\baria-disabled=["']true["']/gi, "")
        .replace(/\btitle=["'][^"']*["']/gi, "")
        .replace(/\s+/g, " ")
        .trim();
      return `<a href="/explorer" ${cleanAttrs}>${content}</a>`;
    }
  );

  // 2. Transform entry CTA buttons: <button ... aurora-entry-button ...> ... </button> -> <a href="/explorer" ...> ... </a>
  out = out.replace(
    /<button\b([^>]*\baurora-entry-button\b[^>]*)>([\s\S]*?)<\/button>/gi,
    (_match, attrs, content) => {
      const cleanAttrs = attrs
        .replace(/\btype=["']button["']/gi, "")
        .replace(/\baria-disabled=["']true["']/gi, "")
        .replace(/\btitle=["'][^"']*["']/gi, "")
        .replace(/\s+/g, " ")
        .trim();
      return `<a href="/explorer" ${cleanAttrs}>${content}</a>`;
    }
  );

  // 3. Transform pricing card Explorer CTA: <a href="/" class="aurora-pricing-cta aurora-cta-explorer" ...>
  out = out.replace(
    /<a\b([^>]*\baurora-cta-explorer\b[^>]*)>/gi,
    (_match, attrs) => `<a${attrs.replace(/\bhref=["']\/["']/g, 'href="/explorer"')}>`
  );

  return out;
}

// Configures contact form submission to FormSubmit (teamsaurora@gmail.com)
// with structured tabular email presentation, field validation, and accessible feedback.
function configureContactForm(html) {
  // 1. Configure form element with FormSubmit action, method, and hidden fields for table format & captcha
  let out = html.replace(
    /<form id=["']contact-form["'][^>]*>/gi,
    `<form id="contact-form" class="aurora-minimal-form" action="https://formsubmit.co/teamsaurora@gmail.com" method="POST" novalidate>
              <!-- FormSubmit configuration: structured tabular formatting -->
              <input type="hidden" name="_template" value="table" />
              <input type="hidden" name="_subject" value="New Aurora Contact Inquiry" />
              <input type="hidden" name="_captcha" value="false" />`
  );

  // 2. Ensure submit button is active and accessible (not disabled)
  out = out.replace(
    /<button([^>]*id=["']contact-submit-btn["'][^>]*)>/gi,
    (_m, attrs) => {
      const clean = attrs
        .replace(/\s*\bdisabled\b/gi, "")
        .replace(/\s*\baria-disabled=["'][^"']*["']/gi, "")
        .replace(/\s*\btitle=["'][^"']*["']/gi, "");
      return `<button${clean}>`;
    }
  );

  // 3. Ensure status banner is initially hidden and ready for polite announcements
  out = out.replace(
    /<div id=["']contact-status["'][^>]*>[\s\S]*?<\/div>/gi,
    '<div id="contact-status" class="contact-status-banner" role="status" aria-live="polite" hidden></div>'
  );

  // 4. Transform the submit handler to post to FormSubmit AJAX endpoint with structured tabular fields
  const ajaxHandler = `form.addEventListener("submit", async (e) => {
        e.preventDefault();
        statusBanner.hidden = true;
        statusBanner.className = "contact-status-banner";
        statusBanner.textContent = "";

        if (!validateClient()) {
          return;
        }

        submitBtn.disabled = true;
        submitBtn.classList.add("is-loading");
        const btnTexts = submitBtn.querySelectorAll(".btn-text");
        btnTexts.forEach((el) => { el.textContent = "SENDING..."; });

        const payload = {
          "Name": nameInput.value.trim(),
          "Email": emailInput.value.trim(),
          "Company": companyInput.value.trim() || "N/A",
          "Message": messageInput.value.trim(),
          "_template": "table",
          "_subject": "New Aurora Contact Inquiry from " + nameInput.value.trim(),
          "_captcha": "false"
        };
        if (botCheck && botCheck.value) {
          payload["bot_check"] = botCheck.value;
        }

        try {
          const res = await fetch("https://formsubmit.co/ajax/teamsaurora@gmail.com", {
            method: "POST",
            headers: {
              "Content-Type": "application/json",
              "Accept": "application/json"
            },
            body: JSON.stringify(payload)
          });

          const data = await res.json().catch(() => ({}));

          if (res.ok && (data.success === "true" || data.success === true)) {
            statusBanner.className = "contact-status-banner is-success";
            statusBanner.textContent = data.message || "Thank you! Your message has been sent to the Aurora team.";
            statusBanner.hidden = false;
            form.reset();
          } else if (data.message && data.message.includes("Activation")) {
            statusBanner.className = "contact-status-banner is-success";
            statusBanner.textContent = "Thank you! An activation confirmation has been sent to the team. Once confirmed, your message will be processed.";
            statusBanner.hidden = false;
            form.reset();
          } else {
            statusBanner.className = "contact-status-banner is-error";
            statusBanner.textContent = data.message || "Failed to submit message. Please try again.";
            statusBanner.hidden = false;
          }
        } catch (err) {
          try {
            form.submit();
            return;
          } catch {
            statusBanner.className = "contact-status-banner is-error";
            statusBanner.textContent = "Network error. Please check your connection and try again.";
            statusBanner.hidden = false;
          }
        } finally {
          submitBtn.disabled = false;
          submitBtn.classList.remove("is-loading");
          const btnTexts = submitBtn.querySelectorAll(".btn-text");
          btnTexts.forEach((el) => { el.textContent = "SUBMIT"; });
        }
      });
    })();`;

  out = out.replace(
    /form\.addEventListener\("submit",\s*(?:async\s*)?\([^)]*\)\s*=>\s*\{[\s\S]*?\}\);\s*\}\)\(\);/gi,
    ajaxHandler
  );

  return out;
}

// Deprecated alias preserved for backwards compatibility with any tooling
const disableContactForm = configureContactForm;

function transformMarketingHtml(page, html) {
  let transformed = connectExplorerCtas(html);
  if (page === "contact") {
    transformed = configureContactForm(transformed);
  }
  if (page === "pricing") {
    transformed = transformed.replace(
      /<a\b([^>]*\baurora-cta-contact\b[^>]*)>/gi,
      (_match, attrs) => `<a${attrs.replace(/\bhref=["']\/contact["']/gi, 'href="mailto:teamsaurora@gmail.com"')}>`
    );
  }
  if (page === "index") {
    transformed = transformed.replace(
      /(<script type="module" src="\/moon-scene\.js"><\/script>\s*)(<script type="module" src="\/navigation\.js"><\/script>)/gi,
      "$2\n  $1"
    );
  }
  return transformed;
}

function build(args) {
  const { source, out } = args;
  if (!fs.existsSync(source) || !fs.statSync(source).isDirectory()) {
    fail(`Marketing source directory not found or unreadable: ${source}`);
  }
  if (out === source || out.startsWith(source + path.sep) || source.startsWith(out + path.sep)) {
    fail("Output directory must be separate from the marketing source directory.");
  }
  if (!out.startsWith(WEB_ROOT + path.sep)) {
    fail(`Output directory must live inside apps/web (${WEB_ROOT}); got ${out}`);
  }
  // The output directory is replaced wholesale, so it must be a dedicated directory.
  const outParts = path.relative(WEB_ROOT, out).split(path.sep);
  if (outParts.length < 2 || ["src", "scripts", "node_modules"].includes(outParts[0])) {
    fail(`Refusing to use ${out} as output: it must be a dedicated directory such as public/marketing.`);
  }
  if (fs.existsSync(out)) {
    if (!fs.statSync(out).isDirectory()) fail(`Output path exists and is not a directory: ${out}`);
    if (fs.readdirSync(out).length > 0 && !fs.existsSync(path.join(out, "marketing-manifest.json"))) {
      fail(`Refusing to overwrite non-empty output directory not created by this script: ${out}`);
    }
  }

  // Phase 1: read & validate every input before writing anything.
  const htmlSources = PAGES.map((page) => [page, requireFile(source, `src/${page}.html`)]);
  const stylesPath = requireFile(source, STYLES);
  const moduleSources = MODULES.map((name) => [name, requireFile(source, `src/${name}.ts`)]);
  const meshGzPath = requireFile(source, MESH_GZ);
  const publicDir = path.join(source, "public");
  if (!fs.existsSync(publicDir) || !fs.statSync(publicDir).isDirectory()) fail(`Missing source directory: public/`);
  const allPublicFiles = walk(publicDir);
  if (allPublicFiles.length === 0) fail("Source public/ directory is empty.");
  const toPublicRel = (file) => path.relative(publicDir, file).split(path.sep).join("/");
  const excluded = new Set(EXCLUDED_PUBLIC_FILES);
  const publicFiles = allPublicFiles.filter((file) => !excluded.has(toPublicRel(file)));
  const excludedFound = allPublicFiles.map(toPublicRel).filter((rel) => excluded.has(rel));

  const compiled = moduleSources.map(([name, file]) => {
    let js;
    try {
      js = compileModule(fs.readFileSync(file, "utf8"));
    } catch (error) {
      if (error instanceof BuildError) throw error;
      fail(`TypeScript compilation failed for src/${name}.ts: ${error.message}`);
    }
    return [name, js];
  });

  let meshBin;
  try {
    meshBin = zlib.gunzipSync(fs.readFileSync(meshGzPath));
  } catch (error) {
    fail(`Failed to gunzip ${MESH_GZ}: ${error.message}`);
  }
  if (meshBin.length === 0) fail("Decompressed NASA mesh is empty.");

  // Phase 2: write into a fresh staging dir, then swap into place.
  const staging = `${out}.tmp-${process.pid}`;
  fs.rmSync(staging, { recursive: true, force: true });
  fs.mkdirSync(staging, { recursive: true });
  const written = [];
  try {
    for (const [page, file] of htmlSources) {
      const content = transformMarketingHtml(page, fs.readFileSync(file, "utf8"));
      write(staging, `${page}.html`, Buffer.from(content, "utf8"), written);
    }
    write(staging, "styles.css", fs.readFileSync(stylesPath), written);
    for (const [name, js] of compiled) write(staging, `${name}.js`, Buffer.from(js, "utf8"), written);
    for (const file of publicFiles) {
      write(staging, path.relative(source, file), fs.readFileSync(file), written);
    }
    write(staging, MESH_BIN, meshBin, written);

    // Phase 3: validate output.
    const missing = [];
    const aliases = new Set();
    const scan = [
      ...PAGES.map((p) => [`${p}.html`, "html"]),
      ["styles.css", "css"],
      ...MODULES.map((m) => [`${m}.js`, "js"])
    ];
    for (const [rel, kind] of scan) {
      const text = fs.readFileSync(path.join(staging, rel), "utf8");
      for (const ref of collectRefs(text, kind)) {
        const result = resolveLocalRef(staging, ref, rel);
        if (result.skip) continue;
        if (!result.ok) missing.push(`${rel} -> ${ref}`);
        else if (result.alias) aliases.add(result.alias);
      }
    }
    // Relative imports must resolve to emitted modules.
    for (const [name, js] of compiled) {
      for (const m of js.matchAll(/from\s+["'](\.[^"']+)["']/g)) {
        const target = path.join(staging, path.posix.normalize(m[1]));
        if (!fs.existsSync(target)) missing.push(`${name}.js -> import ${m[1]}`);
      }
    }
    if (missing.length) fail(`Referenced assets are missing from output:\n  ${missing.join("\n  ")}`);
    for (const rel of EXCLUDED_PUBLIC_FILES) {
      if (fs.existsSync(path.join(staging, "public", rel))) fail(`Excluded file was emitted: public/${rel}`);
    }

    const bareImports = new Set();
    for (const [, js] of compiled) {
      for (const m of js.matchAll(/(?:from|import)\s*\(?\s*["']([^./"'][^"']*)["']/g)) bareImports.add(m[1]);
    }

    const manifest = {
      generatedBy: "scripts/build-marketing-assets.mjs",
      pages: PAGES.map((p) => `${p}.html`),
      modules: MODULES.map((m) => `${m}.js`),
      urlAliasesRequired: [...aliases].sort(),
      bareModuleSpecifiers: [...bareImports].sort(),
      excludedSourceFiles: excludedFound.map((rel) => `public/${rel}`),
      fileCount: written.length,
      files: written
    };
    fs.writeFileSync(path.join(staging, "marketing-manifest.json"), JSON.stringify(manifest, null, 2) + "\n");

    if (args.check) {
      fs.rmSync(staging, { recursive: true, force: true });
      return { manifest, checkOnly: true };
    }
    fs.rmSync(out, { recursive: true, force: true });
    fs.mkdirSync(path.dirname(out), { recursive: true });
    fs.renameSync(staging, out);
    return { manifest, checkOnly: false };
  } catch (error) {
    fs.rmSync(staging, { recursive: true, force: true });
    throw error;
  }
}

export { collectRefs, configureContactForm, connectExplorerCtas, disableContactForm, transformMarketingHtml };

if (process.argv[1] && path.resolve(process.argv[1]) === fileURLToPath(import.meta.url)) {
  try {
    const args = parseArgs(process.argv.slice(2));
    const { manifest, checkOnly } = build(args);
    console.log(`Marketing build ${checkOnly ? "check passed" : "complete"}: ${manifest.fileCount} files, ${manifest.pages.length} pages.`);
    if (manifest.urlAliasesRequired.length) console.log(`URL aliases required by routing: ${manifest.urlAliasesRequired.join(", ")}`);
    if (manifest.bareModuleSpecifiers.length) console.log(`Bare module specifiers (need import map/bundling): ${manifest.bareModuleSpecifiers.join(", ")}`);
    if (!checkOnly) console.log(`Output: ${args.out}`);
  } catch (error) {
    console.error(`Marketing build FAILED: ${error.message}`);
    process.exit(1);
  }
}

