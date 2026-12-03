// Static sanity check for the Python modules in hub/.
//
//   node tools/check.js
//
// Does not replace running the code. It catches the mistakes that are
// expensive to debug at runtime in a Python file: unbalanced brackets,
// stray indentation, tabs mixed with spaces, and lines that are obviously
// truncated.

const fs = require("fs");
const path = require("path");

const ROOT = path.resolve(__dirname, "..");
const HUB = path.join(ROOT, "hub");

function walk(dir, out = []) {
  for (const e of fs.readdirSync(dir, { withFileTypes: true })) {
    const p = path.join(dir, e.name);
    if (e.isDirectory()) {
      if (e.name === "__pycache__" || e.name === ".cache" || e.name === "data") continue;
      walk(p, out);
    } else if (e.name.endsWith(".py")) {
      out.push(p);
    }
  }
  return out;
}

const problems = [];

for (const file of walk(HUB)) {
  const rel = path.relative(ROOT, file);
  const src = fs.readFileSync(file, "utf8");
  const lines = src.split(/\r?\n/);

  // --- bracket balance, ignoring strings and comments --------------------
  let depth = { "(": 0, "[": 0, "{": 0 };
  const closers = { ")": "(", "]": "[", "}": "{" };
  let inTriple = null;
  let inStr = null;

  for (let i = 0; i < lines.length; i++) {
    const line = lines[i];
    let j = 0;
    while (j < line.length) {
      const three = line.slice(j, j + 3);
      const ch = line[j];

      if (inTriple) {
        if (three === inTriple) { inTriple = null; j += 3; continue; }
        j++;
        continue;
      }
      if (inStr) {
        if (ch === "\\") { j += 2; continue; }
        if (ch === inStr) inStr = null;
        j++;
        continue;
      }
      if (three === '"""' || three === "'''") { inTriple = three; j += 3; continue; }
      if (ch === '"' || ch === "'") { inStr = ch; j++; continue; }
      if (ch === "#") break;

      if (ch === "(" || ch === "[" || ch === "{") depth[ch]++;
      else if (closers[ch]) depth[closers[ch]]--;

      j++;
    }
  }

  for (const [k, v] of Object.entries(depth)) {
    if (v !== 0) problems.push(`${rel}: unbalanced '${k}' (net ${v > 0 ? "+" : ""}${v})`);
  }
  if (inTriple) problems.push(`${rel}: unterminated triple-quoted string`);
  if (inStr) problems.push(`${rel}: unterminated string`);

  // --- tabs mixed with spaces -------------------------------------------
  lines.forEach((line, i) => {
    if (/^\t+/.test(line) || /\t/.test(line.slice(0, line.length - line.trimStart().length))) {
      problems.push(`${rel}:${i + 1}: tab indentation`);
    }
  });

  // --- trailing whitespace ----------------------------------------------
  lines.forEach((line, i) => {
    if (/[ \t]+$/.test(line)) problems.push(`${rel}:${i + 1}: trailing whitespace`);
  });

  // --- obviously truncated call (trailing open paren at EOF) ------------
  const last = lines[lines.length - 1];
  if (/[\(\[\{]$/.test(last.trim())) {
    problems.push(`${rel}: file ends with an open bracket`);
  }

  // --- imports referenced but not defined --------------------------------
  const importRe = /^(?:from\s+([\w.]+)\s+import|import\s+([\w.]+))/gm;
  let m;
  const localImports = new Set();
  while ((m = importRe.exec(src)) !== null) {
    const mod = m[1] || m[2];
    if (!mod) continue;
    const leaf = mod.split(".").pop();
    localImports.add(leaf);
    if (mod.startsWith(".") || mod.startsWith("adapters")) {
      // relative / sibling — verify the file exists
      const candidates = [
        path.join(HUB, mod.replace(/\./g, "/") + ".py"),
        path.join(HUB, mod.replace(/\./g, "/"), "__init__.py"),
      ];
      if (!candidates.some((c) => fs.existsSync(c))) {
        problems.push(`${rel}: imports '${mod}' but no matching file found`);
      }
    }
  }

  // --- check that every f-string placeholder has a matching key ---------
  const fstrRe = /f"([^"]*)"|f'([^']*)'/g;
  while ((m = fstrRe.exec(src)) !== null) {
    const body = m[1] || m[2] || "";
    const keys = [...body.matchAll(/\{([a-zA-Z_][\w]*)/g)].map((x) => x[1]);
    for (const k of keys) {
      if (["len", "str", "int", "float", "repr", "chr", "ord"].includes(k)) continue;
      const defined =
        new RegExp(`\\b${k}\\b\\s*=`).test(src) ||
        new RegExp(`\\bdef\\s+${k}\\b`).test(src) ||
        new RegExp(`\\b${k}\\b\\s*,`).test(src) ||
        new RegExp(`\\b${k}\\b\\)`).test(src) ||
        new RegExp(`for\\s+${k}\\b`).test(src) ||
        new RegExp(`\\bin\\s+${k}\\b`).test(src) ||
        new RegExp(`import\\s+.*\\b${k}\\b`).test(src) ||
        new RegExp(`\\b${k}\\b`).test(
          src.split("\n").filter((l) => !l.includes("f\"") && !l.includes("f'")).join("\n")
        );
      if (!defined) {
        problems.push(`${rel}: f-string references '{${k}}' but '${k}' is never assigned`);
      }
    }
  }
}

if (problems.length) {
  console.log(`${problems.length} issue(s):\n`);
  for (const p of problems) console.log("  " + p);
  process.exit(1);
} else {
  const files = walk(HUB);
  console.log(`checked ${files.length} python file(s) — no structural issues found`);
  console.log("note: this is a static check, not an execution test");
}
