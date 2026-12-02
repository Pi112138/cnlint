# 毕业论文格式检测示例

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
