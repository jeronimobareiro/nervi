// SPDX-License-Identifier: GPL-3.0-or-later
//! Reparto de las cargas dibujadas en la planta (U19, issue #78): puntuales, lineales
//! y en zonas, sobre vigas, muros y losas.
//!
//! La regla es la misma de [`super`]: **cada punto de la carga va al borde apoyado
//! más cercano de la losa en la que cae**, al pie de la perpendicular a ese borde.
//! Con las zonas tributarias convexas `R_e` de cada borde apoyado `e` (las mismas que
//! reparten la carga de la losa), una carga se corta por esas zonas y cada parte se
//! proyecta en perpendicular sobre su borde:
//!
//! - **Puntual** `P` en el punto `p` de la zona `R_e`: llega al borde como fuerza
//!   concentrada `P` en la abscisa `s(p)`.
//! - **Lineal** `q(t)` (lineal en el parámetro `t` del segmento, de largo `L`): la
//!   parte `[t_a, t_b]` dentro de `R_e` se proyecta en `[s_a, s_b]`, y como `s` es
//!   afín en `t`, la carga sobre el borde es `q(t(s)) · L · |t_b − t_a| / |s_b − s_a|`,
//!   lineal en `s`: una carga trapezoidal exacta cuya integral es la de `q` sobre la
//!   parte. Si la parte es perpendicular al borde (`|s_b − s_a| ≤ tol`), llega como
//!   fuerza concentrada `∫ q dl`.
//! - **En zona** `q` sobre un polígono `Z`: `Z` se divide en triángulos `T`
//!   ([`crate::huecos::triangular`]) y cada `R_e ∩ T` es convexo, así que su ancho
//!   medido en perpendicular al borde es lineal entre las abscisas de sus vértices
//!   (como en el reparto de la losa): cada tramo es una carga trapezoidal exacta y su
//!   integral es `q · área(R_e ∩ T)`.
//!
//! Una carga (o la parte de una carga) que está sobre el eje de una viga o de un
//! muro del piso la recibe ese elemento entero, sin pasar por la losa. Lo que cae
//! fuera de las losas, en un hueco o en una losa que no se reparte no llega a
//! ningún apoyo: se informa en [`RepartoCargas::sin_repartir`] con un aviso. Así el
//! equilibrio es exacto: lo que reciben los apoyos más lo que no se reparte es la
//! resultante de cada carga, salvo el redondeo de la aritmética de doble precisión.
//!
//! El método es el de las áreas tributarias de la losa aplicado punto a punto (por
//! ejemplo, Nilson, Darwin y Dolan, *Design of Concrete Structures*, 14.ª ed., §12.3,
//! para la carga de superficie). Para un tabique que cruza la zona de un borde en
//! perpendicular, la carga llega concentrada al pie de la perpendicular: es lo que
//! da la regla, y el equilibrio no cambia.

use rayon::prelude::*;

use super::{
    a_apoyo, anchos, area_con_signo, cruz, punto, resta, validar, zonas_losa, ApoyoReparto,
    HuecoReparto, Lado, LosaReparto, ZonaBorde, P2,
};
use crate::error::ErrorNervi;
use crate::huecos::{self, HuecoTriangulado};

/// Forma de una carga en planta.
#[derive(Clone, Debug)]
pub enum FormaCarga {
    /// Fuerza concentrada en un punto.
    Puntual(P2),
    /// Carga por unidad de largo sobre el segmento de `p1` a `p2`.
    Lineal(P2, P2),
    /// Carga por unidad de área sobre un polígono simple (convexo o no).
    Zona(Vec<P2>),
}

/// Carga en planta de un grupo (piso). `valor` es la fuerza (puntual), la carga por
/// metro en `p1` y en `p2` (lineal) o la carga por metro cuadrado (zona, solo
/// `valor[0]`), siempre vertical y hacia abajo si es positiva.
#[derive(Clone, Debug)]
pub struct CargaPlanta {
    pub grupo: usize,
    pub forma: FormaCarga,
    pub valor: [f64; 2],
}

/// Tramo de carga trapezoidal que una carga deja sobre un apoyo: de `q_a` en `a` a
/// `q_b` en `b` (por metro), con `a < b` medidas desde `p1` del apoyo.
#[derive(Clone, Copy, Debug, PartialEq)]
pub struct PiezaCarga {
    pub carga: usize,
    pub apoyo: usize,
    pub a: f64,
    pub b: f64,
    pub q_a: f64,
    pub q_b: f64,
}

