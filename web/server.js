import { createServer } from 'node:http';
import { execFile } from 'node:child_process';
import { randomUUID } from 'node:crypto';
import { createReadStream, existsSync, rmSync } from 'node:fs';
import { mkdtemp, readFile, stat, writeFile } from 'node:fs/promises';
import { tmpdir } from 'node:os';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import { promisify } from 'node:util';
import { resolvePython } from '../src/docx/bridge.js';

const folder = path.dirname(fileURLToPath(import.meta.url));
const run = promisify(execFile);
const jobs = new Map();
const ttl = 30 * 60 * 1000;
const maxUpload = 32 * 1024 * 1024;
const port = Number(process.env.CNLINT_WEB_PORT || 4177);
let python;
const staticFiles = new Map([
  ['/', ['index.html', 'text/html']],
  ['/app.js', ['app.js', 'text/javascript']],
  ['/style.css', ['style.css', 'text/css']],
]);

function expire() {
  for (const [id, job] of jobs) {
    if (!job.busy && Date.now() - job.used > ttl) {
      jobs.delete(id);
      rmSync(job.dir, { recursive: true, force: true, maxRetries: 2 });
    }
  }
}
setInterval(expire, 60_000).unref();
process.on('exit', () => {
  for (const job of jobs.values()) rmSync(job.dir, { recursive: true, force: true, maxRetries: 2 });
});

function json(res, status, value) {
  res.writeHead(status, { 'Content-Type': 'application/json; charset=utf-8' });
  res.end(JSON.stringify(value));
}

async function readJson(req) {
  if (req.headers['content-type']?.split(';')[0] !== 'application/json') {
    throw new Error('请通过应用界面提交文件。');
  }
  const chunks = [];
  let length = 0;
  for await (const chunk of req) {
    length += chunk.length;
    if (length > 2 * maxUpload) throw new Error('文件总大小超过本地预览限制。');
    chunks.push(chunk);
  }
  return JSON.parse(Buffer.concat(chunks).toString('utf8'));
}

function upload(input, extensions) {
  const name = typeof input?.name === 'string' ? path.basename(input.name) : '';
  const extension = path.extname(name).toLowerCase();
  if (!extensions.includes(extension) || typeof input?.data !== 'string') {
    throw new Error('请检查文件格式。论文使用 DOCX，校规使用 DOCX 或 JSON。');
  }
  const bytes = Buffer.from(input.data, 'base64');
  if (!bytes.length || bytes.length > maxUpload) throw new Error('文件为空或超过 32 MB。');
  if (extension === '.docx' && !bytes.subarray(0, 2).equals(Buffer.from('PK'))) {
    throw new Error('此文件无法作为 DOCX 打开。');
  }
  return { name, extension, bytes };
}

async function worker(job, mode, extra = []) {
  python ||= resolvePython().exe;
  if (!python) throw new Error('缺少 Python 或 python-docx。请先安装 python-docx，或指定 CNLINT_PYTHON。');
  try {
    const { stdout } = await run(python, [
      path.join(folder, 'worker.py'), mode, job.dir, ...extra,
    ], {
      windowsHide: true, timeout: 150_000, maxBuffer: 24 * 1024 * 1024, encoding: 'utf8',
      env: { ...process.env, PYTHONIOENCODING: 'utf-8', PYTHONDONTWRITEBYTECODE: '1' },
    });
    return JSON.parse(stdout);
  } catch (error) {
    throw new Error(error.killed ? '处理超时。请尝试页数更少的论文。'
      : (error.stderr?.trim().split('\n').at(-1) || error.message).slice(-360));
  }
}

function percent(value, fallback) {
  if (value === undefined || value === null || value === '') return fallback;
  if (typeof value !== 'number' || !Number.isFinite(value) || value <= 0 || value > 100) {
    throw new Error('留白阈值应大于 0% 且不超过 100%。');
  }
  return value / 100;
}

async function newJob(paper, policy, demo, review = 0.25, limit = null) {
  expire();
  if (jobs.size >= 16) throw new Error('本地任务已满，请关闭窗口并重启服务。');
  const id = randomUUID();
  const dir = await mkdtemp(path.join(tmpdir(), 'cnlint-web-'));
  const job = { dir, used: Date.now(), busy: true };
  jobs.set(id, job);
  try {
    await Promise.all([
      writeFile(path.join(dir, 'paper.docx'), paper.bytes),
      writeFile(path.join(dir, 'policy' + policy.extension), policy.bytes),
    ]);
    const report = await worker(job, 'check', [policy.extension, demo ? 'demo' : 'user',
      String(review), limit === null ? '' : String(limit)]);
    return { id, paperName: paper.name, policyName: policy.name, ...report };
  } catch (error) {
    jobs.delete(id);
    rmSync(dir, { recursive: true, force: true });
    throw error;
  } finally {
    job.busy = false;
  }
}

