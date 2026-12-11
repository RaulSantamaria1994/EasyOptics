#!/usr/bin/env node
import { execFileSync } from "node:child_process";
import { closeSync, existsSync, lstatSync, mkdirSync, openSync, readFileSync, realpathSync, renameSync, rmSync, writeFileSync } from "node:fs";
import { basename, dirname, isAbsolute, join, relative, resolve, sep } from "node:path";
import { fileURLToPath, pathToFileURL } from "node:url";

const here = dirname(fileURLToPath(import.meta.url));
export const ASSETS_DIR = join(here, "..", "assets");

export class DocsReviewError extends Error {
  constructor(message, code = 1) {
    super(message);
    this.code = code;
  }
}

export const DOCS = {
  readme: { file: "README.md", template: "README.template.md", alternates: ["README"] },
  license: { file: "LICENSE", template: "LICENSE.template", alternates: ["LICENCE"] },
  notice: { file: "NOTICE", template: "NOTICE.template" },
  contributing: {
    file: "CONTRIBUTING.md",
    template: "CONTRIBUTING.template.md",
    alternates: ["docs/CONTRIBUTING.md"],
    preferDocsDir: true,
  },
  changelog: { file: "CHANGELOG.md", template: "CHANGELOG.template.md", alternates: ["CHANGES.md"], optional: true },
  security: { file: "SECURITY.md", template: "SECURITY.template.md", optional: true },
  code_of_conduct: { file: "CODE_OF_CONDUCT.md", template: "CODE_OF_CONDUCT.template.md", optional: true },
  env_example: { file: ".env.example", template: "env.example.template", optional: true },
};

export const DELEGATED = {
  agents: {
    file: "AGENTS.md",
    skill: "setup-constitution",
    hint: "Crea o completa AGENTS.md con /setup-constitution, no con docs-review.",
  },
};

const PLACEHOLDER_MARKERS = /\b(TODO|TBD|FIXME|XXX)\b/;
const PLACEHOLDER_BRACKETS = /\[PROJECT(?:_NAME)?\]|\[NOMBRE[_ ]DEL[_ ]PROYECTO\]/i;

export function readIfExists(path) {
  try {
    return readFileSync(path, "utf8");
  } catch (e) {
    if (e.code === "ENOENT") return null;
    throw e;
  }
}

export function resolveWritePath(root, spec) {
  if (spec.preferDocsDir) {
    const docs = join(root, "docs");
    try {
      if (lstatSync(docs).isDirectory() && !resolveExisting(root, { file: spec.file, alternates: [] })) {
        return "docs/CONTRIBUTING.md";
      }
    } catch {
      /* sin docs/ */
    }
  }
  return spec.file;
}

function resolveExisting(root, { file, alternates = [] }) {
  const candidates = [file, ...alternates];
  for (const rel of candidates) {
    const abs = join(root, rel);
    if (existsSync(abs) && lstatSync(abs).isFile()) return rel;
  }
  return null;
}

function stripComments(text) {
  return text.replace(/<!--[\s\S]*?-->/g, "").trim();
}

