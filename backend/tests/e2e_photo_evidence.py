"""端到端验收脚本：覆盖整改图组凭据的检索、签认、撤下、清理与重开全流程。"""
from __future__ import annotations

import json
import os
import sys
import urllib.error
import urllib.parse
import urllib.request

BASE = f"http://127.0.0.1:{os.environ.get('WB_PORT', '8011')}/api"
failures: list[str] = []


def call(method: str, path: str, payload: dict | None = None) -> tuple[int, dict]:
    data = json.dumps(payload).encode() if payload is not None else None
    req = urllib.request.Request(
        BASE + path, data=data, method=method,
        headers={"Content-Type": "application/json"},
    )
    try:
        with urllib.request.urlopen(req) as resp:
            return resp.status, json.loads(resp.read().decode())
    except urllib.error.HTTPError as exc:
        return exc.code, json.loads(exc.read().decode())


def check(name: str, condition: bool, detail: str = "") -> None:
    mark = "PASS" if condition else "FAIL"
    print(f"[{mark}] {name}" + (f" :: {detail}" if detail else ""))
    if not condition:
        failures.append(name)


def action(module: str, entry_id: int, act: str, image_ids=None):
    body = {"action": act}
    if image_ids is not None:
        body["image_ids"] = image_ids
    return call("POST", f"/{module}/{entry_id}/actions", body)


def photo_id(fig: str) -> int:
    _, page = call("GET", "/photo_log?size=200")
    match = [r for r in page["items"] if r.get("图号") == fig]
    assert match, f"seed 里找不到图号 {fig}"
    return match[0]["id"]


# ---------- 1. 工序附近检索：B3 第二轮，只有 P10/P12 可供新办 ----------
status, nearby = call("GET", "/photo_evidence/nearby?" + urllib.parse.urlencode(
    {"section": "B3", "round": 2}))
check("检索接口 200", status == 200)
figs = {item["图号"]: item for item in nearby["items"]}
check("B3 第二轮检索结果为 P10/P12/P20", set(figs) == {"P10", "P12", "P20"}, str(set(figs)))
check("P10 可供新办", figs["P10"]["影像可用性"] == "可供新办")
check("P12 可供新办", figs["P12"]["影像可用性"] == "可供新办")
check("P20 撤下可清理", figs["P20"]["影像可用性"] == "撤下可清理")
check("本轮可组成凭据", nearby["可组成本轮凭据"] is True)

# 邻区 B30 与 B3 第一轮不会混进本轮检索
_, nearby_b30 = call("GET", "/photo_evidence/nearby?" + urllib.parse.urlencode(
    {"section": "B30", "round": 1}))
check("B30 只返回本区 P01/P02",
      {i["图号"] for i in nearby_b30["items"]} == {"P01", "P02"})
_, nearby_r1 = call("GET", "/photo_evidence/nearby?" + urllib.parse.urlencode(
    {"section": "B3", "round": 1}))
check("B3 第一轮只返回 P03/P04",
      {i["图号"] for i in nearby_r1["items"]} == {"P03", "P04"})

# ---------- 2. 试选：B30、B3 第一轮各一张，均不能给 R5(B3/轮2) 签认 ----------
p01, p03 = photo_id("P01"), photo_id("P03")
p10, p12 = photo_id("P10"), photo_id("P12")
status, result = action("rectify", 5, "确认整改", [p01, p12])
check("邻区 B30 影像不能组成本轮凭据", status == 200 and result["ok"] is False, result["message"])
status, result = action("rectify", 5, "确认整改", [p03, p12])
check("B3 第一轮影像不能组成本轮凭据", status == 200 and result["ok"] is False, result["message"])
# 单张不行
status, result = action("rectify", 5, "确认整改", [p10])
check("单张影像不能签认", result["ok"] is False, result["message"])
# 两张前图不行
status, result = action("rectify", 5, "确认整改", [p10, p03])
check("同类(两张前图)不能签认", result["ok"] is False, result["message"])

