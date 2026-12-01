"""现场影像领域服务。

影像除通用状态外，还按图号、施工区段、返工轮次、影像类型（前图/后图）和
关联工序归档，供监理从工序附近检索整改前后图。

影像可用性三分类：
- 可供新办：状态为「已确认」且未撤下，可被新复核凭据选用；
- 撤下且留证：已被整改凭据采用后撤下，永久留证，不能再用于新复核；
- 撤下可清理：从未被任何凭据采用的撤下影像，可由影像人员清理删除。
"""
from __future__ import annotations

from typing import Any

from app.services.base import BaseModuleService
from app.store import store

# 影像可用性分类
AVAILABLE = "可供新办"
WITHDRAWN_KEPT = "撤下且留证"
WITHDRAWN_CLEANABLE = "撤下可清理"
NOT_EFFECTIVE = "未生效"

WITHDRAWN_STATUSES = ("已撤下留证", "已撤下待清理", "已撤回")
EFFECTIVE_STATUS = "已确认"

BEFORE_PHOTO = "前图"
AFTER_PHOTO = "后图"


class PhotoLogService(BaseModuleService):
    MODULE = "photo_log"
    ENTITY = "现场影像"
    OPERATION_TERM = "确认影像"
    ACTION_HOLD = None
    LIST_FIELDS = [
        "拍摄日期", "施工区段", "返工轮次", "图号", "影像类型", "关联工序",
        "拍摄部位", "影像描述", "存储位置", "登记编号", "负责人", "附注",
    ]
    REQUIRED_FIELDS = [
        "拍摄日期", "施工区段", "返工轮次", "图号", "影像类型", "关联工序",
    ]
    STATUS_ORDER = ["草稿", "待确认", "已确认", "已撤下留证", "已撤下待清理"]
    ACTION_RULES = {
        "确认影像": "已确认",
        "提交确认": "待确认",
        "撤下影像": "__withdraw__",
        "清理影像": "__cleanup__",
        "撤回记录": "已撤下待清理",
    }
    NEGATIVE_ACTIONS = ["撤下影像", "清理影像", "撤回记录"]

    # ---- 基础写入：轮次统一成整数，便于精确匹配 ----
    def _create_entry(self, values: dict[str, Any]) -> tuple[dict[str, Any] | None, list[str]]:
        round_value = values.get("返工轮次")
        if round_value not in (None, ""):
            try:
                values["返工轮次"] = int(round_value)
            except (TypeError, ValueError):
                return None, ["返工轮次"]
        return super()._create_entry(values)

    # ---- 凭据引用：整改凭据快照里采用过的影像 id ----
    @staticmethod
    def referenced_photo_ids() -> set[int]:
        ids: set[int] = set()
        for row in store.rows("rectify"):
            credential = row.get("整改图组凭据")
            if not isinstance(credential, dict):
                continue
            for image in credential.get("images", []):
                if image.get("id") is not None:
                    ids.add(int(image["id"]))
        return ids

    @classmethod
    def availability(cls, photo: dict[str, Any]) -> str:
        status = photo.get("status")
        if status == "已撤下待清理":
            return WITHDRAWN_CLEANABLE
        if status == "已撤下留证":
            return WITHDRAWN_KEPT
        if status == "已撤回":
            # 旧数据兜底：被凭据引用过则留证，否则可清理
            return (
                WITHDRAWN_KEPT
                if int(photo.get("id", -1)) in cls.referenced_photo_ids()
                else WITHDRAWN_CLEANABLE
            )
        if status == EFFECTIVE_STATUS:
            return AVAILABLE
        return NOT_EFFECTIVE

    @classmethod
    def decorate(cls, photo: dict[str, Any]) -> dict[str, Any]:
        """给影像记录附加可用性分类，供列表与检索接口共用。"""
        availability = cls.availability(photo)
        photo["影像可用性"] = availability
        photo["可供新办"] = availability == AVAILABLE
        return photo

    def list_entries(self, **kwargs: Any) -> tuple[list[dict[str, Any]], int]:
        filters = kwargs.get("filters") or {}
        # 区段、轮次、图号等定位字段必须精确匹配，避免 B3 命中 B30 这类邻区串号。
        exact_fields = {"施工区段", "返工轮次", "图号", "影像类型", "关联工序"}
        rows = list(store.rows(self.MODULE))
        for field, expected in filters.items():
            if field not in self.LIST_FIELDS:
                continue
            if field in exact_fields:
                rows = [row for row in rows if str(row.get(field, "")) == str(expected)]
            else:
                rows = [
                    row for row in rows
                    if str(expected).casefold() in str(row.get(field, "")).casefold()
                ]
        keyword = kwargs.get("keyword")
        if keyword and self.LIST_FIELDS:
            field = self.LIST_FIELDS[0]
            rows = [
                row for row in rows
                if keyword.casefold() in str(row.get(field, "")).casefold()
            ]
        status = kwargs.get("status")
        if status:
            rows = [row for row in rows if row.get("status") == status]
        page = kwargs.get("page", 1)
        size = kwargs.get("size", 20)
        total = len(rows)
        start = (page - 1) * size
        page_rows = rows[start:start + size]
        for row in page_rows:
            self.decorate(row)
        return page_rows, total

    # ---- 工序附近检索：按区段 + 返工轮次精确过滤，工序/类型可选 ----
    def search_nearby(
        self,
        *,
        section: str | None = None,
        round_no: int | None = None,
        process: str | None = None,
        photo_type: str | None = None,
    ) -> list[dict[str, Any]]:
        rows = list(store.rows(self.MODULE))
        if section:
            rows = [row for row in rows if str(row.get("施工区段", "")) == section]
        if round_no is not None:
            rows = [row for row in rows if row.get("返工轮次") == round_no]
        if process:
            rows = [
                row for row in rows
                if process.casefold() in str(row.get("关联工序", "")).casefold()
            ]
        if photo_type:
            rows = [row for row in rows if str(row.get("影像类型", "")) == photo_type]
        rows.sort(
            key=lambda row: (
                str(row.get("施工区段", "")),
                int(row.get("返工轮次", 0) or 0),
                str(row.get("影像类型", "")),
                int(row.get("id", 0)),
            )
        )
        return [self.decorate(dict(row)) for row in rows]

    def run_action(
        self,
        entry_id: int,
        action: str,
        image_ids: list[int] | None = None,
    ) -> tuple[dict[str, Any] | None, str]:
        with store.edit(self.MODULE):
            entry, message = self._run_action(entry_id, action, image_ids=image_ids)
            # 清理成功时记录已物理删除，用删除回执区分于业务校验失败。
            if entry is None and action == "清理影像" and "已清理删除" in message:
                return {"id": entry_id, "已清理": True}, message
            return entry, message

    # ---- 撤下 / 清理动作 ----
    def _run_action(
        self, entry_id: int, action: str, image_ids: list[int] | None = None,
    ) -> tuple[dict[str, Any] | None, str]:
        entry = store.find(self.MODULE, entry_id)
        if entry is None:
            return None, f"{self.ENTITY} {entry_id} 不存在或已归档"
        target = self.ACTION_RULES.get(action)
        if target is None:
            return None, f"动作「{action}」不属于{self.MODULE}可执行范围"

        if target == "__withdraw__":
            if entry.get("status") in WITHDRAWN_STATUSES:
                return None, f"影像 {entry.get('图号')} 已撤下，不能重复撤下"
            referenced = int(entry_id) in self.referenced_photo_ids()
            entry["status"] = "已撤下留证" if referenced else "已撤下待清理"
            entry["pending"] = False
            entry["abnormal"] = True
            message = (
                f"影像 {entry.get('图号')} 已撤下并留证（已被整改签认采用，不可清理）"
                if referenced
                else f"影像 {entry.get('图号')} 已撤下，待影像人员清理"
            )
            return self.decorate(entry), message

        if target == "__cleanup__":
            if entry.get("status") != "已撤下待清理":
                if entry.get("status") == "已撤下留证":
                    return None, (
                        f"影像 {entry.get('图号')} 是整改签认留证影像，"
                        "不能清理，须保留原始凭据"
                    )
                return None, f"影像 {entry.get('图号')} 不在撤下待清理状态，无法清理"
            if int(entry_id) in self.referenced_photo_ids():
                entry["status"] = "已撤下留证"
                entry["abnormal"] = True
                return None, (
                    f"影像 {entry.get('图号')} 已被整改签认采用，"
                    "已转留证保护，不能清理"
                )
            rows = store.rows(self.MODULE)
            rows[:] = [row for row in rows if int(row.get("id", -1)) != int(entry_id)]
            return None, f"撤下影像 {entry.get('图号')} 已清理删除"

        entry["status"] = target
        entry["pending"] = target not in ("已确认", *WITHDRAWN_STATUSES)
        entry["abnormal"] = action in self.NEGATIVE_ACTIONS
        return self.decorate(entry), f"{self.ENTITY}已{action}"
