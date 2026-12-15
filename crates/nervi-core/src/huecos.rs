// SPDX-License-Identifier: GPL-3.0-or-later
//! Huecos en las losas (issue #148): geometría con la que una abertura declarada en
//! un piso descuenta su área de las losas que toca.
//!
//! Un hueco es un polígono simple en planta, convexo o no. Para recortarlo se lo
//! divide en triángulos ([`triangular`], método de las orejas: Meisters, *Polygons
//! have ears*, Amer. Math. Monthly 82(6), 1975; O'Rourke, *Computational Geometry
//! in C*, 2.ª ed., §1.6). Cada triángulo es convexo, así que la parte de cualquier
//! polígono que cae dentro de él sale de recortarlo con los tres semiplanos de sus
//! lados (Sutherland y Hodgman, *Reentrant polygon clipping*, CACM 17(1), 1974). Si
//! el polígono recortado no es convexo, el resultado puede tener lados de ida y
//! vuelta sobre el borde del triángulo, que no suman área: el área con signo del
//! resultado es exactamente la de la intersección.
//!
//! Los triángulos de un hueco no se superponen y su unión es el hueco, así que el
//! área que un hueco le quita a una losa es la suma de las áreas de la losa dentro
//! de cada triángulo ([`area_quitada`]). Los huecos de un mismo piso no se tocan
//! (lo controla el formato `.nrv`), así que las áreas de varios huecos se suman.

/// Punto en planta.
pub type P2 = [f64; 2];

fn resta(a: P2, b: P2) -> P2 {
    [a[0] - b[0], a[1] - b[1]]
}

fn cruz(a: P2, b: P2) -> f64 {
    a[0] * b[1] - a[1] * b[0]
}

/// Área con signo (fórmula de Gauss): positiva si el contorno es antihorario.
pub fn area_con_signo(p: &[P2]) -> f64 {
    let n = p.len();
    0.5 * (0..n).map(|k| cruz(p[k], p[(k + 1) % n])).sum::<f64>()
}

/// ¿Está `p` dentro del triángulo antihorario `a b c` o sobre su borde?
fn en_triangulo(p: P2, a: P2, b: P2, c: P2) -> bool {
    cruz(resta(b, a), resta(p, a)) >= 0.0
        && cruz(resta(c, b), resta(p, b)) >= 0.0
        && cruz(resta(a, c), resta(p, c)) >= 0.0
}

/// Triángulos (antihorarios) que cubren el polígono simple `poligono` sin
/// superponerse, por el método de las orejas. Los vértices alineados con sus
/// vecinos se saltean (no encierran área). Un polígono sin área no da triángulos.
pub fn triangular(poligono: &[P2]) -> Vec<[P2; 3]> {
    let mut v: Vec<P2> = poligono.to_vec();
    if area_con_signo(&v) < 0.0 {
        v.reverse();
    }
    let mut salida = Vec::with_capacity(v.len().saturating_sub(2));
    while v.len() > 3 {
        let m = v.len();
        let previo = |k: usize| v[(k + m - 1) % m];
        let siguiente = |k: usize| v[(k + 1) % m];
        // Un vértice alineado con sus vecinos se quita sin cortar nada.
        if let Some(k) = (0..m).find(|&k| {
            let (a, b, c) = (previo(k), v[k], siguiente(k));
            cruz(resta(b, a), resta(c, b)) == 0.0
        }) {
            v.remove(k);
            continue;
        }
        // Oreja: vértice convexo cuyo triángulo no contiene otro vértice.
        let oreja = (0..m).find(|&k| {
            let (a, b, c) = (previo(k), v[k], siguiente(k));
            cruz(resta(b, a), resta(c, b)) > 0.0
                && (0..m).all(|j| {
                    let q = v[j];
                    j == k
                        || j == (k + 1) % m
                        || j == (k + m - 1) % m
                        || q == a
                        || q == b
                        || q == c
                        || !en_triangulo(q, a, b, c)
                })
        });
        // Todo polígono simple con más de tres vértices tiene al menos dos orejas
        // (Meisters, 1975); si el redondeo no deja ver ninguna, se corta el primer
        // vértice convexo, que es la mejor aproximación posible.
        let k = match oreja {
            Some(k) => k,
            None => match (0..m)
                .find(|&k| cruz(resta(v[k], previo(k)), resta(siguiente(k), v[k])) > 0.0)
            {
                Some(k) => k,
                None => return salida,
            },
        };
        salida.push([previo(k), v[k], siguiente(k)]);
        v.remove(k);
    }
    if v.len() == 3 && area_con_signo(&v) > 0.0 {
        salida.push([v[0], v[1], v[2]]);
    }
    salida
}