# ---------- 3. 正式签认：P10 前图 + P12 后图 ----------
status, result = action("rectify", 5, "确认整改", [p10, p12])
check("R5 凭 P10/P12 签认成功", result["ok"] is True, result["message"])
entry = result["entry"]
check("回写所用前图 P10", entry["所用前图"] == "P10")
check("回写所用后图 P12", entry["所用后图"] == "P12")
cred = entry["整改图组凭据"]
check("凭据快照前图 id=P10 行", cred["前图"]["id"] == p10 and cred["前图"]["图号"] == "P10")
check("凭据快照后图 id=P12 行", cred["后图"]["id"] == p12 and cred["后图"]["图号"] == "P12")
p12_storage = cred["后图"]["存储位置"]
check("快照固化原存储位置", p12_storage == "nas://photo/B3/r2/P12.jpg", p12_storage)

# ---------- 4. 重复提交旧签认：幂等返回原图组 ----------
status, result2 = action("rectify", 5, "确认整改", [p10, p12])
check("重复提交仍成功(幂等)", result2["ok"] is True, result2["message"])
check("重复提交不改图", result2["entry"]["所用前图"] == "P10"
      and result2["entry"]["所用后图"] == "P12"
      and result2["entry"]["整改图组凭据"]["后图"]["id"] == p12)
check("幂等提示返回原图组", "原图组" in result2["message"], result2["message"])

# ---------- 5. 撤下 P12：已被采用 → 撤下且留证 ----------
status, result = action("photo_log", p12, "撤下影像")
check("P12 撤下成功并提示留证", result["ok"] is True, result["message"])
check("P12 状态=已撤下留证", result["entry"]["status"] == "已撤下留证")
check("P12 可用性=撤下且留证", result["entry"]["影像可用性"] == "撤下且留证")
# 留证影像不能清理
status, result = action("photo_log", p12, "清理影像")
check("留证 P12 拒绝清理", result["ok"] is False, result["message"])
# 撤下的 P12 不能再用于任何新复核（新建一条 B3/轮2 整改来试）
_, created = call("POST", "/rectify", {"values": {
    "整改事项": "R5 防水收口整改", "施工区段": "B3", "返工轮次": 2,
    "责任班组": "防水班组", "整改期限": "2026-11-30"}})
new_rectify = created["entry"]["id"]
status, result = action("rectify", new_rectify, "确认整改", [p10, p12])
check("撤下的 P12 不能用于新复核", result["ok"] is False, result["message"])

# ---------- 6. P13 重拍，仍用原文件名 P12（新行、新 id） ----------
_, created = call("POST", "/photo_log", {"values": {
    "拍摄日期": "2026-11-22", "施工区段": "B3", "返工轮次": 2, "图号": "P12",
    "影像类型": "后图", "关联工序": "R5 防水收口整改",
    "拍摄部位": "B3 防水收口点(重拍)", "影像描述": "P12 撤下后重拍，沿用原文件名",
    "存储位置": "nas://photo/B3/r2/P12-reshoot.jpg", "负责人": "摄影员"}})
p13 = created["entry"]["id"]
check("P13 是新行且 id 不同于旧 P12", p13 != p12, f"new id={p13}, old id={p12}")
action("photo_log", p13, "提交确认")
_, confirmed = action("photo_log", p13, "确认影像")
check("P13 确认生效", confirmed["ok"] is True and confirmed["entry"]["status"] == "已确认")

# 同名顶替检查：旧凭据仍指向旧 P12 的 id 与旧存储位置
_, cred_view = call("GET", f"/rectify/5/credential")
check("旧签认凭据可调出", cred_view["所用后图"] == "P12")
check("旧凭据后图仍是原 P12 行(非 P13)",
      cred_view["credential"]["后图"]["id"] == p12,
      f"快照 id={cred_view['credential']['后图']['id']} vs P13 id={p13}")