function maskCode(text) {
  let out = "";
  let fence = null;
  for (const line of text.replace(/\r/g, "").split("\n")) {
    const m = /^ {0,3}(`{3,}|~{3,})/.exec(line);
    if (fence) {
      out += line.replace(/[^\n]/g, " ");
      if (m && m[1][0] === fence.char && m[1].length >= fence.len && /^\s*$/.test(line.slice(m[0].length))) fence = null;
    } else if (m) {
      fence = { char: m[1][0], len: m[1].length };
      out += line.replace(/[^\n]/g, " ");
    } else out += line;
    out += "\n";
  }
  return out.slice(0, -1);
}

const headings = (text) =>
  maskCode(text.replace(/<!--[\s\S]*?-->/g, "").replace(/\r/g, ""))
    .split("\n")
    .filter((l) => /^##\s/.test(l))
    .map((l) => l.replace(/^##\s+/, "").trim());

function linkTargets(text) {
  const found = [];
  const open = /\[[^\]]*\]\(/g;
  let m;
  while ((m = open.exec(text))) {
    let i = open.lastIndex;
    while (/\s/.test(text[i] ?? "")) i++;
    const start = i;
    let target;
    if (text[i] === "<") {
      const end = text.indexOf(">", i);
      if (end === -1) continue;
      target = text.slice(i + 1, end);
      i = end + 1;
    } else {
      let depth = 0;
      while (i < text.length && !/\s/.test(text[i])) {
        if (text[i] === "(") depth++;
        else if (text[i] === ")") {
          if (depth === 0) break;
          depth--;
        }
        i++;
      }
      target = text.slice(start, i);
    }
    while (/\s/.test(text[i] ?? "")) i++;
    if (text[i] === '"') {
      const end = text.indexOf('"', i + 1);
      if (end === -1) continue;
      i = end + 1;
      while (/\s/.test(text[i] ?? "")) i++;
    }
    if (text[i] !== ")" || target === "") continue;
    found.push(target);
  }
  return found;
}

function linkProblems(text, root, file) {
  const problems = [];
  const dir = dirname(join(root, file));
  const clean = maskCode(text);
  for (const target of linkTargets(clean)) {
    if (/^([a-z][a-z0-9+.-]*:|#)/i.test(target)) continue;
    const raw = target.replace(/#.*$/, "");
    if (raw === "") continue;
    let path = raw;
    try {
      path = decodeURIComponent(raw);
    } catch {
      /* */
    }
    const abs = resolve(dir, path);
    const inside = relative(root, abs);
    if (inside.startsWith("..") || !existsSync(abs)) {
      problems.push(`Enlace roto o fuera del proyecto: ${target}`);
    }
  }
  return problems;
}

export function reviewFile(root, rel, text) {
  const suggestions = [];
  const visible = stripComments(text);
  if (visible.length === 0) suggestions.push("El fichero está vacío o solo tiene comentarios guía.");
  else if (visible.length < 40) suggestions.push("El contenido es muy breve; revisa si falta detalle.");
  if (PLACEHOLDER_MARKERS.test(text) || PLACEHOLDER_BRACKETS.test(text)) {
    suggestions.push("Quedan marcadores de plantilla (TODO, TBD o placeholders entre corchetes).");
  }
  suggestions.push(...linkProblems(text, root, rel));
  return suggestions;
}

export function detectDoc(root, id, spec) {
  const found = resolveExisting(root, spec);
  if (found === null) {
    return {
      id,
      file: spec.file,
      found: null,
      state: "ausente",
      optional: Boolean(spec.optional),
      suggestions: [],
    };
  }
  const text = readIfExists(join(root, found));
  return {
    id,
    file: found,
    canonical: spec.file,
    state: "existe",
    optional: Boolean(spec.optional),
    suggestions: reviewFile(root, found, text ?? ""),
  };
}

export function detectReport({ root }) {
  const files = Object.fromEntries(Object.entries(DOCS).map(([id, spec]) => [id, detectDoc(root, id, spec)]));
  const agentsPath = resolveExisting(root, { file: DELEGATED.agents.file, alternates: [] });
  const agentsText = agentsPath === null ? null : readIfExists(join(root, agentsPath));
  const agentsEmpty = agentsText === null || stripComments(agentsText).length === 0;
  files.agents = {
    id: "agents",
    file: DELEGATED.agents.file,
    found: agentsPath,
    state: agentsEmpty ? "ausente" : "omitido",
    delegated: DELEGATED.agents.skill,
    hint: DELEGATED.agents.hint,
    suggestions: agentsPath && !agentsEmpty ? reviewFile(root, agentsPath, agentsText) : [],
  };
  return { root, files };
}

function assertInsideRoot(root, path) {
  let existing = dirname(path);
  while (true) {
    try {
      lstatSync(existing);
      break;
    } catch (e) {
      if (e.code !== "ENOENT") throw e;
    }
    const parent = dirname(existing);
    if (parent === existing) break;
    existing = parent;
  }
  let real;
  try {
    real = realpathSync(existing);
  } catch {
    throw new DocsReviewError(`No se puede resolver la carpeta de destino ${existing}.`, 2);
  }
  const out = relative(realpathSync(root), real);
  if (out === ".." || out.startsWith(`..${sep}`) || isAbsolute(out)) {
    throw new DocsReviewError(`La carpeta de destino queda fuera del proyecto.`, 2);
  }
}

function writeAtomic(root, path, text) {
  assertInsideRoot(root, path);
  mkdirSync(dirname(path), { recursive: true });
  const tmp = `${path}.${process.pid}.tmp`;
  let fd;
  try {
    fd = openSync(tmp, "wx");
  } catch (e) {
    if (e.code === "EEXIST") {
      throw new DocsReviewError(`Ya existe ${tmp}; bórralo y vuelve a lanzar.`, 2);
    }
    throw e;
  }
  try {
    writeFileSync(fd, text);
  } finally {
    closeSync(fd);
  }
  try {
    renameSync(tmp, path);
  } catch (e) {
    rmSync(tmp, { force: true });
    throw e;
  }
}

const withNewline = (text) => (text.endsWith("\n") ? text : `${text}\n`);

export function validateContent({ root, doc, body, targetFile }) {
  if (!Object.hasOwn(DOCS, doc)) throw new DocsReviewError(`Documento desconocido: ${doc}.`, 2);
  const spec = DOCS[doc];
  const file = targetFile ?? spec.file;
  const { template } = spec;
  const problems = [];
  if (body.includes("<!--")) problems.push("Quita los comentarios HTML de la plantilla antes de escribir.");
  const visible = stripComments(body);
  if (visible.length < 20) problems.push("El contenido es demasiado corto después de quitar comentarios.");
  if (PLACEHOLDER_MARKERS.test(body) || PLACEHOLDER_BRACKETS.test(body)) {
    problems.push("Quedan marcadores de plantilla (TODO, TBD o placeholders entre corchetes).");
  }
  const templatePath = join(ASSETS_DIR, template);
  if (existsSync(templatePath) && template.endsWith(".md")) {
    const templateText = readFileSync(templatePath, "utf8");
    for (const h of headings(templateText)) {
      if (!headings(body).includes(h)) problems.push(`Falta la sección ## ${h}.`);
    }
  }
  problems.push(...linkProblems(body, root, file));
  return problems;
}

