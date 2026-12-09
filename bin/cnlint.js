#!/usr/bin/env node

import { readFileSync, realpathSync } from 'node:fs';
import path from 'node:path';
import process from 'node:process';
import { fileURLToPath } from 'node:url';
import { runChecker, runFixer, dependencyHelp } from '../src/docx/bridge.js';

export async function run(argv, io = {}) {
  const [command, ...args] = argv;
  if (command === 'docx') return runDocx(args, io);
  if (command === '--version' || command === '-v') {
    const stdout = io.stdout ?? ((s) => process.stdout.write(s));
    const packageFile = new URL('../package.json', import.meta.url);
    stdout(JSON.parse(readFileSync(packageFile, 'utf8')).version + '\n');
    return 0;
  }
  if (command === undefined || command === '--help' || command === '-h') {
    return runDocx(['--help'], io);
  }
  const stderr = io.stderr ?? ((s) => process.stderr.write(s));
  stderr('请使用 cnlint docx <论文.docx>，或运行 cnlint --help 查看用法。\n');
  return 2;
}

/**
 * 检测或修正 Word 毕业论文格式。
 */
export async function runDocx(argv, io = {}) {
  const stdout = io.stdout ?? ((s) => process.stdout.write(s));
  const stderr = io.stderr ?? ((s) => process.stderr.write(s));

  if (argv.length === 0 || argv.includes('-h') || argv.includes('--help')) {
    stdout(
      `cnlint — Word 毕业论文格式检测与修订

用法
  cnlint docx <待检测.docx> --spec <格式要求.docx>    用另一份文档作为格式标准
  cnlint docx <待检测.docx> --rules <rules.json>      用 JSON 文件写格式要求
  cnlint docx <学校模板.docx> --extract-requirements  提取正文及文本框中明示的校规（JSON）
  cnlint docx <论文.docx> --requirements <模板.docx或规则.json>  按明示校规检查论文（JSON）
  cnlint docx <文档.docx> --profile                   查看文档当前的格式
  cnlint docx <论文.docx> --structure                 识别论文、表格与图片结构（JSON）
  cnlint docx <论文.docx> --page-layout               按 Word 分页检查图片位置和留白
  cnlint docx <论文.docx> --page-layout --blank-threshold 0.25  设置留白复核阈值
  cnlint docx <论文.docx> --page-layout --max-image-blank 0.30  使用学校明确规定的留白上限
  cnlint docx <论文.docx> --page-layout --screenshots <目录>  导出不合格页截图
  cnlint docx <论文.docx> --page-layout --fix --dry-run  试排并预览留白修复
  cnlint docx <论文.docx> --page-layout --fix --dry-run --allow-image-resize  允许尝试等比缩图
  cnlint docx <论文.docx> --page-layout --fix [--output <副本.docx>]  保存修订副本

修正格式
  -f, --fix            按模板或规则修正段落格式（有备份），或生成留白修订副本
  -n, --dry-run        配合 --fix：只预览将要做哪些修改，不写入

可检查并修正的项
  中文字体、字号、加粗、对齐方式、行距、段前后间距、首行缩进

示例
  # 1. 先检查，看哪里不符合
  cnlint docx 论文.docx --spec 学校模板.docx

  # 2. 预览会怎么改
  cnlint docx 论文.docx --spec 学校模板.docx --fix --dry-run

  # 3. 应用修订（自动备份为 论文.bak.docx）
  cnlint docx 论文.docx --spec 学校模板.docx --fix

说明
  本功能依赖 Python 与 python-docx，首次使用请执行：
    python -m pip install python-docx
  分页检测和修复需 Windows 桌面版 Word，以及 pymupdf、pywin32。

退出码
  0  全部符合要求 / 修正成功
  1  检出未修复的格式或留白问题
  2  参数、文件读取或运行错误
  3  环境不可用（缺少 Python 或 python-docx）
`,
    );
    return argv.length === 0 ? 2 : 0;
  }

  const target = argv[0];
  let rest = argv.slice(1);

  const doFix = rest.includes('-f') || rest.includes('--fix');
  const dryRun = rest.includes('-n') || rest.includes('--dry-run');
  const pageLayout = rest.includes('--page-layout');
  const requirementsMode = rest.includes('--requirements') || rest.includes('--extract-requirements');

  if (requirementsMode && (doFix || dryRun)) {
    stderr('校规提取与校验模式仅生成报告。\n');
    return 2;
  }
  if (rest.includes('--structure') && !pageLayout && (doFix || dryRun)) {
    stderr('结构报告的修正选项需要 --page-layout。\n');
    return 2;
  }

  // 从传给 Python 的参数中剔除 cnlint 自己的开关
  if (!pageLayout) {
    rest = rest.filter((a) => !['-f', '--fix', '-n', '--dry-run'].includes(a));
  }

  // ---- 1) 先检查 ----
  const r = runChecker([target, ...rest], { python: io.python });

  if (r.hints && r.hints.length > 0 && r.code === 3) {
    stderr(`${dependencyHelp(r.hints)}\n`);
    return 3;
  }

  if (r.stdout) stdout(r.stdout);
  if (r.stderr) stderr(r.stderr);

  // 不做修正时，直接透传检查退出码
  if (pageLayout || !doFix) {
    return r.code;
  }

  // ---- 2) 需要修正 ----
  const reportPath = path.resolve(
    path.dirname(path.resolve(target)),
    `${path.basename(target, path.extname(target))}.check.json`,
  );

  if (r.code !== 1) {
    // 没有不符项，或检查本身失败，就没有可修的内容
    if (dryRun) stdout('\n（没有需要修正的内容）\n');
    return r.code;
  }

  stdout('\n' + '─'.repeat(60) + '\n');

  const fixArgs = [target, reportPath];
  if (!dryRun) fixArgs.push('--write');

  const f = runFixer(fixArgs, { python: io.python });

  if (f.code === 3) {
    stderr(`${dependencyHelp(f.hints ?? ['修正脚本执行失败'])}\n`);
    return 3;
  }

  if (f.stdout) stdout(`🔧 ${f.stdout.trim()}\n`);
  if (f.stderr) stderr(f.stderr);

  if (dryRun) {
    stdout('\n提示：以上为预览。确认无误后去掉 --dry-run 即可真正写入。\n');
    return 1;
  }

  // ---- 3) 修正后复检 ----
  stdout('\n' + '─'.repeat(60) + '\n复检中……\n');
  const again = runChecker([target, ...rest], { python: io.python });
  if (again.stdout) stdout(again.stdout);

  return again.code;
}

// 直接执行时运行
const isMain = process.argv[1] && realpathSync(process.argv[1]) === fileURLToPath(import.meta.url);
if (isMain) {
  run(process.argv.slice(2))
    .then((code) => process.exit(code))
    .catch((err) => {
      process.stderr.write(`cnlint: ${err.message}\n`);
      process.exit(2);
    });
}
