const el = (id) => document.getElementById(id);
const node = (tag, className, text) => {
  const result = document.createElement(tag);
  if (className) result.className = className;
  if (text !== undefined) result.textContent = text;
  return result;
};
const fields = {
  font_name: '中文字体', font_name_latin: '西文字体', font_size: '字号', bold: '加粗',
  alignment: '对齐方式', line_spacing: '行距', space_before: '段前间距', space_after: '段后间距',
  first_line_indent: '首行缩进', outer_border_pt: '表格上下边线', header_border_pt: '表头分隔线',
  column_widths_cm: '表格列宽', repeat_header: '重复表头', allow_row_split: '允许跨页断行',
  width_cm: '图片宽度', height_cm: '图片高度', wrap: '图片环绕',
  source: '待核对的校规',
  figure_blank: '图片下方留白',
};
const labels = {
  abstract_heading: '中文摘要标题', abstract_body: '中文摘要正文', abstract_en_heading: '英文摘要标题',
  abstract_en_body: '英文摘要正文', body: '正文', heading_1: '一级标题', heading_2: '二级标题',
  heading_3: '三级标题', toc_heading: '目录标题', toc_level_1: '一级目录', toc_other: '下级目录',
  figure_caption: '图题', table_caption: '表题', table_note: '表注', table_cell: '表格单元格',
  table: '表格', image: '图片', references_heading: '参考文献', appendix_heading: '附录',
  acknowledgments_heading: '致谢', manual: '校规原文',
};
const aligns = { left: '左对齐', right: '右对齐', center: '居中', justify: '两端对齐' };
const wraps = { inline: '嵌入型', square: '四周型', top_and_bottom: '上下型',
  behind_text: '衬于文字下方', in_front_of_text: '浮于文字上方' };
const pt = new Set(['font_size', 'space_before', 'space_after', 'outer_border_pt', 'header_border_pt']);
const groups = {
  typography: '字体字号',
  paragraph: '段落格式',
  table: '表格',
  figure: '图片与图题',
};
const typography = new Set(['font_name', 'font_name_latin', 'font_size', 'bold']);
const tableRoles = new Set(['table', 'table_cell', 'table_caption', 'table_note']);
const state = {
  job: null, issues: [], active: null, filter: 'all', group: null, choosing: false, selected: new Set(),
  version: 'before', page: 1, revision: null, busy: false, files: {},
};
function format(value, field) {
  if (value == null) return '未解析';
  if (Array.isArray(value)) return value.map((v) => format(v, field)).join('、');
  if (typeof value === 'object') {
    if (value.mode === 'exact') return '固定 ' + value.value + ' 磅';
    if (value.mode === 'minimum') return '最小 ' + value.value + ' 磅';
    if (value.mode === 'multiple') return value.value + ' 倍';
  }
  if (typeof value === 'boolean') return value ? '是' : '否';
  if (pt.has(field)) return value + ' 磅';
  if (['column_widths_cm', 'width_cm', 'height_cm'].includes(field)) return value + ' 厘米';
  if (field === 'first_line_indent') return value === 'hanging' ? '悬挂缩进' : value + ' 字符';
  return (field === 'wrap' ? wraps[value] : aligns[value]) ?? String(value);
}
function notify(message) {
  el('announcer').textContent = message;
}
function error(message) {
  el('app-error').hidden = !message;
  el('app-error').textContent = message || '';
}
function busy(value) {
  state.busy = value;
  el('run-check').disabled = value;
  el('load-demo').disabled = value;
  el('issue-list').setAttribute('aria-busy', String(value));
  syncSelection();
}
function syncSelection() {
  const supported = state.issues.filter((issue) => issue.repairable);
  const hasWord = state.job?.preview.kind === 'word';
  const refreshFields = hasWord && el('refresh-fields').checked;
  el('repair-choice').disabled = state.busy || (!supported.length && !hasWord);
  el('selection-tools').hidden = !state.choosing;
  el('repair-choice').textContent = state.choosing ? '完成选择' : '选择修订';
  el('select-all').disabled = !supported.length;
  el('fields-option').hidden = !hasWord;
  el('apply-repair').disabled = state.busy || (!state.selected.size && !refreshFields);
  el('apply-repair').textContent = !state.selected.size && refreshFields ? '更新字段' : '试改 ' + state.selected.size + ' 项';
  el('select-all').checked = supported.length > 0 && state.selected.size === supported.length;
  el('select-all').indeterminate = state.selected.size > 0 && !el('select-all').checked;
}
const blankStates = { notice: '参考', review: '建议复核', expected: '可能为正常分页', noncompliant: '超过校规上限' };
const blankContexts = { prose: '下一页是正文', figure: '下一页以图片开始', table: '下一页是表格',
  section_start: '下一页为章节或分节起页', end_of_document: '末页', within_page: '页内留白' };

