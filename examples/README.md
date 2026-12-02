# 示例

本目录包含可以直接运行的演示材料。

## Markdown 示例

`markdown/demo.md` 是一份**故意写错**的文档，涵盖 cnlint 能发现的全部问题类型。

```bash
# 1. 查看会检出哪些问题（不修改文件）
node ./bin/cnlint.js examples/markdown/demo.md

# 2. 预览修复方案（不写入）
node ./bin/cnlint.js examples/markdown/demo.md --fix --dry-run

# 3. 实际修复
node ./bin/cnlint.js examples/markdown/demo.md --fix
```

预期结果：

- 检出 12 个问题：中英文缺空格、重复标点、半角引号、错别字、英文全角标点
- 其中 7 处可自动修复，其余 5 处（错别字、英文全角标点）需人工确认
- 代码块与行内代码内的文字**完全不受影响**

恢复示例到初始状态：

```bash
git checkout examples/markdown/demo.md
```

## Word 示例

`docx/` 目录包含两份 Word 文档：

| 文件 | 作用 |
|---|---|
| `sample-格式要求.docx` | 格式完全正确的基准文档 |
| `sample-待检测.docx` | 故意做错若干处的待检测文档 |

使用前需安装 Python 依赖：

```bash
pip install python-docx
```

```bash
# 1. 检查格式
node ./bin/cnlint.js docx examples/docx/sample-待检测.docx \
  --spec examples/docx/sample-格式要求.docx

# 2. 预览修复
node ./bin/cnlint.js docx examples/docx/sample-待检测.docx \
  --spec examples/docx/sample-格式要求.docx --fix --dry-run

# 3. 实际修复（自动备份为 .bak.docx）
node ./bin/cnlint.js docx examples/docx/sample-待检测.docx \
  --spec examples/docx/sample-格式要求.docx --fix
```

预期结果：检出 4 处格式不符（字号、字体、首行缩进），修复后复检全部通过。

### 用 JSON 定义格式要求

不想准备基准文档时，可以用 `docx/rules.example.json` 直接写规则：

```bash
node ./bin/cnlint.js docx examples/docx/sample-待检测.docx \
  --rules examples/docx/rules.example.json
```

JSON 中的 `headings` 键表示标题级别：`0` 为一级标题，`1` 为二级标题，依此类推。

### 重新生成样例文档

```bash
python examples/docx/make_samples.py
```

## 配置示例

仓库根目录的 `.cnlintrc.example.json` 展示了配置文件的写法：

```json
{
  "rules": {
    "space-between-cn-en": "error",
    "no-duplicate-punctuation": "warn",
    "quotes": "error",
    "fullwidth-punct-in-latin": "warn",
    "spelling": "warn"
  },
  "ignore": ["node_modules/**", "CHANGELOG.md"]
}
```

复制为 `.cnlintrc.json` 即可生效。规则级别可选 `error`、`warn`、`off`。