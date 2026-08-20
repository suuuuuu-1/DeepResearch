# 测试文档

## 测试结构

```
tests/
├── conftest.py              # 测试配置和工具
├── test_plan_node.py        # 测试规划节点
├── test_research_node.py    # 测试研究节点
├── test_reflect_node.py     # 测试审计节点
├── test_write_node.py       # 测试写作节点
├── test_verify_node.py      # 测试验证节点
├── test_graph.py            # 测试工作流图
├── test_research_agent.py   # 测试研究 Agent
└── ...
```

## 运行测试

### 使用 pytest（推荐）

```bash
# 安装测试依赖
pip install -r requirements.txt

# 运行所有测试
pytest

# 运行特定文件
pytest tests/test_plan_node.py

# 运行特定测试
pytest tests/test_plan_node.py::TestPlanNode::test_plan_generates_specialist_tasks

# 显示详细输出
pytest -v

# 生成覆盖率报告
pytest --cov=src/backend --cov-report=html
```

### 使用 unittest

```bash
# 运行所有测试
python run_tests.py

# 运行特定文件
python -m unittest tests.test_plan_node

# 运行特定测试类
python -m unittest tests.test_plan_node.TestPlanNode

# 运行特定测试方法
python -m unittest tests.test_plan_node.TestPlanNode.test_plan_generates_specialist_tasks
```

## 测试覆盖

### 节点层测试

| 节点 | 测试文件 | 覆盖内容 |
|------|---------|---------|
| plan | test_plan_node.py | 规划生成、名称规范化、专家限制 |
| research | test_research_node.py | 并行执行、来源去重、错误处理 |
| reflect | test_reflect_node.py | 证据验证、域名检测、修复触发 |
| write | test_write_node.py | 草稿生成、来源格式化、Prompt选择 |
| verify | test_verify_node.py | 报告验证、官方主张防护 |

### 工作流测试

| 测试 | 文件 | 覆盖内容 |
|------|------|---------|
| 图结构 | test_graph.py | 节点完整性、边连接、条件路由 |
| 条件逻辑 | test_graph.py | should_continue 函数的所有分支 |

### Agent 层测试

| 测试 | 文件 | 覆盖内容 |
|------|------|---------|
| 工具会话 | test_research_agent.py | 搜索、提取、预算管理 |

## Mock 工具

### conftest.py 提供的工具

```python
# Mock 提供者
MockSearchProvider()    # Mock 搜索 API
MockExtractProvider()   # Mock 提取 API

# 工厂函数
create_mock_source()    # 创建 Mock 来源
create_mock_state()     # 创建 Mock State
```

### 使用示例

```python
from tests.conftest import create_mock_state, create_mock_source

# 创建测试状态
state = create_mock_state(
    user_query="Test question?",
    search_results=[
        create_mock_source(
            source_id="S1",
            title="Test Source",
            url="https://example.com",
        )
    ],
)
```

## 测试策略

### 单元测试
- 每个节点函数独立测试
- Mock 外部依赖（LLM、API）
- 测试边界条件和错误处理

### 集成测试
- test_multi_agent.py：端到端工作流
- test_eval_harness.py：Eval 框架

### 测试原则
1. **隔离性**：每个测试独立运行
2. **确定性**：Mock 外部调用，结果可预测
3. **速度**：单元测试快速执行
4. **覆盖率**：核心逻辑 >80%

## CI/CD

### GitHub Actions 示例

```yaml
name: Tests

on: [push, pull_request]

jobs:
  test:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v3
      - uses: actions/setup-python@v4
        with:
          python-version: '3.11'
      - run: pip install -r requirements.txt
      - run: pytest --cov=src/backend --cov-report=xml
      - uses: codecov/codecov-action@v3
```

## 添加新测试

### 1. 创建测试文件

```python
# tests/test_new_feature.py
import unittest
from src.backend.nodes.new_feature import new_function

class TestNewFeature(unittest.TestCase):
    def test_basic_functionality(self):
        result = new_function("input")
        self.assertEqual(result, "expected")
```

### 2. 运行测试

```bash
pytest tests/test_new_feature.py
```

### 3. 检查覆盖率

```bash
pytest --cov=src/backend/nodes/new_feature
```

## 调试测试

### 使用 pdb

```bash
pytest --pdb  # 失败时进入调试器
```

### 使用 print

```bash
pytest -s  # 显示 print 输出
```

### 只运行失败的测试

```bash
pytest --lf  # last failed
```

## 常见问题

### Q: 测试运行很慢？
A: 使用 `-n auto` 并行运行（需要 pytest-xdist）

### Q: 如何跳过某些测试？
A: 使用 `@pytest.mark.skip` 或 `-m "not slow"`

### Q: 如何测试异步函数？
A: 使用 `unittest.IsolatedAsyncioTestCase` 或 pytest-asyncio

## 测试报告

运行测试后会生成：

- 终端输出：测试结果摘要
- htmlcov/：HTML 覆盖率报告
- .coverage：覆盖率数据文件

查看覆盖率报告：

```bash
open htmlcov/index.html  # macOS
start htmlcov/index.html  # Windows
```