/// Fuerza concentrada que una carga deja sobre un apoyo en la abscisa `s` (desde
/// `p1` del apoyo).
#[derive(Clone, Copy, Debug, PartialEq)]
pub struct PuntualCarga {
    pub carga: usize,
    pub apoyo: usize,
    pub s: f64,
    pub p: f64,
}

/// Por qué parte de una carga no llega a ningún apoyo.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum MotivoCarga {
    /// Cae fuera de las losas del piso o en un hueco.
    FueraDeLosas,
    /// Cae en una losa que no se reparte (ver los avisos del reparto de la losa).
    LosaSinRepartir,
}

/// Aviso sobre una carga.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub struct AvisoCarga {
    pub carga: usize,
    pub motivo: MotivoCarga,
}

/// Resultado de [`repartir_cargas`].
#[derive(Clone, Debug, Default)]
pub struct RepartoCargas {
    pub piezas: Vec<PiezaCarga>,
    pub puntuales: Vec<PuntualCarga>,
    /// `sin_repartir[k]`: fuerza de la carga `k` que no llega a ningún apoyo.
    pub sin_repartir: Vec<f64>,
    pub avisos: Vec<AvisoCarga>,
}

/// Losa preparada: su contorno, su caja, sus triángulos (para medir lo que cae en
/// ella si no se reparte) y sus zonas tributarias, si se reparte.
struct LosaPreparada {
    grupo: usize,
    contorno: Vec<P2>,
    caja: [f64; 4],
    triangulos: Vec<[P2; 3]>,
    zonas: Option<Vec<ZonaBorde>>,
}

/// Lo que se junta de una carga.
#[derive(Default)]
struct Salida {
    piezas: Vec<PiezaCarga>,
    puntuales: Vec<PuntualCarga>,
    sin_repartir: f64,
    motivos: Vec<MotivoCarga>,
}

impl Salida {
    fn perder(&mut self, f: f64, motivo: MotivoCarga) {
        self.sin_repartir += f;
        if !self.motivos.contains(&motivo) {
            self.motivos.push(motivo);
        }
    }
}

/// ¿Está `p` dentro del polígono convexo antihorario `c`, o a menos de `tol` de él?
fn en_convexo(c: &[P2], p: P2, tol: f64) -> bool {
    let n = c.len();
    (0..n).all(|k| {
        let (a, b) = (c[k], c[(k + 1) % n]);
        let d = resta(b, a);
        let largo = d[0].hypot(d[1]);
        largo == 0.0 || cruz(d, resta(p, a)) / largo >= -tol
    })
}

fn en_triangulos(ts: &[[P2; 3]], p: P2, tol: f64) -> bool {
    ts.iter().any(|t| en_convexo(t, p, tol))
}

/// Intervalo del parámetro `t ∈ [0, 1]` del segmento `p1 + t·d` dentro del polígono
/// convexo antihorario `c` (Cyrus y Beck, *Generalized two- and three-dimensional
/// clipping*, Computers & Graphics 3(1), 1978).
fn recortar_segmento(c: &[P2], p1: P2, d: P2) -> Option<(f64, f64)> {
    let (mut t0, mut t1) = (0.0_f64, 1.0_f64);
    let n = c.len();
    for k in 0..n {
        let (a, b) = (c[k], c[(k + 1) % n]);
        // Interior a la izquierda de a→b: g(t) = cruz(b − a, p(t) − a) ≥ 0.
        let e = resta(b, a);
        let g0 = cruz(e, resta(p1, a));
        let dg = cruz(e, d);
        if dg == 0.0 {
            if g0 < 0.0 {
                return None;
            }
            continue;
        }
        let t = -g0 / dg;
        if dg > 0.0 {
            t0 = t0.max(t);
        } else {
            t1 = t1.min(t);
        }
        if t0 > t1 {
            return None;
        }
    }
    Some((t0, t1))
}