function layoutItems(job) {
  return (job.preview.image_whitespace?.image_blank_advisories || []).map((gap, index) => {
    const measured = gap.height_cm + ' 厘米，约占版心 ' + (gap.body_height_ratio * 100).toFixed(1) + '%';
    const scope = blankContexts[gap.context] || '图片附近';
    return { id: 'blank-' + index, field: 'figure_blank', role: 'layout', status: 'layout',
      page: gap.page, text: measured, label: blankStates[gap.status],
      source: { text: scope + '。' + measured + '。\n' + gap.suggestions.map((option, n) =>
        (n + 1) + '. ' + option.text).join('\n') } };
  });
}
async function request(url, data) {
  const response = await fetch(url, data ? {
    method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(data),
  } : {});
  const value = await response.json();
  if (!response.ok) throw new Error(value.error || '本地检测失败。');
  return value;
}
async function loadReport(loader) {
  if (state.busy) return;
  busy(true);
  error('');
  notify('正在检查论文');
  if (!state.job) el('issue-list').replaceChildren(node('p','empty-state','正在读取文档…'));
  try {
    const job = await loader();
    state.job = job;
    const findings = [...job.report.findings].sort((a, b) =>
      (a.paragraph ?? Infinity) - (b.paragraph ?? Infinity) || a.id - b.id);
    const layout = layoutItems(job);
    state.issues = [...findings, ...layout, ...job.report.manual_review.map((source, i) => ({
      field: 'source', role: 'manual', id: 'manual-' + i, status: 'review', source, text: source.text,
    }))];
    state.filter = 'all';
    state.group = null;
    state.active = state.issues[0] || null;
    state.page = state.active?.page ?? 1;
    state.selected = new Set();
    state.choosing = false;
    state.version = 'before';
    state.revision = null;
    el('refresh-fields').checked = false;
    el('context').textContent = job.demo ? '演示样例' : '检查结果';
    el('document-name').textContent = job.paperName.replace(/\.docx$/i, '');
    el('policy-caption').textContent = job.policyName;
    el('count-mismatch').textContent = state.issues.filter((issue) => issue.status === 'mismatch').length;
    el('count-review').textContent = state.issues.filter((issue) => issue.status === 'review').length;
    el('filters').querySelector('[data-filter=layout]').hidden = !layout.length;
    el('export-report').disabled = false;
    renderBreakdown();
    renderIssues();
    renderPreview();
    renderEvidence();
    notify('检查完成');
  } catch (failure) {
    error(failure.message);
    if (!state.job) el('issue-list').replaceChildren(node('p','empty-state','请导入文件，或重新加载演示。'));
  } finally {
    busy(false);
  }
}
function useFile(key, file) {
  if (!file) return;
  const allowed = key === 'paper' ? /\.docx$/i : /\.(docx|json)$/i;
  if (!allowed.test(file.name)) {
    error(key === 'paper' ? '论文请选择 .docx 文件。' : '校规请选择 DOCX 模板或规则 JSON。');
    return;
  }
  state.files[key] = file;
  el(key + '-name').textContent = file.name;
  error('');
}
function encoded(file) {
  return new Promise((resolve, reject) => {
    const reader = new FileReader();
    reader.onload = () => resolve({ name: file.name, data: reader.result.split(',')[1] });
    reader.onerror = () => reject(new Error('无法读取 ' + file.name));
    reader.readAsDataURL(file);
  });
}
function issueGroup(issue) {
  if (issue.page) return '第 ' + issue.page + ' 页';
  if (issue.role === 'manual') return '人工复核';
  return labels[issue.role] || '其他格式';
}
function location(issue) {
  if (issue.role === 'layout') return '第 ' + issue.page + ' 页';
  if (issue.image) return '图片 ' + issue.image + ' · 第 ' + issue.paragraph + ' 段';
  if (issue.paragraph) return '第 ' + issue.paragraph + ' 段';
  if (issue.table) return '表 ' + issue.table;
  return '校规说明';
}
function breakdownGroup(issue) {
  if (tableRoles.has(issue.role)) return 'table';
  if (issue.role === 'figure_caption' || issue.role === 'image') return 'figure';
  return typography.has(issue.field) ? 'typography' : 'paragraph';
}

