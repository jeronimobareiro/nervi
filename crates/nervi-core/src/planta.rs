// SPDX-License-Identifier: GPL-3.0-or-later
//! Geometría en planta para las herramientas de dibujo del edificio (#73, #31).
//!
//! - [`pano_en`]: el paño cerrado por vigas y muros que contiene un punto (la
//!   herramienta *Losa* crea la losa con un clic adentro).
//! - [`cruces`]: los cruces entre segmentos (columnas en los cruces de los ejes).
//! - [`partir`]: dónde cortar un segmento en los puntos que caen sobre él (una viga
//!   dibujada de punta a punta se parte en cada columna).
//! - [`panos`] y [`panos_libres`]: todos los paños de la planta, o los que todavía no
//!   tienen losa (*Losas automáticas*, M16 de la Idea 5); con
//!   [`panos_libres_con_huecos`], salteando los que tapa un hueco (#148).
//! - [`vigas_entre_columnas`]: las vigas sobre los ejes entre columnas consecutivas
//!   (*Vigas automáticas*, M15 de la Idea 5).
//!
//! El paño se busca en el grafo plano de los segmentos partidos en sus cruces: se
//! quitan las puntas sueltas (vértices de grado 1), se tira un rayo desde el punto
//! hasta el primer lado que toca y se recorre la cara que queda a la izquierda,
//! tomando en cada vértice el lado siguiente en sentido horario desde el que se
//! llegó (recorrido de caras de una subdivisión plana; de Berg, Cheong, van Kreveld
//! y Overmars, *Computational Geometry*, 3.ª ed., §2.2). Si la cara es la exterior
//! (área con signo negativa) no hay paño. Las islas dentro del paño no cuentan.

use crate::huecos::{area_con_signo, area_quitada, HuecoTriangulado};
use crate::numeros::piso_i64;
use std::collections::HashMap;

fn sub(a: [f64; 2], b: [f64; 2]) -> [f64; 2] {
    [a[0] - b[0], a[1] - b[1]]
}

fn cruz(a: [f64; 2], b: [f64; 2]) -> f64 {
    a[0] * b[1] - a[1] * b[0]
}

fn largo(a: [f64; 2]) -> f64 {
    a[0].hypot(a[1])
}

/// Parámetros `(t, u)` del cruce de los segmentos `a` y `b`, si se cruzan (con los
/// extremos incluidos, a menos de `tol` en largo).
fn cruce(a: [[f64; 2]; 2], b: [[f64; 2]; 2], tol: f64) -> Option<(f64, f64)> {
    let r = sub(a[1], a[0]);
    let s = sub(b[1], b[0]);
    let (lr, ls) = (largo(r), largo(s));
    let den = cruz(r, s);
    if lr == 0.0 || ls == 0.0 || den.abs() <= 1e-12 * lr * ls {
        return None;
    }
    let q = sub(b[0], a[0]);
    let t = cruz(q, s) / den;
    let u = cruz(q, r) / den;
    let (et, eu) = (tol / lr, tol / ls);
    ((-et..=1.0 + et).contains(&t) && (-eu..=1.0 + eu).contains(&u))
        .then(|| (t.clamp(0.0, 1.0), u.clamp(0.0, 1.0)))
}

/// Parámetro del punto `p` sobre el segmento `s` si está a menos de `tol` de él.
fn sobre(p: [f64; 2], s: [[f64; 2]; 2], tol: f64) -> Option<f64> {
    let d = sub(s[1], s[0]);
    let l2 = d[0] * d[0] + d[1] * d[1];
    if l2 == 0.0 {
        return None;
    }
    let t = (sub(p, s[0])[0] * d[0] + sub(p, s[0])[1] * d[1]) / l2;
    let q = [s[0][0] + t * d[0], s[0][1] + t * d[1]];
    let et = tol / l2.sqrt();
    ((-et..=1.0 + et).contains(&t) && largo(sub(p, q)) <= tol).then(|| t.clamp(0.0, 1.0))
}

/// Dónde partir el segmento `s` en los `puntos` que caen sobre él (a menos de `tol`),
/// sin contar sus extremos: parámetros entre 0 y 1, ordenados y sin repetir.
pub fn partir(s: [[f64; 2]; 2], puntos: &[[f64; 2]], tol: f64) -> Vec<f64> {
    let l = largo(sub(s[1], s[0]));
    if l == 0.0 {
        return Vec::new();
    }
    let et = tol / l;
    let mut ts: Vec<f64> = puntos
        .iter()
        .filter_map(|&p| sobre(p, s, tol))
        .filter(|&t| t > et && t < 1.0 - et)
        .collect();
    ts.sort_by(f64::total_cmp);
    ts.dedup_by(|a, b| (*a - *b) <= et);
    ts
}

