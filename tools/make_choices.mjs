// 選択式の選択肢を作る（Lemma の tools/make_choices.mjs と同じ考え方を、生物の答えの形に合わせたもの）
//   node tools/make_choices.mjs [content フォルダ]        … content/choices.json を作り直す
//   node tools/make_choices.mjs [content] --check          … 書き出さずに、今の choices.json と同じか調べる
//
// 作り方（AI ではなく決まった手順なので、何度実行しても同じ結果）：
//   語{ }  … 同じ単元・同じ分野の用語カード（content/bio/terms.json）と、ほかの問題の 語{ } の答えから、
//            語尾（〜細胞・〜体・〜酵素 など）や文字の種類・長さが近いものを選ぶ。
//            正解の別の書き方（語{ } の | の後ろ）・用語カードの説明に正解の語が出てくるもの（言い換えのおそれ）は使わない。
//   塩基配列（AUGCCU など）・遺伝子型（YyRr など）… 用語ではなく、同じ形の別の配列・遺伝子型を使う（用語が並ぶと、考えなくても正解が分かるため）。
//   約{ }・数 … 値を 2倍・半分・10倍・1/10 などに変える（有効数字は正解と同じ）。正解が 100％ 以下の割合なら 100％ を超える値、頻度・確率なら 1 を超える値は使わない。
//   比     … 項の数をそろえて、よく出る別の比・項を入れ替えた比を使う。
//   選ぶ・すべて選ぶ・並べる・記述 … もともと選ぶ形か自己採点なので作らない（null）。
//   content/choices_exclude.json に書いた語は誤答に使わない（正解とも言える語など）。
//   content/choices_prefer.json に書いた誤答は、作った誤答の代わりに使う（自動では種類のそろった誤答が選べない問題。欄ごとに 3 つ）。
//     図の名称のように、同じ問題のほかの欄の正解と見分けることが問いの中心なら、その語を書いてもよい（アクチンフィラメントとミオシンフィラメントなど）。
//   どの候補も、アプリの採点（js/answer.js の checkField）で「不正解」になることを確かめる。3つそろわない欄は null（入力式のまま）。
//   誤概念の誤答 … content/misconceptions.json の distractors（{problem, field, value}）に書いた値は、必ず誤答の先頭に入れ、
//            その誤答を選んだら誤概念として記録できるよう choices.json の mc に { 欄: { 値: 誤概念ID } } を書く。
// choices.json：{ 問題ID: { spec: 入力用の答え, f: [ [正解, 誤答, 誤答, 誤答] | null, …（欄の順） ], mc?: { 欄: { 値: 誤概念ID } } } }
// 入力用の答えが変わった問題は spec が合わなくなるので、build_data.py はその問題の選択肢を使わない（ここを実行し直す）。
import fs from 'fs';
import path from 'path';
import { fileURLToPath } from 'url';
import { parseSpec, checkField, normWord, roundSig } from '../js/answer.js';

const ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..');
const args = process.argv.slice(2).filter(a => !a.startsWith('--'));
const content = path.resolve(args[0] || path.join(ROOT, 'content'));
const CHECK = process.argv.includes('--check');

function seedOf(s) { let h = 2166136261; for (const c of s) { h ^= c.charCodeAt(0); h = Math.imul(h, 16777619); } return h >>> 0; }
function rng(seed) { let x = seed || 1; return () => { x ^= x << 13; x >>>= 0; x ^= x >>> 17; x ^= x << 5; x >>>= 0; return x / 4294967296; }; }
const read = (p) => JSON.parse(fs.readFileSync(p, 'utf8'));

