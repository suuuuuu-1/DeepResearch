# DeepResearch

基于 LangGraph 的反思式深度研究智能体。输入一个问题，自动规划搜索策略、并行检索资料、多轮反思补充、最终生成 Markdown 研究报告。

## 界面预览

![DeepResearch 前端界面](output/playwright/readme/deepresearch-ui.png)

## 核心流程

```
用户输入
   ↓
Plan — 生成 3~5 条搜索查询
   ↓
Research — asyncio.gather 并行搜索（Tavily）
   ↓
Reflect — 评估信息是否充足，列出缺失角度
   ↓ 不足（≤3轮）        ↓ 充足或已达3轮
  Plan（补充查询）      Write — 生成报告
                          ↓
                       前端展示 + 下载
```

## 技术栈

| 层 | 技术 |
|---|---|
| LLM | Claude claude-opus-4-8 (Anthropic) |
| 工作流编排 | LangGraph (StateGraph) |
| 结构化输出 | Pydantic + `with_structured_output` |
| 网络搜索 | Tavily API |
| 后端接口 | FastAPI + SSE 流式推送 |
| 前端 | React + TypeScript + Vite |

## 目录结构

```
DeepResearch/
├── api.py                    # FastAPI 入口，SSE 流式接口
├── main.py                   # 命令行入口（调试用）
├── requirements.txt
├── .env                      # 不提交，见 .env.example
├── src/backend/
│   ├── graph.py              # LangGraph 工作流定义
│   ├── state.py              # TypedDict 状态定义
│   ├── schemas.py            # Pydantic 结构化输出模型
│   ├── config.py             # 配置集中管理
│   ├── prompts.py            # 所有 Prompt 集中管理
│   ├── nodes/
│   │   ├── planner.py        # 规划节点（生成查询）
│   │   ├── researcher.py     # 搜索节点（并行）
│   │   ├── reflect.py        # 反思节点（评估充分性）
│   │   └── writer.py         # 写作节点（生成报告）
│   └── tool/
│       └── search.py         # Tavily 搜索工具（含超时重试）
└── frontend/                 # Vite + React + TS 前端
    └── src/
        └── App.tsx
```

## 快速开始

### 1. 克隆并配置环境变量

```bash
git clone https://github.com/suuuuuu-1/DeepResearch.git
cd DeepResearch
cp .env.example .env
# 编辑 .env，填入你的 API Key
```

### 2. 启动后端

```bash
python -m venv venv
# Windows:
venv\Scripts\activate
# macOS/Linux:
source venv/bin/activate

pip install -r requirements.txt
uvicorn api:app --reload
# 后端运行在 http://localhost:8000
```

### 3. 启动前端

```bash
cd frontend
npm install
npm run dev
# 前端运行在 http://localhost:5173
```

打开 `http://localhost:5173`，输入问题，点击"开始研究"。

## 环境变量

```env
ANTHROPIC_API_KEY=sk-...
ANTHROPIC_BASE_URL=          # 可选，国内代理地址
TAVILY_API_KEY=tvly-...
```

## 主要设计决策

- **反思循环**：Reflect 节点使用 Pydantic 结构化输出，返回 `is_sufficient`、`missing_aspects`、`reason`，比 JSON 解析更可靠
- **跨轮累积**：多轮搜索结果合并去重（按 URL），不会覆盖上一轮
- **并行搜索**：`asyncio.gather` 同时发出所有查询，总耗时 ≈ 最慢那一条
- **超时重试**：单条查询最多 30 秒，失败自动重试一次，仍失败则跳过，其他查询不受影响
- **SSE 流式**：前端实时收到每个节点的进度，报告生成后立即渲染

## License

MIT
