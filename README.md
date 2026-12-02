# cnlint · 毕业论文 Word 格式检测与修订

用 `cnlint` 查看毕业论文的各章节和图表格式，按学校模板检查排版，再用 Word 试排图片页留白的修复方案。输入文件为 `.docx`。

| 任务 | 能读取或处理的内容 |
| --- | --- |
| 识别论文结构 | 中英文摘要、目录、正文、参考文献、标题、图题和表题，附段落位置和分章节格式汇总 |
| 查看图表格式 | 表格的网格列宽与边框，图片的尺寸和环绕方式 |
| 核对学校模板 | 按另一个 Word 文件或 JSON 规则检查标题和正文的字体、字号、加粗、对齐、行距、段前段后间距和首行缩进 |
| 检查实际分页 | 按 Word 渲染结果输出图片的页码、坐标和留白告警，可导出带标注的截图 |
| 修订并复查 | 预览段落格式或图片页留白的修复方案，应用后重新检查 |

## 环境与启动

从仓库目录运行下列命令。需要 Node.js 18+、Python 3.9+ 和 `python-docx`。

```powershell
python -m pip install python-docx
node .\bin\cnlint.js --help
```

如果使用的是虚拟环境，可将 `CNLINT_PYTHON` 指向该环境的 Python。结构识别和模板校验可以直接读取 Word 文件。**实际分页、截图和留白修复需要 Windows 桌面版 Microsoft Word**，以及以下依赖。

```powershell
python -m pip install pymupdf pywin32
```

## 学校模板还没拿到时

```powershell
node .\bin\cnlint.js docx ".\论文.docx" --structure
node .\bin\cnlint.js docx ".\论文.docx" --page-layout --screenshots ".\不合格页"
```

`--structure` 输出 JSON，按章节列出标题、正文、目录条目、图表题注和表格单元格的格式，并列出未识别到的主要章节。段落编号从 1 起算，包含空段落与表格单元格。表格网格列宽和图片尺寸以厘米为单位。

`--page-layout` 在同一份报告加入 Word 实际页码和以页面左上角为原点的坐标，单位为磅。默认把图片或附近题注上下、连续横跨正文版心且达到版心高度 **25%** 的留白标为不合格。可用 `--blank-threshold 0.30` 把阈值改为 30%。页边距和图片侧边的空白不计入。告警贴近页尾时，报告还会显示下一页首段的图片、表格和分页约束。

## 拿到学校模板后

```powershell
# 检测段落格式
node .\bin\cnlint.js docx ".\论文.docx" --spec ".\学校模板.docx"

# 预览将修改的格式
node .\bin\cnlint.js docx ".\论文.docx" --spec ".\学校模板.docx" --fix --dry-run

# 应用格式修订，先生成 .bak.docx 备份，再复查
node .\bin\cnlint.js docx ".\论文.docx" --spec ".\学校模板.docx" --fix
```

如果学校给的是书面要求，可以把**支持的标题和正文规则**录入 [JSON 示例](examples/docx/rules.example.json)，用 `--rules` 代替 `--spec`。[仓库中的 Word 样例](examples/README.md) 提供了可直接验证的模板和待修订文档。

## 试排并修复图片页留白

```powershell
node .\bin\cnlint.js docx ".\论文.docx" --page-layout --fix --dry-run
node .\bin\cnlint.js docx ".\论文.docx" --page-layout --fix --output ".\论文修订稿.docx"
```

工具会按下一页开头的内容尝试解除普通正文的段前分页，或等比例缩小相邻的嵌入式图片组，保持图片和题注同页。Word 重新分页验证成功后，工具将修订稿写入新文件，原论文保留。省略 `--output` 时，默认输出 `论文.layout-fixed.docx`。

论文结构识别根据常见标题、编号和 Word 字段判断。表格边框、列宽及图片环绕目前用于报告。浮动图环绕、表格跨页和分节符需要结合学校要求人工处理。

## 退出状态

| 退出码 | 含义 |
| --- | --- |
| 0 | 检查通过、修订后通过，或成功生成结构报告 |
| 1 | 检出未修复的问题，或预览发现原稿有问题 |
| 2 | 参数、文件读取或运行错误 |
| 3 | 缺少可用的 Python 或 `python-docx` |

[MIT 许可证](LICENSE)
