"""
运行测试套件

支持 unittest 和 pytest 两种方式
"""
import subprocess
import sys
from pathlib import Path


def run_with_pytest():
    """使用 pytest 运行测试（推荐）"""
    try:
        import pytest

        print("使用 pytest 运行测试...")
        result = pytest.main([
            "tests/",
            "-v",
            "--cov=src/backend",
            "--cov-report=term-missing",
            "--cov-report=html",
        ])
        return result
    except ImportError:
        print("❌ pytest 未安装")
        print("💡 安装: pip install pytest pytest-asyncio pytest-cov")
        return None


def run_with_unittest():
    """使用 unittest 运行测试"""
    import unittest

    print("使用 unittest 运行测试...")
    loader = unittest.TestLoader()
    suite = loader.discover("tests", pattern="test_*.py")
    runner = unittest.TextTestRunner(verbosity=2)
    result = runner.run(suite)
    return 0 if result.wasSuccessful() else 1


def main():
    print("=" * 70)
    print("DeepResearch 测试套件")
    print("=" * 70)
    print()

    # 优先使用 pytest
    result = run_with_pytest()

    # 如果 pytest 不可用，使用 unittest
    if result is None:
        print()
        print("回退到 unittest...")
        result = run_with_unittest()

    return result


if __name__ == "__main__":
    sys.exit(main())
