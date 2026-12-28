"""Shared in-memory checks for the offline browser and localhost."""
import cmath
import json
import re
from chart_review import BLOCKING, blocks_export, run
from project_lessons import match_rows, validate_lessons
from quick_lint import sections


def validate_records(data):
    """Check the exact pretty-printed UTF-8 format downloaded by both UIs."""
    rows = validate_lessons(data)
    if len(json.dumps(rows, ensure_ascii=False, indent=2).encode("utf-8")) > 256000:
        raise ValueError("导出的复盘文件将超过 256000 字节。请缩短内容或先另存已有记录。")
    return rows


def screen_straights(report):
    """Exact closest approach on ideal single straight segments, not game sensors."""
    unit = {str(k):cmath.rect(1,k*cmath.pi/4) for k in range(1,9)}
    pieces=[]
    for e in report["events"]:
        if e["kind"]=="slide" and e["parts"]==[e["pad"]+"-"+e["target"]]:
            start=unit[e["pad"]]
            velocity=(unit[e["target"]]-start)/(e["end"]-e["start"])
            pieces.append((e,start,velocity))
        elif e["pad"]=="C":
            pieces.append((e,0j,0j))
    if not any(v for _,_,v in pieces):
        return
    report["geometry"]="straight_only"
    active=[]
    budget=50000
    for e,x,v in sorted(pieces,key=lambda p:p[0]["start"]):
        t=e["start"]
        active=[p for p in active if p[0]["end"]>=t]
        for f,y,w in active:
            budget-=1
            if budget<0:
                report["geometry"]="partial"
                return
            if not (v or w):
                continue
            # Ignore intentional common launch/landing contacts. Other
            # timing checks cover heads, tail collisions and simultaneous hits.
            lo=max(0.,.04*(e["end"]-t) if v else 0.,
                   f["start"]+.04*(f["end"]-f["start"])-t if w else 0.)
            hi=min(e["end"]-t-(.04*(e["end"]-t) if v else 0.),
                   f["end"]-t-(.04*(f["end"]-f["start"]) if w else 0.))
            if hi<lo:
                continue
            delta=x-y-w*(t-f["start"])
            speed=v-w
            dt=max(lo,min(hi,-(delta*speed.conjugate()).real/abs(speed)**2)) if speed else lo
            if abs(delta+dt*speed)>.14+1e-9:
                continue
            if v and w and e["cell"]==f["cell"] and e["pad"]==f["pad"] and e["target"]!=f["target"]:
                continue
            cells=[f["cell"],e["cell"]]
            together=v and w and e["target"]==f["target"] and abs(e["end"]-f["end"])<1e-8 and e["pad"]!=f["pad"]
            code="near_tail" if together else "path_pair" if v and w else "path_contact"
            report["flags"].append(dict(code=code,
                time=round(e["end"] if together else t+dt,6),cells=cells,notes=[f["note"],e["note"]],
                source=[report["source_cells"][k] for k in cells],
                evidence="两条直星同刻收于同一键，确认收手方式。" if together else "单段直线近似，需在播放器核对掌形和感应。"))
        if e["end"]>t:
            active.append((e,x,v))


def inspect_score(payload, geometry=None):
    text = payload.get("text")
    if not isinstance(text, str) or not text.strip():
        raise ValueError("请先选取 maidata.txt，或在编辑区粘贴 simai。")
    text = text.lstrip("\ufeff").replace("\r\n", "\n").replace("\r", "\n")
    if len(text) > 500_000:
        raise ValueError("谱面过长，请拆分到单一难度后再检查。")
    slots, issues = sections(text)
    if issues:
        raise ValueError(str(issues))
    choices = [k for k, body in slots if body.strip()]
    if not choices:
        raise ValueError("没有可检查的难度，请确认 &inote_N= 后有音符。")
    chosen = payload.get("slot") or ("inote_5" if "inote_5" in choices else choices[0])
    if chosen not in choices:
        raise ValueError("找不到选择的难度，请重新选择。")
    diff = None if chosen == "chart" else int(chosen[6:])
    draft = bool(payload.get("draft"))
    try:
        report, plain = run(text, draft=draft, difficulty=diff, geometry=geometry, pseudo_each=not draft)
    except ValueError as exc:
        message = str(exc)
        loc = re.search(r"cell (\d+):", message)
        line = None
        if loc:
            body = dict(slots)[chosen]
            base = 0 if diff is None else re.search(r"(?m)^[ \t]*&"+chosen+r"=", text).end()
            cell = int(loc[1])
            body = re.sub(r"(?m)^[ \t]*\|\|[^\r\n]*", lambda m: " "*len(m[0]), body) if not draft else body
            cells = body.split(",")
            start = base + sum(len(c)+1 for c in cells[:cell-1])
            token = cells[cell-1]
            line = 1 + text.count("\n", 0, start+len(token)-len(token.lstrip()))
        issue = dict(error=message, line=line, slots=choices, selected=chosen)
        if message.startswith("missing standalone E"):
            body = dict(slots)[chosen]
            base = 0 if diff is None else re.search(r"(?m)^[ \t]*&"+chosen+r"=", text).end()
            commented = re.sub(r"(?m)^[ \t]*\|\|[^\r\n]*", lambda m: " "*len(m[0]), body)
            end = base + len(commented.rstrip())
            issue["append_at"] = end
        return issue
    if not geometry:
        screen_straights(report)
    rows = validate_records(payload.get("lessons", []))
    report["lessons"] = match_rows(report, rows)
    for row in report["lessons"]["matches"]:
        for hit in row["occurrences"]:
            hit["source"] = [report["source_cells"][n] for n in hit["cells"]]
    report["slots"], report["selected"] = choices, chosen
    for flag in report["flags"]:
        code = flag["code"]
        level = "risk"
        if code in BLOCKING:
            level = "block"
        elif code in ("launch_contact", "path_launch", "fan_manual") or (
                code == "repeat_or_overlap" and flag["gap_s"] > 0):
            level = "info"
        flag["level"] = level
    report["blocked"] = blocks_export(report)
    if draft and not report["blocked"]:
        report["plain"] = plain
    return report


def inspect_all(payload, geometry=None):
    text = payload.get("text")
    if not isinstance(text,str) or not 0<len(text)<=500000:
        raise ValueError("请选择有效的谱面。")
    slots,issues = sections(text.lstrip("\ufeff").replace("\r\n","\n").replace("\r","\n"))
    if issues:
        raise ValueError(str(issues))
    choices = [k for k,body in slots if body.strip()]
    if not choices or len(choices)>16 or payload.get("draft"):
        raise ValueError("请选择含 1 至 16 张普通谱的文件，手标稿请逐张检查。")
    results = []
    coverage = "sampled" if geometry else "straight_only"
    for slot in choices:
        try:
            r = inspect_score(dict(payload,slot=slot),geometry)
        except ValueError as exc:
            r = {"error":str(exc)}
        if r.get("geometry")=="partial" or r.get("error"):
            coverage="partial"
        results.append(dict(slot=slot,error=r.get("error"),blocked=r.get("blocked",True),
            counts={k:sum(f["level"]==k for f in r.get("flags",[])) for k in ("block","risk","info")}))
    return dict(rows=results,geometry=coverage,blocked=any(x["blocked"] for x in results))
