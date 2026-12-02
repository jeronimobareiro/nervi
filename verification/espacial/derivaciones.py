# SPDX-License-Identifier: GPL-3.0-or-later
"""Soluciones de referencia, independientes del motor, de los casos de ``verification/espacial/``.

Nada de este archivo usa Nervi. Se resuelve con aritmética exacta (``sympy``):

* ``mgz_5_4_redondeo()`` y ``mgz_5_8_redondeo()`` vuelven a resolver los sistemas
  que imprime el libro de McGuire, Gallagher y Ziemian con sus coeficientes
  redondeados, para mostrar que los resultados publicados salen de ese redondeo y
  explicar la diferencia con la solución exacta de Nervi (ver los ``.toml``).
* ``portico_un_piso()``: método directo de la rigidez escrito barra por barra, con
  la matriz de rigidez de la barra espacial de McGuire, Gallagher y Ziemian, 2.ª ed.,
  ec. 4.34, y la transformación de la ec. 5.16, en racionales.
* ``edificio_diafragma()``: edificio de cortante con planta asimétrica, con la
  matriz de rigidez de piso de A. K. Chopra, *Dynamics of Structures*, 1.ª ed. (1995),
  cap. 9 (sistemas de varios pisos con planta asimétrica): cada piso tiene tres
  grados de libertad (``ux``, ``uy``, ``rz`` del centro) y cada columna aporta
  ``12EI/h³`` en cada dirección y ``GJ/h`` a torsión.

Uso (``sympy`` no es dependencia de Nervi, solo de esta derivación)::

    pip install sympy
    python verification/espacial/derivaciones.py

Imprime los valores que figuran como ``valor`` en cada ``[[esperado]]``.
"""

from __future__ import annotations

import mpmath
import sympy as sp

R = sp.Rational


def mostrar(titulo, valores):
    print(f"\n== {titulo}")
    for nombre, v in valores.items():
        print(f"  {nombre:>34} = {float(v): .15g}")


# --- 1. Rehacer las cuentas del libro con sus coeficientes impresos ------------------
def mgz_5_4_redondeo():
    # Ej. 5.4, p. 105: sistema [K]{Δ} = {P} con los coeficientes que imprime el libro.
    K = 200 * sp.Matrix(
        [
            [R("2.522"), R("-0.1124"), R("-1.7612")],
            [R("-0.1124"), R("1.147"), R("0.2103")],
            [R("-1.7612"), R("0.2103"), R("8.757")],
        ]
    )
    u = K.LUsolve(sp.Matrix([200, 600, -800]))
    mostrar("MGZ Ej. 5.4 con la matriz redondeada del libro (mm)", dict(ua=u[0], va=u[1], wa=u[2]))


def mgz_5_8_redondeo():
    # Ej. 5.8, p. 118: el libro escribe 0.00949, 1 x 10^5 y 0.4 x 10^5 (sin sumar
    # 7.692 y 14.423 de la torsión ni el 0.0046875 exacto).
    K = 200 * sp.Matrix(
        [
            [R("0.00949"), R("18.75"), R("12.00")],
            [R("18.75"), R(10) ** 5, 0],
            [R("12.00"), 0, R("0.4") * 10**5],
        ]
    )
    P = sp.Matrix([-5, 0, 0]) - sp.Matrix([R("7.50"), 0, R("6.25") * 10**3])
    u = K.LUsolve(P)
    mostrar("MGZ Ej. 5.8 con la matriz redondeada del libro", dict(wb=u[0], txb=u[1], tyb=u[2]))


