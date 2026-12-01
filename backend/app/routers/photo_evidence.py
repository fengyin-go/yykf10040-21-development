"""整改影像凭据接口。

- 工序附近检索：监理从工序（区段 + 返工轮次）入口检索前图/后图，
  每条影像带可用性分类，新办复核只能选「可供新办」的影像；
- 整改图组凭据查询：旧签认重开时调出签认当时实际采用的图像快照，
  撤下、清理或同名顶替都不会改变凭据内容。
"""
from __future__ import annotations

from typing import Any

from fastapi import APIRouter, HTTPException, Query

from app.services import service_for
from app.services.photo_log import (
    AFTER_PHOTO,
    AVAILABLE,
    BEFORE_PHOTO,
    PhotoLogService,
)

router = APIRouter(prefix="/api", tags=["整改影像凭据"])


@router.get("/photo_evidence/nearby")
def search_nearby(
    section: str = Query(..., description="施工区段，如 B3"),
    round: int = Query(..., alias="round", description="返工轮次，如 2"),
    process: str | None = Query(default=None, description="关联工序名称，模糊匹配"),
    photo_type: str | None = Query(default=None, alias="type", description="前图/后图"),
) -> dict[str, Any]:
    """按准确区段和返工轮次检索工序附近的前后图。"""
    photo_service: PhotoLogService = service_for("photo_log")  # type: ignore[assignment]
    photos = photo_service.search_nearby(
        section=section.strip(),
        round_no=round,
        process=(process or "").strip() or None,
        photo_type=(photo_type or "").strip() or None,
    )
    before = [photo for photo in photos if photo.get("影像类型") == BEFORE_PHOTO]
    after = [photo for photo in photos if photo.get("影像类型") == AFTER_PHOTO]
    selectable = [photo for photo in photos if photo.get("影像可用性") == AVAILABLE]
    return {
        "section": section,
        "round": round,
        "process": process,
        "items": photos,
        "前图": before,
        "后图": after,
        "可供新办": selectable,
        "可组成本轮凭据": len([p for p in before if p.get("影像可用性") == AVAILABLE]) > 0
        and len([p for p in after if p.get("影像可用性") == AVAILABLE]) > 0,
    }


@router.get("/rectify/{entry_id}/credential")
def get_credential(entry_id: int) -> dict[str, Any]:
    """调出整改签认当时实际采用的整改图组凭据（不可变快照）。"""
    rectify_service = service_for("rectify")
    entry = rectify_service.get_entry(entry_id)
    if entry is None:
        raise HTTPException(status_code=404, detail=f"整改记录 {entry_id} 不存在或已归档")
    credential = rectify_service.credential_for(entry_id)
    if credential is None:
        raise HTTPException(status_code=404, detail=f"整改记录 {entry_id} 尚未形成整改图组凭据")
    return {
        "rectify_id": entry_id,
        "整改事项": entry.get("整改事项"),
        "所用前图": entry.get("所用前图"),
        "所用后图": entry.get("所用后图"),
        "credential": credential,
    }