/// Recorta `poligono` con el semiplano `g(p) ≤ 0`, `g` afín (Sutherland y Hodgman).
pub(crate) fn recortar(poligono: &[P2], g: impl Fn(P2) -> f64) -> Vec<P2> {
    let n = poligono.len();
    let mut salida = Vec::with_capacity(n + 1);
    for k in 0..n {
        let a = poligono[k];
        let b = poligono[(k + 1) % n];
        let (ga, gb) = (g(a), g(b));
        if ga <= 0.0 {
            salida.push(a);
        }
        if (ga < 0.0 && gb > 0.0) || (ga > 0.0 && gb < 0.0) {
            let r = ga / (ga - gb);
            salida.push([a[0] + r * (b[0] - a[0]), a[1] + r * (b[1] - a[1])]);
        }
    }
    salida
}

/// La parte de `poligono` dentro del triángulo antihorario `t`. Si `poligono` es
/// convexo, el resultado es el polígono convexo de la intersección; si no, puede
/// tener lados de ida y vuelta, pero su área con signo es la de la intersección.
pub fn dentro_de_triangulo(poligono: &[P2], t: &[P2; 3]) -> Vec<P2> {
    let mut r = poligono.to_vec();
    for k in 0..3 {
        let (a, b) = (t[k], t[(k + 1) % 3]);
        // Interior a la izquierda de a→b: cruz(b − a, p − a) ≥ 0.
        r = recortar(&r, |p| -cruz(resta(b, a), resta(p, a)));
        if r.is_empty() {
            break;
        }
    }
    r
}

/// Caja `[xmin, ymin, xmax, ymax]` de unos puntos.
pub fn caja(puntos: &[P2]) -> [f64; 4] {
    puntos.iter().fold(
        [
            f64::INFINITY,
            f64::INFINITY,
            f64::NEG_INFINITY,
            f64::NEG_INFINITY,
        ],
        |c, p| {
            [
                c[0].min(p[0]),
                c[1].min(p[1]),
                c[2].max(p[0]),
                c[3].max(p[1]),
            ]
        },
    )
}

/// ¿Se superponen dos cajas (con el borde incluido)?
pub fn cajas_se_tocan(a: &[f64; 4], b: &[f64; 4]) -> bool {
    a[0] <= b[2] && b[0] <= a[2] && a[1] <= b[3] && b[1] <= a[3]
}

/// Un hueco preparado para recortar: sus triángulos y su caja.
#[derive(Clone, Debug)]
pub struct HuecoTriangulado {
    pub triangulos: Vec<[P2; 3]>,
    pub caja: [f64; 4],
}

impl HuecoTriangulado {
    pub fn new(contorno: &[P2]) -> HuecoTriangulado {
        HuecoTriangulado {
            triangulos: triangular(contorno),
            caja: caja(contorno),
        }
    }
}

/// Área (positiva) de `poligono` que cae dentro de los huecos. Los huecos no se
/// superponen entre sí, así que es el área que pierde la losa.
pub fn area_quitada<'a>(
    poligono: &[P2],
    huecos: impl IntoIterator<Item = &'a HuecoTriangulado>,
) -> f64 {
    let c = caja(poligono);
    let mut total = 0.0;
    for h in huecos.into_iter().filter(|h| cajas_se_tocan(&c, &h.caja)) {
        for t in &h.triangulos {
            let r = dentro_de_triangulo(poligono, t);
            if r.len() >= 3 {
                total += area_con_signo(&r).abs();
            }
        }
    }
    total
}