/// Cruces entre los segmentos (cada par una vez), sin repetir puntos a menos de `tol`.
pub fn cruces(segmentos: &[[[f64; 2]; 2]], tol: f64) -> Vec<[f64; 2]> {
    let mut salida = Vertices::new(tol);
    for i in 0..segmentos.len() {
        for j in i + 1..segmentos.len() {
            if let Some((t, _)) = cruce(segmentos[i], segmentos[j], tol) {
                let [a, b] = segmentos[i];
                salida.indice([a[0] + t * (b[0] - a[0]), a[1] + t * (b[1] - a[1])]);
            }
        }
    }
    salida.puntos
}

/// Vértices únicos a menos de `tol` (grilla de celdas de lado `tol`).
struct Vertices {
    tol: f64,
    puntos: Vec<[f64; 2]>,
    celdas: HashMap<(i64, i64), Vec<usize>>,
}

impl Vertices {
    fn new(tol: f64) -> Self {
        Self {
            tol: tol.max(f64::MIN_POSITIVE),
            puntos: Vec::new(),
            celdas: HashMap::new(),
        }
    }

    fn celda(&self, p: [f64; 2]) -> (i64, i64) {
        (piso_i64(p[0] / self.tol), piso_i64(p[1] / self.tol))
    }

    fn indice(&mut self, p: [f64; 2]) -> usize {
        let (i, j) = self.celda(p);
        for di in -1..=1 {
            for dj in -1..=1 {
                if let Some(v) = self.celdas.get(&(i + di, j + dj)) {
                    for &k in v {
                        if largo(sub(self.puntos[k], p)) <= self.tol {
                            return k;
                        }
                    }
                }
            }
        }
        let k = self.puntos.len();
        self.puntos.push(p);
        self.celdas.entry((i, j)).or_default().push(k);
        k
    }
}

/// Una cara del grafo: sus vértices y los semilados que la recorren.
type Cara = (Vec<usize>, Vec<(usize, usize)>);

/// Grafo plano de los segmentos partidos en sus cruces, sin puntas sueltas: los
/// vértices, sus vecinos ordenados por ángulo (antihorario) y la cantidad de lados
/// antes de quitar las puntas.
struct Grafo {
    pts: Vec<[f64; 2]>,
    vecinos: Vec<Vec<usize>>,
    nlados: usize,
}

