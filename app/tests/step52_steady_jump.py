# -*- coding: utf-8 -*-
"""恒定堰-闸水跃：正算/反算/页面验收。"""
import json
import sys
import urllib.request

BASE = "http://127.0.0.1:8000"
OK = TOTAL = 0


def check(label, cond, detail=""):
    global OK, TOTAL
    TOTAL += 1
    if cond:
        OK += 1
    print(("%s %s" % ("✅" if cond else "❌", label))
          + (("  —— " + str(detail)) if detail else ""))


def post(path, obj, timeout=120):
    req = urllib.request.Request(BASE + path, data=json.dumps(obj).encode(),
                                 headers={"Content-Type": "application/json"},
                                 method="POST")
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read().decode())


BASE_CASE = dict(Q=30, b=6, m=0, n=0.015, i0=0.0008, L=2000,
                 weir_s=500, weir_z=1.5, weir_bw=6, weir_m=0.385,
                 gate_bw=6, gate_mu=0.62, gate_a=1.2, gate_sill=0,
                 phi=0.95, sigma_d=1.05, basin_x0=500, basin_x1=520)


def main():
    r = post("/api/steady/jump", BASE_CASE)
    check("正算可算", r.get("ok"), r.get("error"))
    check("堰上总水头 H0≈2.05", abs(r["H0"] - 2.05) < 0.05, r["H0"])
    check("堰脚水深 h1≈0.70", abs(r["h_toe"] - 0.70) < 0.08, r["h_toe"])
    check("水跃在堰脚下游 5–20 m", 505 <= r["xj"] <= 520, r["xj"])
    check("跃前 Fr≈2.4", 2.2 <= r["Fr1"] <= 2.7, r["Fr1"])
    check("跃后 h2≈2.25", abs(r["h2"] - 2.25) < 0.25, r["h2"])
    check("h0 有值", r.get("h0") and abs(r["h0"] - 2.25) < 0.05, r.get("h0"))
    check("hc 有值", r.get("hc") and abs(r["hc"] - 1.366) < 0.05, r.get("hc"))
    check("跃尾出池判定", r.get("pool_verdict") == "tail_out", r.get("pool_verdict"))
    check("跃尾约 523.4", abs(r.get("tail_x", 0) - (r["xj"] + r["Lj"])) < 0.1, r.get("tail_x"))
    check("池尾余量为负", r.get("margin_tail") < 0, r.get("margin_tail"))
    check("所需池长", r.get("required_pool") and r["required_pool"] > 12, r.get("required_pool"))

    r = post("/api/steady/jump_inverse", dict(BASE_CASE, x_target=510))
    check("反算可算", r.get("ok"), r.get("error"))
    check("反算开度 1.0–1.3", 1.0 <= r.get("a", 0) <= 1.3, r.get("a"))
    check("反算回代跃位", abs(r.get("x_forward", 0) - 510) < 1.5, r.get("x_forward"))
    check("反算给出灵敏度", r.get("sensitivity") is not None, r.get("sensitivity"))

    r = post("/api/steady/jump_inverse", dict(BASE_CASE, x_target=560))
    check("超自然跃位判不可行", r.get("ok") is False and "自然跃位" in (r.get("error") or ""),
          r.get("error"))

    html = urllib.request.urlopen(BASE + "/steady.html", timeout=10).read().decode("utf-8")
    check("消能页可访问", "堰-闸联合调节" in html and 'id="cProfile"' in html)
    check("消能页有正算/反算", 'id="mFwd"' in html and 'id="mInv"' in html and 'id="runBtn"' in html)
    check("消能页有开度曲线", 'id="cCurve"' in html)
    check("主页面有消能入口", "/steady.html" in
          urllib.request.urlopen(BASE + "/", timeout=10).read().decode("utf-8"))
    check("非恒定页不再放消能", "/steady.html" not in
          urllib.request.urlopen(BASE + "/unsteady.html", timeout=10).read().decode("utf-8"))
    r = post("/api/steady/ai", {"text": "把水跃调到消力池中",
                                  "params": BASE_CASE})
    check("AI 参谋可响应", r.get("ok") and (r.get("reply") or ""), r)
    check("AI 给出开度或解释", r.get("act") == "set_opening" or "水跃" in (r.get("reply") or ""), r.get("act"))
    check("AI 不拿正算 sigma 推断", ("σ" not in (r.get("reply") or "")) and "安全余量" not in (r.get("reply") or ""), r.get("reply"))
    check("消能页有 AI 聊天", "AI 参谋" in html and "aiSend" in html)
    check("正反算表单分离", "openField" in html and "targetField" in html)

    print("=" * 60)
    print("通过 %d / %d" % (OK, TOTAL))
    return 0 if OK == TOTAL else 1


if __name__ == "__main__":
    sys.exit(main())