/// Primera zona de la losa que contiene a `p`.
fn zona_de(zonas: &[ZonaBorde], p: P2, tol: f64) -> Option<&ZonaBorde> {
    zonas
        .iter()
        .find(|z| en_convexo(&z.zona, p, tol))
        .or_else(|| {
            // Por redondeo, un punto del borde de la losa puede quedar apenas fuera de
            // todas: va a la zona más cercana.
            zonas.iter().min_by(|a, b| {
                distancia_convexo(&a.zona, p).total_cmp(&distancia_convexo(&b.zona, p))
            })
        })
}

/// Cuánto queda `p` fuera del polígono convexo antihorario `c` (0 si está dentro).
fn distancia_convexo(c: &[P2], p: P2) -> f64 {
    let n = c.len();
    (0..n)
        .map(|k| {
            let (a, b) = (c[k], c[(k + 1) % n]);
            let d = resta(b, a);
            let largo = d[0].hypot(d[1]);
            if largo == 0.0 {
                0.0
            } else {
                (-cruz(d, resta(p, a)) / largo).max(0.0)
            }
        })
        .fold(0.0, f64::max)
}

/// Contexto de un piso: sus apoyos, sus losas y sus huecos.
struct Piso<'a> {
    apoyos: Vec<(usize, &'a ApoyoReparto)>,
    losas: Vec<&'a LosaPreparada>,
    huecos: Vec<&'a HuecoTriangulado>,
    /// Contornos de los huecos, en el orden de `huecos`.
    contornos_huecos: Vec<&'a [P2]>,
}

/// Lo que recibe el apoyo `k` en el punto de abscisa `s` del borde de la zona.
fn puntual_en_borde(z: &ZonaBorde, piso: &Piso, carga: usize, s: f64, p: f64, out: &mut Salida) {
    if let Some((k, la)) = a_apoyo(z, &piso.apoyos, s) {
        out.puntuales.push(PuntualCarga {
            carga,
            apoyo: k,
            s: la.s(z.lado.en(s.clamp(0.0, z.lado.largo))),
            p,
        });
    }
}

/// Tramo trapezoidal sobre el borde de la zona, de `qa` en `sa` a `qb` en `sb`
/// (`sa < sb`), cortado donde cambia el apoyo que cubre el borde.
fn tramo_en_borde(
    z: &ZonaBorde,
    piso: &Piso,
    carga: usize,
    (sa, qa): (f64, f64),
    (sb, qb): (f64, f64),
    out: &mut Salida,
) {
    let mut cortes = vec![sa, sb];
    for &(lo, hi, _) in &z.tramos {
        for x in [lo, hi] {
            if x > sa && x < sb {
                cortes.push(x);
            }
        }
    }
    cortes.sort_by(f64::total_cmp);
    cortes.dedup();
    let q = |s: f64| qa + (qb - qa) * (s - sa) / (sb - sa);
    for par in cortes.windows(2) {
        let (s0, s1) = (par[0], par[1]);
        if s1 <= s0 {
            continue;
        }
        let Some((k, la)) = a_apoyo(z, &piso.apoyos, 0.5 * (s0 + s1)) else {
            continue;
        };
        let (a, b) = (la.s(z.lado.en(s0)), la.s(z.lado.en(s1)));
        let (q0, q1) = (q(s0), q(s1));
        out.piezas.push(if a <= b {
            PiezaCarga {
                carga,
                apoyo: k,
                a,
                b,
                q_a: q0,
                q_b: q1,
            }
        } else {
            PiezaCarga {
                carga,
                apoyo: k,
                a: b,
                b: a,
                q_a: q1,
                q_b: q0,
            }
        });
    }
}

fn repartir_puntual(k: usize, p: P2, f: f64, piso: &Piso, tol: f64) -> Salida {
    let mut out = Salida::default();
    // Sobre el eje de una viga o de un muro: la recibe entera.
    for &(i, ap) in &piso.apoyos {
        let la = Lado::new(ap.p1, ap.p2);
        let s = la.s(p);
        if la.t(p).abs() <= tol && s >= -tol && s <= la.largo + tol {
            out.puntuales.push(PuntualCarga {
                carga: k,
                apoyo: i,
                s: s.clamp(0.0, la.largo),
                p: f,
            });
            return out;
        }
    }
    if huecos_contienen(piso, p, tol) {
        out.perder(f, MotivoCarga::FueraDeLosas);
        return out;
    }
    for losa in &piso.losas {
        if !en_caja(&losa.caja, p, tol) || !en_triangulos(&losa.triangulos, p, tol) {
            continue;
        }
        match losa.zonas.as_deref().and_then(|zs| zona_de(zs, p, tol)) {
            Some(z) => puntual_en_borde(z, piso, k, z.lado.s(p), f, &mut out),
            None => out.perder(f, MotivoCarga::LosaSinRepartir),
        }
        return out;
    }
    out.perder(f, MotivoCarga::FueraDeLosas);
    out
}