# --- 2. Barra espacial (McGuire, Gallagher y Ziemian, ec. 4.34) ----------------------
def rigidez_local(E, G, A, Iy, Iz, J, L):
    """Matriz 12x12 en ejes locales, GDL por extremo ``u, v, w, θx, θy, θz``."""
    k = sp.zeros(12, 12)
    a, t = E * A / L, G * J / L
    z1, z2, z3, z4 = 12 * E * Iz / L**3, 6 * E * Iz / L**2, 4 * E * Iz / L, 2 * E * Iz / L
    y1, y2, y3, y4 = 12 * E * Iy / L**3, 6 * E * Iy / L**2, 4 * E * Iy / L, 2 * E * Iy / L
    valores = {
        (0, 0): a, (0, 6): -a, (6, 6): a,
        (3, 3): t, (3, 9): -t, (9, 9): t,
        # Flexión en el plano x-y (v, θz).
        (1, 1): z1, (1, 5): z2, (1, 7): -z1, (1, 11): z2,
        (5, 5): z3, (5, 7): -z2, (5, 11): z4,
        (7, 7): z1, (7, 11): -z2, (11, 11): z3,
        # Flexión en el plano x-z (w, θy = -dw/dx).
        (2, 2): y1, (2, 4): -y2, (2, 8): -y1, (2, 10): -y2,
        (4, 4): y3, (4, 8): y2, (4, 10): y4,
        (8, 8): y1, (8, 10): y2, (10, 10): y3,
    }  # fmt: skip
    for (i, j), v in valores.items():
        k[i, j] = k[j, i] = v
    return k


def ejes_locales(pi, pj, referencia=None):
    """Filas: versores x, y, z locales en globales (convención de Nervi,
    ``docs/convenciones.md`` §Ejes locales de barra)."""
    x = sp.Matrix(pj) - sp.Matrix(pi)
    L = sp.sqrt(x.dot(x))
    x = x / L
    if referencia is None:
        horizontal = sp.sqrt(x[0] ** 2 + x[1] ** 2)
        if horizontal == 0:  # barra vertical: z = -Y, y = z x x
            z = sp.Matrix([0, -1, 0])
            y = z.cross(x)
            return sp.Matrix.vstack(x.T, y.T, z.T), L
        referencia = (0, 0, 1)
    z = x.cross(sp.Matrix(referencia))
    z = z / sp.sqrt(z.dot(z))
    y = z.cross(x)
    return sp.Matrix.vstack(x.T, y.T, z.T), L


def transformacion(lam):
    T = sp.zeros(12, 12)
    for b in range(4):
        T[3 * b : 3 * b + 3, 3 * b : 3 * b + 3] = lam
    return T


def fuerzas_empotramiento(L, cargas):
    """Fuerzas de empotramiento perfecto sobre la barra (ejes locales).

    ``cargas``: lista de ``("uniforme", qx, qy, qz)`` o ``("puntual", a, px, py, pz)``.
    Plano x-y: las de la viga biempotrada (Hibbeler, *Structural Analysis*,
    tabla de momentos de empotramiento). Plano x-z: las mismas con ``θy = -dw/dx``.
    """
    f = sp.zeros(12, 1)
    for c in cargas:
        if c[0] == "uniforme":
            _, qx, qy, qz = c
            f[0] += -qx * L / 2
            f[6] += -qx * L / 2
            f[1] += -qy * L / 2
            f[5] += -qy * L**2 / 12
            f[7] += -qy * L / 2
            f[11] += qy * L**2 / 12
            f[2] += -qz * L / 2
            f[4] += qz * L**2 / 12
            f[8] += -qz * L / 2
            f[10] += -qz * L**2 / 12
        else:
            _, a, px, py, pz = c
            b = L - a
            f[0] += -px * b / L
            f[6] += -px * a / L
            for p, (fi, mi, fj, mj), s in ((py, (1, 5, 7, 11), 1), (pz, (2, 4, 8, 10), -1)):
                f[fi] += -p * b**2 * (3 * a + b) / L**3
                f[mi] += -s * p * a * b**2 / L**2
                f[fj] += -p * a**2 * (a + 3 * b) / L**3
                f[mj] += s * p * a**2 * b / L**2
    return f