impl Grafo {
    fn new(segmentos: &[[[f64; 2]; 2]], tol: f64) -> Self {
        // 1. Partir cada segmento en sus cruces con los demás.
        let n = segmentos.len();
        let mut cortes: Vec<Vec<f64>> = vec![vec![0.0, 1.0]; n];
        for i in 0..n {
            let [a, b] = segmentos[i];
            let (x0, x1) = (a[0].min(b[0]) - tol, a[0].max(b[0]) + tol);
            let (y0, y1) = (a[1].min(b[1]) - tol, a[1].max(b[1]) + tol);
            for j in i + 1..n {
                let [c, d] = segmentos[j];
                if c[0].max(d[0]) < x0
                    || c[0].min(d[0]) > x1
                    || c[1].max(d[1]) < y0
                    || c[1].min(d[1]) > y1
                {
                    continue;
                }
                if let Some((t, u)) = cruce(segmentos[i], segmentos[j], tol) {
                    cortes[i].push(t);
                    cortes[j].push(u);
                } else {
                    // Superpuestos o colineales: los extremos de uno parten al otro.
                    for q in [c, d] {
                        if let Some(t) = sobre(q, segmentos[i], tol) {
                            cortes[i].push(t);
                        }
                    }
                    for q in [a, b] {
                        if let Some(u) = sobre(q, segmentos[j], tol) {
                            cortes[j].push(u);
                        }
                    }
                }
            }
        }
        // 2. Vértices y lados únicos.
        let mut vert = Vertices::new(tol);
        let mut lados: Vec<(usize, usize)> = Vec::new();
        for (i, ts) in cortes.iter_mut().enumerate() {
            ts.sort_by(f64::total_cmp);
            let [a, b] = segmentos[i];
            let mut anterior: Option<usize> = None;
            for &t in ts.iter() {
                let k = vert.indice([a[0] + t * (b[0] - a[0]), a[1] + t * (b[1] - a[1])]);
                if let Some(j) = anterior {
                    if j != k {
                        lados.push((j.min(k), j.max(k)));
                    }
                }
                anterior = Some(k);
            }
        }
        lados.sort_unstable();
        lados.dedup();
        let pts = vert.puntos;
        let nv = pts.len();
        // 3. Quitar las puntas sueltas (grado 1) hasta que no quede ninguna.
        let mut vecinos: Vec<Vec<usize>> = vec![Vec::new(); nv];
        for &(a, b) in &lados {
            vecinos[a].push(b);
            vecinos[b].push(a);
        }
        let mut pila: Vec<usize> = (0..nv).filter(|&v| vecinos[v].len() == 1).collect();
        while let Some(v) = pila.pop() {
            if vecinos[v].len() != 1 {
                continue;
            }
            let w = vecinos[v][0];
            vecinos[v].clear();
            vecinos[w].retain(|&x| x != v);
            if vecinos[w].len() == 1 {
                pila.push(w);
            }
        }
        // 4. Vecinos ordenados por ángulo (antihorario).
        for (v, vs) in vecinos.iter_mut().enumerate() {
            vs.sort_by(|&a, &b| {
                let da = sub(pts[a], pts[v]);
                let db = sub(pts[b], pts[v]);
                da[1].atan2(da[0]).total_cmp(&db[1].atan2(db[0]))
            });
        }
        Self {
            pts,
            vecinos,
            nlados: lados.len(),
        }
    }

    /// Recorre la cara que queda a la izquierda del semilado `desde → hasta`: en cada
    /// vértice toma el lado anterior en sentido antihorario al de vuelta. Devuelve los
    /// vértices de la cara y los semilados recorridos, o `None` si no se cierra.
    fn cara(&self, mut desde: usize, mut hasta: usize) -> Option<Cara> {
        let inicio = (desde, hasta);
        let mut cara = vec![desde];
        let mut semilados = vec![inicio];
        for _ in 0..=2 * self.nlados {
            let vs = &self.vecinos[hasta];
            let k = vs.iter().position(|&x| x == desde)?;
            let siguiente = vs[(k + vs.len() - 1) % vs.len()];
            desde = hasta;
            hasta = siguiente;
            if (desde, hasta) == inicio {
                break;
            }
            cara.push(desde);
            semilados.push((desde, hasta));
        }
        ((desde, hasta) == inicio).then_some((cara, semilados))
    }

    /// El polígono de la cara si es un paño (área positiva), sin vértices alineados y
    /// empezando por el de más abajo (y más a la izquierda).
    fn pano(&self, cara: &[usize], tol: f64) -> Option<Vec<[f64; 2]>> {
        let poligono: Vec<[f64; 2]> = cara.iter().map(|&v| self.pts[v]).collect();
        if area(&poligono) <= 0.0 {
            return None;
        }
        // Sin vértices alineados (la viga partida en una columna deja uno).
        let m = poligono.len();
        let limpio: Vec<[f64; 2]> = (0..m)
            .filter(|&k| {
                let a = poligono[(k + m - 1) % m];
                let b = poligono[k];
                let c = poligono[(k + 1) % m];
                let (u, w) = (sub(b, a), sub(c, b));
                cruz(u, w).abs() > tol * largo(u).max(largo(w)) || (u[0] * w[0] + u[1] * w[1]) < 0.0
            })
            .map(|k| poligono[k])
            .collect();
        if limpio.len() < 3 {
            return None;
        }
        // Empieza en el vértice de abajo a la izquierda, para que el resultado no
        // dependa del orden de los segmentos.
        let k = (0..limpio.len())
            .min_by(|&i, &j| abajo_izquierda(limpio[i], limpio[j]))
            .unwrap_or(0);
        let mut salida = limpio[k..].to_vec();
        salida.extend_from_slice(&limpio[..k]);
        Some(salida)
    }
}

fn abajo_izquierda(a: [f64; 2], b: [f64; 2]) -> std::cmp::Ordering {
    a[1].total_cmp(&b[1]).then(a[0].total_cmp(&b[0]))
}

