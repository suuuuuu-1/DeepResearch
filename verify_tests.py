"""
验证测试文件结构和导入
"""
import sys
from pathlib import Path

# 测试文件列表
test_files = [
    "tests/conftest.py",
    "tests/test_plan_node.py",
    "tests/test_research_node.py",
    "tests/test_reflect_node.py",
    "tests/test_write_node.py",
    "tests/test_verify_node.py",
    "tests/test_graph.py",
    "tests/test_research_agent.py",
    "tests/README.md",
]

print("检查测试文件...")
missing_files = []
for test_file in test_files:
    path = Path(test_file)
    if path.exists():
        print(f"✓ {test_file}")
    else:
        print(f"✗ {test_file} (不存在)")
        missing_files.append(test_file)

print(f"\n总结: {len(test_files) - len(missing_files)}/{len(test_files)} 文件存在")

if missing_files:
    print("\n缺失文件:")
    for f in missing_files:
        print(f"  - {f}")
    sys.exit(1)

print("\n✅ 所有测试文件已创建")

# 检查测试数量
print("\n统计测试数量...")
import re

total_tests = 0
for test_file in test_files:
    if not test_file.endswith(".py"):
        continue
    try:
        content = Path(test_file).read_text(encoding="utf-8")
        # 统计 async def test_ 和 def test_
        test_count = len(re.findall(r"(async )?def test_\w+", content))
        if test_count > 0:
            print(f"  {Path(test_file).name}: {test_count} 个测试")
            total_tests += test_count
    except Exception as e:
        print(f"  {test_file}: 读取失败 ({e})")

print(f"\n✅ 总共 {total_tests} 个测试用例")
