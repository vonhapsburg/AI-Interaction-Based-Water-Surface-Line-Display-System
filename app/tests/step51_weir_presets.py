# -*- coding: utf-8 -*-
"""闸-堰/闸-堰-闸预设与随机宽顶堰验收。"""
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


def post(path, obj, timeout=300):
    req = urllib.request.Request(BASE + path, data=json.dumps(obj).encode(),
                                 headers={"Content-Type": "application/json"},
                                 method="POST")
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read().decode())


def main():
    html = urllib.request.urlopen(BASE + "/unsteady.html", timeout=10).read().decode("utf-8")
    check("闸-堰预设按钮", 'data-p="gate_weir"' in html and "闸-堰联合演进" in html)
    check("闸-堰-闸预设按钮", 'data-p="gate_weir_gate"' in html and "闸-堰-闸联合演进" in html)
    check("随机宽顶堰按钮", 'id="randWeirBtn"' in html and "随机宽顶堰" in html)
    check("randomCase 支持堰", "mode === 3" in html and "weir: true" in html)

    # 预设直接按 API 参数验算
    g = dict(type="gate", s=900, b_g=6, z_s=0, mu=0.62,
             a0=1.0, a_end=0.5, t_close=3600, t_ramp=1800)
    w = dict(type="weir", s=2100, b_w=6, z_s=0.0, m=0.385)
    base = dict(model="preissmann", L=3000, b=6, m=0, n=0.015, i0=0.001,
                Q0=10, Qpeak=20, t_peak=3600, t_base=7200, t_end=10 * 3600,
                Nx=101, h_dn=1.0)
    r = post("/api/unsteady/run", dict(base, gate={"structures": [g, w]}))
    check("闸-堰可算", r.get("ok"), r.get("error"))
    d = r["result"]["diagnostics"]
    check("闸-堰计数", d.get("gate_count") == 1 and d.get("weir_count") == 1, d)
    check("闸-堰水量", d.get("mass_err", 1) < 0.005, d.get("mass_err"))
    peaks = [s["peak_Q"] for s in r["result"]["stations"]]
    check("闸-堰下游不超上游峰值", max(peaks) <= 20.5, max(peaks))

    g1 = dict(g, s=1200)
    g2 = dict(g, s=3000, a_end=0.6, t_close=5400)
    w2 = dict(w, s=4500)
    base2 = dict(base, L=6000, Nx=121, h_dn=1.6)
    r = post("/api/unsteady/run", dict(base2, gate={"structures": [g1, w2, g2]}))
    d = r["result"]["diagnostics"]
    check("闸-堰-闸可算", r.get("ok"), r.get("error"))
    check("闸-堰-闸计数", d.get("gate_count") == 2 and d.get("weir_count") == 1, d)
    check("闸-堰-闸水量", d.get("mass_err", 1) < 0.005, d.get("mass_err"))
    peaks = [s["peak_Q"] for s in r["result"]["stations"]]
    check("闸-堰-闸下游不超上游峰值", max(peaks) <= 20.5, max(peaks))

    # 随机宽顶堰：多次生成、参数变化、返回即可再算
    vals = []
    for _ in range(8):
        r = post("/api/unsteady/random", {"weir": True})
        if not r.get("ok"):
            continue
        w = r["params"]["weir"]
        vals.append((w["s_pct"], w["b_w"], w["z_s"], w["m"], r["params"]["hdn"]))
    check("随机宽顶堰可用", len(vals) >= 7, len(vals))
    check("随机宽顶堰真随机", len(set(vals)) >= 4, len(set(vals)))
    if vals:
        check("随机堰参数完整", all(v[1] and v[2] is not None and v[3] for v in vals))

    r = post("/api/unsteady/chat", {"text": "随机宽顶堰"})
    check("聊天随机宽顶堰", r.get("act") == "random" and r.get("weir") is True, r)

    print("=" * 60)
    print("通过 %d / %d" % (OK, TOTAL))
    return 0 if OK == TOTAL else 1


if __name__ == "__main__":
    sys.exit(main())
