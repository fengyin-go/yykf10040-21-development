"""回归检查：所有模块的动作接口在新增 image_ids 参数后仍可正常分派，不抛 TypeError。"""
from __future__ import annotations

import sys

sys.path.insert(0, "/workspace/backend")

from app.services import SERVICES

for key, service in SERVICES.items():
    rows = service.list_entries(page=1, size=1)[0]
    if not rows:
        print(f"[SKIP] {key} 无数据")
        continue
    entry_id = rows[0]["id"]
    # 用一个一定存在于动作表的动作（提交确认），带空 image_ids 走完整分派。
    action = "提交确认" if "提交确认" in service.ACTION_RULES else next(iter(service.ACTION_RULES))
    entry, message = service.run_action(entry_id, action, image_ids=[])
    assert entry is not None, f"{key} 动作失败：{message}"
    print(f"[OK] {key:14s} #{entry_id} {action} -> {entry['status']}")
print("全部模块动作分派正常")