check("旧凭据保留原存储位置，未被 P13 顶替",
      cred_view["credential"]["后图"]["存储位置"] == p12_storage)

# ---------- 7. 新办候选：只剩 P10 与 P13 可供新办，旧 P12 不在候选 ----------
_, nearby_after = call("GET", "/photo_evidence/nearby?" + urllib.parse.urlencode(
    {"section": "B3", "round": 2}))
selectable = {i["图号"]: i["id"] for i in nearby_after["可供新办"]}
check("新办候选含 P10 与重拍 P12(P13)", set(selectable) == {"P10", "P12"})
check("候选里的 P12 是 P13 新行", selectable["P12"] == p13)
withdrawn = {i["图号"]: i["影像可用性"] for i in nearby_after["items"]
             if i["影像可用性"] != "可供新办"}
check("旧 P12 行显示撤下且留证", withdrawn.get("P12") in (None, "撤下且留证"))
old_p12_row = next(i for i in nearby_after["items"] if i["id"] == p12)
check("旧 P12 行明确为撤下且留证", old_p12_row["影像可用性"] == "撤下且留证")

# P13 生效并被监理选用 → 新复核可办
status, result = action("rectify", new_rectify, "确认整改", [p10, p13])
check("选用 P13 后新复核签认成功", result["ok"] is True, result["message"])
check("新复核回写后图仍显示图号 P12(同名)", result["entry"]["所用后图"] == "P12")
check("新复核凭据后图行是 P13", result["entry"]["整改图组凭据"]["后图"]["id"] == p13)

# ---------- 8. 清理：P20 从未被采用，可正常清理；P13 未撤下不可清理 ----------
p20 = photo_id("P20")
status, result = action("photo_log", p20, "清理影像")
check("未关联签认的撤下影像 P20 可清理", result["ok"] is True, result["message"])
_, page = call("GET", "/photo_log?size=200")
check("P20 已从影像库删除", all(r.get("图号") != "P20" or r["id"] != p20 for r in page["items"]))
status, result = action("photo_log", p13, "清理影像")
check("未撤下的 P13 不能清理", result["ok"] is False, result["message"])
# 已被新复核采用的 P13 撤下后必须留证，不能清理
status, result = action("photo_log", p13, "撤下影像")
check("P13 采用后撤下转留证", result["ok"] is True
      and result["entry"]["status"] == "已撤下留证", result["message"])
status, result = action("photo_log", p13, "清理影像")
check("采用后的 P13 拒绝清理", result["ok"] is False, result["message"])

# ---------- 9. 清理后重开 R5 旧签认 ----------
_, cred_final = call("GET", "/rectify/5/credential")
check("清理后旧签认仍可打开", cred_final["rectify_id"] == 5)
check("旧签认仍是原 P10/P12 内容",
      cred_final["credential"]["前图"]["图号"] == "P10"
      and cred_final["credential"]["后图"]["图号"] == "P12"
      and cred_final["credential"]["后图"]["id"] == p12)
# 再送一次原签认
status, result3 = action("rectify", 5, "确认整改", [p10, p12])
check("重送原签认幂等且不改图", result3["ok"] is True
      and result3["entry"]["整改图组凭据"]["后图"]["id"] == p12, result3["message"])

# ---------- 10. 现场影像列表带可用性字段，过滤仍可用 ----------
status, page = call("GET", "/photo_log?" + urllib.parse.urlencode(
    {"施工区段": "B3", "size": "200"}))
check("列表过滤 B3 生效", status == 200
      and all(r["施工区段"] == "B3" for r in page["items"]))
check("列表每条带影像可用性", all("影像可用性" in r for r in page["items"]))

print()
if failures:
    print(f"共 {len(failures)} 项失败：{failures}")
    sys.exit(1)
print("全部验收通过")