function renderBreakdown() {
  el('breakdown').hidden = false;
  const counts = Object.fromEntries(Object.keys(groups).map((key) => [key, 0]));
  const mismatches = state.issues.filter((issue) => issue.status === 'mismatch');
  for (const issue of mismatches) counts[breakdownGroup(issue)]++;
  const peak = Math.max(...Object.values(counts));
  const leaders = Object.keys(groups).filter((key) => counts[key] === peak).map((key) => groups[key]);
  const review = state.issues.filter((issue) => issue.status === 'review').length;
  const layout = state.issues.filter((issue) => issue.status === 'layout').length;
  const main = peak ? '最多的是' + leaders.join('和') +
    '（' + (leaders.length > 1 ? '各 ' : '') + peak + ' 项）' : '未检出明确格式差异';
  el('breakdown-note').textContent = main +
    (review ? '，另有 ' + review + ' 项待复核' : '') +
    (layout ? '，' + layout + ' 条图片留白提示' : '') + '。';
  const cards = [];
  const objects = state.job.report.objects;
  for (const [key, label] of Object.entries(groups)) {
    const card = node('button','breakdown-card');
    card.type = 'button';
    card.disabled = counts[key] === 0;
    card.setAttribute('aria-pressed', String(state.group === key));
    card.append(node('span','breakdown-label',label));
    const count = node('span','','');
    count.append(node('strong','breakdown-number',counts[key]), document.createTextNode(' 项差异'));
    card.append(count);
    const hint = key === 'table' && objects ? '识别到 ' + objects.tables + ' 张表'
      : key === 'figure' && objects ? '识别到 ' + objects.images + ' 张图'
        : key === 'typography' ? '字体、字号和加粗' : '对齐、行距、间距与缩进';
    card.append(node('span','',hint));
    card.addEventListener('click', () => {
      const selected = state.group === key ? null : key;
      state.group = selected;
      state.filter = selected ? 'mismatch' : 'all';
      renderBreakdown();
      renderIssues();
      el('issue-list').scrollTop = 0;
      el('breakdown-items').querySelectorAll('button')[cards.indexOf(card)]?.focus();
    });
    cards.push(card);
  }
  el('breakdown-items').replaceChildren(...cards);
}
function renderIssues() {
  if (!state.job) return;
  const list = el('issue-list');
  const rememberedScroll = list.scrollTop;
  const content = document.createDocumentFragment();
  const matches = state.issues.filter((issue) =>
    (state.filter === 'all' || issue.status === state.filter) &&
    (!state.group || breakdownGroup(issue) === state.group));
  for (const button of el('filters').querySelectorAll('button')) {
    button.classList.toggle('active', button.dataset.filter === state.filter);
    button.setAttribute('aria-pressed', String(button.dataset.filter === state.filter));
  }
  let group;
  for (const issue of matches) {
    const nextGroup = issueGroup(issue);
    if (group !== nextGroup) {
      group = nextGroup;
      content.append(node('h3','issue-group',group));
    }
    const line = node('div','issue-line');
    if (state.choosing && issue.repairable) {
      const checkbox = node('input');
      checkbox.type = 'checkbox';
      checkbox.checked = state.selected.has(issue.id);
      checkbox.setAttribute('aria-label', '选择修订 ' + fields[issue.field] + '，' + location(issue));
      checkbox.addEventListener('change', () => {
        if (checkbox.checked) state.selected.add(issue.id);
        else state.selected.delete(issue.id);
        syncSelection();
      });
      line.append(checkbox);
    }
    const card = node('button','issue-card');
    card.type = 'button';
    card.dataset.id = issue.id;
    card.setAttribute('aria-current', String(state.active?.id === issue.id));
    const title = node('span','title',fields[issue.field] || issue.field);
    title.append(node('span','chip' + (issue.status === 'review' || issue.status === 'layout' ? ' review' : ''),
      issue.label || (issue.status === 'review' ? '待复核' : '差异')));
    const info = node('small','',location(issue) + (issue.text ? ' · ' + issue.text : ''));
    card.append(title,info);
    if (issue.field !== 'source' && issue.role !== 'layout') {
      const values = node('span','values',format(issue.actual,issue.field));
      values.append(node('span','','→'),node('strong','',format(issue.expected,issue.field)));
      card.append(values);
    }
    card.addEventListener('click', () => {
      for (const current of list.querySelectorAll('[aria-current=true]')) current.setAttribute('aria-current','false');
      card.setAttribute('aria-current','true');
      state.active = issue;
      if (state.version !== 'before') state.version = 'before';
      if (issue.page) state.page = issue.page;
      renderPreview(true);
      renderEvidence();
    });
    line.append(card);
    content.append(line);
  }
  if (!matches.length) content.append(node('p','empty-state',
    state.filter === 'all' ? '当前校规检查没有发现问题。' : '没有此类问题。'));
  list.replaceChildren(content);
  list.scrollTop = rememberedScroll;
}
function renderPreview(jump = false) {
  if (!state.job) return;
  const view = state.version === 'after' && state.revision ? state.revision.preview : state.job.preview;
  const preview = el('document-preview');
  const oldScroll = preview.scrollTop;
  const paragraph = state.active?.paragraph;
  const useParagraph = view.kind === 'word' && paragraph && !view.positions[paragraph];
  const canPage = view.kind === 'word' && !useParagraph;
  el('page-controls').hidden = !canPage;
  el('version-controls').hidden = !state.revision;
  for (const button of el('version-controls').querySelectorAll('button')) {
    button.classList.toggle('active', button.dataset.version === state.version);
    button.setAttribute('aria-pressed', String(button.dataset.version === state.version));
  }
  el('preview-mode').textContent = canPage ? 'Word 实际分页'
    : useParagraph ? '此项按段落定位' : '结构预览 · 点击问题定位段落';
  if (state.revision && state.version === 'after') {
    const outstanding = state.revision.report.findings.filter((i) => i.status === 'mismatch').length;
    el('preview-mode').textContent += ' · ' + state.revision.applied + ' 项修订通过复检，剩余 ' + outstanding + ' 项差异';
    if (state.revision.layout_changes?.length) el('preview-mode').textContent += ' · 已消除新增空白页';
    if (state.revision.refreshed_fields) el('preview-mode').textContent += ' · 已更新 ' + state.revision.refreshed_fields + ' 个 Word 字段';
    if (state.revision.field_note) el('preview-mode').textContent += ' · ' + state.revision.field_note;
  }
  if (canPage) {
    if (jump && view.positions[paragraph]) state.page = view.positions[paragraph];
    state.page = Math.max(1, Math.min(view.pages, state.page));
    el('prev-page').disabled = state.page <= 1;
    el('next-page').disabled = state.page >= view.pages;
    el('page-count').textContent = state.page + ' / ' + view.pages;
    const page = node('img','word-page');
    page.alt = 'Word 渲染的第 ' + state.page + ' 页';
    page.src = '/api/jobs/' + state.job.id + '/page/' + state.version + '/' + state.page
      + (state.version === 'after' ? '?id=' + state.revision.id : '');
    if (preview.firstElementChild?.getAttribute('src') !== page.getAttribute('src')) {
      preview.replaceChildren(page);
      preview.scrollTop = 0;
    }
  } else {
    const sheet = node('article','sheet');
    const abstract = view.paragraphs.find((p) => p.index === 1);
    sheet.append(node('h3','',abstract?.text || state.job.paperName.replace(/\.docx$/i,'')));
    for (const item of view.paragraphs) {
      if (item.index === abstract?.index) continue;
      const p = node('p','paragraph' + (item.heading ? ' heading' : '') +
        (item.index === paragraph ? ' marked' : ''),item.text);
      p.dataset.paragraph = item.index;
      sheet.append(p);
    }
    preview.replaceChildren(sheet);
    preview.scrollTop = jump ? Math.max(0,(sheet.querySelector('.marked')?.offsetTop || sheet.offsetTop)
      - preview.offsetTop - 24) : oldScroll;
  }
}
function renderEvidence() {
  const issue = state.active;
  el('evidence').hidden = !issue;
  if (issue) {
    const layout = issue.role === 'layout';
    el('evidence-heading').textContent = layout ? '可选处理建议' : '要求依据';
    el('evidence-location').textContent = issue.page && !layout ? '第 ' + issue.page + ' 页 · ' + location(issue) : location(issue);
    el('evidence-text').classList.toggle('layout-recommendations', layout);
    el('evidence-text').textContent = issue.source?.text || '此记录没有附带模板原文。';
  }
}

