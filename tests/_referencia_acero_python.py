# SPDX-License-Identifier: GPL-3.0-or-later
"""Referencia: verificación de barras I según AISC 360-22 en Python puro.

Escrita aparte del motor en Rust, a partir de la norma, para la comparación cruzada
de ``test_acero_referencia.py`` y de ``scripts/medir_acero.py --python``. Recorre
cada barra y cada fila en Python: es la forma lenta que la regla de rendimiento
manda a Rust. No es API.
"""

from __future__ import annotations

import math

import numpy as np
import numpy.typing as npt

from nervi.design.aisc360 import DatosBarra, MaterialAcero, PerfilI, Verificacion


def _clase(lam: float, lp: float, lr: float) -> str:
    return "compacta" if lam <= lp else ("no compacta" if lam <= lr else "esbelta")


def disponibles(p: PerfilI, m: MaterialAcero, b: DatosBarra) -> tuple[float, ...]:
    """``(tracción, compresión, Mx, My, V alma, V alas)`` disponibles con LRFD."""
    E, G, Fy, Fu = m.e, m.g, m.fy, m.fu
    lcz = b.lcy if b.lcz is None else b.lcz
    lb = b.lcy if b.lb is None else b.lb
    an = p.a if b.an is None else b.an
    raiz = math.sqrt(E / Fy)
    kc = min(max(4 / math.sqrt(p.h / p.tw), 0.35), 0.76)
    lam_f = p.bf / (2 * p.tf)
    lam_w = p.h / p.tw

    # D2
    pt = min(0.90 * Fy * p.a, 0.75 * Fu * b.u * an)

    # E3, E4, E7
    def fe(lc: float, r: float) -> float:
        return math.pi**2 * E / (lc / r) ** 2 if lc > 0 else math.inf

    fez = (math.pi**2 * E * p.cw / lcz**2 + G * p.j) / (p.ix + p.iy) if lcz > 0 else math.inf
    fe_min = min(fe(b.lcx, p.rx), fe(b.lcy, p.ry), fez)
    fn = 0.658 ** (Fy / fe_min) * Fy if Fy / fe_min <= 2.25 else 0.877 * fe_min
    ae = p.a
    lr_f = 0.64 * math.sqrt(kc * E / Fy) if p.soldado else 0.56 * raiz
    lr_w = 1.49 * raiz
    for bb, lam, lr, t, c1, c2, n in (
        (p.bf / 2, lam_f, lr_f, p.tf, 0.22, 1.49, 4),
        (p.h, lam_w, lr_w, p.tw, 0.18, 1.31, 1),
    ):
        if lam > lr and lam > lr * math.sqrt(Fy / fn):
            fel = (c2 * lr / lam) ** 2 * Fy
            be = bb * (1 - c1 * math.sqrt(fel / fn)) * math.sqrt(fel / fn)
            # Justo pasado el límite, E7-3 da apenas más que b: el ancho efectivo no
            # puede superar el real.
            ae -= n * max(bb - be, 0.0) * t
    pc = 0.90 * fn * ae

    # F2 a F5
    lpf = 0.38 * raiz
    lrf = 0.95 * math.sqrt(kc * E / (0.7 * Fy)) if p.soldado else 1.0 * raiz
    lpw, lrw = 3.76 * raiz, 5.70 * raiz
    ala = _clase(lam_f, lpf, lrf)
    alma = _clase(lam_w, lpw, lrw)
    cb = b.cb
    cands = []

    def lr_ltb(r: float, fl: float) -> float:
        x = p.j / (p.sx * p.ho)
        return 1.95 * r * E / fl * math.sqrt(x + math.sqrt(x * x + 6.76 * (fl / E) ** 2))

    def fcr_el(r: float) -> float:
        return (
            cb
            * math.pi**2
            * E
            / (lb / r) ** 2
            * math.sqrt(1 + 0.078 * p.j / (p.sx * p.ho) * (lb / r) ** 2)
        )

    if alma == "compacta":
        mp = Fy * p.zx
        lp = 1.76 * p.ry * raiz
        lr = lr_ltb(p.rts, 0.7 * Fy)
        cands.append(mp)
        if lp < lb <= lr:
            cands.append(min(mp, cb * (mp - (mp - 0.7 * Fy * p.sx) * (lb - lp) / (lr - lp))))
        elif lb > lr:
            cands.append(min(mp, fcr_el(p.rts) * p.sx))
        if ala == "no compacta":
            cands.append(mp - (mp - 0.7 * Fy * p.sx) * (lam_f - lpf) / (lrf - lpf))
        elif ala == "esbelta":
            cands.append(0.9 * E * kc * p.sx / lam_f**2)
    elif alma == "no compacta":
        myc = Fy * p.sx
        mp = min(Fy * p.zx, 1.6 * myc)
        rpc = min(mp / myc - (mp / myc - 1) * (lam_w - lpw) / (lrw - lpw), mp / myc)
        aw = p.h * p.tw / (p.bf * p.tf)
        rt = p.bf / math.sqrt(12 * (1 + aw / 6))
        lp = 1.1 * rt * raiz
        lr = lr_ltb(rt, 0.7 * Fy)
        tope = rpc * myc
        cands.append(tope)
        if lp < lb <= lr:
            cands.append(min(tope, cb * (tope - (tope - 0.7 * Fy * p.sx) * (lb - lp) / (lr - lp))))
        elif lb > lr:
            cands.append(min(tope, fcr_el(rt) * p.sx))
        if ala == "no compacta":
            cands.append(tope - (tope - 0.7 * Fy * p.sx) * (lam_f - lpf) / (lrf - lpf))
        elif ala == "esbelta":
            cands.append(0.9 * E * kc * p.sx / lam_f**2)
    else:
        aw = min(p.h * p.tw / (p.bf * p.tf), 10.0)
        rpg = min(1 - aw / (1200 + 300 * aw) * (lam_w - 5.7 * raiz), 1.0)
        rt = p.bf / math.sqrt(12 * (1 + aw / 6))
        lp = 1.1 * rt * raiz
        lr = math.pi * rt * math.sqrt(E / (0.7 * Fy))
        cands.append(rpg * Fy * p.sx)
        if lp < lb <= lr:
            cands.append(rpg * min(Fy, cb * (Fy - 0.3 * Fy * (lb - lp) / (lr - lp))) * p.sx)
        elif lb > lr:
            cands.append(rpg * min(Fy, cb * math.pi**2 * E / (lb / rt) ** 2) * p.sx)
        if ala == "no compacta":
            cands.append(rpg * (Fy - 0.3 * Fy * (lam_f - lpf) / (lrf - lpf)) * p.sx)
        elif ala == "esbelta":
            cands.append(rpg * 0.9 * E * kc / lam_f**2 * p.sx)
    mcx = 0.90 * min(cands)

    # F6
    mpy = min(Fy * p.zy, 1.6 * Fy * p.sy)
    if ala == "compacta":
        mny = mpy
    elif ala == "no compacta":
        mny = mpy - (mpy - 0.7 * Fy * p.sy) * (lam_f - lpf) / (lrf - lpf)
    else:
        mny = min(mpy, 0.70 * E / lam_f**2 * p.sy)
    mcy = 0.90 * mny

    # G2.1 y G6
    aw_v = p.d * p.tw
    if not p.soldado and lam_w <= 2.24 * raiz:
        vca = 1.00 * 0.6 * Fy * aw_v
    else:
        lim = 1.10 * math.sqrt(5.34 * E / Fy)
        cv1 = 1.0 if lam_w <= lim else lim / lam_w
        vca = 0.90 * 0.6 * Fy * aw_v * cv1
    r12 = math.sqrt(1.2 * E / Fy)
    if lam_f <= 1.10 * r12:
        cv2 = 1.0
    elif lam_f <= 1.37 * r12:
        cv2 = 1.10 * r12 / lam_f
    else:
        cv2 = 1.51 * 1.2 * E / (lam_f**2 * Fy)
    vcf = 0.90 * 0.6 * Fy * p.bf * p.tf * cv2 * 2
    return pt, pc, mcx, mcy, vca, vcf


