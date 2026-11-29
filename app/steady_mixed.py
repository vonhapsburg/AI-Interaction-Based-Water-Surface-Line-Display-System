# -*- coding: utf-8 -*-
"""恒定堰-闸水跃：正算跃位 / 反算开度。

模型：堰流 → 堰面能量方程 → 堰脚急流 → 共轭水深 → 闸前缓流回水。
假定：矩形/梯形渠道、自由堰、闸后自由孔流、消力池不参与水力。
"""
import math

G = 9.81


def _area(b, m, h):
    return h * (b + m * h)


def _top(b, m, h):
    return b + 2.0 * m * h


def _perim(b, m, h):
    return b + 2.0 * h * math.sqrt(1.0 + m * m)


def _props(b, m, h):
    A = _area(b, m, h)
    P = _perim(b, m, h)
    R = A / max(P, 1e-12)
    return A, _top(b, m, h), R


def _manning_sf(n, Q, A, R):
    return n * n * Q * abs(Q) / (max(A, 1e-12) ** 2 * max(R, 1e-12) ** (4.0 / 3.0))


def _dhdx(Q, b, m, n, i0, h):
    A, T, R = _props(b, m, h)
    Sf = _manning_sf(n, Q, A, R)
    Fr2 = Q * Q * T / (G * max(A, 1e-12) ** 3)
    den = 1.0 - Fr2
    if abs(den) < 1e-3:
        den = math.copysign(1e-3, den) if den else 1e-3
    return (i0 - Sf) / den


def _critical_depth(Q, b, m):
    lo, hi = 1e-3, 50.0
    for _ in range(80):
        mid = 0.5 * (lo + hi)
        A = _area(b, m, mid)
        T = _top(b, m, mid)
        if Q * Q * T / (G * A ** 3) > 1.0:
            lo = mid
        else:
            hi = mid
    return 0.5 * (lo + hi)


def _momentum(Q, b, m, h):
    A = _area(b, m, h)
    if A <= 0:
        return 1e99
    # 梯形断面形心高度
    ybar = h * (3.0 * b + 2.0 * m * h) / (6.0 * (b + m * h))
    return Q * Q / (G * A) + A * ybar


def conjugate_depth(Q, b, m, h1):
    """跃后共轭水深；矩形用解析式，梯形用动量函数二分。"""
    if abs(m) < 1e-9:
        Fr1 = Q / (_area(b, m, h1) * math.sqrt(G * h1))
        return 0.5 * h1 * (math.sqrt(1.0 + 8.0 * Fr1 * Fr1) - 1.0), Fr1
    M1 = _momentum(Q, b, m, h1)
    lo, hi = h1, max(20.0, 20.0 * h1)
    for _ in range(100):
        mid = 0.5 * (lo + hi)
        if _momentum(Q, b, m, mid) < M1:
            lo = mid
        else:
            hi = mid
    h2 = 0.5 * (lo + hi)
    Fr1 = Q / (_area(b, m, h1) * math.sqrt(G * _area(b, m, h1) / max(_top(b, m, h1), 1e-9)))
    return h2, Fr1


def _march(Q, b, m, n, i0, x0, h0, x1, nx=401):
    """从 x0 向 x1 积分 GVF，返回 x,h。"""
    xs = [x0]
    hs = [h0]
    dx = (x1 - x0) / max(nx - 1, 1)
    h = h0
    for i in range(1, nx):
        k1 = _dhdx(Q, b, m, n, i0, h)
        k2 = _dhdx(Q, b, m, n, i0, max(h + 0.5 * dx * k1, 0.01))
        k3 = _dhdx(Q, b, m, n, i0, max(h + 0.5 * dx * k2, 0.01))
        k4 = _dhdx(Q, b, m, n, i0, max(h + dx * k3, 0.01))
        h = h + dx * (k1 + 2 * k2 + 2 * k3 + k4) / 6.0
        if h <= 0.02 or h > 100:
            break
        xs.append(x0 + i * dx)
        hs.append(h)
    return xs, hs


