const fs = require('fs');
const cues = JSON.parse(fs.readFileSync('cues.json', 'utf8'));
const N = cues.length;
const files = fs.readdirSync('chunks').filter(f => /^chunk\d+\.txt$/.test(f)).sort((a, b) => parseInt(a.match(/\d+/)) - parseInt(b.match(/\d+/)));
let next = 1, bad = 0, changed = 0;
for (const f of files) {
  const src = fs.readFileSync('chunks/' + f, 'utf8').trimEnd().split('\n');
  const outPath = 'fixed/' + f;
  if (!fs.existsSync(outPath)) { console.log('MISSING', f, 'expected lines', src.length, 'ids', next + '..' + (next + src.length - 1)); bad++; next += src.length; continue; }
  const out = fs.readFileSync(outPath, 'utf8').trimEnd().split('\n');
  if (out.length !== src.length) { console.log('LINECOUNT', f, 'expected', src.length, 'got', out.length); bad++; }
  for (let i = 0; i < src.length; i++) {
    const id = next + i;
    const m = (out[i] || '').match(/^(\d+)\|(.*)$/);
    if (!m || parseInt(m[1]) !== id) { console.log('BADLINE', f, 'line', i + 1, 'expected id', id, 'got', JSON.stringify((out[i] || '').slice(0, 30))); bad++; break; }
    if (out[i] !== src[i]) changed++;
  }
  next += src.length;
}
if (next - 1 !== N) { console.log('TOTAL', next - 1, 'vs cues', N); bad++; }
console.log(bad === 0 ? `OK chunks=${files.length} lines=${N} changed=${changed}` : `FAIL bad=${bad}`);
process.exit(bad === 0 ? 0 : 1);