/// ¿Cae `p` dentro de un hueco? Un punto sobre el borde del hueco (a menos de
/// `tol`) sigue sobre la losa.
fn huecos_contienen(piso: &Piso, p: P2, tol: f64) -> bool {
    piso.huecos
        .iter()
        .zip(&piso.contornos_huecos)
        .any(|(h, c)| {
            en_caja(&h.caja, p, 0.0)
                && en_triangulos(&h.triangulos, p, 0.0)
                && distancia_al_contorno(c, p) > tol
        })
}

/// Distancia de `p` al contorno cerrado `c`.
fn distancia_al_contorno(c: &[P2], p: P2) -> f64 {
    let n = c.len();
    (0..n)
        .map(|k| {
            let (a, b) = (c[k], c[(k + 1) % n]);
            let d = resta(b, a);
            let l2 = punto(d, d);
            let t = if l2 > 0.0 {
                (punto(resta(p, a), d) / l2).clamp(0.0, 1.0)
            } else {
                0.0
            };
            let q = resta(p, [a[0] + t * d[0], a[1] + t * d[1]]);
            q[0].hypot(q[1])
        })
        .fold(f64::INFINITY, f64::min)
}

fn en_caja(c: &[f64; 4], p: P2, tol: f64) -> bool {
    p[0] >= c[0] - tol && p[0] <= c[2] + tol && p[1] >= c[1] - tol && p[1] <= c[3] + tol
}

/// Intervalos de `[0, 1]` que quedan después de quitar `quitar`.
fn restar_intervalo(libres: &mut Vec<(f64, f64)>, quitar: (f64, f64)) {
    let mut nuevos = Vec::with_capacity(libres.len() + 1);
    for &(a, b) in libres.iter() {
        if quitar.1 <= a || quitar.0 >= b {
            nuevos.push((a, b));
            continue;
        }
        if quitar.0 > a {
            nuevos.push((a, quitar.0));
        }
        if quitar.1 < b {
            nuevos.push((quitar.1, b));
        }
    }
    *libres = nuevos;
}

