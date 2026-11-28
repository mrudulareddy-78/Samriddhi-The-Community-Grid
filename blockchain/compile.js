// Compiles all Samriddhi contracts with solc-js and writes ABI + bytecode artifacts.
// Usage (optional, artifacts are already included):  npm install solc@0.8.24 && node compile.js
const fs = require('fs');
const path = require('path');
const solc = require('solc');

const dir = path.join(__dirname, 'contracts');
const sources = {};
for (const f of fs.readdirSync(dir).filter(f => f.endsWith('.sol'))) {
  sources[f] = { content: fs.readFileSync(path.join(dir, f), 'utf8') };
}
const input = {
  language: 'Solidity',
  sources,
  settings: { optimizer: { enabled: true, runs: 200 }, evmVersion: 'paris',
              outputSelection: { '*': { '*': ['abi', 'evm.bytecode.object'] } } },
};
const out = JSON.parse(solc.compile(JSON.stringify(input), { import: p => ({ contents: fs.readFileSync(path.join(dir, p), 'utf8') }) }));
let failed = false;
for (const e of out.errors || []) {
  console.log(`${e.severity}: ${e.formattedMessage}`);
  if (e.severity === 'error') failed = true;
}
if (failed) process.exit(1);
const outDir = path.join(__dirname, 'artifacts');
fs.mkdirSync(outDir, { recursive: true });
for (const [file, contracts] of Object.entries(out.contracts)) {
  for (const [name, c] of Object.entries(contracts)) {
    if (!c.evm.bytecode.object) continue; // abstract
    fs.writeFileSync(path.join(outDir, `${name}.json`), JSON.stringify({
      contractName: name, sourceFile: file, compiler: `solc ${solc.version()}`,
      abi: c.abi, bytecode: '0x' + c.evm.bytecode.object }, null, 2));
    console.log(`compiled ${name} (${c.evm.bytecode.object.length / 2} bytes)`);
  }
}