/// Área con signo de un polígono (positiva si es antihorario).
fn area(poligono: &[[f64; 2]]) -> f64 {
    (0..poligono.len())
        .map(|k| cruz(poligono[k], poligono[(k + 1) % poligono.len()]))
        .sum::<f64>()
        / 2.0
}

/// El paño cerrado por los `segmentos` que contiene `p`, como polígono antihorario
/// sin vértices alineados, empezando por el de más abajo (y más a la izquierda);
/// `None` si `p` no está dentro de ninguno. `tol` es la
/// distancia a la que dos puntos se consideran el mismo.
pub fn pano_en(segmentos: &[[[f64; 2]; 2]], p: [f64; 2], tol: f64) -> Option<Vec<[f64; 2]>> {
    let g = Grafo::new(segmentos, tol);
    let pts = &g.pts;
    // 5. Rayo desde p en una dirección cualquiera (no paralela a los ejes, para no
    //    pasar justo por un vértice en los casos comunes): el primer lado que toca.
    let dir = [0.937_212_3_f64.cos(), 0.937_212_3_f64.sin()];
    let mut primero: Option<(f64, usize, usize)> = None;
    for (a, vs) in g.vecinos.iter().enumerate() {
        for &b in vs {
            if a > b {
                continue;
            }
            let s = sub(pts[b], pts[a]);
            let den = cruz(dir, s);
            if den == 0.0 {
                continue;
            }
            let q = sub(pts[a], p);
            let t = cruz(q, s) / den; // distancia sobre el rayo
            let u = cruz(q, dir) / den; // parámetro sobre el lado
            if t > 0.0 && (0.0..=1.0).contains(&u) && primero.map_or(true, |(tm, _, _)| t < tm) {
                primero = Some((t, a, b));
            }
        }
    }
    let (_, a, b) = primero?;
    // El semilado que deja a p a su izquierda.
    let (desde, hasta) = if cruz(sub(pts[b], pts[a]), sub(p, pts[a])) > 0.0 {
        (a, b)
    } else {
        (b, a)
    };
    let (cara, _) = g.cara(desde, hasta)?;
    g.pano(&cara, tol)
}

/// Todos los paños cerrados por los `segmentos` (las caras acotadas de su grafo
/// plano, M16 de la Idea 5), cada uno como lo da [`pano_en`] para un punto de
/// adentro. Ordenados por su primer vértice, de abajo hacia arriba y de izquierda a
/// derecha. Las islas dentro de un paño no lo recortan, como en [`pano_en`].
pub fn panos(segmentos: &[[[f64; 2]; 2]], tol: f64) -> Vec<Vec<[f64; 2]>> {
    let g = Grafo::new(segmentos, tol);
    let mut visto: std::collections::HashSet<(usize, usize)> = std::collections::HashSet::new();
    let mut salida = Vec::new();
    for (a, vs) in g.vecinos.iter().enumerate() {
        for &b in vs {
            if visto.contains(&(a, b)) {
                continue;
            }
            let Some((cara, semilados)) = g.cara(a, b) else {
                visto.insert((a, b));
                continue;
            };
            visto.extend(semilados);
            if let Some(p) = g.pano(&cara, tol) {
                salida.push(p);
            }
        }
    }
    salida.sort_by(|p, q| abajo_izquierda(p[0], q[0]));
    salida
}

/// ¿Está `p` dentro del polígono simple `poligono`? (regla par-impar; los puntos
/// justo sobre el borde pueden dar cualquiera de las dos respuestas).
pub fn dentro(p: [f64; 2], poligono: &[[f64; 2]]) -> bool {
    let n = poligono.len();
    let mut adentro = false;
    for k in 0..n {
        let a = poligono[k];
        let b = poligono[(k + 1) % n];
        if (a[1] > p[1]) != (b[1] > p[1]) {
            let x = a[0] + (p[1] - a[1]) / (b[1] - a[1]) * (b[0] - a[0]);
            if p[0] < x {
                adentro = !adentro;
            }
        }
    }
    adentro
}

