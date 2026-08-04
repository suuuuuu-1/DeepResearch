from datetime import datetime


def current_date_iso() -> str:
    """返回服务运行环境中的本地日期。"""
    return datetime.now().astimezone().date().isoformat()