fn repartir_lineal(
    k: usize,
    p1: P2,
    p2: P2,
    (q1, q2): (f64, f64),
    metros: f64,
    piso: &Piso,
    tol: f64,
) -> Salida {
    let mut out = Salida::default();
    let d = resta(p2, p1);
    let largo = d[0].hypot(d[1]);
    let en = |t: f64| [p1[0] + t * d[0], p1[1] + t * d[1]];
    let q = |t: f64| q1 + (q2 - q1) * t;
    // Fuerza de la parte [ta, tb] (kN): integral exacta de q, lineal.
    let fuerza = |ta: f64, tb: f64| 0.5 * (q(ta) + q(tb)) * (tb - ta) * largo * metros;
    let mut libres: Vec<(f64, f64)> = vec![(0.0, 1.0)];
    // 1. Partes sobre el eje de una viga o de un muro: las recibe ese elemento.
    for &(i, ap) in &piso.apoyos {
        if libres.is_empty() {
            break;
        }
        let la = Lado::new(ap.p1, ap.p2);
        if la.t(p1).abs() > tol || la.t(p2).abs() > tol {
            continue;
        }
        let (u1, u2) = (
            punto(resta(ap.p1, p1), d) / (largo * largo),
            punto(resta(ap.p2, p1), d) / (largo * largo),
        );
        let (lo, hi) = (u1.min(u2).max(0.0), u1.max(u2).min(1.0));
        if (hi - lo) * largo <= tol {
            continue;
        }
        let tomar: Vec<(f64, f64)> = libres
            .iter()
            .map(|&(a, b)| (a.max(lo), b.min(hi)))
            .filter(|&(a, b)| (b - a) * largo > 0.0)
            .collect();
        for (ta, tb) in tomar {
            restar_intervalo(&mut libres, (ta, tb));
            let (sa, sb) = (la.s(en(ta)), la.s(en(tb)));
            let (a, b, qa, qb) = if sa <= sb {
                (sa, sb, q(ta), q(tb))
            } else {
                (sb, sa, q(tb), q(ta))
            };
            out.piezas.push(PiezaCarga {
                carga: k,
                apoyo: i,
                a: a.max(0.0),
                b: b.min(la.largo),
                q_a: qa,
                q_b: qb,
            });
        }
    }
    if libres.is_empty() {
        return out;
    }
    // 2. El resto se corta donde cruza los bordes de las zonas, de las losas y de los
    // huecos, y cada parte va a la zona que contiene su punto medio.
    let mut cortes: Vec<f64> = libres.iter().flat_map(|&(a, b)| [a, b]).collect();
    let mut agregar = |c: &[P2]| {
        if let Some((a, b)) = recortar_segmento(c, p1, d) {
            cortes.extend([a, b]);
        }
    };
    for losa in &piso.losas {
        match &losa.zonas {
            Some(zs) => zs.iter().for_each(|z| agregar(&z.zona)),
            None => losa.triangulos.iter().for_each(|t| agregar(t)),
        }
    }
    for h in &piso.huecos {
        h.triangulos.iter().for_each(|t| agregar(t));
    }
    cortes.sort_by(f64::total_cmp);
    cortes.dedup();
    for &(a, b) in &libres {
        let dentro: Vec<f64> = std::iter::once(a)
            .chain(cortes.iter().copied().filter(|&c| c > a && c < b))
            .chain(std::iter::once(b))
            .collect();
        for par in dentro.windows(2) {
            let (ta, tb) = (par[0], par[1]);
            if tb <= ta {
                continue;
            }
            let f = fuerza(ta, tb);
            let medio = en(0.5 * (ta + tb));
            if huecos_contienen(piso, medio, tol) {
                out.perder(f, MotivoCarga::FueraDeLosas);
                continue;
            }
            let Some(losa) = piso
                .losas
                .iter()
                .find(|l| en_caja(&l.caja, medio, tol) && en_triangulos(&l.triangulos, medio, tol))
            else {
                out.perder(f, MotivoCarga::FueraDeLosas);
                continue;
            };
            let Some(z) = losa.zonas.as_deref().and_then(|zs| zona_de(zs, medio, tol)) else {
                out.perder(f, MotivoCarga::LosaSinRepartir);
                continue;
            };
            let (sa, sb) = (z.lado.s(en(ta)), z.lado.s(en(tb)));
            if (sb - sa).abs() <= tol {
                puntual_en_borde(z, piso, k, 0.5 * (sa + sb), f, &mut out);
                continue;
            }
            // q por metro de borde: la parte mide (tb − ta)·L y se proyecta en |sb − sa|.
            let factor = (tb - ta) * largo / (sb - sa).abs();
            let (qa, qb) = (q(ta) * factor, q(tb) * factor);
            let (ini, fin) = if sa < sb {
                ((sa, qa), (sb, qb))
            } else {
                ((sb, qb), (sa, qa))
            };
            tramo_en_borde(z, piso, k, ini, fin, &mut out);
        }
    }
    out
}