/// Un punto estrictamente dentro del polígono simple `poligono` (con área): sobre la
/// horizontal a media altura entre las dos cotas más bajas de sus vértices, el medio
/// del primer tramo interior. `None` si el polígono no tiene área.
pub fn punto_interior(poligono: &[[f64; 2]]) -> Option<[f64; 2]> {
    let mut ys: Vec<f64> = poligono.iter().map(|q| q[1]).collect();
    ys.sort_by(f64::total_cmp);
    ys.dedup();
    if ys.len() < 2 {
        return None;
    }
    let y = 0.5 * (ys[0] + ys[1]);
    let n = poligono.len();
    let mut xs: Vec<f64> = (0..n)
        .filter_map(|k| {
            let a = poligono[k];
            let b = poligono[(k + 1) % n];
            ((a[1] > y) != (b[1] > y)).then(|| a[0] + (y - a[1]) / (b[1] - a[1]) * (b[0] - a[0]))
        })
        .collect();
    xs.sort_by(f64::total_cmp);
    (xs.len() >= 2 && xs[1] > xs[0]).then(|| [0.5 * (xs[0] + xs[1]), y])
}

/// Los paños de [`panos`] que todavía no tienen losa: los que tienen un punto
/// interior fuera de todos los polígonos `ocupados` (las losas que ya hay en la
/// planta). Herramienta *Losas automáticas* (M16 de la Idea 5).
pub fn panos_libres(
    segmentos: &[[[f64; 2]; 2]],
    ocupados: &[Vec<[f64; 2]>],
    tol: f64,
) -> Vec<Vec<[f64; 2]>> {
    panos_libres_con_huecos(segmentos, ocupados, &[], tol)
}

/// Como [`panos_libres`], salteando además los paños que tapan los `huecos` del
/// piso (issue #148): los que tienen dentro de los huecos toda su área salvo, a lo
/// sumo, una franja de ancho `tol` a lo largo del contorno. Un hueco más chico que el
/// paño no lo saltea: la losa se crea y el hueco le descuenta su parte.
pub fn panos_libres_con_huecos(
    segmentos: &[[[f64; 2]; 2]],
    ocupados: &[Vec<[f64; 2]>],
    huecos: &[Vec<[f64; 2]>],
    tol: f64,
) -> Vec<Vec<[f64; 2]>> {
    let huecos: Vec<HuecoTriangulado> = huecos.iter().map(|h| HuecoTriangulado::new(h)).collect();
    panos(segmentos, tol)
        .into_iter()
        .filter(|p| match punto_interior(p) {
            Some(q) => !ocupados.iter().any(|o| dentro(q, o)),
            None => false,
        })
        .filter(|p| {
            if huecos.is_empty() {
                return true;
            }
            let n = p.len();
            let perimetro: f64 = (0..n).map(|k| largo(sub(p[(k + 1) % n], p[k]))).sum();
            let area = area_con_signo(p).abs();
            area - area_quitada(p, &huecos) > tol * perimetro
        })
        .collect()
}

/// Vigas automáticas sobre los ejes, entre columnas (M15 de la Idea 5).
///
/// Para cada eje toma las `columnas` que caen sobre él (a menos de `tol`, entre sus
/// extremos), las ordena a lo largo del eje y propone una viga entre cada par de
/// columnas consecutivas, salvo donde ya hay una viga (`existentes`) sobre ese eje
/// que pasa por el medio del tramo. También salta los tramos que ya propuso para
/// otro eje igual (ejes repetidos). Devuelve los tramos `[p1, p2]` en el orden de
/// los ejes y, en cada eje, desde su `p1`; los extremos son los puntos de las
/// columnas tal cual.
pub fn vigas_entre_columnas(
    ejes: &[[[f64; 2]; 2]],
    columnas: &[[f64; 2]],
    existentes: &[[[f64; 2]; 2]],
    tol: f64,
) -> Vec<[[f64; 2]; 2]> {
    let mut salida: Vec<[[f64; 2]; 2]> = Vec::new();
    for &eje in ejes {
        let l = largo(sub(eje[1], eje[0]));
        if l == 0.0 {
            continue;
        }
        let mut sobre_eje: Vec<(f64, [f64; 2])> = columnas
            .iter()
            .filter_map(|&c| sobre(c, eje, tol).map(|t| (t, c)))
            .collect();
        sobre_eje.sort_by(|a, b| a.0.total_cmp(&b.0));
        sobre_eje.dedup_by(|a, b| largo(sub(a.1, b.1)) <= tol);
        // Las vigas que ya hay sobre la línea de este eje.
        let en_linea: Vec<[[f64; 2]; 2]> = existentes
            .iter()
            .chain(salida.iter())
            .filter(|v| distancia_a_recta(v[0], eje) <= tol && distancia_a_recta(v[1], eje) <= tol)
            .copied()
            .collect();
        for par in sobre_eje.windows(2) {
            let (a, b) = (par[0].1, par[1].1);
            let medio = [0.5 * (a[0] + b[0]), 0.5 * (a[1] + b[1])];
            if en_linea.iter().any(|&v| sobre(medio, v, tol).is_some()) {
                continue;
            }
            salida.push([a, b]);
        }
    }
    salida
}

