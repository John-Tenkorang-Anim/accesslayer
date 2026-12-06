/**
 * Running a document's code, in this browser.
 *
 * Nothing is sent to AccessLayer's server or anyone else: the code runs in
 * WebAssembly builds of the languages, loaded the first time someone presses
 * Run (R: webR, Python: Pyodide; JavaScript runs in a worker). Each language
 * keeps one session per page, like a notebook, so a listing can use what the
 * listings above it defined.
 */

export type OutputItem = { kind: "out" | "err"; text: string };
export type RunResult = {
  items: OutputItem[];
  /** Plots the code drew, as image URLs. */
  images: string[];
  error: string | null;
};
type Status = (message: string) => void;

const WEBR_URL = "https://webr.r-wasm.org/v0.6.1/webr.mjs";
const PYODIDE_URL = "https://cdn.jsdelivr.net/pyodide/v314.0.8/full/";

export const RUNNABLE = new Set(["r", "python", "javascript"]);

export const LANGUAGE_NAMES: Record<string, string> = {
  r: "R",
  python: "Python",
  javascript: "JavaScript",
  sql: "SQL",
  bash: "Shell",
  java: "Java",
  c: "C",
  go: "Go",
};

/** What the first run downloads, said before it happens. */
export const FIRST_RUN_NOTE: Record<string, string> = {
  r: "The first run downloads R for your browser (about 30 MB) from webr.r-wasm.org, and the packages the code loads.",
  python: "The first run downloads Python for your browser (about 10 MB) from cdn.jsdelivr.net, and the packages the code imports.",
  javascript: "",
};

export function isReady(language: string): boolean {
  return language === "javascript" || sessions.has(language);
}

const sessions = new Map<string, unknown>();

export async function run(language: string, code: string, status: Status): Promise<RunResult> {
  if (language === "r") return runR(code, status);
  if (language === "python") return runPython(code, status);
  if (language === "javascript") return runJavaScript(code);
  return { items: [], images: [], error: "This language can't run in the browser." };
}

/** Start the language again with nothing defined. */
export async function restart(language: string) {
  const session = sessions.get(language);
  sessions.delete(language);
  if (language === "r") ((await session) as WebR | undefined)?.close();
  if (language === "python") ((await session) as Worker | undefined)?.terminate();
}

// --- R ------------------------------------------------------------------------------

type WebR = {
  init(): Promise<void>;
  close(): void;
  evalRBoolean(code: string): Promise<boolean>;
  installPackages(packages: string[], options?: { quiet?: boolean }): Promise<void>;
  Shelter: new () => Promise<{
    captureR(
      code: string,
      options: Record<string, unknown>,
    ): Promise<{ output: { type: string; data: unknown }[]; images: ImageBitmap[] }>;
    purge(): void;
  }>;
};

const R_BUILT_IN = new Set([
  "base", "stats", "utils", "graphics", "grDevices", "methods", "datasets", "tools", "grid",
  "parallel", "splines", "stats4", "compiler", "tcltk",
]);

async function webR(status: Status): Promise<WebR> {
  let session = sessions.get("r") as Promise<WebR> | undefined;
  if (!session) {
    session = (async () => {
      status("Starting R…");
      const mod = (await import(/* webpackIgnore: true */ /* turbopackIgnore: true */ WEBR_URL)) as {
        WebR: new () => WebR;
      };
      const r = new mod.WebR();
      await r.init();
      return r;
    })();
    sessions.set("r", session);
    session.catch(() => sessions.delete("r"));
  }
  return session;
}