def normal_depth(Q, b, m, n, i0):
    """曼宁正常水深；i0<=0 时返回 None。"""
    if i0 <= 0:
        return None
    lo, hi = 1e-3, 50.0
    for _ in range(100):
        mid = 0.5 * (lo + hi)
        A = _area(b, m, mid)
        R = A / _perim(b, m, mid)
        cap = A * R ** (2.0 / 3.0) * math.sqrt(i0) / max(n, 1e-9)
        if cap < Q:
            lo = mid
        else:
            hi = mid
    return 0.5 * (lo + hi)


def _validate(Q, b, m, n, i0, L, weir_s, weir_z, weir_bw, weir_m,
              gate_bw, gate_mu, gate_a, gate_sill, phi, basin_x0, basin_x1,
              sigma_d=1.05, weir_L=5.0):
    """统一输入校验；非法时给出中文原因（服务端映射为 400）。"""
    try:
        Q = float(Q); b = float(b); m = float(m); n = float(n)
        i0 = float(i0); L = float(L); weir_s = float(weir_s)
        weir_z = float(weir_z); weir_bw = float(weir_bw); weir_m = float(weir_m)
        gate_bw = float(gate_bw); gate_mu = float(gate_mu)
        gate_a = float(gate_a); gate_sill = float(gate_sill); phi = float(phi)
        sigma_d = float(sigma_d); weir_L = float(weir_L)
    except (TypeError, ValueError):
        raise ValueError("参数必须是数值，请检查流量、尺寸、坡度等输入")
    if Q <= 0: raise ValueError("流量 Q 必须大于 0")
    if b <= 0: raise ValueError("底宽 b 必须大于 0")
    if m < 0: raise ValueError("边坡 m 不能为负")
    if n <= 0: raise ValueError("糙率 n 必须大于 0")
    if i0 <= 0: raise ValueError("底坡 i0 必须大于 0（本模块不支持平坡/负坡）")
    if L <= 0: raise ValueError("渠长 L 必须大于 0")
    if not (0 < weir_s < L): raise ValueError("堰位必须在 0 与渠长之间")
    if weir_z < 0: raise ValueError("堰顶高程不能为负")
    if weir_bw <= 0: raise ValueError("堰宽必须大于 0")
    if not (0 < weir_m <= 1.0): raise ValueError("堰流系数 m 应在 0–1 之间")
    if gate_bw <= 0: raise ValueError("闸宽必须大于 0")
    if not (0 < gate_mu <= 1.0): raise ValueError("闸流量系数 μ 应在 0–1 之间")
    if gate_a < 0: raise ValueError("闸门开度不能为负")
    if gate_sill < 0: raise ValueError("闸底槛不能为负")
    if not (0 < phi <= 1.0): raise ValueError("堰面流速系数 φ 应在 0–1 之间")
    if sigma_d <= 0: raise ValueError("设计淹没系数必须大于 0")
    if weir_L <= 0: raise ValueError("堰顶长度 L_w 必须大于 0")
    if (basin_x0 is None) != (basin_x1 is None):
        raise ValueError("消力池起点与终点必须同时给出")
    if basin_x0 is not None:
        basin_x0 = float(basin_x0); basin_x1 = float(basin_x1)
        if not (0 <= basin_x0 < basin_x1 <= L):
            raise ValueError("消力池区间必须满足 0 ≤ 起点 < 终点 ≤ 渠长")


def _weir_head(Q, b_w, mcoef):
    return (Q / max(mcoef * b_w * math.sqrt(2.0 * G), 1e-12)) ** (2.0 / 3.0)


def _toe_depth(Q, b, m, z, H0, phi):
    target = z + H0
    hc = _critical_depth(Q, b, m)

    def f(h):
        A = _area(b, m, h)
        return h + Q * Q / (2.0 * G * max(A, 1e-9) ** 2 * max(phi, 1e-6) ** 2) - target

    lo, hi = 1e-3, hc
    # f(lo) > 0, f(hc) 可能 <0；在 [小, 临界] 内取小根
    flo, fhi = f(lo), f(hi)
    if flo * fhi > 0:
        # 兜底：全区间找
        hi = max(2.0 * hc, 1.0)
        fhi = f(hi)
    for _ in range(100):
        mid = 0.5 * (lo + hi)
        fm = f(mid)
        if flo * fm <= 0:
            hi = mid
        else:
            lo = mid
            flo = fm
    h1 = 0.5 * (lo + hi)
    A, T, _ = _props(b, m, h1)
    Fr1 = Q / (A * math.sqrt(G * A / max(T, 1e-9)))
    return h1, Fr1


