"""
简单的语法检查和导入验证（不运行实际测试）
"""
import ast
import sys
from pathlib import Path


def check_syntax(file_path: Path) -> tuple[bool, str]:
    """检查 Python 文件语法"""
    try:
        code = file_path.read_text(encoding="utf-8")
        ast.parse(code)
        return True, "OK"
    except SyntaxError as e:
        return False, f"SyntaxError at line {e.lineno}: {e.msg}"
    except Exception as e:
        return False, str(e)


def main():
    test_files = [
        "tests/conftest.py",
        "tests/test_plan_node.py",
        "tests/test_research_node.py",
        "tests/test_reflect_node.py",
        "tests/test_write_node.py",
        "tests/test_verify_node.py",
        "tests/test_graph.py",
    ]

    print("检查测试文件语法...")
    print("=" * 60)

    all_ok = True
    for test_file in test_files:
        path = Path(test_file)
        if not path.exists():
            print(f"✗ {test_file} - 文件不存在")
            all_ok = False
            continue

        ok, msg = check_syntax(path)
        status = "✓" if ok else "✗"
        print(f"{status} {test_file:40s} {msg}")
        if not ok:
            all_ok = False

    print("=" * 60)

    if all_ok:
        print("\n✅ 所有测试文件语法正确")
        print("\n💡 要运行实际测试，请先安装依赖：")
        print("   pip install -r requirements.txt")
        print("   pytest")
        return 0
    else:
        print("\n❌ 部分文件有语法错误")
        return 1


if __name__ == "__main__":
    sys.exit(main())