/** Packages the code loads: library(x), require(x), x::f. */
export function rPackages(code: string): string[] {
  const found = new Set<string>();
  const uncommented = code.replace(/#.*$/gm, "");
  for (const m of uncommented.matchAll(/\b(?:library|require|requireNamespace)\(\s*["']?([A-Za-z][\w.]*)/g)) {
    found.add(m[1]);
  }
  for (const m of uncommented.matchAll(/\b([A-Za-z][\w.]*)::/g)) found.add(m[1]);
  return [...found].filter((p) => !R_BUILT_IN.has(p));
}

async function runR(code: string, status: Status): Promise<RunResult> {
  const r = await webR(status);
  const missing: string[] = [];
  for (const pkg of rPackages(code)) {
    if (await r.evalRBoolean(`requireNamespace("${pkg}", quietly = TRUE)`)) continue;
    status(`Installing ${pkg}…`);
    await r.installPackages([pkg], { quiet: true });
    if (!(await r.evalRBoolean(`requireNamespace("${pkg}", quietly = TRUE)`))) missing.push(pkg);
  }
  status("Running…");
  const shelter = await new r.Shelter();
  const items: OutputItem[] = missing.length
    ? [{ kind: "err", text: `Not available for R in the browser: ${missing.join(", ")}.` }]
    : [];
  try {
    const result = await shelter.captureR(code, {
      withAutoprint: true,
      captureStreams: true,
      captureConditions: false,
      captureGraphics: { width: 720, height: 480 },
    });
    for (const o of result.output) {
      if (typeof o.data === "string") items.push({ kind: o.type === "stdout" ? "out" : "err", text: o.data });
    }
    return { items, images: result.images.map(bitmapUrl), error: null };
  } catch (err) {
    return { items, images: [], error: errorText(err) };
  } finally {
    shelter.purge();
  }
}

function bitmapUrl(image: ImageBitmap): string {
  const canvas = document.createElement("canvas");
  canvas.width = image.width;
  canvas.height = image.height;
  canvas.getContext("2d")?.drawImage(image, 0, 0);
  return canvas.toDataURL("image/png");
}

// --- Python -------------------------------------------------------------------------

const PYTHON_WORKER = `
import { loadPyodide } from "${PYODIDE_URL}pyodide.mjs";
let py = null;
const FIGURES = \`
import sys
_al_images = []
if "matplotlib.pyplot" in sys.modules:
    import io, base64
    import matplotlib.pyplot as _al_plt
    for _al_n in _al_plt.get_fignums():
        _al_buf = io.BytesIO()
        _al_plt.figure(_al_n).savefig(_al_buf, format="png", dpi=110, bbox_inches="tight")
        _al_images.append("data:image/png;base64," + base64.b64encode(_al_buf.getvalue()).decode())
    _al_plt.close("all")
_al_images
\`;
self.onmessage = async ({ data }) => {
  const { id, code } = data;
  const items = [];
  const say = (status) => self.postMessage({ id, status });
  try {
    if (!py) {
      say("Starting Python…");
      py = await loadPyodide({ indexURL: "${PYODIDE_URL}" });
      py.runPython("import os; os.environ['MPLBACKEND'] = 'Agg'");
    }
    py.setStdout({ batched: (text) => items.push({ kind: "out", text: text + "\\n" }) });
    py.setStderr({ batched: (text) => items.push({ kind: "err", text: text + "\\n" }) });
    await py.loadPackagesFromImports(code, { messageCallback: (m) => say(m) });
    say("Running…");
    const value = await py.runPythonAsync(code);
    if (value !== undefined && value !== null) {
      items.push({ kind: "out", text: String(value) + "\\n" });
      value.destroy?.();
    }
    const figures = py.runPython(FIGURES);
    const images = figures.toJs();
    figures.destroy();
    self.postMessage({ id, result: { items, images, error: null } });
  } catch (err) {
    self.postMessage({ id, result: { items, images: [], error: String(err && err.message || err) } });
  }
};
`;

let nextId = 1;

function pythonWorker(): Worker {
  let worker = sessions.get("python") as Worker | undefined;
  if (!worker) {
    const url = URL.createObjectURL(new Blob([PYTHON_WORKER], { type: "text/javascript" }));
    worker = new Worker(url, { type: "module" });
    sessions.set("python", worker);
  }
  return worker;
}

function runPython(code: string, status: Status): Promise<RunResult> {
  const worker = pythonWorker();
  const id = nextId++;
  return new Promise((resolve) => {
    const onMessage = ({ data }: MessageEvent) => {
      if (data.id !== id) return;
      if (data.status) status(data.status);
      if (data.result) {
        worker.removeEventListener("message", onMessage);
        resolve({ ...data.result, error: data.result.error ? tidyTraceback(data.result.error) : null });
      }
    };
    const onError = (e: ErrorEvent) => {
      worker.removeEventListener("error", onError);
      sessions.delete("python");
      resolve({ items: [], images: [], error: e.message || "Python could not be started." });
    };
    worker.addEventListener("message", onMessage);
    worker.addEventListener("error", onError);
    worker.postMessage({ id, code });
  });
}

/** Keep the part of a Python traceback about the person's code, not Pyodide's internals. */
function tidyTraceback(text: string): string {
  const lines = text.trim().split("\n");
  const mine = lines.findIndex((l) => l.includes('File "<exec>"'));
  return (mine >= 0 ? ["Traceback (most recent call last):", ...lines.slice(mine)] : lines).join("\n");
}

// --- JavaScript ---------------------------------------------------------------------

const JS_WORKER = `
const show = (args) => args.map((a) => {
  if (typeof a === "string") return a;
  try { return JSON.stringify(a, null, 2) ?? String(a); } catch { return String(a); }
}).join(" ") + "\\n";
self.onmessage = async ({ data }) => {
  const items = [];
  console.log = console.info = (...a) => items.push({ kind: "out", text: show(a) });
  console.error = console.warn = (...a) => items.push({ kind: "err", text: show(a) });
  try {
    const AsyncFunction = Object.getPrototypeOf(async function () {}).constructor;
    const value = await new AsyncFunction(data.code)();
    if (value !== undefined) items.push({ kind: "out", text: show([value]) });
    self.postMessage({ items, images: [], error: null });
  } catch (err) {
    self.postMessage({ items, images: [], error: String(err && err.stack || err) });
  }
};
`;

const JS_TIME_LIMIT = 10_000;

function runJavaScript(code: string): Promise<RunResult> {
  // A fresh worker each run: nothing can reach the page, and a loop that never
  // ends is stopped by ending the worker.
  const url = URL.createObjectURL(new Blob([JS_WORKER], { type: "text/javascript" }));
  const worker = new Worker(url);
  return new Promise((resolve) => {
    const timer = setTimeout(() => {
      worker.terminate();
      resolve({ items: [], images: [], error: "Stopped after 10 seconds. Does a loop never end?" });
    }, JS_TIME_LIMIT);
    worker.onmessage = ({ data }) => {
      clearTimeout(timer);
      worker.terminate();
      URL.revokeObjectURL(url);
      resolve(data as RunResult);
    };
    worker.postMessage({ code });
  });
}

function errorText(err: unknown): string {
  if (err instanceof Error) return err.message;
  return String(err);
}

/** An error that usually means the code needs listings above it to run first. */
export function needsEarlierCode(error: string): boolean {
  return /could not find function|object '.*' not found|is not defined|NameError|not found/i.test(error);
}