for (const type of ['paper','policy']) {
  el(type).addEventListener('change', (event) => useFile(type,event.target.files[0]));
  const zone = el(type + '-zone');
  zone.addEventListener('dragover',(event) => { event.preventDefault(); zone.classList.add('dragging'); });
  zone.addEventListener('dragleave',() => zone.classList.remove('dragging'));
  zone.addEventListener('drop',(event) => {
    event.preventDefault();
    zone.classList.remove('dragging');
    useFile(type,event.dataTransfer.files[0]);
  });
}
el('check-form').addEventListener('submit',(event) => {
  event.preventDefault();
  if (!state.files.paper || !state.files.policy) return error('请先选择论文和校规文件。');
  if (state.files.paper.size + state.files.policy.size > 32*1024*1024) return error('文件总大小不能超过 32 MB。');
  loadReport(async () => {
    const [paper,policy] = await Promise.all([encoded(state.files.paper),encoded(state.files.policy)]);
    return request('/api/check',{ paper,policy,
      blankReview: el('blank-review').value ? el('blank-review').valueAsNumber : null,
      schoolBlankLimit: el('school-blank-limit').value ? el('school-blank-limit').valueAsNumber : null });
  });
});
el('load-demo').addEventListener('click',() => loadReport(() => request('/api/demo')));
el('filters').addEventListener('click',(event) => {
  const { filter } = event.target.dataset;
  if (filter) {
    state.filter = filter;
    state.group = null;
    if (state.job) renderBreakdown();
    renderIssues();
    el('issue-list').scrollTop = 0;
  }
});
el('export-report').addEventListener('click',() => {
  const { report,paperName,policyName } = state.job;
  const blob = new Blob([JSON.stringify({ ...report, document:paperName, template:policyName,
    image_whitespace:state.job.preview.image_whitespace },null,2)],{type:'application/json'});
  const url = URL.createObjectURL(blob);
  const link = node('a');
  link.href = url;
  link.download = paperName.replace(/\.docx$/i,'') + '-校规报告.json';
  link.click();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
});
el('repair-choice').addEventListener('click',() => {
  state.choosing = !state.choosing;
  syncSelection();
  renderIssues();
});
el('select-all').addEventListener('change',(event) => {
  state.selected = new Set(event.target.checked ? state.issues.filter((i) => i.repairable).map((i) => i.id) : []);
  syncSelection();
  renderIssues();
});
el('refresh-fields').addEventListener('change',syncSelection);
el('apply-repair').addEventListener('click',async () => {
  busy(true);
  error('');
  try {
    const result = await request('/api/jobs/' + state.job.id + '/repair',{
      ids:[...state.selected], refreshFields:el('refresh-fields').checked,
    });
    state.revision = { ...result, id:Date.now() };
    state.version = 'after';
    el('download-revision').href = '/api/jobs/' + state.job.id + '/download';
    renderPreview(true);
    notify('修订预览通过复检');
  } catch (failure) {
    error(failure.message);
  } finally {
    busy(false);
  }
});
el('version-controls').addEventListener('click',(event) => {
  const { version } = event.target.dataset;
  if (version) {
    state.version = version;
    renderPreview(true);
  }
});
el('prev-page').addEventListener('click',() => { state.page--; renderPreview(); });
el('next-page').addEventListener('click',() => { state.page++; renderPreview(); });
loadReport(() => request('/api/demo'));
