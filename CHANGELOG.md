# 更新日志

本项目的所有重要变更都会记录在此文件中。

格式参考 [Keep a Changelog](https://keepachangelog.com/zh-CN/1.1.0/)，
版本号遵循 [语义化版本](https://semver.org/lang/zh-CN/)。

## [0.1.0] - 2026-11-19

首个公开版本。

### 新增

- **Markdown 检查**：5 条规则
  - `space-between-cn-en`：中英文/数字之间缺空格
  - `no-duplicate-punctuation`：重复标点（`，，`、`？？`）
  - `quotes`：中文正文误用半角双引号
  - `fullwidth-punct-in-latin`：英文语境误用全角标点
  - `spelling`：常见错别字
- **错别字词典**：413 条（2 字词 173、3 字 5、4 字成语 235），含误报白名单
- **自动修复**：`--fix` 修复无歧义问题，`--dry-run` 预览
- **检查与修复分离**：报告分「已修复」与「仍需人工处理」两块
- **Markdown 结构感知**：识别标题、列表、引用、表格、加粗、分隔线，跳过语法标记只查正文
- **防误报保护**：围栏代码块、行内代码、URL、链接目标均不参与检查
- **二进制文件保护**：自动识别并跳过 `.docx`/`.xlsx`/`.pdf` 等二进制文件
- **Word 格式检查**：`cnlint docx` 子命令
  - 7 类格式：中文字体、字号、加粗、对齐、行距、段前后间距、首行缩进
  - 按标题级别分别规定
  - 支持用另一份 Word 或 JSON 作为格式标准
  - `--fix` 自动修正，自动备份并复检
  - 正文多基准匹配，封面/落款不被误判
- **大模型语义审校**（可选）：`--semantic` 排除专有名词等误报
  - 兼容任意 OpenAI 兼容接口（DeepSeek / 通义千问 / 智谱 / Ollama）
  - 结果缓存避免重复计费
  - 缺少密钥或接口异常时自动降级
- **配置文件**：`.cnlintrc.json` 自定义规则级别与忽略路径
- **命令行选项**：`--ext`、`--staged`、`--fix`、`--dry-run`、`--semantic`、`--quiet`、`--config`

### 工程质量

- 142 个自动化测试，覆盖规则、修复、词典、结构感知、语义审校、Word 检查
- GitHub Actions CI，覆盖 Node 18/20/22 × Ubuntu/Windows 共 6 个任务
- 零第三方运行时依赖（Node 侧）
- 发布工作流：打 tag 自动发布 npm 并创建 Release