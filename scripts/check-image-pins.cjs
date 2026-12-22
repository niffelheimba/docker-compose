#!/usr/bin/env node
'use strict';
// Check repository defaults only. Never read deployment .env files or secrets.
const fs = require('node:fs');
const path = require('node:path');
const cp = require('node:child_process');
const root = path.resolve(__dirname, '..');
const files = cp.execFileSync('git', ['ls-files', '*compose*.yaml', '*compose*.yml'], { cwd: root, encoding: 'utf8' }).trim().split('\n').filter(Boolean);
function defaults(value) {
  // Innermost defaults first, including Fluxer's nested registry-owner default.
  for (let depth = 0; depth < 10 && value.includes('${'); depth++) {
    const next = value.replace(/\$\{[A-Za-z_][A-Za-z0-9_]*:-([^{}]*)\}/g, '$1');
    if (next === value) throw Error('Image variable must declare a pinned default');
    value = next;
  }
  if (value.includes('${')) throw Error('Unresolved image variable');
  return value;
}
let count = 0;
const failures = [];
for (const file of files) {
  fs.readFileSync(path.join(root, file), 'utf8').split(/\r?\n/).forEach((line, index) => {
    const match = /^\s*image:\s*(.*?)(?:\s+#.*)?$/.exec(line);
    if (!match) return;
    count++;
    try {
      const ref = defaults(match[1]).replace(/^['"]|['"]$/g, '');
      const [nameTag, digest] = ref.split('@');
      const colon = nameTag.lastIndexOf(':');
      if (colon <= nameTag.lastIndexOf('/')) throw Error('Image has no version tag');
      const image = nameTag.slice(0, colon).replace(/^docker\.io\/(?:library\/)?/, '');
      const tag = nameTag.slice(colon + 1);
      const publisherVersion = (image === 'zenika/alpine-chrome' && /^\d+$/.test(tag)) ||
        (image === 'chrislusf/seaweedfs' && /^\d+\.\d+$/.test(tag)) ||
        (image === 'postgres' && /^\d+\.\d+-alpine$/.test(tag));
      if (!publisherVersion && !/^(?:v|bambuddy-)?\d+\.\d+\.\d+(?:[-+][A-Za-z0-9_.-]+)?$/.test(tag)) throw Error('Image tag is moving, partial, or unrecognized: ' + tag);
      if (!image.startsWith('northlake/') && !/^sha256:[a-f0-9]{64}$/.test(digest || '')) throw Error('Published image lacks exact manifest digest');
    } catch (error) { failures.push(`${file}:${index + 1}: ${error.message}`); }
  });
}
if (failures.length) { console.error(failures.join('\n')); process.exitCode = 1; }
else console.log(`Image pins verified: ${count} image references in ${files.length} Compose files (including archive and profile defaults).`);
