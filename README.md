# 施工作业日志台

施工员、监理和项目经理协同填报每日作业日志、核对工序验收、追踪材料进场与设备调度。

界面使用 Vue 3 + Vite + TypeScript，服务使用 FastAPI（Python）。
两边各自独立启动，前端 dev server 已关掉自动打开页面，启动后按终端打印的地址手工打开。

## 目录结构

```text
.
├── frontend/                 Vue 3 + Vite + TypeScript 前端
│   ├── src/views/WorkbenchView.vue|tsx  全部模块共享工作台
│   ├── src/views/PhotoEvidenceView.vue  整改图组凭据检索与签认入口
│   ├── src/data/modules.ts              业务模块配置
│   ├── src/api/              统一请求封装
│   └── vite.config.ts        dev server 配置（open: false）
├── backend/                  FastAPI（Python） 后端
│   ├── app/routers/resource.py  通用查询/导出/登记/动作接口
│   ├── app/routers/photo_evidence.py  工序附近检索与图组凭据接口
│   ├── app/services/<key>.py    每个模块独立领域逻辑
│   ├── app/services/base.py     共享服务骨架
│   └── app/store.py          内存数据仓库与示例数据
├── .gitignore
└── docker-compose.yml
```

## 启动

### 后端

```bash
cd backend
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
./run.sh
```

健康检查：`curl http://127.0.0.1:8000/api/health`

### 前端

```bash
cd frontend
npm ci
npm run dev
```

前端默认监听 `http://127.0.0.1:5173/`，dev server 不会自动打开浏览器，
需要自己访问。`/api` 由 vite 代理到后端 `http://127.0.0.1:8000`。

## 业务模块

| 模块 | 目录 | 业务对象 | 主要字段 |
| --- | --- | --- | --- |
| 作业日志 | `daily_log` | 日志 | 施工日期、施工部位、作业内容 |
| 材料进场 | `material_in` | 材料进场 | 材料名称、规格型号、进场数量 |
| 设备调度 | `equipment` | 设备 | 设备名称、设备型号、调度时间 |
| 工序验收 | `inspection` | 工序验收 | 工序名称、验收日期、验收结果 |
| 安全检查 | `safety` | 安全检查 | 检查日期、检查部位、隐患描述 |
| 班组登记 | `worker` | 班组 | 班组名称、值班日期、出勤人数 |
| 砼浇筑记录 | `concrete` | 砼浇筑 | 浇筑部位、浇筑方量、配合比编号 |
| 钢筋验收 | `rebar` | 钢筋验收 | 验收部位、规格等级、绑扎间距 |
| 模板拆除 | `formwork` | 模板拆除 | 拆除部位、浇筑日期、养护天数 |
| 检测报告 | `test_report` | 检测报告 | 报告编号、检测项目、检测结果 |
| 变更签证 | `change_order` | 变更签证 | 变更内容、变更原因、工程量增减 |
| 气象观测 | `weather_log` | 气象观测 | 观测时间、温度读数、风速等级 |
| 余料退场 | `material_out` | 余料退场 | 材料名称、退场数量、退场原因 |
| 节点计划 | `milestone` | 节点计划 | 节点名称、计划日期、实际日期 |
| 现场影像 | `photo_log` | 现场影像 | 拍摄日期、施工区段、返工轮次、图号、影像类型（前图/后图）、关联工序 |
| 分包管理 | `subcontractor` | 分包管理 | 分包单位、承包范围、进场日期 |
| 工器具领用 | `tooling` | 工器具 | 工具名称、规格型号、领用数量 |
| 止水节点 | `water_stop` | 止水节点 | 节点部位、止水材料、施工日期 |
| 整改记录 | `rectify` | 整改记录 | 整改事项、施工区段、返工轮次、所用前图、所用后图 |
| 竣工移交 | `completion` | 竣工移交 | 移交项目、移交日期、接收单位 |

## 整改图组凭据

监理不再只按日期、部位查文本，而是从「整改图组凭据」入口（`/photo_evidence`）
按**准确施工区段 + 返工轮次**检索工序附近的前图、后图：

- 列表接口的区段、轮次、图号等定位字段走**精确匹配**，`B3` 不会再命中 `B30`；
  影像类型、关联工序也可一并收窄。
- 影像按可用性分三类，列表与检索接口均回传 `影像可用性`：
  - `可供新办`：已确认且未撤下，可被新复核凭据选用；
  - `撤下且留证`：已被整改凭据采用后撤下，永久留证，不能再用于新复核、不能清理；
  - `撤下可清理`：从未被任何凭据采用的撤下影像，影像人员可执行「清理影像」删除。
- 整改签认（`确认整改`）必须携带 `image_ids`，且只能是与整改记录**同区段、同轮次、
  当前仍生效的一张前图加一张后图**；单张、同类两张、邻区或其他轮次影像一律拒绝。
- 签认后回写 `所用前图`/`所用后图` 图号，并在 `整改图组凭据` 中固化签认当时的图像快照
  （含影像行 id 与存储位置）。之后影像撤下、清理或同名重拍都不会顶替旧签认：
  - `GET /api/rectify/{id}/credential` 调出旧签认当时实际看到的照片；
  - 对已签认记录重复提交 `确认整改` 幂等返回原图组，不改图。
- 撤下动作（`撤下影像`）会依据影像是否被凭据采用，自动落到「已撤下留证」或
  「已撤下待清理」；只有后者能被「清理影像」物理删除。

凭据相关接口：

```text
GET  /api/photo_evidence/nearby?section=B3&round=2[&process=R5][&type=前图]
GET  /api/rectify/{entry_id}/credential
POST /api/rectify/{entry_id}/actions   body: {"action": "确认整改", "image_ids": [前图id, 后图id]}
POST /api/photo_log/{entry_id}/actions  body: {"action": "撤下影像" | "清理影像"}
```

### 内置验收场景（种子数据）

- B30 第 1 轮 P01/P02、B3 第 1 轮 P03/P04：邻区/邻轮影像，不能进 B3 第 2 轮凭据；
- B3 第 2 轮 P10（前图）、P12（后图）：R5 第二轮返工签认实际采用；
- B3 第 2 轮 P20：未关联任何签认即撤下，可直接清理；
- 整改记录 #5「R5 防水收口整改」（B3 / 第 2 轮）用于完整演练签认、撤下、同名重拍、
  清理与旧签认重开流程。

## 约定

- 全部模块共享`frontend/src/views/WorkbenchView.vue|tsx`和一套资源路由。
- 各模块的校验和状态流转位于对应的服务文件中。
- 列表接口统一返回 `{ items, total, page, size }`，动作接口统一返回 `{ ok, message }`。
- 状态流转只允许在 `app/services` 里改，路由层不做业务判断。
