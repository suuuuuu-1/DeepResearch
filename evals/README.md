# DeepResearch Eval Harness

这套评测用于比较当前单Agent流程与后续Agent/Multi-Agent版本。它不把“像一篇好文章”当作唯一目标，而是检查研究过程、证据链、任务约束、相对质量和工程成本。

## 评测口径

### 1. 结构门禁

以下检查只显示通过或失败，不计入研究质量总分：

- 报告是否生成
- 来源数量是否处于用例要求范围
- 是否存在引用
- 引用ID是否全部有效
- 最终来源利用率
- 来源是否都包含正文证据
- 反思轮次是否超过上限

内部保留旧版结构分值用于机器兼容，但人工报告不会把“结构完整”展示为“质量100分”。

### 2. 可审计质量指标

使用 `--judge` 后，裁判先按六个维度各打0～5分，再加权为原始100分：

- 正确性：25%
- 任务覆盖：20%
- 证据支撑：25%
- 来源质量：10%
- 时间严谨性：10%
- 分析深度：10%

最终展示的是“审计后质量分”，不是直接采用裁判原始分。系统同时计算一项可审计指标分：Rubric覆盖25%、关键主张支持35%、可信来源20%、指定域名覆盖10%、时间问题10%，并按“裁判原始分60%＋可审计指标40%”融合。

若裁判结论与其明细矛盾，还会触发硬性封顶：

- 存在不支持或无法验证的关键主张时，正确性最多3分、证据支撑最多2分
- Rubric单项低分会限制任务完整性
- 可信来源不足或缺失指定官方域名会限制来源质量
- 存在明确时间问题时，时间严谨性最多3分

审计后分取“融合分”和“封顶后的六维分”中较低者，避免裁判一边列出缺陷、一边仍给满分。

逐用例报告还会输出：

- Rubric逐项得分与覆盖率
- 5～10项关键事实主张的引用核验
- 充分支持、部分支持、不支持、无法验证的主张数量
- 每个来源的一手、权威、二手或低质量分级
- 指定官方域名覆盖率
- 具体时间问题与关键缺陷

这些指标仍由LLM协助判定，必须通过同页保存的完整报告和正文证据进行人工抽查。

### 3. 核心评测与Smoke

`cases.jsonl` 中的用例分为：

- `smoke`：验证基本链路，结果不进入核心胜率。
- `core`：包含时间边界、冲突信息、数字条件、官方来源和安全限制等更有区分度的任务。

总体报告以核心用例平均质量为主，不使用简单题抬高核心结果。

### 4. 匿名A/B胜负

绝对分容易出现高分拥挤。比较版本时，应以匿名A/B结果为主要质量指标。裁判看不到版本身份，并从六个维度比较回答A和B。

默认会交换A/B位置再判一次：

- 两次结论一致，记录基线胜、候选胜或平局。
- 两次结论不一致，视为位置敏感，最终按平局处理。

核心报告展示候选版本的决胜局胜率；Smoke不进入该胜率。

### 5. 时间与成本

每个用例记录：

- 总耗时
- 模型调用次数
- 搜索查询次数
- 输入、输出和总Token
- 可选估算成本

Token和成本只统计被测DeepResearch工作流，不包含Eval裁判自身消耗。第三方接口未返回Token时相应字段可能为0。

## 运行基线

先运行Smoke验证链路：

```powershell
.\venv\Scripts\python.exe -m evals.run `
  --label baseline-smoke `
  --case langgraph-positioning `
  --judge `
  --output evals/results/baseline-smoke.json
```

运行完整基线：

```powershell
.\venv\Scripts\python.exe -m evals.run `
  --label single-agent-baseline `
  --judge `
  --input-cost-per-million 0 `
  --output-cost-per-million 0 `
  --output evals/results/single-agent-baseline.json
```

价格参数应替换成实际供应商价格；不传时只记录Token，不估算美元成本。
如只想运行核心用例，可以增加 `--suite core`；正式基线和候选版本必须使用相同筛选条件。

每完成一道用例就立即写入：

```text
evals/results/
├── single-agent-baseline.json
├── single-agent-baseline.md
└── single-agent-baseline-cases/
    ├── agi-current-stage.md
    └── ...
```

- JSON供程序读取。
- 总览Markdown用于定位异常。
- 每道用例的Markdown包含完整回答、过程轨迹、评分明细、来源和正文证据。
- 中途停止时，已经完成的用例仍然保留。

## 运行候选版本

完成Agent或Multi-Agent改动后，使用完全相同的用例和预算运行：

```powershell
.\venv\Scripts\python.exe -m evals.run `
  --label multi-agent-v1 `
  --judge `
  --output evals/results/multi-agent-v1.json
```

## 数值与工程指标对比

```powershell
.\venv\Scripts\python.exe -m evals.compare `
  evals/results/single-agent-baseline.json `
  evals/results/multi-agent-v1.json `
  --output evals/results/single-vs-multi.md
```

## 匿名双向A/B比较

```powershell
.\venv\Scripts\python.exe -m evals.pairwise `
  evals/results/single-agent-baseline.json `
  evals/results/multi-agent-v1.json `
  --output evals/results/single-vs-multi-pairwise.json
```

默认每题调用裁判两次以消除A/B位置偏差。调试时可以用 `--single-pass` 降低成本，但正式结论不建议使用单次判断。

## 比较纪律

- 基线和候选必须使用相同的 `cases.jsonl`；工具会记录并校验文件SHA256。
- 两次运行应固定被测模型、裁判模型、搜索和Token预算。
- 在线搜索会波动，重要实验应在接近的时间段运行，必要时重复运行。
- 正式实验应在干净工作区运行；结果会记录Git提交、dirty状态和工作区指纹。
- 先看核心用例匿名胜率，再看可审计错误和覆盖率，最后结合时间、Token和成本决定是否升级。
- LLM裁判不是真值。正式结论至少人工抽查低分、胜负关键题和10%～20%的其他用例。
- `evals/results/` 已加入 `.gitignore`，评测产物默认只保存在本地。
