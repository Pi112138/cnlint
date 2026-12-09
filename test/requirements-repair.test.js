import { execFileSync } from 'node:child_process';
import { test } from 'node:test';
import { fileURLToPath } from 'node:url';
import { resolvePython } from '../src/docx/bridge.js';

const root = fileURLToPath(new URL('../', import.meta.url));

test('repairs requirements at the run level and keeps character indentation valid', (t) => {
  const { exe } = resolvePython();
  if (!exe) return t.skip('python-docx is unavailable');
  execFileSync(exe, ['-c', [
    'from pathlib import Path',
    'from tempfile import TemporaryDirectory',
    'import sys',
    'sys.path.insert(0, "scripts/docx")',
    'from docx import Document',
    'from docx.oxml.ns import qn',
    'from docx.shared import Pt',
    'from requirements import check_requirements',
    'from requirements_repair import repair_requirements, repairable',
    '',
    'def set_run(run, size, east, latin):',
    '    run.font.size = Pt(size)',
    '    run.font.name = latin',
    '    run._r.get_or_add_rPr().get_or_add_rFonts().set(qn("w:eastAsia"), east)',
    '    run.bold = False',
    '',
    'with TemporaryDirectory() as temp:',
    '    source = Path(temp) / "original.docx"',
    '    target = Path(temp) / "revision.docx"',
    '    doc = Document()',
    '    doc.add_heading("一、绪论", 1)',
    '    paragraph = doc.add_paragraph()',
    '    paragraph.paragraph_format.first_line_indent = Pt(21)',
    '    set_run(paragraph.add_run("检测 "), 10.5, "仿宋", "Arial")',
    '    set_run(paragraph.add_run("Word"), 12, "微软雅黑", "Arial")',
    '    doc.save(source)',
    '    fields = {"font_size": 12, "font_name": "宋体", "font_name_latin": "Times New Roman",',
    '              "bold": True, "first_line_indent": 2}',
    '    rules = {"schema": "cnlint/requirements-v1", "template": "test",',
    '             "rules": {"body": [{"fields": fields, "source": {"text": "test"}}]}}',
    '    baseline = check_requirements(source, rules)["findings"]',
    '    selected = [item for item in baseline if repairable(item)]',
    '    assert {i["field"] for i in selected} == {"font_size", "font_name", "font_name_latin", "bold"}',
    '    report = repair_requirements(source, target, rules, baseline, selected)',
    '    assert not report["findings"] and report["dependent_indent_adjustments"] == [2]',
    '    changed = Document(target).paragraphs[1]',
    '    assert changed.text == "检测 Word"',
    '    assert changed.runs[0].font.name == "Arial"',
    '    assert changed.runs[1]._r.rPr.rFonts.get(qn("w:eastAsia")) == "微软雅黑"',
    '    assert Document(source).paragraphs[1].runs[0].font.size.pt == 10.5',
  ].join('\n')], { cwd: root, encoding: 'utf8', env: { ...process.env, PYTHONDONTWRITEBYTECODE: '1' } });
});