def verificar(p: PerfilI, m: MaterialAcero, b: DatosBarra, filas: npt.ArrayLike) -> Verificacion:
    """Fila más exigida, con LRFD, igual que ``aisc360.verificar``."""
    pt, pc, mcx, mcy, vca, vcf = disponibles(p, m, b)
    mejor = None
    for i, (n, mx, my, vx, vy) in enumerate(np.asarray(filas, dtype=float)):
        traccion = n > 0
        pr = abs(n) / (pt if traccion else pc)
        mm = abs(mx) / mcx + abs(my) / mcy
        h1a = pr >= 0.2
        h1 = pr + 8 / 9 * mm if h1a else pr / 2 + mm
        ra, rf = abs(vx) / vca, abs(vy) / vcf
        razon, gob = h1, "H1-1a" if h1a else "H1-1b"
        if ra > razon:
            razon, gob = ra, "corte del alma"
        if rf > razon:
            razon, gob = rf, "corte de las alas"
        if mejor is None or razon > mejor[0]:
            mejor = (razon, i, gob, h1, ra, rf, traccion)
    if mejor is None:
        return Verificacion(0.0, -1, "", "", 0.0, 0.0, 0.0, False)
    razon, i, gob, h1, ra, rf, traccion = mejor
    if gob.startswith("H1"):
        articulo = f"AISC 360-22 {'H1.2' if traccion else 'H1.1'} ({gob})"
    else:
        articulo = f"AISC 360-22 {'G2.1' if gob == 'corte del alma' else 'G6'}"
    return Verificacion(razon, i, gob, articulo, h1, ra, rf, traccion)