def solve(Q, b=6.0, m=0.0, n=0.015, i0=0.001, L=3000.0,
          weir_s=2100.0, weir_z=0.0, weir_bw=None, weir_m=0.385,
          gate_x=None, gate_bw=6.0, gate_mu=0.62, gate_a=1.0,
          gate_sill=0.0, phi=0.94, basin_x0=None, basin_x1=None,
          sigma_d=1.05, weir_L=5.0):
    """正算：给定闸门开度，返回水跃位置与剖面。"""
    _validate(Q, b, m, n, i0, L, weir_s, weir_z,
              b if weir_bw is None else weir_bw, weir_m,
              gate_bw, gate_mu, gate_a, gate_sill, phi,
              basin_x0, basin_x1, sigma_d, weir_L)
    if weir_bw is None:
        weir_bw = b
    if gate_x is None:
        gate_x = L
    H0 = _weir_head(Q, weir_bw, weir_m)
    hk = 2.0 * H0 / 3.0
    z = float(weir_z)
    hu = z + H0
    # 堰上游回水：以堰前水深为上边界，向上游积分 M1/M2
    x_up, h_up = _march(Q, b, m, n, i0, weir_s, hu, 0.0, nx=240)
    h1_toe, Fr_toe = _toe_depth(Q, b, m, z, H0, phi)

    # 堰脚到闸的急流段；到临界断面即停，不能越到缓流
    x_s, h_s = _march(Q, b, m, n, i0, weir_s + 1e-6, h1_toe, gate_x)
    xs2, hs2 = [x_s[0]], [h_s[0]]
    for _i in range(1, len(x_s)):
        _A = _area(b, m, h_s[_i])
        _T = _top(b, m, h_s[_i])
        _Fr = Q / (_A * math.sqrt(G * _A / max(_T, 1e-9)))
        xs2.append(x_s[_i])
        hs2.append(h_s[_i])
        if _Fr <= 1.02:
            break
    x_s, h_s = xs2, hs2
    # 闸前水深（自由孔流）；闸全开时最低只能到正常水深
    h_gate_orifice = gate_sill + Q * Q / (2.0 * G * (gate_mu * gate_bw * max(gate_a, 1e-4)) ** 2)
    _hn = normal_depth(Q, b, m, n, i0)
    gate_controlled = bool(_hn is None or h_gate_orifice > _hn + 1e-6)
    a_ctrl = None
    if _hn and _hn > gate_sill + 1e-6 and gate_mu > 0 and gate_bw > 0:
        a_ctrl = Q / (gate_mu * gate_bw * math.sqrt(2.0 * G * (_hn - gate_sill)))
    h_gate = h_gate_orifice
    if _hn and h_gate < _hn:
        h_gate = _hn
    # 从闸向上游推缓流
    x_t, h_t = _march(Q, b, m, n, i0, gate_x, h_gate, weir_s + 1e-6)

    # 对撞：f = h_缓 - h2(急)
    import numpy as np
    h_tw = np.interp(x_s, x_t[::-1], h_t[::-1])
    h2 = np.array([conjugate_depth(Q, b, m, h)[0] for h in h_s])
    f = h_tw - h2
    # 只允许在急流段找跃；缓流段无共轭定义
    fr = []
    for _h in h_s:
        _A = _area(b, m, _h)
        _T = _top(b, m, _h)
        fr.append(Q / (_A * math.sqrt(G * _A / max(_T, 1e-9))))
    f = np.array([f[i] if fr[i] > 1.0 else float("nan") for i in range(len(f))])
    xj = None
    for i in range(1, len(f)):
        if math.isnan(f[i - 1]) or math.isnan(f[i]):
            continue
        if f[i - 1] == 0:
            xj = x_s[i - 1]
            break
        if f[i - 1] * f[i] < 0:
            w = abs(f[i - 1]) / (abs(f[i - 1]) + abs(f[i]))
            xj = x_s[i - 1] + w * (x_s[i] - x_s[i - 1])
            break

    if xj is None:
        status = "no_jump"
        if len(f) and not math.isnan(f[0]) and f[0] > 0:
            status = "jump_drowned"
        msg = "找不到水跃交点：可能是尾水过高（淹没）或过低（跃被冲走）"
    else:
        h1 = float(np.interp(xj, x_s, h_s))
        h2j, Fr1 = conjugate_depth(Q, b, m, h1)
        status = "ok"
        msg = "水跃已定位"
    if xj is not None:
        h1 = float(np.interp(xj, x_s, h_s))
        h2j, Fr1 = conjugate_depth(Q, b, m, h1)
        h_tail = float(np.interp(xj, x_t[::-1], h_t[::-1]))
        sigma = (h_tail - h2j) / max(h2j, 1e-9)
        jump_type = ("强水跃" if Fr1 > 4.5 else
                     "稳定水跃" if Fr1 > 2.5 else
                     "摆动水跃" if Fr1 > 1.7 else "弱水跃")
        Lj = 6.9 * max(h2j - h1, 0.0)
    else:
        h1 = h2j = Fr1 = h_tail = sigma = Lj = 0.0
        jump_type = "—"

    # 跃尾判定：整个水跃区间，不是跃首点
    tail_x = (xj + Lj) if xj is not None else None
    margin_head = margin_tail = required_pool = None
    pool_verdict = "unknown"
    if xj is not None and basin_x0 is not None and basin_x1 is not None:
        margin_head = xj - basin_x0
        margin_tail = basin_x1 - tail_x
        required_pool = Lj + 3.0
        if xj < basin_x0:
            pool_verdict = "upstream"
        elif xj > basin_x1:
            pool_verdict = "beyond"
        elif tail_x <= basin_x1:
            pool_verdict = "inside"
        else:
            pool_verdict = "tail_out"
    in_basin = pool_verdict == "inside"

    _hn = normal_depth(Q, b, m, n, i0)
    _hc = _critical_depth(Q, b, m)
    _Ac = _area(b, m, _hc)
    _Pc = _perim(b, m, _hc)
    _Rc = _Ac / max(_Pc, 1e-12)
    _ic = n * n * Q * Q / (max(_Ac, 1e-9) ** 2 * max(_Rc, 1e-9) ** (4.0 / 3.0))
    _slope = ("缓坡" if i0 < _ic else ("陡坡" if i0 > _ic else "临界坡"))
    _lw_h0 = (weir_L / H0) if H0 > 0 else None
    _hs_h0 = ((h_tail - z) / H0) if H0 > 0 else None

    return {
        "ok": xj is not None,
        "status": status, "message": msg,
        "Q": Q, "H0": H0, "hu": hu, "hk": hk,
        "h_toe": h1_toe, "Fr_toe": Fr_toe,
        "xj": xj, "h1": h1, "h2": h2j, "Fr1": Fr1,
        "h_tail": h_tail, "sigma": sigma, "Lj": Lj,
        "jump_type": jump_type, "in_basin": in_basin,
        "tail_x": tail_x, "pool_verdict": pool_verdict,
        "margin_head": margin_head, "margin_tail": margin_tail,
        "required_pool": required_pool,
        "h0": _hn, "hc": _hc, "ic": _ic, "slope_type": _slope,
        "lw_h0": _lw_h0, "hs_h0": _hs_h0, "weir_L": weir_L,
        "gate_a": gate_a, "h_gate": h_gate,
        "h_gate_orifice": h_gate_orifice,
        "gate_controlled": gate_controlled,
        "a_ctrl": a_ctrl,
        "basin": [basin_x0, basin_x1],
        "profile": {"x": x_s, "h": h_s, "x_tw": x_t, "h_tw": h_t,
                    "x_up": x_up, "h_up": h_up},
    }