fn repartir_zona(k: usize, contorno: &[P2], q: f64, metros: f64, piso: &Piso, tol: f64) -> Salida {
    let mut out = Salida::default();
    let triangulos = huecos::triangular(contorno);
    let caja = huecos::caja(contorno);
    let area_total = area_con_signo(contorno).abs();
    let mut repartida = 0.0;
    let mut en_sin_repartir = 0.0;
    for losa in piso
        .losas
        .iter()
        .filter(|l| huecos::cajas_se_tocan(&caja, &l.caja))
    {
        let Some(zonas) = &losa.zonas else {
            // Lo que cae en una losa que no se reparte.
            for t in &triangulos {
                let r = huecos::dentro_de_triangulo(&losa.contorno, t);
                if r.len() >= 3 {
                    en_sin_repartir += area_con_signo(&r).abs();
                }
            }
            continue;
        };
        for z in zonas {
            let le = z.lado;
            // Partes R ∩ T (convexas) en coordenadas del borde, y de cada una lo que
            // cae en los huecos.
            let mut partes: Vec<Vec<P2>> = Vec::new();
            let mut en_huecos: Vec<Vec<P2>> = Vec::new();
            for t in &triangulos {
                let r = huecos::dentro_de_triangulo(&z.zona, t);
                if r.len() < 3 || area_con_signo(&r).abs() <= tol * tol {
                    continue;
                }
                repartida += area_con_signo(&r).abs();
                let cr = huecos::caja(&r);
                for h in piso
                    .huecos
                    .iter()
                    .filter(|h| huecos::cajas_se_tocan(&cr, &h.caja))
                {
                    for th in &h.triangulos {
                        let rh = huecos::dentro_de_triangulo(&r, th);
                        if rh.len() >= 3 && area_con_signo(&rh).abs() > tol * tol {
                            repartida -= area_con_signo(&rh).abs();
                            en_huecos.push(rh.iter().map(|&p| [le.s(p), le.t(p)]).collect());
                        }
                    }
                }
                partes.push(r.iter().map(|&p| [le.s(p), le.t(p)]).collect());
            }
            if partes.is_empty() {
                continue;
            }
            let mut cortes: Vec<f64> = partes
                .iter()
                .chain(&en_huecos)
                .flat_map(|r| r.iter().map(|p| p[0]))
                .collect();
            let smin = cortes.iter().copied().fold(f64::INFINITY, f64::min);
            let smax = cortes.iter().copied().fold(f64::NEG_INFINITY, f64::max);
            for &(lo, hi, _) in &z.tramos {
                for x in [lo, hi] {
                    if x > smin && x < smax {
                        cortes.push(x);
                    }
                }
            }
            cortes.sort_by(f64::total_cmp);
            cortes.dedup();
            // q por unidad de ancho del modelo -> por metro de borde.
            let qm = q * metros;
            for par in cortes.windows(2) {
                let (sa, sb) = (par[0], par[1]);
                if sb <= sa {
                    continue;
                }
                let (mut wa, mut wb) = (0.0, 0.0);
                for r in &partes {
                    let (a, b) = anchos(r, sa, sb);
                    wa += a;
                    wb += b;
                }
                for r in &en_huecos {
                    let (a, b) = anchos(r, sa, sb);
                    wa -= a;
                    wb -= b;
                }
                let (wa, wb) = (wa.max(0.0), wb.max(0.0));
                if wa <= tol && wb <= tol {
                    continue;
                }
                tramo_en_borde(z, piso, k, (sa, qm * wa), (sb, qm * wb), &mut out);
            }
        }
    }
    let m2 = metros * metros;
    if en_sin_repartir > tol * tol {
        out.perder(q * en_sin_repartir * m2, MotivoCarga::LosaSinRepartir);
    }
    let fuera = area_total - repartida - en_sin_repartir;
    if fuera > tol * area_total.sqrt().max(tol) {
        out.perder(q * fuera * m2, MotivoCarga::FueraDeLosas);
    }
    out
}