// ---- 正規データ
const probs = [];
for (const fd of fs.readdirSync(path.join(content, 'problems')).sort()) {
  const dir = path.join(content, 'problems', fd);
  if (!fs.statSync(dir).isDirectory()) continue;
  for (const id of fs.readdirSync(dir).sort()) {
    const f = path.join(dir, id, 'problem.json');
    if (fs.existsSync(f)) probs.push(read(f));
  }
}
const terms = read(path.join(content, 'bio', 'terms.json')).terms;
// 誤答に使わない語：{ 問題ID: [{ field?, value, why }] }（正解とも言える・紛らわしい誤答。tools/ai_audit.py などが足す）
const exPath = path.join(content, 'choices_exclude.json');
const EXCLUDE = fs.existsSync(exPath) ? read(exPath).exclude : {};
// 手で書いた誤答：{ 問題ID: [{ field, values: [3つ], why }] }
const prPath = path.join(content, 'choices_prefer.json');
const PREFER = fs.existsSync(prPath) ? read(prPath).prefer : {};
// build_data.py の grading_spec と同じ：小問ごとに1行
export function specOf(p) {
  const lines = p.answer.parts.filter(pt => pt.grading).map(pt => (pt.id === 'main' ? pt.grading : `(${pt.id}) ${pt.grading}`));
  return lines.length ? lines.join('\n') : null;
}

// ---- 語：候補の集まり（単元 → 語）。用語カードの語と、ほかの問題の 語{ } の答え
const wordPool = new Map();   // unit → Map(語 → 説明)
const addWord = (unit, w, def = '') => {
  if (!w || w.length > 16) return;
  if (!wordPool.has(unit)) wordPool.set(unit, new Map());
  const m = wordPool.get(unit);
  if (!m.has(w) || (def && !m.get(w))) m.set(w, def);
};
for (const t of terms) addWord(t.unit, t.term.replace(/（.*?）|\(.*?\)/g, ''), t.def);
for (const p of probs) {
  const s = specOf(p);
  if (!s) continue;
  let spec; try { spec = parseSpec(s); } catch { continue; }
  for (const part of spec.parts) for (const f of part.fields) if (f.kind === 'word') addWord(p.unit, f.accept[0]);
}
// 用語の説明（言い換えの検出用）：語 → 説明（どの単元でも）
const defOf = new Map(terms.map(t => [t.term, t.def || '']));

// ---- 塩基配列・遺伝子型：同じ形の誤答
const isSeq = (w) => /^[ACGTU]{3,}$/.test(w);
const isGenotype = (w) => /^(?:([a-z])\1{1,2})+$/i.test(w);   // aa・Aaa・YyRr（同じ文字が 2〜3 個ずつ並ぶ）
// アミノ酸の名前：ほかのアミノ酸を使う（用語カードにはアミノ酸の名前がほとんど無いため）
const AMINO = ['アラニン', 'グリシン', 'セリン', 'リシン', 'ロイシン', 'グルタミン酸', 'フェニルアラニン', 'トリプトファン', 'メチオニン', 'システイン', 'バリン', 'チロシン'];
function symbolChoices(p, f, k) {
  const correct = f.accept[0], r = rng(seedOf(`${p.id}#${k}`)), rna = correct.includes('U');
  let cand;
  if (AMINO.includes(correct)) cand = AMINO.map(x => ({ x, o: r() })).sort((a, b) => a.o - b.o).map(y => y.x);
  else if (isSeq(correct)) {
    const comp = { A: rna ? 'U' : 'T', T: 'A', U: 'A', G: 'C', C: 'G' };
    const rev = (s) => [...s].reverse().join(''), cmp = (s) => [...s].map(c => comp[c]).join('');
    cand = [rev(correct), cmp(correct), rna ? correct.replace(/U/g, 'T') : correct.replace(/T/g, 'U'), cmp(rev(correct))];
    if (rna && correct.length === 3) cand = ['UAA', 'UAG', 'UGA', ...cand];   // コドン：終止コドンを先に
  } else {
    // 遺伝子ごとに、顕性の文字の数を変えた組をすべて作る
    const genes = correct.match(/([a-z])\1{1,2}/gi);
    const kinds = (g, n) => Array.from({ length: n + 1 }, (_, i) => g[0].toUpperCase().repeat(n - i) + g[0].toLowerCase().repeat(i));
    cand = genes.reduce((a, g) => a.flatMap(x => kinds(g, g.length).map(y => x + y)), ['']);
    cand = cand.map(x => ({ x, o: r() })).sort((a, b) => a.o - b.o).map(y => y.x);
    if (genes.length === 1) cand.push(...kinds(genes[0], genes[0].length === 2 ? 3 : 2).slice(1));   // 足りなければ核相のちがう組
  }
  const out = [];
  for (const x of cand) if (out.length < 3 && x !== correct && !out.includes(x) && !ok(f, x) && !(EXCLUDE[p.id] || []).some(e => (e.field === undefined || e.field === k) && e.value === x)) out.push(x);
  return out.length === 3 ? [correct, ...out] : null;
}