const server = createServer(async (req, res) => {
  res.setHeader('Cache-Control', 'no-store');
  res.setHeader('X-Content-Type-Options', 'nosniff');
  res.setHeader('X-Frame-Options', 'DENY');
  res.setHeader('Content-Security-Policy', "default-src 'self'; img-src 'self' blob: data:; connect-src 'self'; object-src 'none'; base-uri 'none'; frame-ancestors 'none'");
  const hosts = new Set(['127.0.0.1:' + port, 'localhost:' + port]);
  if (!hosts.has(req.headers.host)) return json(res, 403, { error: '请从本机地址访问。' });
  if (req.headers.origin && req.headers.origin !== 'http://' + req.headers.host) {
    return json(res, 403, { error: '请从应用页面访问。' });
  }
  try {
    const { pathname } = new URL(req.url, 'http://localhost');
    if (req.method === 'GET' && staticFiles.has(pathname)) {
      const [entry, mime] = staticFiles.get(pathname);
      res.writeHead(200, { 'Content-Type': mime + '; charset=utf-8' });
      return res.end(await readFile(path.join(folder, entry)));
    }
    if (req.method === 'GET' && pathname === '/api/demo') {
      const sample = path.resolve(folder, '../examples/docx/毕业论文综合回归/01-综合混合错误原稿.docx');
      const rules = path.join(folder, 'demo-rules.json');
      const value = await newJob({ name: '校园共享单车站点的分时利用研究.docx', bytes: await readFile(sample) },
        { name: '论文格式演示规则.json', extension: '.json', bytes: await readFile(rules) }, true);
      return json(res, 200, value);
    }
    if (req.method === 'POST' && pathname === '/api/check') {
      const body = await readJson(req);
      const paper = upload(body.paper, ['.docx']);
      const policy = upload(body.policy, ['.docx', '.json']);
      if (paper.bytes.length + policy.bytes.length > maxUpload) throw new Error('文件总大小不能超过 32 MB。');
      return json(res, 200, await newJob(paper, policy, false,
        percent(body.blankReview, 0.25), percent(body.schoolBlankLimit, null)));
    }
    const match = /^\/api\/jobs\/([a-f0-9-]{36})\/(repair|download|page\/(before|after)\/([1-9]\d{0,2}))$/.exec(pathname);
    const job = match && jobs.get(match[1]);
    if (!job) return json(res, 404, { error: '找不到本地任务，请重新检测。' });
    job.used = Date.now();
    if (req.method === 'POST' && match[2] === 'repair') {
      if (job.busy) return json(res, 409, { error: '正在生成修订预览。' });
      job.busy = true;
      try {
        const body = await readJson(req);
        if (!Array.isArray(body.ids) || body.ids.length > 2000 || !body.ids.every(Number.isSafeInteger)) {
          throw new Error('请选择需要预览的修订项。');
        }
        return json(res, 200, await worker(job, 'repair',
          [JSON.stringify(body.ids), body.refreshFields === true ? 'fields' : '']));
      } finally {
        job.busy = false;
      }
    }
    if (req.method === 'GET') {
      const download = match[2] === 'download';
      if (!download && !match[3]) return json(res, 405, { error: '请求方法不支持。' });
      const file = path.join(job.dir, download ? 'revision.docx' : match[3] + '-' + match[4] + '.png');
      if (!existsSync(file)) return json(res, 404, { error: '该文件尚未生成。' });
      const headers = { 'Content-Type': download ? 'application/vnd.openxmlformats-officedocument.wordprocessingml.document' : 'image/png',
        'Content-Length': (await stat(file)).size };
      if (download) headers['Content-Disposition'] = "attachment; filename*=UTF-8''" + encodeURIComponent('论文-修订副本.docx');
      res.writeHead(200, headers);
      return createReadStream(file).pipe(res);
    }
    json(res, 405, { error: '请求方法不支持。' });
  } catch (error) {
    if (!res.headersSent) json(res, 400, { error: error.message });
    else res.end();
  }
});

server.listen(port, '127.0.0.1', () => process.stdout.write('cnlint 本地工作台 → http://127.0.0.1:' + port + '\n'));
