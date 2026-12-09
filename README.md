<div align="center">

<h1>🎓 cnlint</h1>
<p><strong>毕业论文 Word 格式检测与修订</strong></p>
<p>逐章核对学校模板，按 Word 实际分页找出图下留白，预览修订效果。</p>

[![CI](https://github.com/Pi112138/cnlint/actions/workflows/ci.yml/badge.svg)](https://github.com/Pi112138/cnlint/actions/workflows/ci.yml)
![Node.js 18+](https://img.shields.io/badge/Node.js-18%2B-43853d)
![Python 3.9+](https://img.shields.io/badge/Python-3.9%2B-3776ab)
[![MIT License](https://img.shields.io/badge/License-MIT-52627a)](LICENSE)

[快速开始](#quick-start) · [修订效果](#results) · [按模板校验](#template-check) · [修复图片页留白](#page-repair) · [18 份测试样例](examples/docx/毕业论文综合回归/README.md)

</div>

<a id="results"></a>

## 📄 修订前后，论文有什么变化？

下表选自 18 份可下载的 Word 回归样例。段落格式按随附的测试模板核对，图片页按 Windows 桌面版 Word 实际分页，留白阈值设为版心高度的 25%。

| 样例 | 原稿 | 修订后 |
| --- | --- | --- |
| 01 · 综合格式 | 10 个段落共 20 处差异，涉及字体、字号、加粗、对齐、缩进、行距及段前后间距 | 模板复检 **0 处差异**，全文 **3 页 → 2 页** |
| 10 · 图后正文另起一页 | 图下仍有空间，后续正文却启用了段前分页 | 正文回流，**2 页 → 1 页** |
| 14 · 三组图片挤页 | 第三组图文被推到第 2 页，第 1 页出现留白告警 | 三图等比缩至 **92%**，三组图文排在第 1 页，留白告警消除。第 2 页仍只有少量正文 |
| 16 · 图与题注分离 | 图在第 1 页，题注因段前分页落在第 2 页 | 解除题注的段前分页，图与题注同页，**2 页 → 1 页** |

![上排展示综合稿第 2 页修订前后，下排展示三组图片在第 1 页的排布变化](examples/docx/毕业论文综合回归/修订效果.png)

**同样是图下留白，处理方式取决于成因。** 在 06 号样例中，下一页是要求另起一页的章标题，工具保留分页并报告留白。11 号的手动分页符、12 号的题注大间距和连续空段也触发告警，目前需要人工调整。

**复检后仍需核对的细节**包括目录页码、段内混排和文献引用。01 号通过模板复检后，手工目录里的错误页码 `99` 和一句话后半段异常的 `19` 磅字号仍在。15 号还收录了正文引用缺少对应条目、参考文献编号重复两种情况。全部原稿、预期现象和复测命令见[逐份样例清单](examples/docx/毕业论文综合回归/README.md)。

<details>
<summary>另一个实测案例：17 页作品介绍文档的图片留白修订</summary>

一份 17 页的 Word 文档在第 13 页留下了 **6.86 厘米**空白。下一张图需要和题注同页，剩余空间装不下整组。`cnlint` 调用 Word 试排，将相邻三张图等比例缩至原尺寸的 90%，再逐页复查。

| 检查项 | 原稿 | 修订稿 |
| --- | --- | --- |
| 第 13 页 | 2 张图，页尾留白占版心高度 **27.56%** | 3 张图，各自与题注同页 |
| 全文分页 | 17 页，1 页触发留白告警 | **16 页，0 页触发告警** |

</details>

## 🔎 一份论文能检查什么

| 任务 | 能读取或处理的内容 |
| --- | --- |
| 识别论文结构 | 中英文摘要、目录、正文、参考文献、标题、图题和表题，附段落位置和分章节格式汇总 |
| 查看图表格式 | 表格的网格列宽与边框，图片的尺寸和环绕方式 |
| 核对学校模板 | 按另一个 Word 文件或 JSON 规则检查标题和正文的字体、字号、加粗、对齐、行距、段前段后间距和首行缩进 |
| 检查实际分页 | 按 Word 渲染结果输出图片的页码、坐标和留白告警，可导出带标注的截图 |
| 修订并复查 | 预览段落格式或图片页留白的修复方案，应用后重新检查 |

<a id="quick-start"></a>

## 🚀 快速开始

### 本地网页工作台

```powershell
python -m pip install python-docx
npm run web
```

打开浏览器访问 `http://127.0.0.1:4177`。页面默认载入可操作的演示样例，也可以导入自己的论文 DOCX 和校规 DOCX 或 JSON。点击问题可查看对应段落和校规原文，支持导出 JSON。可以勾选字体、字号、加粗、首行缩进、对齐、行距和段前段后间距的修订，复检通过后下载独立的 Word 副本。字体和字号修订会定位到具体文字片段。

如果规则明确给出了表格线宽、各列宽度、重复表头、跨页断行或插图宽高，也可以按规则修订。浮动图片可在明确指定的环绕类型间切换。校规允许例外的表格列为待复核。

使用桌面版 Word 预览时，可勾选更新现有的 Word 自动目录页码和本地交叉引用。工作台也会复核样式调整是否产生空白页，遇到可明确定位的独立分页符时尝试调整，并用 Word 重新分页验证。

Windows 安装桌面 Word、`pywin32` 和 `pymupdf` 后，导入论文时可查看 Word 实际分页。其他环境可使用按段落定位的结构预览。服务只监听本机地址。

从仓库目录运行下列命令。需要 Node.js 18+、Python 3.9+ 和 `python-docx`。

```powershell
python -m pip install python-docx
node .\bin\cnlint.js docx ".\examples\docx\毕业论文综合回归\01-综合混合错误原稿.docx" --structure
```

如果使用的是虚拟环境，可将 `CNLINT_PYTHON` 指向该环境的 Python。结构识别和模板校验可以直接读取 Word 文件。**实际分页、截图和留白修复需要 Windows 桌面版 Microsoft Word**，以及以下依赖。

```powershell
python -m pip install pymupdf pywin32
```

## 🧭 没有模板，先看结构与分页

```powershell
node .\bin\cnlint.js docx ".\论文.docx" --structure
node .\bin\cnlint.js docx ".\论文.docx" --page-layout --screenshots ".\不合格页"
```

`--structure` 输出 JSON，按章节列出标题、正文、目录条目、图表题注和表格单元格的格式，并列出未识别到的主要章节。段落编号从 1 起算，包含空段落与表格单元格。表格网格列宽和图片尺寸以厘米为单位。

`--page-layout` 按 Word 实际分页，测量图片或紧邻题注下方横跨正文版心的连续留白。报告同时显示厘米数和版心占比。默认低于 15% 不提示，15% 到 25% 之间给出参考，达到 25% 建议复核。章首强制起页、分节和末页可产生自然留白。只有提供学校明确要求的 `--max-image-blank` 后，超过校规上限才标为不合格。`--blank-threshold 0.30` 将复核阈值设为 30%。网页版可在「图片留白设置」填写这两个值。

报告会根据下一页内容建议调整分页、让相关正文回流、补充有依据的图文说明、精简重复段落或等比试调图片。扩写和精简由作者决定。截图内部文字由人工复核。

<a id="template-check"></a>

## 📐 按学校模板校验格式

模板里的文字说明可直接作为校规来源。用下列命令提取文字规则，再生成论文检查报告。两个命令均输出 JSON。

```powershell
node .\bin\cnlint.js docx ".\学校模板.docx" --extract-requirements
node .\bin\cnlint.js docx ".\论文.docx" --requirements ".\学校模板.docx"
```

也可将提取结果保存为 UTF-8 JSON，再传给 `--requirements`。该模式读取正文与文本框中的明确要求，按摘要、目录、各级标题、正文、图表题注和表格单元格检查可判定的属性。报告给出段落或表格位置、期望值、实际值和模板原文。固定 20 磅行距按固定值校验。三线表的线宽可核对，模板允许例外的情况会列为待复核。其余识别到的说明保留在 `manual_review` 中，未匹配到论文内容的规则范围列在 `unmatched_rule_roles`。

### 从样式示例推断格式

```powershell
# 检测段落格式
node .\bin\cnlint.js docx ".\论文.docx" --spec ".\学校模板.docx"

# 预览将修改的格式
node .\bin\cnlint.js docx ".\论文.docx" --spec ".\学校模板.docx" --fix --dry-run

# 应用格式修订，先生成 .bak.docx 备份，再复查
node .\bin\cnlint.js docx ".\论文.docx" --spec ".\学校模板.docx" --fix
```

如果学校给的是书面要求，可以把**支持的标题和正文规则**录入 [JSON 示例](examples/docx/rules.example.json)，用 `--rules` 代替 `--spec`。[仓库中的 Word 样例](examples/README.md) 提供了可直接验证的模板和待修订文档。

<a id="page-repair"></a>

## 🖼️ 试排并修复图片页留白

```powershell
node .\bin\cnlint.js docx ".\论文.docx" --page-layout --fix --dry-run
node .\bin\cnlint.js docx ".\论文.docx" --page-layout --fix --dry-run --allow-image-resize
node .\bin\cnlint.js docx ".\论文.docx" --page-layout --fix --output ".\论文修订稿.docx"
```

工具可尝试解除普通正文的段前分页。显式加上 `--allow-image-resize` 后，才会试着等比例缩小相邻的嵌入式图片组，并验证图与题注同页。Word 重新分页验证成功后，工具将修订稿写入新文件。省略 `--output` 时，默认输出 `论文.layout-fixed.docx`。

论文结构识别根据常见标题、编号和 Word 字段判断。表格边框、列宽及图片环绕目前用于报告。浮动图环绕、表格跨页和分节符需要结合学校要求人工处理。

<details>
<summary><strong>命令行退出码</strong></summary>

| 退出码 | 含义 |
| --- | --- |
| 0 | 检查通过、修订后通过，或成功生成结构报告 |
| 1 | 检出未修复的问题，或预览发现原稿有问题 |
| 2 | 参数、文件读取或运行错误 |
| 3 | 缺少可用的 Python 或 `python-docx` |

</details>

---

[Word 样例](examples/README.md) · [更新日志](CHANGELOG.md) · [MIT 许可证](LICENSE)