const script = (w) => /^[゠-ヿー・A-Za-z0-9⁺⁻\-]+$/.test(w) ? 'kana' : /[A-Za-z]/.test(w) ? 'mix' : 'kanji';
function wordChoices(p, f, k, others = []) {
  const correct = f.accept[0];
  if (isSeq(correct) || isGenotype(correct) || AMINO.includes(correct)) return symbolChoices(p, f, k);
  const nc = new Set(f.accept.map(normWord));
  // 同じ問題のほかの欄の正解は誤答に使わない（(1) の選択肢に (3) の答えが出ると紛らわしい）
  const taken = new Set(others.map(normWord));
  const field = p.unit.split('-')[0];
  const cands = new Map();
  for (const [unit, m] of wordPool) {
    const near = unit === p.unit ? 0 : unit.startsWith(field) ? 1 : 2;
    if (near === 2) continue;
    for (const [w, def] of m) if (!cands.has(w) || cands.get(w).near > near) cands.set(w, { w, def, near });
  }
  const tail = (w, n) => w.slice(-n);
  const scored = [];
  for (const c of cands.values()) {
    const w = c.w, nw = normWord(w);
    if (nc.has(nw) || taken.has(nw)) continue;
    // 人や点検で「正解とも言える」とした語は誤答に使わない（content/choices_exclude.json）
    if ((EXCLUDE[p.id] || []).some(x => (x.field === undefined || x.field === k) && normWord(x.value) === nw)) continue;
    // 正解を含む・正解に含まれる語（ミトコンドリア と ミトコンドリアDNA など）は、紛らわしいので使わない
    if ([...nc].some(x => x.includes(nw) || nw.includes(x))) continue;
    // 言い換えのおそれ：どちらかの説明に、もう一方の語が出てくる
    const d1 = c.def || defOf.get(w) || '', d2 = defOf.get(correct) || '';
    if (f.accept.some(a => d1.includes(a)) || d2.includes(w)) continue;
    let sc = 0;
    if (c.near === 0) sc += 3;
    if (tail(w, 2) === tail(correct, 2)) sc += 4; else if (tail(w, 1) === tail(correct, 1)) sc += 2;
    if (script(w) === script(correct)) sc += 2;
    sc -= Math.abs(w.length - correct.length) * 0.5;
    scored.push({ w, sc });
  }
  const r = rng(seedOf(`${p.id}#${k}`));
  scored.forEach(x => { x.sc += r() * 1.5; });   // 同点の並びを問題ごとに散らす（決まった乱数）
  scored.sort((a, b) => b.sc - a.sc || (a.w < b.w ? -1 : 1));
  const out = [];
  for (const { w } of scored) {
    if (out.length >= 3) break;
    if (isSeq(w) || isGenotype(w)) continue;   // 用語の答えに、配列や遺伝子型は混ぜない
    if (out.some(x => normWord(x) === normWord(w))) continue;
    if (ok(f, w)) continue;   // 採点で正解になる候補は使わない
    out.push(w);
  }
  return out.length === 3 ? [correct, ...out] : null;
}

