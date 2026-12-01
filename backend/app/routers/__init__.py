"""业务路由汇总：所有模块共用一套资源路由，由领域服务完成分派。"""
from __future__ import annotations

from app.routers import photo_evidence, resource

# 凭据路由含固定路径，必须先于通配的资源路由注册，避免被 /api/{module} 抢匹配。
ROUTERS = [photo_evidence, resource]
