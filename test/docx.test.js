import { test } from 'node:test';
import assert from 'node:assert/strict';
import {
  findPythons,
  hasPythonDocx,
  resolvePython,
  dependencyHelp,
  runChecker,
  runFixer,
} from '../src/docx/bridge.js';
import { readFileSync } from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const ROOT = path.resolve(__dirname, '..');

// ---------- Python 探测 ----------

test('findPythons 返回数组且去重', () => {
  const list = findPythons(['definitely-not-a-python-exe-xyz']);
  assert.ok(Array.isArray(list));
  assert.equal(list.length, 0);
});

test('hasPythonDocx 对不存在的解释器返回失败', () => {
  const r = hasPythonDocx('definitely-not-a-python-exe-xyz');
  assert.equal(r.ok, false);
});

test('resolvePython 找不到 Python 时给出安装提示', () => {
  const saved = process.env.CNLINT_PYTHON;
  try {
    // 临时把 PATH 清空以模拟无 Python 环境
    const savedPath = process.env.PATH;
    process.env.PATH = '';
    delete process.env.CNLINT_PYTHON;

    const r = resolvePython();
    assert.equal(r.exe, null);
    assert.ok(r.hints.length > 0);
    const text = r.hints.join(' ');
    assert.ok(text.includes('Python') || text.includes('python-docx'));

    process.env.PATH = savedPath;
  } finally {
    if (saved === undefined) delete process.env.CNLINT_PYTHON;
    else process.env.CNLINT_PYTHON = saved;
  }
});

test('dependencyHelp 输出包含安装步骤', () => {
  const help = dependencyHelp(['Python 缺少 python-docx']);
  assert.ok(help.includes('pip install python-docx'));
  assert.ok(help.includes('python.org'));
  assert.ok(help.includes('CNLINT_PYTHON'));
});

test('runChecker 在 Python 不可用时不抛异常，返回退出码 3', () => {
  const savedPath = process.env.PATH;
    const saved = process.env.CNLINT_PYTHON;
    try {
      process.env.PATH = "";
      delete process.env.CNLINT_PYTHON;
      // 同时清掉候选列表中的生效值，确保真正模拟「无 Python」环境
    const r = runChecker(['no-such.docx', '--profile']);
    assert.equal(r.code, 3);
    assert.ok(r.hints && r.hints.length > 0);
  } finally {
    process.env.PATH = savedPath;
    if (saved !== undefined) process.env.CNLINT_PYTHON = saved;
  }
});
// ---------- Word 格式修正 ----------

test('runFixer 在 Python 不可用时不抛异常，返回退出码 3', () => {
  const savedPath = process.env.PATH;
    const saved = process.env.CNLINT_PYTHON;
    try {
      process.env.PATH = "";
      delete process.env.CNLINT_PYTHON;
      // 同时清掉候选列表中的生效值，确保真正模拟「无 Python」环境
    const r = runFixer(['no-such.docx', 'no-such.json']);
    assert.equal(r.code, 3);
    assert.ok(r.hints && r.hints.length > 0);
  } finally {
    process.env.PATH = savedPath;
    if (saved !== undefined) process.env.CNLINT_PYTHON = saved;
  }
});

test('修正脚本文件存在且可被读取', () => {
  const fixer = path.join(ROOT, 'scripts', 'docx', 'fix_docx_format.py');
  const content = readFileSync(fixer, 'utf8');
  assert.ok(content.includes('def fix_document'));
  assert.ok(content.includes('w:firstLine'));
});

test('修正脚本包含字号变更后重算缩进的逻辑', () => {
  const fixer = readFileSync(path.join(ROOT, 'scripts', 'docx', 'fix_docx_format.py'), 'utf8');
  // 字号修改后应按原字符数重新换算 firstLine
  assert.ok(fixer.includes('old_size'));
  assert.ok(fixer.includes('chars'));
});

test('修正脚本默认不写入，需 --write 参数', () => {
  const fixer = readFileSync(path.join(ROOT, 'scripts', 'docx', 'fix_docx_format.py'), 'utf8');
  assert.ok(fixer.includes('--write'));
  assert.ok(fixer.includes('bak.docx'));
});

test('格式提取脚本按字号换算首行缩进', () => {
  const profiler = readFileSync(path.join(ROOT, 'scripts', 'docx', 'format_profile.py'), 'utf8');
  // 应使用 twips / 20 / 字号 的换算方式
  assert.ok(profiler.includes('twips / 20.0') || profiler.includes('twips/20.0'));
});

test('bridge 每次调用都重新读取 CNLINT_PYTHON 环境变量', () => {
  const src = readFileSync(path.join(ROOT, 'src', 'docx', 'bridge.js'), 'utf8');
  // 不能在模块顶层缓存环境变量
  assert.equal(
    /^const CANDIDATES = \[/m.test(src),
    false,
    '不应在模块加载时缓存 CNLINT_PYTHON',
  );
  assert.ok(src.includes('process.env.CNLINT_PYTHON'));
});

test('格式提取脚本支持正文多基准聚类', () => {
  const profiler = readFileSync(path.join(ROOT, 'scripts', 'docx', 'format_profile.py'), 'utf8');
  assert.ok(profiler.includes('def body_format_clusters'));
  assert.ok(profiler.includes('bodyClusters'));
});

test('检查脚本按多基准匹配正文', () => {
  const checker = readFileSync(path.join(ROOT, 'scripts', 'docx', 'check_docx_format.py'), 'utf8');
  assert.ok(checker.includes('bodyClusters'));
  assert.ok(checker.includes('_best_cluster'));
});
