# -*- coding: utf-8 -*-
"""宽顶堰下游急流拦截 + ⑦ 临界标注验收。"""
import json
import urllib.error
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


def post(path, obj):
    req = urllib.request.Request(BASE + path, data=json.dumps(obj).encode(),
                                 headers={"Content-Type": "application/json"},
                                 method="POST")
    try:
        with urllib.request.urlopen(req, timeout=300) as r:
            return r.status, json.loads(r.read().decode())
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read().decode())


def main():
    base = dict(model="preissmann", L=2000, b=5, m=0, n=0.015, i0=0.001,
                Q0=10, Qpeak=10, t_peak=3600, t_base=7200, t_end=3600, Nx=61)
    w = {"structures": [dict(type="weir", s=1200, b_w=5, z_s=5.0, m=0.385)]}

    code, r = post("/api/unsteady/run", dict(base, h_dn=3.8, gate=w))
    check("下游低于堰顶被拒绝", r.get("ok") is False, r.get("ok"))
    err = r.get("error") or ""
    check("错误说明急流", "急流" in err, err[:60])
    check("给出最低下游水位建议", "5.90" in err, err[:120])

    code, r = post("/api/unsteady/run", dict(base, h_dn=6.0, gate=w))
    check("提高下游水位后可算", r.get("ok") is True, r.get("error"))

    html = urllib.request.urlopen(BASE + "/unsteady.html", timeout=10).read().decode("utf-8")
    check("页面说明下游急流会拒绝",
          "下游水面低于堰顶" in html and "拒绝计算" in html)
    check("⑦ 图标注 hk", "hk=2/3H0" in html and "zCrest + hk" in html)
    check("⑦ 图说明缓流近似", "缓流近似" in html)

    print("=" * 60)
    print("通过 %d / %d" % (OK, TOTAL))
    return 0 if OK == TOTAL else 1


if __name__ == "__main__":
    raise SystemExit(main())