def solve_inverse(Q, x_target, b=6.0, m=0.0, n=0.015, i0=0.001, L=3000.0,
                  weir_s=2100.0, weir_z=0.0, weir_bw=None, weir_m=0.385,
                  gate_bw=6.0, gate_mu=0.62, gate_sill=0.0, phi=0.94,
                  basin_x0=None, basin_x1=None, sigma_d=1.05,
                  a_min=0.05, a_max=10.0, weir_L=5.0):
    """反算：让水跃落在 x_target 所需闸门开度（正算扫描 + 二分）。"""
    _validate(Q, b, m, n, i0, L, weir_s, weir_z,
              b if weir_bw is None else weir_bw, weir_m,
              gate_bw, gate_mu, 1.0, gate_sill, phi,
              basin_x0, basin_x1, sigma_d, weir_L)
    try:
        x_target = float(x_target)
    except (TypeError, ValueError):
        raise ValueError("目标跃首要给数值")
    if not (weir_s < x_target <= L):
        raise ValueError("目标跃首必须在堰下游到渠末之间")
    if a_min <= 0 or a_max <= a_min:
        raise ValueError("开度搜索区间必须满足 0 < a_min < a_max")
    if weir_bw is None:
        weir_bw = b

    def fwd(a):
        return solve(Q, b, m, n, i0, L, weir_s, weir_z, weir_bw, weir_m,
                     L, gate_bw, gate_mu, a, gate_sill, phi,
                     basin_x0, basin_x1, sigma_d, weir_L)

    # 先扫一遍，找有效区间与单调方向
    grid = [a_min + (a_max - a_min) * k / 120.0 for k in range(121)]
    pts = []
    for a in grid:
        r = fwd(a)
        if r.get("xj") is not None:
            pts.append((a, r["xj"]))
    if len(pts) < 2:
        return {"ok": False, "error": "该目标位置无有效开度：尾水无法形成稳定水跃"}
    # 目标超出可调范围
    xs = [p[1] for p in pts]
    if x_target > max(xs) + 1e-6:
        return {"ok": False, "error": "目标位置超过自然跃位（闸全开极限），仅靠调闸不可达",
                "a_range": [pts[0][0], pts[-1][0]], "x_range": [min(xs), max(xs)]}
    if x_target < min(xs) - 1e-6:
        return {"ok": False, "error": "目标位置在堰脚上游，调闸不可达",
                "a_range": [pts[0][0], pts[-1][0]], "x_range": [min(xs), max(xs)]}

    # 找最近的两个点，二分
    best = min(range(len(pts)), key=lambda k: abs(pts[k][1] - x_target))
    lo = max(0, best - 1)
    hi = min(len(pts) - 1, best + 1)
    # 保证跨越
    for k in range(len(pts) - 1):
        if (pts[k][1] - x_target) * (pts[k + 1][1] - x_target) <= 0:
            lo, hi = k, k + 1
            break
    aL, xL = pts[lo]
    aR, xR = pts[hi]
    for _ in range(40):
        aM = 0.5 * (aL + aR)
        rM = fwd(aM)
        if rM.get("xj") is None:
            break
        xM = rM["xj"]
        if (xL - x_target) * (xM - x_target) <= 0:
            aR, xR = aM, xM
        else:
            aL, xL = aM, xM
        if abs(xM - x_target) < 0.02:
            break
    a = 0.5 * (aL + aR)
    r = fwd(a)
    sens = None
    try:
        rp = fwd(min(a + 0.01, a_max))
        rm = fwd(max(a - 0.01, a_min))
        if rp.get("xj") is not None and rm.get("xj") is not None:
            sens = (rp["xj"] - rm["xj"]) / 0.02
    except Exception:
        pass
    h1 = r.get("h1", 0.0)
    h2 = r.get("h2", 0.0)
    return {
        "ok": True, "a": a, "a_min": a_min, "a_max": a_max,
        "x_target": x_target,
        "x_forward": r.get("xj"),
        "error_target": (None if r.get("xj") is None else r["xj"] - x_target),
        "h1": h1, "h2": h2, "Fr1": r.get("Fr1"),
        "h_gate": r.get("h_gate"), "sigma": r.get("sigma"),
        "sigma_d": sigma_d,
        "sensitivity": sens,
        "in_basin": (basin_x0 is not None and basin_x1 is not None
                     and basin_x0 <= x_target <= basin_x1),
        "forward": r,
    }
