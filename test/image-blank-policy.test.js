import { execFileSync } from 'node:child_process';
import { test } from 'node:test';
import { fileURLToPath } from 'node:url';
import { findPythons } from '../src/docx/bridge.js';

test('default whitespace advice distinguishes page context and explicit school limits', (t) => {
  const [python] = findPythons();
  if (!python) return t.skip('Python is unavailable');
  execFileSync(python, ['-c', [
    'import sys',
    'sys.path.insert(0, "scripts/docx")',
    'from blank_policy import summarize_image_gaps',
    'def page(ratio, start):',
    '    band = {"top_pt": 700*(1-ratio), "bottom_pt": 700, "body_height_ratio": ratio}',
    '    return {"page": 1, "body_bottom_pt": 700, "next_page_start": start, "large_blank_bands": [band]}',
    'draft = summarize_image_gaps([page(0.31, {"inline_picture_count": 1})], 0.25)',
    'assert draft["review_pages"] == [1] and draft["noncompliant_pages"] == []',
    'assert {s["code"] for s in draft["image_blank_advisories"][0]["suggestions"]} == {"expand_explanation", "condense_text", "optional_resize"}',
    'opening = summarize_image_gaps([page(0.45, {"starts_new_section": True})], 0.25)',
    'assert opening["action_pages"] == [] and opening["image_blank_advisories"][0]["status"] == "expected"',
    'strict = summarize_image_gaps([page(0.31, {})], 0.25, 0.3)',
    'assert strict["noncompliant_pages"] == [1]',
    'equal = summarize_image_gaps([page(0.3, {})], 0.25, 0.3)',
    'assert equal["noncompliant_pages"] == []',
    'under = summarize_image_gaps([page(0.10, {})], 0.25)',
    'assert not under["image_blank_advisories"]',
  ].join('\n')], {
    cwd: fileURLToPath(new URL('../', import.meta.url)),
    env: { ...process.env, PYTHONDONTWRITEBYTECODE: '1' },
  });
});