/// Reparte las `cargas` en planta a los apoyos de su piso, con las mismas losas,
/// apoyos, huecos y tolerancia que [`super::repartir_con_huecos`]. `metros` es el
/// largo en metros de la unidad de longitud de las coordenadas: las cargas lineales
/// van en kN/m, las de zona en kN/m² y las puntuales en kN, y los tramos salen en
/// kN/m con las fuerzas en kN.
pub fn repartir_cargas(
    losas: &[LosaReparto],
    apoyos: &[ApoyoReparto],
    huecos_piso: &[HuecoReparto],
    cargas: &[CargaPlanta],
    metros: f64,
    tol: f64,
) -> Result<RepartoCargas, ErrorNervi> {
    if !(metros.is_finite() && metros > 0.0) {
        return Err(ErrorNervi::ModeloInvalido(
            "la unidad de longitud del reparto tiene que ser positiva".into(),
        ));
    }
    // Las mismas comprobaciones que el reparto de las losas.
    validar(losas, apoyos, huecos_piso, tol)?;
    for (k, c) in cargas.iter().enumerate() {
        let finito = |p: &P2| p.iter().all(|x| x.is_finite());
        let valido = c.valor.iter().all(|x| x.is_finite())
            && match &c.forma {
                FormaCarga::Puntual(p) => finito(p),
                FormaCarga::Lineal(a, b) => finito(a) && finito(b) && a != b,
                FormaCarga::Zona(z) => {
                    z.len() >= 3 && z.iter().all(finito) && area_con_signo(z) != 0.0
                }
            };
        if !valido {
            return Err(ErrorNervi::ModeloInvalido(format!(
                "la carga {k} no es válida (coordenadas o valores no finitos, segmento \
                 sin largo o zona sin área)"
            )));
        }
    }
    let preparadas: Vec<LosaPreparada> = losas
        .par_iter()
        .enumerate()
        .map(|(k, l)| {
            let del_piso: Vec<(usize, &ApoyoReparto)> = apoyos
                .iter()
                .enumerate()
                .filter(|(_, a)| a.grupo == l.grupo)
                .collect();
            let mut avisos = Vec::new();
            LosaPreparada {
                grupo: l.grupo,
                contorno: l.contorno.clone(),
                caja: huecos::caja(&l.contorno),
                triangulos: huecos::triangular(&l.contorno),
                zonas: zonas_losa(k, l, &del_piso, tol, &mut avisos),
            }
        })
        .collect();
    let huecos_t: Vec<(usize, HuecoTriangulado)> = huecos_piso
        .iter()
        .map(|h| (h.grupo, HuecoTriangulado::new(&h.contorno)))
        .collect();
    let piso_de = |g: usize| Piso {
        apoyos: apoyos
            .iter()
            .enumerate()
            .filter(|(_, a)| a.grupo == g)
            .collect(),
        losas: preparadas.iter().filter(|l| l.grupo == g).collect(),
        huecos: huecos_t
            .iter()
            .filter(|(gh, _)| *gh == g)
            .map(|(_, h)| h)
            .collect(),
        contornos_huecos: huecos_piso
            .iter()
            .filter(|h| h.grupo == g)
            .map(|h| h.contorno.as_slice())
            .collect(),
    };
    let mut grupos: Vec<usize> = cargas.iter().map(|c| c.grupo).collect();
    grupos.sort_unstable();
    grupos.dedup();
    let pisos: Vec<(usize, Piso)> = grupos.iter().map(|&g| (g, piso_de(g))).collect();
    let salidas: Vec<Salida> = cargas
        .par_iter()
        .enumerate()
        .map(|(k, c)| {
            let Some((_, piso)) = pisos.iter().find(|(g, _)| *g == c.grupo) else {
                return Salida::default();
            };
            match &c.forma {
                FormaCarga::Puntual(p) => repartir_puntual(k, *p, c.valor[0], piso, tol),
                FormaCarga::Lineal(a, b) => {
                    repartir_lineal(k, *a, *b, (c.valor[0], c.valor[1]), metros, piso, tol)
                }
                FormaCarga::Zona(z) => repartir_zona(k, z, c.valor[0], metros, piso, tol),
            }
        })
        .collect();
    let mut r = RepartoCargas::default();
    for (k, s) in salidas.into_iter().enumerate() {
        r.piezas.extend(s.piezas);
        r.puntuales.extend(s.puntuales);
        r.sin_repartir.push(s.sin_repartir);
        r.avisos.extend(
            s.motivos
                .into_iter()
                .map(|motivo| AvisoCarga { carga: k, motivo }),
        );
    }
    Ok(r)
}

#[cfg(test)]
mod pruebas {
    use super::*;

    #[test]
    fn segmento_en_cuadrado() {
        let c = [[0.0, 0.0], [2.0, 0.0], [2.0, 2.0], [0.0, 2.0]];
        let (a, b) = recortar_segmento(&c, [-1.0, 1.0], [4.0, 0.0]).unwrap_or((9.0, 9.0));
        assert!((a - 0.25).abs() < 1e-15 && (b - 0.75).abs() < 1e-15);
        assert!(recortar_segmento(&c, [-1.0, 3.0], [4.0, 0.0]).is_none());
    }

    #[test]
    fn intervalos() {
        let mut l = vec![(0.0, 1.0)];
        restar_intervalo(&mut l, (0.2, 0.4));
        restar_intervalo(&mut l, (0.9, 1.0));
        assert_eq!(l, vec![(0.0, 0.2), (0.4, 0.9)]);
    }
}
