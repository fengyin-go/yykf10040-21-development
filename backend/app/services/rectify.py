"""整改记录领域服务。

整改确认前检查关联工序是否已验收；确认时必须凭「整改图组凭据」签认：
只有与整改记录同一施工区段、同一返工轮次，且当前仍生效（已确认、未撤下）
的一张前图和一张后图才能组成凭据，单张或邻区影像均不受理。

签认后把所用图号回写到整改记录，并保存签认当时的图像快照。此后即使影像
被撤下、清理或被同名新图顶替，旧签认仍能调出当时实际看到的照片；重复提交
旧签认幂等返回原图组，不改图。
"""
from __future__ import annotations

from typing import Any

from app.services.base import BaseModuleService
from app.services.photo_log import AFTER_PHOTO, BEFORE_PHOTO, EFFECTIVE_STATUS
from app.store import store


class RectifyService(BaseModuleService):
    MODULE = "rectify"
    ENTITY = "整改记录"
    OPERATION_TERM = "确认整改"
    LIST_FIELDS = [
        "整改事项", "施工区段", "返工轮次", "责任班组", "整改期限",
        "所用前图", "所用后图", "复核结果", "登记编号", "负责人", "附注",
    ]
    REQUIRED_FIELDS = ["整改事项", "施工区段", "返工轮次", "责任班组", "整改期限"]
    STATUS_ORDER = ["草稿", "待确认", "已确认", "已撤回"]
    ACTION_RULES = {"确认整改": "已确认", "提交确认": "待确认", "撤回记录": "已撤回"}
    NEGATIVE_ACTIONS = ["撤回记录"]

    def _create_entry(self, values: dict[str, Any]) -> tuple[dict[str, Any] | None, list[str]]:
        round_value = values.get("返工轮次")
        if round_value not in (None, ""):
            try:
                values["返工轮次"] = int(round_value)
            except (TypeError, ValueError):
                return None, ["返工轮次"]
        return super()._create_entry(values)

    def list_entries(self, **kwargs: Any) -> tuple[list[dict[str, Any]], int]:
        filters = kwargs.get("filters") or {}
        exact_fields = {"施工区段", "返工轮次", "所用前图", "所用后图"}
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
        return rows[start:start + size], total

    def linked_inspections(self, rectify_item: str) -> list[dict[str, Any]]:
        """查找与该整改事项关联的已验收工序。"""
        return [
            row for row in store.rows("inspection")
            if rectify_item in str(row.get("工序名称", ""))
        ]

    def credential_for(self, entry_id: int) -> dict[str, Any] | None:
        """返回签认当时保存的整改图组凭据（含图像快照）。"""
        entry = store.find(self.MODULE, entry_id)
        if entry is None:
            return None
        credential = entry.get("整改图组凭据")
        return credential if isinstance(credential, dict) else None

    def _snapshot_image(self, photo: dict[str, Any]) -> dict[str, Any]:
        """固化签认当时实际看到的图像内容，防止后续撤下/同名顶替污染旧证据。"""
        return {
            "id": photo.get("id"),
            "图号": photo.get("图号"),
            "影像类型": photo.get("影像类型"),
            "施工区段": photo.get("施工区段"),
            "返工轮次": photo.get("返工轮次"),
            "关联工序": photo.get("关联工序"),
            "拍摄日期": photo.get("拍摄日期"),
            "拍摄部位": photo.get("拍摄部位"),
            "存储位置": photo.get("存储位置"),
            "签认时状态": photo.get("status"),
        }

    def _build_credential(
        self, entry: dict[str, Any], image_ids: list[int],
    ) -> tuple[dict[str, Any] | None, str]:
        if not image_ids or len(image_ids) != 2:
            return None, "整改图组凭据必须由本轮一张前图和一张后图组成，单张不能签认"
        unique_ids = list(dict.fromkeys(int(value) for value in image_ids))
        if len(unique_ids) != 2:
            return None, "整改图组凭据必须包含两张不同的影像"

        section = str(entry.get("施工区段", ""))
        round_no = entry.get("返工轮次")
        photos = [store.find("photo_log", photo_id) for photo_id in unique_ids]
        if any(photo is None for photo in photos):
            return None, "所选影像不存在或已被清理，无法组成本轮凭据"

        problems: list[str] = []
        for photo in photos:
            label = f"{photo.get('影像类型', '影像')} {photo.get('图号', photo.get('id'))}"
            if str(photo.get("施工区段", "")) != section:
                problems.append(f"{label} 属于区段 {photo.get('施工区段')}，与本区段 {section} 不符（邻区影像不能组成本轮凭据）")
            if photo.get("返工轮次") != round_no:
                problems.append(f"{label} 属于第 {photo.get('返工轮次')} 轮返工，与本轮第 {round_no} 轮不符")
            if photo.get("status") != EFFECTIVE_STATUS:
                problems.append(f"{label} 当前状态为「{photo.get('status')}」，已撤下或未生效的影像不能用于新复核")

        types = sorted(str(photo.get("影像类型", "")) for photo in photos)
        if types != sorted([BEFORE_PHOTO, AFTER_PHOTO]):
            problems.append("整改图组凭据必须是一张前图加一张后图，同类影像不能组成本轮凭据")
        if problems:
            return None, "；".join(problems)

        before = next(photo for photo in photos if photo.get("影像类型") == BEFORE_PHOTO)
        after = next(photo for photo in photos if photo.get("影像类型") == AFTER_PHOTO)
        credential = {
            "施工区段": section,
            "返工轮次": round_no,
            "整改事项": entry.get("整改事项"),
            "前图": self._snapshot_image(before),
            "后图": self._snapshot_image(after),
            "images": [self._snapshot_image(before), self._snapshot_image(after)],
        }
        return credential, ""

    def _run_action(
        self, entry_id: int, action: str, image_ids: list[int] | None = None,
    ) -> tuple[dict[str, Any] | None, str]:
        entry = store.find(self.MODULE, entry_id)
        if entry is None:
            return None, f"{self.ENTITY} {entry_id} 不存在或已归档"
        target = self.ACTION_RULES.get(action)
        if target is None:
            return None, f"动作「{action}」不属于{self.MODULE}可执行范围"

        if target == "已确认":
            # 幂等：已签认的记录重复提交，原样返回当时的图组凭据，不改图。
            existing = entry.get("整改图组凭据")
            if entry.get("status") == "已确认" and isinstance(existing, dict):
                return entry, (
                    f"整改记录已签认，重复提交仍返回原图组："
                    f"前图 {existing['前图']['图号']}、后图 {existing['后图']['图号']}"
                )

            linked = self.linked_inspections(str(entry.get("整改事项", "")))
            if not linked:
                return None, f"未找到「{entry.get('整改事项')}」关联的工序验收记录，无法确认"
            if not any(r.get("status") == "已确认" for r in linked):
                return None, f"关联工序「{entry.get('整改事项')}」尚未验收，先完成工序验收"

            credential, error = self._build_credential(entry, image_ids or [])
            if credential is None:
                return None, f"整改图组凭据不成立：{error}"

            entry["整改图组凭据"] = credential
            # 回写所用图号，现场影像据此区分留证与可清理照片。
            entry["所用前图"] = credential["前图"]["图号"]
            entry["所用后图"] = credential["后图"]["图号"]

        entry["status"] = target
        entry["pending"] = target not in ("已确认", self.STATUS_ORDER[-1])
        entry["abnormal"] = action in self.NEGATIVE_ACTIONS
        return entry, (
            f"{self.ENTITY}已{action}，图组凭据：前图 {entry.get('所用前图')}、后图 {entry.get('所用后图')}"
            if target == "已确认" and image_ids
            else f"{self.ENTITY}已{action}"
        )