/// Distancia de `p` a la recta que pasa por el segmento `s`.
fn distancia_a_recta(p: [f64; 2], s: [[f64; 2]; 2]) -> f64 {
    let d = sub(s[1], s[0]);
    let l = largo(d);
    if l == 0.0 {
        return largo(sub(p, s[0]));
    }
    cruz(d, sub(p, s[0])).abs() / l
}

// --- Revisión de geometría (M32 y M33 de la Idea 5) ---------------------------------

/// Grilla de celdas de lado `tol` con los índices de los puntos que caen en cada una.
fn celdas(puntos: &[[f64; 2]], tol: f64) -> (f64, HashMap<(i64, i64), Vec<usize>>) {
    let lado = tol.max(f64::MIN_POSITIVE);
    let mut c: HashMap<(i64, i64), Vec<usize>> = HashMap::new();
    for (k, p) in puntos.iter().enumerate() {
        c.entry((piso_i64(p[0] / lado), piso_i64(p[1] / lado)))
            .or_default()
            .push(k);
    }
    (lado, c)
}

/// Pares `(i, j)` con `i < j` de puntos a una distancia `d` con `0 < d ≤ tol`: puntos
/// que se quisieron iguales y no lo son (nudos cercanos). Los iguales no cuentan.
/// Ordenados.
pub fn nudos_cercanos(puntos: &[[f64; 2]], tol: f64) -> Vec<(usize, usize)> {
    let (lado, c) = celdas(puntos, tol);
    let mut pares = Vec::new();
    for (i, p) in puntos.iter().enumerate() {
        let (ci, cj) = (piso_i64(p[0] / lado), piso_i64(p[1] / lado));
        for di in -1..=1 {
            for dj in -1..=1 {
                if let Some(v) = c.get(&(ci + di, cj + dj)) {
                    for &j in v {
                        if j > i {
                            let d = largo(sub(puntos[j], *p));
                            if d > 0.0 && d <= tol {
                                pares.push((i, j));
                            }
                        }
                    }
                }
            }
        }
    }
    pares.sort_unstable();
    pares
}

/// Fusionar nudos cercanos (M33): para cada punto, el índice del punto que lo
/// representa. Los puntos a menos de `tol` (en cadena) forman un grupo y todos toman
/// el primero del grupo en el orden dado; así quien llama decide quién manda (por
/// ejemplo, las columnas antes que las vigas).
pub fn agrupar(puntos: &[[f64; 2]], tol: f64) -> Vec<usize> {
    let n = puntos.len();
    let mut padre: Vec<usize> = (0..n).collect();
    fn raiz(padre: &mut [usize], mut k: usize) -> usize {
        while padre[k] != k {
            padre[k] = padre[padre[k]];
            k = padre[k];
        }
        k
    }
    let (lado, c) = celdas(puntos, tol);
    for (i, p) in puntos.iter().enumerate() {
        let (ci, cj) = (piso_i64(p[0] / lado), piso_i64(p[1] / lado));
        for di in -1..=1 {
            for dj in -1..=1 {
                if let Some(v) = c.get(&(ci + di, cj + dj)) {
                    for &j in v {
                        if j > i && largo(sub(puntos[j], *p)) <= tol {
                            let (a, b) = (raiz(&mut padre, i), raiz(&mut padre, j));
                            // El menor índice queda de raíz: el primero del grupo.
                            let (a, b) = (a.min(b), a.max(b));
                            padre[b] = a;
                        }
                    }
                }
            }
        }
    }
    (0..n).map(|k| raiz(&mut padre, k)).collect()
}