def rigidez_directa(nudos, barras, apoyos, nodales, cargas_barra):
    """Resuelve el pórtico espacial. Devuelve desplazamientos, reacciones y
    fuerzas de extremo locales (sobre la barra) de cada barra."""
    n = 6 * len(nudos)
    K = sp.zeros(n, n)
    F = sp.zeros(n, 1)
    for k, v in nodales.items():
        F[6 * k : 6 * k + 6, 0] += sp.Matrix(v)
    datos = []
    for e, b in enumerate(barras):
        lam, L = ejes_locales(nudos[b["i"]], nudos[b["j"]], b.get("referencia"))
        T = transformacion(lam)
        kl = rigidez_local(b["E"], b["G"], b["A"], b["Iy"], b["Iz"], b["J"], L)
        fe = fuerzas_empotramiento(L, cargas_barra.get(e, []))
        kg, feg = T.T * kl * T, T.T * fe
        gdl = list(range(6 * b["i"], 6 * b["i"] + 6)) + list(range(6 * b["j"], 6 * b["j"] + 6))
        for p, gp in enumerate(gdl):
            F[gp] -= feg[p]
            for q, gq in enumerate(gdl):
                K[gp, gq] += kg[p, q]
        datos.append((T, kl, fe, gdl))
    libres = [g for g in range(n) if not apoyos.get(g // 6, [False] * 6)[g % 6]]
    u = sp.zeros(n, 1)
    sol = K.extract(libres, libres).LUsolve(F.extract(libres, [0]))
    for p, g in enumerate(libres):
        u[g] = sp.nsimplify(sol[p])
    fuerzas = []
    reacciones = sp.zeros(n, 1)
    for T, kl, fe, gdl in datos:
        ue = sp.Matrix([u[g] for g in gdl])
        f = kl * T * ue + fe
        fuerzas.append(f)
        fg = T.T * f
        for p, g in enumerate(gdl):
            reacciones[g] += fg[p]
    # Reacción: fuerza del apoyo sobre la estructura = Σ (fuerzas de las barras
    # sobre el nudo, cambiadas de signo) ... = Σ fuerzas de extremo globales - cargas nodales.
    for k, v in nodales.items():
        for d in range(6):
            reacciones[6 * k + d] -= v[d]
    return u, reacciones, fuerzas


# --- 3. Pórtico espacial de un piso -------------------------------------------------
def portico_un_piso():
    E, G = 3 * 10**7, R(25, 2) * 10**6
    col = dict(E=E, G=G, A=R(15, 100), Iy=R(1125, 10**6), Iz=R(3125, 10**6), J=R(28, 10**4))
    viga = dict(E=E, G=G, A=R(15, 100), Iy=R(78125, 10**8), Iz=R(45, 10**4), J=R(25, 10**4))
    h = R(7, 2)
    planta = [(0, 0), (6, 0), (6, 4), (0, 4)]
    nudos = [(x, y, 0) for x, y in planta] + [(x, y, h) for x, y in planta]
    barras = [
        dict(i=0, j=4, **col),
        dict(i=1, j=5, **col),
        dict(i=2, j=6, referencia=(R(3, 5), R(4, 5), 0), **col),  # columna girada
        dict(i=3, j=7, **col),
        dict(i=4, j=5, **viga),  # 4: sobre X
        dict(i=5, j=6, **viga),  # 5: sobre Y
        dict(i=7, j=6, **viga),  # 6: sobre X
        dict(i=4, j=7, **viga),  # 7: sobre Y
    ]
    apoyos = {k: [True] * 6 for k in range(4)}
    nodales = {
        7: [30, 0, 0, 0, 0, 0],
        5: [0, -15, 0, 0, 0, 0],
        6: [0, 0, 0, 0, 0, 10],
    }
    cargas = {
        4: [("uniforme", 0, -20, 0)],  # global -Z = local -y en una viga sobre X
        5: [("puntual", R(3, 2), 0, -40, 0)],
        6: [("uniforme", 0, -12, 0)],
        7: [("puntual", 1, 0, 0, 25)],  # local z de una viga sobre Y = +X
    }
    u, r, f = rigidez_directa(nudos, barras, apoyos, nodales, cargas)
    v = {}
    for d, nom in enumerate(("ux", "uy", "uz", "rx", "ry", "rz")):
        v[f"nudo 6 {nom}"] = u[36 + d]
    v["nudo 4 ux"] = u[24]
    v["nudo 7 uy"] = u[43]
    for d, nom in enumerate(("Rx", "Ry", "Rz", "Mx", "My", "Mz")):
        v[f"reaccion nudo 0 {nom}"] = r[d]
    for d, nom in enumerate(("Rx", "Ry", "Mx", "My", "Mz")):
        v[f"reaccion nudo 2 {nom}"] = r[12 + (0, 1, 3, 4, 5)[d]]
    # Esfuerzos en la base de la columna girada (x = 0): N = -f1, T = -f4,
    # My = -f5, Mz = -f6, Vy = f2, Vz = -f3.
    fc = f[2]
    v |= {
        "col 2 N(0)": -fc[0], "col 2 T(0)": -fc[3], "col 2 My(0)": -fc[4],
        "col 2 Mz(0)": -fc[5], "col 2 Vy(0)": fc[1], "col 2 Vz(0)": -fc[2],
    }  # fmt: skip
    # Viga 5 bajo la carga puntual (x = 1.5): Mz = -f6 + f2·x.
    v["viga 5 Mz(1.5)"] = -f[5][5] + f[5][1] * R(3, 2)
    v["viga 7 My(1)"] = -f[7][4] - f[7][2] * 1
    v["viga 4 extremo j Fy"] = f[4][7]
    v["viga 4 extremo j Mz"] = f[4][11]
    v["viga 6 extremo i Mx"] = f[6][3]
    mostrar("Pórtico espacial de un piso", v)
    return v


# --- 4. Edificio de 3 pisos con diafragma rígido ------------------------------------
def edificio_diafragma():
    E, G = 3 * 10**7, R(25, 2) * 10**6
    alturas = [4, 3, 3]
    # Columnas (x, y, Iz, Iy, J): Iz da la rigidez en X y Iy la rigidez en Y
    # (columna vertical: y local = -X, z local = -Y).
    columnas = [
        (0, 0, R(54, 10**4), R(54, 10**4), R(91, 10**4)),  # 0,6 x 0,6
        (8, 0, R(3125, 10**6), R(1125, 10**6), R(28, 10**4)),  # 0,3 x 0,5 (h sobre X)
        (8, 5, R(1125, 10**6), R(3125, 10**6), R(28, 10**4)),  # 0,5 x 0,3 (h sobre Y)
        (0, 5, R(3125, 10**6), R(3125, 10**6), R(53, 10**4)),
    ]
    xm = sum(c[0] for c in columnas) / R(len(columnas))  # maestro en el centroide
    ym = sum(c[1] for c in columnas) / R(len(columnas))
    q = sp.symbols("ux1 uy1 rz1 ux2 uy2 rz2 ux3 uy3 rz3")
    piso = [q[3 * k : 3 * k + 3] for k in range(3)]

    def columna_en(k, c):
        """ux, uy, rz de la columna c en el piso k (0 = terreno)."""
        if k < 0:
            return 0, 0, 0
        ux, uy, rz = piso[k]
        return ux - (c[1] - ym) * rz, uy + (c[0] - xm) * rz, rz

    energia = 0
    for k, h in enumerate(alturas):
        for c in columnas:
            a, b = columna_en(k, c), columna_en(k - 1, c)
            kx, ky, kt = 12 * E * c[2] / h**3, 12 * E * c[3] / h**3, G * c[4] / h
            energia += (
                kx * (a[0] - b[0]) ** 2 + ky * (a[1] - b[1]) ** 2 + kt * (a[2] - b[2]) ** 2
            ) / 2
    K = sp.hessian(energia, q)
    # Fuerzas en los maestros (Fx, Fy, Mz por piso) más Fy = 20 en la columna (8, 5)
    # del piso 3: por trabajo virtual pasa al maestro como Fy y Mz = (x - xm)·Fy.
    P = sp.Matrix([40, 10, 0, 60, 20, 5, 80, 30, 10])
    P[7] += 20
    P[8] += (8 - xm) * 20
    u = K.LUsolve(P)
    v = {f"{n}": u[k] for k, n in enumerate(q)}
    # Columna (8, 0), piso 1 (entre el terreno y el piso 1): desplazamiento relativo.
    c = columnas[1]
    a = [s.subs(dict(zip(q, u, strict=True))) for s in columna_en(0, c)]
    h = alturas[0]
    kx, ky = 12 * E * c[2] / h**3, 12 * E * c[3] / h**3
    v["col (8,0) piso 1 ux"] = a[0]
    v["col (8,0) reaccion Rx"] = -kx * a[0]
    v["col (8,0) reaccion Ry"] = -ky * a[1]
    v["col (8,0) reaccion Mz"] = -G * c[4] / h * a[2]
    # Empotrada-empotrada con giros impedidos: momentos de extremo 6EIΔ/h².
    v["col (8,0) reaccion My"] = -6 * E * c[2] / h**2 * a[0]
    v["col (8,0) reaccion Mx"] = 6 * E * c[3] / h**2 * a[1]
    # Cortante total del piso 1 en X = suma de las fuerzas en X.
    v["corte basal X"] = sum(P[0::3])
    # Columna (0, 5), piso 3: Vz local = cortante en Y (z local = -Y).
    c = columnas[3]
    s3 = [x.subs(dict(zip(q, u, strict=True))) for x in columna_en(2, c)]
    s2 = [x.subs(dict(zip(q, u, strict=True))) for x in columna_en(1, c)]
    v["col (0,5) piso 3 delta uy"] = s3[1] - s2[1]
    v["col (0,5) piso 3 corte Y"] = 12 * E * c[3] / alturas[2] ** 3 * (s3[1] - s2[1])
    mostrar("Edificio de 3 pisos con diafragma rígido", v)
    return v


# --- 4. Edificios con planta asimétrica de Chopra, cap. 13 ---------------------------
# Modal y espectro con 40 dígitos (mpmath, que viene con sympy): k y m como los arma
# el libro (ec. 9.5.25 a 9.5.27), modos normalizados a masa, Γ = φᵀ m iota,
# D = Γ A / ω², fuerzas f = k u y combinación SRSS y CQC con rho de la ec. 13.7.10
# (ζ = 5 %). El espectro de diseño solo interviene por sus ordenadas A/g en los
# periodos, que el libro da.
def _modal(k, m, iota):
    mp = mpmath
    mp.mp.dps = 40
    n = k.rows
    raiz = [mp.sqrt(mp.mpf(sp.N(m[i, i], 50))) for i in range(n)]
    a = mp.matrix(n, n)
    for i in range(n):
        for j in range(n):
            a[i, j] = mp.mpf(sp.N(k[i, j], 50)) / (raiz[i] * raiz[j])
    w2, v = mp.eigsy(a)
    modos = []
    for c in range(n):
        phi = [v[i, c] / raiz[i] for i in range(n)]
        gamma = sum(phi[i] * mp.mpf(sp.N(m[i, i], 50)) * iota[i] for i in range(n))
        if gamma < 0:  # signo: Γ positivo en la dirección de la excitación
            phi, gamma = [-x for x in phi], -gamma
        modos.append((mp.sqrt(w2[c]), phi, gamma))
    return sorted(modos, key=lambda t: t[0])


def _rho(wi, wj, zeta):
    b = wi / wj
    return 8 * zeta**2 * (1 + b) * b**1.5 / ((1 - b**2) ** 2 + 4 * zeta**2 * b * (1 + b) ** 2)


def _combinar(r, w, zeta=0.05):
    mp = mpmath
    zeta = mp.mpf(zeta)
    srss = mp.sqrt(sum(x**2 for x in r))
    cqc = mp.sqrt(
        sum(_rho(w[i], w[j], zeta) * r[i] * r[j] for i in range(len(r)) for j in range(len(r)))
    )
    return srss, cqc


def chopra_13_13():
    """Ej. 13.13: dos pisos, diafragmas rígidos, pórtico A en Y (x = 1,5 ft) y B y C
    en X (y = ±10 ft). GDL: uy1, uy2, uθ1, uθ2 en el centro de masa. kips, ft, s."""
    mp = mpmath
    ky = sp.Matrix([[225, -75], [-75, 75]])
    kx = sp.Matrix([[120, -40], [-40, 40]])
    e, d, b = R(3, 2), 20, 30
    k = sp.zeros(4, 4)
    k[:2, :2], k[:2, 2:], k[2:, :2] = ky, e * ky, e * ky
    k[2:, 2:] = e**2 * ky + R(d**2, 2) * kx
    g = R(322, 10)
    m1, m2 = 120 / g, 60 / g
    r2 = R(b**2 + d**2, 12)
    m = sp.diag(m1, m2, m1 * r2, m2 * r2)
    modos = _modal(k, m, [1, 1, 0, 0])
    a_g = [R("0.595"), R("0.688"), R("1.191"), R("1.355")]
    v = {}
    vba, w = [], []
    for n, (wn, phi, gamma) in enumerate(modos, 1):
        v[f"T{n}"] = 2 * mp.pi / wn
        v[f"w{n}"] = wn
        v[f"Gamma{n}"] = gamma
        for etiqueta, x in zip(("uy1", "uy2", "uth1", "uth2"), phi, strict=True):
            v[f"phi{n} {etiqueta}"] = x
        dn = gamma * mp.mpf(sp.N(a_g[n - 1] * g, 50)) / wn**2
        # Fuerzas laterales del pórtico A: kA (uy + e uθ) y corte basal = suma.
        f = [sum(ky[i, j] * (phi[j] + e * phi[2 + j]) for j in range(2)) * dn for i in range(2)]
        vba.append(f[0] + f[1])
        w.append(wn)
        v[f"VbA{n}"] = vba[-1]
    v["VbA SRSS"], v["VbA CQC"] = _combinar(vba, w)
    mostrar("Chopra Ej. 13.13, solución exacta", v)
    return v


def chopra_13_13_redondeo():
    # P. 539: el libro calcula f_A1 con Γ1 = 1.591, D1 = 13.29 in y φ1 a cuatro
    # cifras, y combina los cortes con los términos de la tabla E13.13c.
    ky = sp.Matrix([[225, -75], [-75, 75]])
    phi = sp.Matrix([R("0.2134"), R("0.4269")]) + R(3, 2) * sp.Matrix([R("-0.0201"), R("-0.0403")])
    f = R("1.591") * R("13.29") / 12 * ky * phi
    terminos = [R("2344.039"), R("2905.669"), R("146.502"), R("176.807")]
    cruzados = [R("839.912"), R("10.833"), R("7.839"), R("19.748"), R("13.250"), R("51.797")]
    mostrar(
        "Chopra Ej. 13.13 con los valores redondeados del libro",
        {
            "fA1 piso 1": f[0],
            "fA1 piso 2": f[1],
            "VbA1": f[0] + f[1],
            "VbA SRSS (tabla E13.13c)": sp.sqrt(sum(terminos)),
            "VbA CQC (tabla E13.13c)": sp.sqrt(sum(terminos) + 2 * sum(cruzados)),
        },
    )


def chopra_13_12():
    """Ej. 13.7, 13.8 y 13.12 (sistema del ej. 10.6): un piso, m = 60 kips/g, pórtico
    A (75 kips/ft) en x = 1,5 ft y B y C (40 kips/ft) en y = ±10 ft. GDL: uy, uθ."""
    mp = mpmath
    g = R(322, 10)
    kA, kB, xA, yB, b, d = 75, 40, R(3, 2), 10, 30, 20
    k = sp.Matrix([[kA, xA * kA], [xA * kA, xA**2 * kA + 2 * yB**2 * kB]])
    m = 60 / g
    r2 = R(b**2 + d**2, 12)
    modos = _modal(k, sp.diag(m, m * r2), [1, 0])
    a_g = [R("0.381"), R("0.497")]
    v, w = {}, []
    resp = {"uy": [], "b/2 uth": [], "Vb": [], "VbA": [], "VbB": []}
    for n, (wn, phi, gamma) in enumerate(modos, 1):
        v[f"T{n}"], v[f"w{n}"], v[f"Gamma{n}"] = 2 * mp.pi / wn, wn, gamma
        v[f"phi{n} uy"], v[f"phi{n} uth"] = phi
        dn = gamma * mp.mpf(sp.N(a_g[n - 1] * g, 50)) / wn**2
        uy, uth = phi[0] * dn, phi[1] * dn
        resp["uy"].append(uy)
        resp["b/2 uth"].append(b / 2 * uth)
        resp["VbA"].append(kA * (uy + xA * uth))
        resp["Vb"].append(resp["VbA"][-1])  # solo el pórtico A resiste en Y
        resp["VbB"].append(kB * (-yB * uth))
        w.append(wn)
        for clave, lista in resp.items():
            v[f"{clave} modo {n}"] = lista[-1]
    for clave, lista in resp.items():
        v[f"{clave} SRSS"], v[f"{clave} CQC"] = _combinar(lista, w)
    mostrar("Chopra Ej. 13.12, solución exacta (desplazamientos en ft)", v)
    return v


def chopra_13_12_redondeo():
    # P. 535-536: el libro usa Γ, φ y D redondeados (por ejemplo Γ1 = -0.974, φ1 =
    # (-0.5228, 0.0493), D1 = 0.3547 ft) y combina con rho12 = 0.322.
    G, P, D = (
        (R("-0.974"), R("-0.956")),
        ((R("-0.5228"), R("0.0493")), (R("-0.5131"), R("-0.0502"))),
        (R("0.3547"), R("0.3468")),
    )
    uy = [G[n] * P[n][0] * D[n] for n in range(2)]
    ut = [15 * G[n] * P[n][1] * D[n] for n in range(2)]
    vba = [75 * G[n] * (P[n][0] + R(3, 2) * P[n][1]) * D[n] for n in range(2)]
    vbb = [40 * G[n] * (-10 * P[n][1]) * D[n] for n in range(2)]
    rho = R("0.322")
    v = {}
    for nombre, r in (
        ("uy (in)", [12 * x for x in uy]),
        ("b/2 uth (in)", [12 * x for x in ut]),
        ("VbA", vba),
        ("VbB", vbb),
    ):
        v[f"{nombre} modo 1"], v[f"{nombre} modo 2"] = r
        v[f"{nombre} SRSS"] = sp.sqrt(r[0] ** 2 + r[1] ** 2)
        v[f"{nombre} CQC"] = sp.sqrt(r[0] ** 2 + r[1] ** 2 + 2 * rho * r[0] * r[1])
    mostrar("Chopra Ej. 13.12 con los valores redondeados del libro", v)


if __name__ == "__main__":
    mgz_5_4_redondeo()
    mgz_5_8_redondeo()
    portico_un_piso()
    edificio_diafragma()
    chopra_13_13_redondeo()
    chopra_13_13()
    chopra_13_12_redondeo()
    chopra_13_12()
