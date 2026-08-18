/**
 * Every JSX component tag must be imported or defined in the file that uses it.
 *
 * Vite does not check this. An undefined identifier inside JSX compiles to a plain
 * reference, so `<ClipTower />` with no import builds clean, ships, and throws
 * `ReferenceError: ClipTower is not defined` at first paint — a blank page from a green
 * build. That is exactly how it happened: a merge took the usage from one side and the
 * import from the other, and every check in CI passed.
 *
 * Deliberately not a linter. No config, no dependency, no opinion about style — one
 * question, asked of the whole tree: is this name reachable from here?
 *
 *     node scripts/test-jsx-refs.mjs
 */

import { readdir, readFile } from 'node:fs/promises'
import path from 'node:path'
import { fileURLToPath } from 'node:url'

const SRC = path.join(path.dirname(fileURLToPath(import.meta.url)), '..', 'src')

// Capitalised JSX tags only: `<div>` is html, `<Panel>` is a component that has to come
// from somewhere. Dotted tags (`<Foo.Bar />`) are checked on their root.
const TAG = /<([A-Z][A-Za-z0-9_]*)/g
// Anything that puts a name in scope: an import of any shape, or a local declaration.
const BINDINGS = [
  /import\s+([A-Za-z0-9_$]+)\s*(?:,|from)/g,          // default
  /import\s*\{([^}]*)\}\s*from/g,                      // named (split below)
  /import\s+[A-Za-z0-9_$]+\s*,\s*\{([^}]*)\}\s*from/g, // default + named
  /import\s*\*\s*as\s+([A-Za-z0-9_$]+)/g,              // namespace
  /(?:function|class)\s+([A-Za-z0-9_$]+)/g,            // local declaration
  /(?:const|let|var)\s+([A-Za-z0-9_$]+)\s*=/g,         // local assignment
]

async function walk(dir) {
  const out = []
  for (const entry of await readdir(dir, { withFileTypes: true })) {
    const full = path.join(dir, entry.name)
    if (entry.isDirectory()) out.push(...(await walk(full)))
    else if (/\.jsx?$/.test(entry.name)) out.push(full)
  }
  return out
}

const failures = []
let checked = 0

for (const file of (await walk(SRC)).sort()) {
  const source = await readFile(file, 'utf8')
  // Comments and strings can hold anything that looks like a tag — a JSX example inside a
  // doc comment is not a reference. Strip them before matching.
  const code = source
    .replace(/\/\*[\s\S]*?\*\//g, '')
    .replace(/(^|[^:])\/\/.*$/gm, '$1')
    .replace(/'(?:\\.|[^'\\])*'|"(?:\\.|[^"\\])*"|`(?:\\.|[^`\\])*`/g, "''")

  const bound = new Set()
  for (const pattern of BINDINGS) {
    for (const [, names] of code.matchAll(pattern)) {
      for (const name of names.split(',')) {
        const bare = name.trim().split(/\s+as\s+/).pop().trim()
        if (bare) bound.add(bare)
      }
    }
  }

  const used = new Set([...code.matchAll(TAG)].map(([, name]) => name))
  for (const name of used) {
    checked += 1
    // React namespaces its own two, and neither is imported.
    if (name === 'Fragment' || name === 'React') continue
    if (!bound.has(name)) {
      failures.push(`${path.relative(SRC, file)}: <${name}> is used but never imported or defined`)
    }
  }
}

console.log(`checked ${checked} JSX component reference(s)`)
if (failures.length) {
  for (const failure of failures) console.log(`  FAIL  ${failure}`)
  console.log(`\n0 passed, ${failures.length} failed`)
  process.exit(1)
}
console.log('\nevery JSX component reference resolves')