/// Pares `(i, j)` de segmentos colineales que se superponen en más de `tol` (vigas o
/// muros dibujados dos veces o encimados), con el largo superpuesto. Solo se comparan
/// segmentos del mismo `grupo` (el piso). Ordenados por `(i, j)`.
pub fn superpuestos(
    segmentos: &[[[f64; 2]; 2]],
    grupo: &[i64],
    tol: f64,
) -> Vec<(usize, usize, f64)> {
    let mut por_grupo: HashMap<i64, Vec<usize>> = HashMap::new();
    for (k, &g) in grupo.iter().enumerate() {
        por_grupo.entry(g).or_default().push(k);
    }
    let mut salida = Vec::new();
    for ids in por_grupo.values() {
        for (x, &i) in ids.iter().enumerate() {
            let [a, b] = segmentos[i];
            let d = sub(b, a);
            let l = largo(d);
            if l == 0.0 {
                continue;
            }
            let u = [d[0] / l, d[1] / l];
            let (x0, x1) = (a[0].min(b[0]) - tol, a[0].max(b[0]) + tol);
            let (y0, y1) = (a[1].min(b[1]) - tol, a[1].max(b[1]) + tol);
            for &j in &ids[x + 1..] {
                let [c, e] = segmentos[j];
                if c[0].max(e[0]) < x0
                    || c[0].min(e[0]) > x1
                    || c[1].max(e[1]) < y0
                    || c[1].min(e[1]) > y1
                    || distancia_a_recta(c, segmentos[i]) > tol
                    || distancia_a_recta(e, segmentos[i]) > tol
                {
                    continue;
                }
                // Intervalo de j proyectado sobre la recta de i.
                let tc = (c[0] - a[0]) * u[0] + (c[1] - a[1]) * u[1];
                let te = (e[0] - a[0]) * u[0] + (e[1] - a[1]) * u[1];
                let solape = l.min(tc.max(te)) - 0.0_f64.max(tc.min(te));
                if solape > tol {
                    salida.push((i.min(j), i.max(j), solape));
                }
            }
        }
    }
    salida.sort_by_key(|p| (p.0, p.1));
    salida
}

/// ¿Qué lados del polígono `contorno` no están apoyados en ningún `apoyo` (vigas y
/// muros)? Un lado está apoyado si los apoyos colineales con él (a menos de `tol`)
/// lo cubren entero, salvo huecos de hasta `tol`. Devuelve los índices `k` de los
/// lados `contorno[k] → contorno[k + 1]` sin apoyo.
pub fn lados_sin_apoyo(contorno: &[[f64; 2]], apoyos: &[[[f64; 2]; 2]], tol: f64) -> Vec<usize> {
    let m = contorno.len();
    (0..m)
        .filter(|&k| {
            let lado = [contorno[k], contorno[(k + 1) % m]];
            let d = sub(lado[1], lado[0]);
            let l = largo(d);
            if l <= tol {
                return false;
            }
            let u = [d[0] / l, d[1] / l];
            let mut tramos: Vec<(f64, f64)> = apoyos
                .iter()
                .filter(|s| {
                    distancia_a_recta(s[0], lado) <= tol && distancia_a_recta(s[1], lado) <= tol
                })
                .map(|s| {
                    let t0 = (s[0][0] - lado[0][0]) * u[0] + (s[0][1] - lado[0][1]) * u[1];
                    let t1 = (s[1][0] - lado[0][0]) * u[0] + (s[1][1] - lado[0][1]) * u[1];
                    (t0.min(t1), t0.max(t1))
                })
                .collect();
            tramos.sort_by(|a, b| a.0.total_cmp(&b.0));
            let mut cubierto = 0.0_f64;
            for (t0, t1) in tramos {
                if t0 > cubierto + tol {
                    break;
                }
                cubierto = cubierto.max(t1);
            }
            cubierto < l - tol
        })
        .collect()
}

/// ¿Qué `puntos` no tienen debajo ni un punto de `apoyos` ni un segmento de
/// `segmentos` a menos de `tol`? (columnas que no nacen de una columna ni de un muro
/// del piso de abajo). Devuelve sus índices.
pub fn puntos_sin_apoyo(
    puntos: &[[f64; 2]],
    apoyos: &[[f64; 2]],
    segmentos: &[[[f64; 2]; 2]],
    tol: f64,
) -> Vec<usize> {
    let (lado, c) = celdas(apoyos, tol);
    (0..puntos.len())
        .filter(|&i| {
            let p = puntos[i];
            let (ci, cj) = (piso_i64(p[0] / lado), piso_i64(p[1] / lado));
            let en_punto = (-1..=1).any(|di| {
                (-1..=1).any(|dj| {
                    c.get(&(ci + di, cj + dj))
                        .is_some_and(|v| v.iter().any(|&j| largo(sub(apoyos[j], p)) <= tol))
                })
            });
            !en_punto && !segmentos.iter().any(|&s| sobre(p, s, tol).is_some())
        })
        .collect()
}