// ---- 数
const ok = (f, text) => { try { return checkField(f, { mode: 'plain', text, sel: new Set(), seq: [] }).ok === true; } catch { return false; } };
function fmt(v, sig) {
  const r = roundSig(v, sig);
  const e = Math.floor(Math.log10(Math.abs(r)));
  if (e >= 5 || e <= -4) {
    const m = r / 10 ** e;
    return `${m.toFixed(Math.max(0, sig - 1))}×10^${e}`;
  }
  return String(+r.toFixed(Math.max(0, sig - 1 - e)));
}
function numberChoices(p, f, k) {
  let correct, make;
  if (f.kind === 'approx') {
    correct = f.src.replace(/\s/g, '');
    const v = f.value, sig = f.sig;
    // 正解と同じ書き方にそろえる（×10^ の形なら同じ形、小数ならその桁数）
    const dm = correct.match(/^-?\d+(?:\.(\d+))?$/);
    make = dm ? (m) => (v * m).toFixed(dm[1] ? dm[1].length : 0) : (m) => fmt(v * m, sig);
  } else if (f.kind === 'expr' && /^\d+(\.\d+)?$/.test(String(f.value.src).trim())) {
    correct = String(f.value.src).trim();
    const v = Number(correct), dec = correct.includes('.');
    make = (m) => (dec ? (v * m).toFixed(correct.split('.')[1].length) : Number.isInteger(v * m) ? String(v * m) : null);
  } else return null;
  const r = rng(seedOf(`${p.id}#${k}`));
  const shuffled = (list) => list.map(x => ({ x, o: r() })).sort((a, b) => a.o - b.o).map(y => y.x);
  // 2つは正解を何倍かしたもの、3つ目はその誤答をさらに何倍かしたもの（正解だけが「真ん中」に見えないように）
  const tries = [];
  for (const m of shuffled([2, 0.5, 10, 0.1, 3, 1.5, 4, 0.25])) tries.push(m);
  const percent = /^[%％]$/.test(f.unit || '') && Number(correct) <= 100;   // 割合：100％ を超える値はすぐ誤りと分かる
  const freq = !f.unit && Number(correct) <= 1 && /頻度|確率/.test(JSON.stringify(p.statement));   // 頻度・確率は 1 を超えない
  const out = [];
  const push = (m) => {
    const s = make(m);
    if (!s || s === correct || out.includes(s) || Number(s) === 0 || !Number.isFinite(Number(s.replace('×10^', 'e')))) return false;
    if (ok(f, s)) return false;
    if (percent && Number(s) > 100) return false;
    if (freq && Number(s) > 1) return false;
    out.push(s); return true;
  };
  for (const m of tries) { if (out.length >= 2) break; push(m); }
  const first = out.length ? Number(out[0].replace('×10^', 'e')) / Number(correct.replace('×10^', 'e')) : 2;
  for (const m of shuffled([2, 0.5, 3, 10, 0.1])) { if (out.length >= 3) break; push(first * m); }
  for (const m of tries) { if (out.length >= 3) break; push(m); }
  return out.length === 3 ? [correct, ...out] : null;
}
const COMMON_RATIOS = ['1:1', '1:2', '2:1', '3:1', '1:3', '1:2:1', '1:1:1:1', '9:3:3:1', '9:3:4', '9:7', '15:1', '12:3:1', '13:3', '9:6:1', '3:3:1:1', '1:1:1', '2:1:1', '27:9:9:9:3:3:3:1'];
function ratioChoices(p, f, k) {
  const correct = f.items.join(':');
  const n = f.items.length;
  const r = rng(seedOf(`${p.id}#${k}`));
  const cand = COMMON_RATIOS.filter(x => x.split(':').length === n);
  // 項を入れ替えた比（並びが違う＝別の答え）
  if (n >= 2) { const s = f.items.slice(); s.reverse(); cand.push(s.join(':')); }
  if (n >= 3) { const s = f.items.slice(); [s[0], s[1]] = [s[1], s[0]]; cand.push(s.join(':')); }
  const list = [...new Set(cand)].map(x => ({ x, o: r() })).sort((a, b) => a.o - b.o).map(y => y.x);
  const out = [];
  for (const x of list) {
    if (out.length >= 3) break;
    if (x === correct || ok(f, x)) continue;
    out.push(x);
  }
  return out.length === 3 ? [correct, ...out] : null;
}