/// La parte de `poligono` (simple, convexo o no) que queda fuera de los `huecos`,
/// como polígonos convexos antihorarios que no se superponen. Sirve para dibujar
/// una losa con sus huecos recortados. Se triangula el polígono y a cada pieza se le
/// resta cada triángulo de los huecos: `C \ T` (con `C` y `T` convexos) son las
/// piezas convexas `C ∩ {g_k > 0} ∩ {g_j ≤ 0, j < k}`, con `g_k ≤ 0` el semiplano
/// interior del lado `k` de `T`. Las piezas sin área (menos de `tol²`) se descartan.
pub fn restar(poligono: &[P2], huecos: &[HuecoTriangulado], tol: f64) -> Vec<Vec<P2>> {
    let mut piezas: Vec<Vec<P2>> = triangular(poligono).iter().map(|t| t.to_vec()).collect();
    let c = caja(poligono);
    for h in huecos.iter().filter(|h| cajas_se_tocan(&c, &h.caja)) {
        for t in &h.triangulos {
            let ct = caja(t);
            let mut nuevas = Vec::with_capacity(piezas.len());
            for pieza in piezas {
                if !cajas_se_tocan(&caja(&pieza), &ct) {
                    nuevas.push(pieza);
                    continue;
                }
                let mut resto = pieza;
                for k in 0..3 {
                    let (a, b) = (t[k], t[(k + 1) % 3]);
                    // Fuera del lado k: cruz(b − a, p − a) ≤ 0.
                    let fuera = recortar(&resto, |p| cruz(resta(b, a), resta(p, a)));
                    if fuera.len() >= 3 && area_con_signo(&fuera).abs() > tol * tol {
                        nuevas.push(fuera);
                    }
                    resto = recortar(&resto, |p| -cruz(resta(b, a), resta(p, a)));
                    if resto.len() < 3 {
                        break;
                    }
                }
            }
            piezas = nuevas;
        }
    }
    piezas
}

#[cfg(test)]
mod pruebas {
    use super::*;

    #[test]
    fn triangular_una_l() {
        let l = [
            [0.0, 0.0],
            [4.0, 0.0],
            [4.0, 1.0],
            [1.0, 1.0],
            [1.0, 3.0],
            [0.0, 3.0],
        ];
        let t = triangular(&l);
        assert_eq!(t.len(), 4);
        let suma: f64 = t.iter().map(|x| area_con_signo(x)).sum();
        assert!((suma - 6.0).abs() < 1e-14);
        assert!(t.iter().all(|x| area_con_signo(x) > 0.0));
    }

    #[test]
    fn restar_un_hueco_centrado() {
        let losa = [[0.0, 0.0], [4.0, 0.0], [4.0, 4.0], [0.0, 4.0]];
        let h = [HuecoTriangulado::new(&[
            [1.0, 1.0],
            [3.0, 1.0],
            [3.0, 3.0],
            [1.0, 3.0],
        ])];
        let piezas = restar(&losa, &h, 1e-9);
        let suma: f64 = piezas.iter().map(|p| area_con_signo(p)).sum();
        assert!((suma - 12.0).abs() < 1e-12);
        assert!(piezas.iter().all(|p| area_con_signo(p) > 0.0));
    }

    #[test]
    fn triangular_horario_y_alineados() {
        // Cuadrado horario con un punto en medio de un lado.
        let c = [[0.0, 0.0], [0.0, 2.0], [2.0, 2.0], [2.0, 0.0], [1.0, 0.0]];
        let t = triangular(&c);
        let suma: f64 = t.iter().map(|x| area_con_signo(x)).sum();
        assert!((suma - 4.0).abs() < 1e-14);
    }
}