/// [`lados_sin_apoyo`] de varias losas de un mismo piso con los mismos `apoyos`: para
/// cada contorno, solo se miran los apoyos que tocan su rectángulo envolvente.
pub fn losas_sin_apoyo(
    contornos: &[Vec<[f64; 2]>],
    apoyos: &[[[f64; 2]; 2]],
    tol: f64,
) -> Vec<Vec<usize>> {
    contornos
        .iter()
        .map(|c| {
            let (mut x0, mut y0, mut x1, mut y1) = (f64::MAX, f64::MAX, f64::MIN, f64::MIN);
            for q in c {
                x0 = x0.min(q[0]);
                y0 = y0.min(q[1]);
                x1 = x1.max(q[0]);
                y1 = y1.max(q[1]);
            }
            let cerca: Vec<[[f64; 2]; 2]> = apoyos
                .iter()
                .filter(|s| {
                    s[0][0].max(s[1][0]) >= x0 - tol
                        && s[0][0].min(s[1][0]) <= x1 + tol
                        && s[0][1].max(s[1][1]) >= y0 - tol
                        && s[0][1].min(s[1][1]) <= y1 + tol
                })
                .copied()
                .collect();
            lados_sin_apoyo(c, &cerca, tol)
        })
        .collect()
}

/// Si el segmento `s` toca el rectángulo `[x0, y0, x1, y1]` (borde incluido).
fn segmento_toca(s: [[f64; 2]; 2], r: [f64; 4]) -> bool {
    let adentro = |p: [f64; 2]| p[0] >= r[0] && p[0] <= r[2] && p[1] >= r[1] && p[1] <= r[3];
    if adentro(s[0]) || adentro(s[1]) {
        return true;
    }
    if s[0][0].max(s[1][0]) < r[0]
        || s[0][0].min(s[1][0]) > r[2]
        || s[0][1].max(s[1][1]) < r[1]
        || s[0][1].min(s[1][1]) > r[3]
    {
        return false;
    }
    let esquinas = [[r[0], r[1]], [r[2], r[1]], [r[2], r[3]], [r[0], r[3]]];
    (0..4).any(|k| cruce(s, [esquinas[k], esquinas[(k + 1) % 4]], 0.0).is_some())
}

/// Las formas que elige un rectángulo `[x0, y0, x1, y1]` arrastrado en la planta (Idea 5,
/// M1). Cada forma es una lista de puntos: abierta (una viga o un muro, por su eje) o
/// cerrada (`cerradas[k]`: el contorno de una columna o de una losa).
///
/// Con `cruce` falso (ventana, de izquierda a derecha) se eligen las formas con todos
/// sus puntos dentro; con `cruce` verdadero (de derecha a izquierda), las que lo tocan:
/// un punto dentro, un lado que lo corta o, si es cerrada, el rectángulo dentro de ella.
/// Devuelve los índices en orden.
pub fn en_rectangulo(
    formas: &[Vec<[f64; 2]>],
    cerradas: &[bool],
    rect: [f64; 4],
    cruce_: bool,
) -> Vec<usize> {
    let r = [
        rect[0].min(rect[2]),
        rect[1].min(rect[3]),
        rect[0].max(rect[2]),
        rect[1].max(rect[3]),
    ];
    let adentro = |p: &[f64; 2]| p[0] >= r[0] && p[0] <= r[2] && p[1] >= r[1] && p[1] <= r[3];
    formas
        .iter()
        .enumerate()
        .filter(|(k, f)| {
            if f.is_empty() {
                return false;
            }
            if !cruce_ {
                return f.iter().all(adentro);
            }
            let cerrada = cerradas.get(*k).copied().unwrap_or(false);
            let n = f.len();
            let lados = if cerrada && n > 1 { n } else { n - 1 };
            if f.iter().any(adentro) {
                return true;
            }
            if (0..lados).any(|i| segmento_toca([f[i], f[(i + 1) % n]], r)) {
                return true;
            }
            cerrada && n >= 3 && dentro([r[0], r[1]], f)
        })
        .map(|(k, _)| k)
        .collect()
}
