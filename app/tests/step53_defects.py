# -*- coding: utf-8 -*-
"""缺陷报告第二轮：阻断项与高危回归。"""
import json
import sys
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


def post(path, obj, timeout=300):
    req = urllib.request.Request(BASE + path, data=json.dumps(obj).encode(),
                                 headers={"Content-Type": "application/json"},
                                 method="POST")
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.status, json.loads(r.read().decode())
    except urllib.error.HTTPError as e:
        try:
            return e.code, json.loads(e.read().decode())
        except Exception:
            return e.code, {}


BASE_CASE = dict(Q=30, b=6, m=0, n=0.015, i0=0.0008, L=2000,
                 weir_s=500, weir_z=1.5, weir_bw=6, weir_m=0.385,
                 weir_L=5, gate_bw=6, gate_mu=0.62, gate_a=1.2,
                 gate_sill=0, phi=0.95, sigma_d=1.05,
                 basin_x0=500, basin_x1=520)


def main():
    # N3 参数校验
    cases = [
        ("负堰位", dict(BASE_CASE, weir_s=-10)),
        ("负流量", dict(BASE_CASE, Q=-30)),
        ("零闸宽", dict(BASE_CASE, gate_bw=0)),
        ("零流量系数", dict(BASE_CASE, gate_mu=0)),
        ("池位反序", dict(BASE_CASE, basin_x0=520, basin_x1=500)),
        ("未知字段", dict(BASE_CASE, foo=1)),
    ]
    for name, body in cases:
        code, r = post("/api/steady/jump", body)
        check("%s → 400" % name, code == 400, (code, r.get("error")))
    check("错误带中文原因", "必须" in (r.get("error") or "") or "不能" in (r.get("error") or ""),
          r.get("error"))

    # N4 梯形堰脚
    code, r0 = post("/api/steady/jump", dict(BASE_CASE, m=0.0))
    code, r1 = post("/api/steady/jump", dict(BASE_CASE, m=1.5))
    h0, h1 = r0["h_toe"], r1["h_toe"]
    A1 = h1 * (6 + 1.5 * h1)
    E1 = h1 + 30 * 30 / (2 * 9.81 * A1 * A1 * 0.95 ** 2)
    target = 1.5 + r1["H0"]
    check("梯形堰脚与矩形不同", abs(h1 - h0) > 0.03, (h0, h1))
    check("梯形能量方程闭合", abs(E1 - target) < 1e-6, (E1, target))

    # H5 非恒定入口校验
    for name, body in [
        ("L=0", dict(L=0, b=5, Q0=10, Qpeak=20, t_end=3600)),
        ("t_end=0", dict(L=1000, b=5, Q0=10, Qpeak=20, t_end=0)),
        ("h_dn=0", dict(L=1000, b=5, Q0=10, Qpeak=20, t_end=3600, h_dn=0)),
    ]:
        code, r = post("/api/unsteady/run", body)
        check("%s → 400" % name, code == 400, (code, r.get("error")))

    # H4 不可行约束不再 500
    code, r = post("/api/unsteady/optimize",
                   dict(L=2000, b=6, Q0=10, Qpeak=30, t_peak=3600,
                        t_base=7200, t_end=28800, Nx=41, h_dn=1.5,
                        gate={"s_pct": 50, "b_g": 6, "a0": 1.0,
                              "a_end": 0.6, "t_close": 0.8, "t_ramp": 0.5},
                        max_stage=0.2, steps=3, use_ai=False), timeout=300)
    check("不可行寻优不 500", code == 200 and r.get("ok") is not False, (code, r.get("error")))

    # H3 小时→秒
    sys.path.insert(0, r"C:\Users\26287\Documents\deepseek-harness\default-workspace\gvf-web")
    from unsteady import schedule_ai
    check("闸门时间 0.8h→2880s", abs(schedule_ai._hours_to_seconds(0.8, 0.8) - 2880) < 1e-9,
          schedule_ai._hours_to_seconds(0.8, 0.8))

    # N15 反算参数校验
    code, r = post("/api/steady/jump_inverse",
                   dict(BASE_CASE, x_target=None, a_min=0.5, a_max=3.0))
    check("反算缺目标 → 400", code == 400, (code, r.get("error")))
    code, r = post("/api/steady/jump_inverse",
                   dict(BASE_CASE, x_target=510, a_min=3.0, a_max=1.0))
    check("反算区间反序 → 400", code == 400, (code, r.get("error")))

    # N5 AI 意图
    code, r = post("/api/steady/ai", {"text": "开度调到1.1", "params": BASE_CASE})
    check("开度调到1.1 不误判反算", r.get("act") != "set_opening", r.get("reply"))
    check("无跃位不追加 0.0 核算", "跃首 0.0 m" not in (r.get("reply") or ""),
          r.get("reply"))

    print("=" * 60)
    print("通过 %d / %d" % (OK, TOTAL))
    return 0 if OK == TOTAL else 1


if __name__ == "__main__":
    sys.exit(main())