export function writeDoc({ root, doc, body }) {
  if (!Object.hasOwn(DOCS, doc)) throw new DocsReviewError(`--doc tiene que ser uno de: ${Object.keys(DOCS).join(", ")}.`, 2);
  const spec = DOCS[doc];
  const existing = resolveExisting(root, spec);
  if (existing !== null) {
    return { doc, file: existing, result: "conservado" };
  }
  const targetFile = resolveWritePath(root, spec);
  const problems = validateContent({ root, doc, body, targetFile });
  if (problems.length) throw new DocsReviewError(`${targetFile} rechazado:\n${problems.map((p) => `- ${p}`).join("\n")}`, 2);
  const path = join(root, targetFile);
  writeAtomic(root, path, withNewline(stripComments(body)));
  return { doc, file: targetFile, result: "creado" };
}

export const USAGE = [
  "Uso: docs-review.mjs <detect|write> [opciones]",
  "  detect                          Estado y sugerencias por fichero (JSON). No escribe nada.",
  "  write --doc ID --from FICHERO   Crea el documento si falta (nunca pisa uno existente).",
  `  IDs de --doc: ${Object.keys(DOCS).join(", ")}`,
  "Opciones: --root RUTA",
].join("\n");

export function parseArgs(argv) {
  const [command, ...rest] = argv;
  const opts = { command, root: null, doc: null, from: null };
  for (let i = 0; i < rest.length; i++) {
    const a = rest[i];
    if (a === "--root" || a === "--doc" || a === "--from") {
      const value = rest[++i];
      if (value === undefined || value === "" || value.startsWith("--")) throw new DocsReviewError(`${a} necesita un valor.`, 2);
      opts[a.slice(2)] = value;
    } else throw new DocsReviewError(`Argumento desconocido: ${a}\n${USAGE}`, 2);
  }
  return opts;
}

function resolveRoot(opts) {
  if (opts.root) return resolve(opts.root);
  try {
    const out = execFileSync("git", ["rev-parse", "--show-toplevel"], { cwd: process.cwd(), encoding: "utf8", stdio: ["ignore", "pipe", "ignore"] });
    return out.trim() || process.cwd();
  } catch {
    return process.cwd();
  }
}

export function run(argv) {
  const opts = parseArgs(argv);
  if (!["detect", "write"].includes(opts.command)) throw new DocsReviewError(USAGE, 2);
  const root = resolveRoot(opts);
  if (opts.command === "detect") return JSON.stringify(detectReport({ root }), null, 2);
  if (!opts.doc) throw new DocsReviewError(`Falta --doc con uno de: ${Object.keys(DOCS).join(", ")}.`, 2);
  if (!opts.from) throw new DocsReviewError("Falta --from con el fichero que trae el contenido.", 2);
  const text = readIfExists(resolve(opts.from));
  if (text === null) throw new DocsReviewError(`No existe el fichero ${opts.from}.`, 2);
  return JSON.stringify(writeDoc({ root, doc: opts.doc, body: text.replace(/\r/g, "") }), null, 2);
}

if (process.argv[1] && pathToFileURL(realpathSync(process.argv[1])).href === import.meta.url) {
  try {
    console.log(run(process.argv.slice(2)));
  } catch (e) {
    console.error(e.message);
    process.exit(e instanceof DocsReviewError ? e.code : 1);
  }
}