// ---- 誤概念から作った誤答（content/misconceptions.json の distractors）
const mcDistractors = new Map();   // 問題ID → [{ field, value, mc }]
for (const m of read(path.join(content, 'misconceptions.json')).misconceptions) {
  for (const d of m.distractors || []) {
    if (!mcDistractors.has(d.problem)) mcDistractors.set(d.problem, []);
    mcDistractors.get(d.problem).push({ field: d.field, value: d.value, mc: m.id });
  }
}

// ---- 作る
const result = {};
let nProb = 0, nField = 0, nMade = 0;
for (const p of probs) {
  const s = specOf(p);
  if (!s) continue;
  let spec; try { spec = parseSpec(s); } catch (e) { console.error(`${p.id}: 入力用の答えを読めません（${e.message}）`); continue; }
  const fields = spec.parts.flatMap(pt => pt.fields);
  const ch = fields.map((f, k) => {
    if (['self', 'pick', 'order'].includes(f.kind)) return null;
    nField++;
    const others = fields.filter((g, j) => j !== k && g.kind === 'word').flatMap(g => g.accept);
    let c = f.kind === 'word' ? wordChoices(p, f, k, others) : f.kind === 'ratio' ? ratioChoices(p, f, k) : numberChoices(p, f, k);
    const pf = (PREFER[p.id] || []).find(x => x.field === k);
    if (pf) {
      if (new Set(pf.values).size !== 3 || pf.values.some(v => ok(f, v))) { console.error(`${p.id} 欄${k + 1}：choices_prefer.json の誤答は、不正解になるものを 3 つ書いてください`); process.exitCode = 1; }
      else c = [c ? c[0] : f.kind === 'word' ? f.accept[0] : f.src, ...pf.values];
    }
    // 正解の選択肢は、入力したときにも正解になる書き方であること（選択式と記述式で採点が食い違わないように）
    if (c && !ok(f, c[0])) { console.error(`${p.id} 欄${k + 1}：正解の選択肢「${c[0]}」が採点で正解になりません`); c = null; }
    // 誤概念の誤答を先頭の誤答に入れる（採点で不正解になることを確かめる）
    for (const d of (mcDistractors.get(p.id) || []).filter(d => d.field === k)) {
      if (!c) { console.error(`${p.id} 欄${k + 1}：選択肢を作れないので、誤概念の誤答「${d.value}」を入れられません`); break; }
      if (ok(f, d.value)) { console.error(`${p.id} 欄${k + 1}：誤概念の誤答「${d.value}」が採点で正解になります`); process.exitCode = 1; continue; }
      c = [c[0], d.value, ...c.slice(1).filter(x => x !== d.value)].slice(0, 4);
    }
    if (c) nMade++;
    return c;
  });
  const mc = {};
  for (const d of mcDistractors.get(p.id) || []) if (ch[d.field] && ch[d.field].includes(d.value)) (mc[d.field] = mc[d.field] || {})[d.value] = d.mc;
  if (ch.some(Boolean)) { result[p.id] = { spec: s, f: ch, ...(Object.keys(mc).length ? { mc } : {}) }; nProb++; }
}

// 1問1行（差分を見やすく）
const text = '{\n' + Object.entries(result).map(([id, v]) => `${JSON.stringify(id)}:${JSON.stringify(v)}`).join(',\n') + '\n}\n';
const out = path.join(content, 'choices.json');
if (CHECK) {
  const cur = fs.existsSync(out) ? fs.readFileSync(out, 'utf8') : '';
  if (cur !== text) { console.error('content/choices.json が今の入力用の答えと合っていません → node tools/make_choices.mjs を実行してください'); process.exit(1); }
  console.log(`choices.json は最新です（${nProb}問・${nMade} / ${nField}欄）`);
} else {
  fs.writeFileSync(out, text);
  console.log(`content/choices.json：${nProb}問・選択肢を作れた欄 ${nMade} / ${nField}`);
}
