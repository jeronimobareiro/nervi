// SPDX-License-Identifier: GPL-3.0-or-later
//! Predimensionado del edificio y reducción de la sobrecarga por área de influencia
//! (tarea C8, issues #79 y #82).
//!
//! Propone secciones iniciales antes del análisis, con reglas de la norma de
//! hormigón (ACI 318-19 y CIRSOC 201-2005, que en estos artículos usan los mismos
//! coeficientes) y de la norma de cargas (ASCE 7-16 y CIRSOC 101-2005). Se
//! implementa el método y se cita el artículo; no se transcriben las normas.
//!
//! - **Losas en una dirección y vigas** ([`altura_minima_una_direccion`]): altura
//!   mínima `ℓ / n` según cómo apoya el tramo, multiplicada por `0,4 + fy/700` si el
//!   acero no es de 420 MPa. ACI 318-19 Tablas 7.3.1.1 y 9.3.1.1 (y su nota (a));
//!   CIRSOC 201-2005 Tabla 9.5(a).
//! - **Losas en dos direcciones con vigas** ([`altura_minima_dos_direcciones`]): ACI
//!   318-19 §8.3.1.2, ecuaciones (b) y (d) de la Tabla 8.3.1.2, con `αfm` el promedio
//!   de `αf = Ecb Ib / (Ecs Is)` de los bordes del paño; CIRSOC 201-2005 §9.5.3.3.
//!   Como `Is` depende del espesor que se busca, se resuelve la condición
//!   `h ≥ h_mín(αfm(h))` en forma cerrada por tramos (ver la función).
//! - **Columnas** ([`predimensionar_columnas`]): área de influencia de cada columna
//!   en cada piso (cada punto de losa va a la columna más cercana: celdas de
//!   Voronoi recortadas a las losas), cargas acumuladas desde arriba, carga axial
//!   mayorada con las combinaciones gravitatorias y área bruta necesaria con la
//!   resistencia a compresión pura de ACI 318-19 §22.4.2.1 y §22.4.2.2 con
//!   `φ = 0,65` (Tabla 21.2.2); CIRSOC 201-2005 §10.3.6.2 y §9.3.2.2.
//! - **Reducción de la sobrecarga** ([`factor_reduccion_sobrecarga`]): ASCE 7-16
//!   §4.7.2, ecuación (4.7-1) en unidades SI, con `KLL` de la Tabla 4.7-1 y los
//!   topes de §4.7.2; CIRSOC 101-2005 §4.8.1 con la Tabla 4.2.
//!
//! Unidades: longitudes en m, alturas en m, cargas de superficie en kN/m²,
//! fuerzas en kN, resistencias y módulos en MPa.

use rayon::prelude::*;

use crate::error::ErrorNervi;
use crate::huecos::{area_con_signo, caja, cajas_se_tocan};

type P2 = [f64; 2];

// --- Reducción de la sobrecarga --------------------------------------------------

/// Área `KLL · AT` desde la que se permite reducir la sobrecarga: 400 pie² en
/// ASCE 7-16 §4.7.2 (37,16 m² en SI; CIRSOC 101-2005 §4.8.1).
pub const KLL_AT_MINIMA: f64 = 37.16;
/// Sobrecarga por encima de la cual no se reduce: 100 lb/pie², ASCE 7-16 §4.7.3
/// (4,79 kN/m²; CIRSOC 101-2005 §4.8.2).
pub const SOBRECARGA_MAXIMA_REDUCIBLE: f64 = 4.79;

/// Factor `L / L0` de ASCE 7-16 §4.7.2, ecuación (4.7-1) en SI:
/// `0,25 + 4,57 / √(KLL · AT)`, con `AT` en m². No se reduce (factor 1) si
/// `KLL · AT < 37,16 m²`. El resultado no baja de 0,50 en elementos que soportan
/// un solo piso ni de 0,40 en los que soportan dos o más (`pisos`).
pub fn factor_reduccion_sobrecarga(kll: f64, area: f64, pisos: usize) -> f64 {
    let ka = kll * area;
    if ka.is_nan() || ka < KLL_AT_MINIMA {
        return 1.0;
    }
    let f = 0.25 + 4.57 / ka.sqrt();
    let tope = if pisos >= 2 { 0.40 } else { 0.50 };
    f.clamp(tope, 1.0)
}

// --- Alturas mínimas -------------------------------------------------------------

/// Cómo apoya un tramo de losa en una dirección o de viga.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Apoyos {
    /// Simplemente apoyado en los dos extremos.
    Simple,
    /// Continuo en un extremo.
    UnExtremoContinuo,
    /// Continuo en los dos extremos.
    AmbosContinuos,
    /// Voladizo.
    Voladizo,
}

/// Elemento al que se le da la altura mínima de [`altura_minima_una_direccion`].
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Elemento {
    /// Losa maciza en una dirección (ACI 318-19 Tabla 7.3.1.1).
    Losa,
    /// Viga (ACI 318-19 Tabla 9.3.1.1).
    Viga,
}

/// Factor por la tensión de fluencia del acero, `0,4 + fy/700` (ACI 318-19 Tablas
/// 7.3.1.1 y 9.3.1.1, nota (a); CIRSOC 201-2005 Tabla 9.5(a)). Vale 1 en 420 MPa.
pub fn factor_fy(fy: f64) -> f64 {
    0.4 + fy / 700.0
}

/// Divisor `n` de `ℓ / n` de la altura mínima.
pub fn divisor(elemento: Elemento, apoyos: Apoyos) -> f64 {
    match (elemento, apoyos) {
        (Elemento::Losa, Apoyos::Simple) => 20.0,
        (Elemento::Losa, Apoyos::UnExtremoContinuo) => 24.0,
        (Elemento::Losa, Apoyos::AmbosContinuos) => 28.0,
        (Elemento::Losa, Apoyos::Voladizo) => 10.0,
        (Elemento::Viga, Apoyos::Simple) => 16.0,
        (Elemento::Viga, Apoyos::UnExtremoContinuo) => 18.5,
        (Elemento::Viga, Apoyos::AmbosContinuos) => 21.0,
        (Elemento::Viga, Apoyos::Voladizo) => 8.0,
    }
}

/// Altura mínima `ℓ / n · (0,4 + fy/700)` de una losa en una dirección o de una
/// viga de hormigón de peso normal que no sostiene tabiques que se dañen con las
/// flechas. `luz` en m, `fy` en MPa; devuelve m.
pub fn altura_minima_una_direccion(elemento: Elemento, apoyos: Apoyos, luz: f64, fy: f64) -> f64 {
    luz / divisor(elemento, apoyos) * factor_fy(fy)
}

/// Paño de losa en dos direcciones apoyado en vigas o muros en sus cuatro bordes.
#[derive(Clone, Copy, Debug, PartialEq)]
pub struct PanoDosDirecciones {
    /// Luz libre en la dirección larga, m.
    pub luz_libre: f64,
    /// Luz libre larga sobre luz libre corta (`β ≥ 1`).
    pub beta: f64,
    /// `αfm · h³`, en m³: `αfm = c / h³` con `h` el espesor de la losa (`∞` si algún
    /// borde apoya en un muro, que es infinitamente más rígido que la losa).
    pub c: f64,
    /// Algún borde discontinuo tiene `αf < 0,80` (ACI 318-19 §8.3.1.2.1): la altura
    /// mínima sube 10 %.
    pub borde_debil: bool,
}

/// Resultado de [`altura_minima_dos_direcciones`].
#[derive(Clone, Copy, Debug, PartialEq)]
pub struct AlturaDosDirecciones {
    /// Altura mínima, m.
    pub h: f64,
    /// `αfm` con esa altura.
    pub alfa_fm: f64,
}

/// Espesores mínimos absolutos de ACI 318-19 Tabla 8.3.1.2: 125 mm con
/// `0,2 < αfm ≤ 2` y 90 mm con `αfm > 2`.
const H_MIN_MEDIO: f64 = 0.125;
const H_MIN_RIGIDO: f64 = 0.090;

/// Altura mínima de una losa en dos direcciones con vigas entre apoyos en todos los
/// bordes (ACI 318-19 §8.3.1.2, Tabla 8.3.1.2; CIRSOC 201-2005 §9.5.3.3):
///
/// - `αfm > 2`: `h ≥ ℓn (0,8 + fy/1400) / (36 + 9β)` y `h ≥ 90 mm`;
/// - `0,2 < αfm ≤ 2`: `h ≥ ℓn (0,8 + fy/1400) / (36 + 5β(αfm − 0,2))` y `h ≥ 125 mm`;
/// - `αfm ≤ 0,2`: losa sin vigas (§8.3.1.1), fuera del alcance: devuelve `None`.
///
/// Como `αfm = c / h³` depende del espesor buscado, se busca la menor `h` que cumple
/// su propia condición. Con `A = ℓn (0,8 + fy/1400)`: en el tramo rígido
/// (`h < h₂ = (c/2)^⅓`) la condición es `h ≥ max(90 mm, A/(36 + 9β))`; en el tramo
/// medio (`h₂ ≤ h < h₀,₂ = (c/0,2)^⅓`), multiplicando por el denominador (positivo),
/// queda `P(h) = (36 − β) h + 5βc / h² − A ≥ 0`, con `P` convexa: si no se cumple al
/// empezar el tramo, se cumple desde su única raíz a la derecha, que se halla por
/// bisección hasta que el intervalo no se puede achicar más en doble precisión.
/// Con el 10 % de §8.3.1.2.1 se multiplica `A` (y los mínimos absolutos no cambian).
pub fn altura_minima_dos_direcciones(
    p: &PanoDosDirecciones,
    fy: f64,
) -> Option<AlturaDosDirecciones> {
    let aumento = if p.borde_debil { 1.1 } else { 1.0 };
    let a = p.luz_libre * (0.8 + fy / 1400.0) * aumento;
    let beta = p.beta;
    let rigida = (a / (36.0 + 9.0 * beta)).max(H_MIN_RIGIDO);
    if p.c.is_infinite() {
        return Some(AlturaDosDirecciones {
            h: rigida,
            alfa_fm: f64::INFINITY,
        });
    }
    if p.c.is_nan() || p.c <= 0.0 {
        return None;
    }
    let alfa = |h: f64| p.c / (h * h * h);
    let h2 = (p.c / 2.0).cbrt();
    if rigida < h2 {
        return Some(AlturaDosDirecciones {
            h: rigida,
            alfa_fm: alfa(rigida),
        });
    }
    let h02 = (p.c / 0.2).cbrt();
    let inicio = h2.max(H_MIN_MEDIO);
    if inicio >= h02 {
        return None;
    }
    let pol = |h: f64| (36.0 - beta) * h + 5.0 * beta * p.c / (h * h) - a;
    let h = if pol(inicio) >= 0.0 {
        inicio
    } else {
        if pol(h02) < 0.0 {
            return None;
        }
        let (mut lo, mut hi) = (inicio, h02);
        loop {
            let m = 0.5 * (lo + hi);
            if m <= lo || m >= hi {
                break hi;
            }
            if pol(m) >= 0.0 {
                hi = m;
            } else {
                lo = m;
            }
        }
    };
    Some(AlturaDosDirecciones {
        h,
        alfa_fm: alfa(h),
    })
}

// --- Geometría de la planta -------------------------------------------------------

/// Losa de un piso (`grupo`) con su contorno en planta (m).
#[derive(Clone, Debug)]
pub struct LosaPredim {
    pub grupo: usize,
    pub contorno: Vec<P2>,
    /// Módulo de elasticidad del hormigón de la losa, MPa.
    pub e: f64,
}

/// Viga de un piso: eje en planta, ancho y altura de su sección (m) y módulo de
/// elasticidad (MPa).
#[derive(Clone, Copy, Debug)]
pub struct VigaPredim {
    pub grupo: usize,
    pub p1: P2,
    pub p2: P2,
    pub b: f64,
    pub h: f64,
    pub e: f64,
}

/// Muro que apoya un piso: su eje en planta.
#[derive(Clone, Copy, Debug)]
pub struct MuroPredim {
    pub grupo: usize,
    pub p1: P2,
    pub p2: P2,
}

/// Cómo se predimensionó una losa.
#[derive(Clone, Copy, Debug, PartialEq)]
pub enum TipoLosa {
    /// En una dirección, entre dos bordes opuestos apoyados.
    UnaDireccion(Apoyos),
    /// Voladizo desde su único borde apoyado.
    Voladizo,
    /// En dos direcciones, apoyada en sus cuatro bordes.
    DosDirecciones { beta: f64, alfa_fm: f64 },
}

/// Por qué una losa no se predimensionó.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum MotivoLosa {
    /// El contorno no es un rectángulo (todavía no se predimensiona).
    NoRectangular,
    /// Ningún borde apoyado, o solo dos bordes contiguos.
    Apoyos,
    /// Con vigas tan flexibles que es una losa sin vigas (`αfm ≤ 0,2`, §8.3.1.1).
    SinVigas,
}

/// Predimensionado de una losa.
#[derive(Clone, Copy, Debug, PartialEq)]
pub enum ResultadoLosa {
    Hecho {
        tipo: TipoLosa,
        /// Luz con que se calculó (m): la del tramo en una dirección o en voladizo,
        /// la libre larga en dos direcciones.
        luz: f64,
        /// Altura mínima, m.
        h: f64,
    },
    NoHecho(MotivoLosa),
}

/// Índices de cada grupo (piso): `por_grupo(n, g)[k]` son los `i < n` con `g(i) == k`.
fn por_grupo(n: usize, g: impl Fn(usize) -> usize) -> Vec<Vec<usize>> {
    let mut salida: Vec<Vec<usize>> = Vec::new();
    for i in 0..n {
        let k = g(i);
        if salida.len() <= k {
            salida.resize_with(k + 1, Vec::new);
        }
        salida[k].push(i);
    }
    salida
}

fn resta(a: P2, b: P2) -> P2 {
    [a[0] - b[0], a[1] - b[1]]
}

fn cruz(a: P2, b: P2) -> f64 {
    a[0] * b[1] - a[1] * b[0]
}

fn prod(a: P2, b: P2) -> f64 {
    a[0] * b[0] + a[1] * b[1]
}

fn largo(a: P2) -> f64 {
    a[0].hypot(a[1])
}

/// Contorno antihorario sin vértices repetidos ni alineados (a `tol`).
fn simplificar(contorno: &[P2], tol: f64) -> Vec<P2> {
    let mut p: Vec<P2> = contorno.to_vec();
    if area_con_signo(&p) < 0.0 {
        p.reverse();
    }
    loop {
        let n = p.len();
        if n < 3 {
            return p;
        }
        let quitar = (0..n).find(|&k| {
            let (a, b, c) = (p[(k + n - 1) % n], p[k], p[(k + 1) % n]);
            let ac = resta(c, a);
            let l = largo(ac);
            largo(resta(b, a)) <= tol || l <= tol || (cruz(ac, resta(b, a)) / l).abs() <= tol
        });
        match quitar {
            Some(k) => {
                p.remove(k);
            }
            None => return p,
        }
    }
}

/// Lado de un rectángulo: extremos, dirección unitaria y normal hacia afuera.
#[derive(Clone, Copy)]
struct Borde {
    a: P2,
    u: P2,
    n: P2,
    largo: f64,
}

impl Borde {
    fn new(a: P2, b: P2) -> Borde {
        let d = resta(b, a);
        let l = largo(d);
        let u = [d[0] / l, d[1] / l];
        Borde {
            a,
            u,
            n: [u[1], -u[0]],
            largo: l,
        }
    }
    /// Largo de la parte del segmento `p q` que corre sobre este borde (a `tol`).
    fn solape(&self, p: P2, q: P2, tol: f64) -> f64 {
        let (tp, tq) = (
            prod(resta(p, self.a), self.n),
            prod(resta(q, self.a), self.n),
        );
        if tp.abs() > tol || tq.abs() > tol {
            return 0.0;
        }
        let (sp, sq) = (
            prod(resta(p, self.a), self.u),
            prod(resta(q, self.a), self.u),
        );
        let (lo, hi) = (sp.min(sq).max(0.0), sp.max(sq).min(self.largo));
        (hi - lo).max(0.0)
    }
}

/// Qué hay sobre un borde del paño.
#[derive(Clone, Copy, Debug, Default)]
struct DatosBorde {
    /// Largo cubierto por vigas y muros.
    apoyado: f64,
    /// Largo cubierto por muros.
    muro: f64,
    /// `Σ Ecb Ib · largo` de las vigas sobre el borde (para promediar).
    eib: f64,
    /// Largo cubierto por vigas.
    vigas: f64,
    /// Mayor ancho de viga sobre el borde, m.
    b: f64,
    /// Luz perpendicular del paño vecino del otro lado (0 si no hay).
    vecino: f64,
}

/// Predimensiona las losas: rectángulos (con vértices alineados de más, que se
/// quitan) apoyados en vigas o muros de su piso. Un borde está apoyado si vigas y
/// muros cubren al menos la mitad de su largo; es continuo si otra losa del piso
/// apoya en él del otro lado. Para `Is` de cada borde se toma el ancho entre los
/// ejes de los paños de cada lado (ACI 318-19 §8.10.2.7; un borde extremo, solo la
/// mitad del propio) y para `Ib` la sección rectangular de la viga, sin la parte de
/// losa que permite §8.4.1.8: da `αf` menor y una losa algo más gruesa (del lado
/// seguro).
pub fn predimensionar_losas(
    losas: &[LosaPredim],
    vigas: &[VigaPredim],
    muros: &[MuroPredim],
    fy: f64,
    tol: f64,
) -> Vec<ResultadoLosa> {
    let rects: Vec<Option<[Borde; 4]>> = losas
        .iter()
        .map(|l| {
            let p = simplificar(&l.contorno, tol);
            if p.len() != 4 {
                return None;
            }
            let b: [Borde; 4] = std::array::from_fn(|k| Borde::new(p[k], p[(k + 1) % 4]));
            let recto = (0..4).all(|k| prod(b[k].u, b[(k + 1) % 4].u).abs() * b[k].largo <= tol);
            recto.then_some(b)
        })
        .collect();
    let cajas: Vec<[f64; 4]> = losas.iter().map(|l| caja(&l.contorno)).collect();
    let vigas_de = por_grupo(vigas.len(), |i| vigas[i].grupo);
    let muros_de = por_grupo(muros.len(), |i| muros[i].grupo);
    let losas_de = por_grupo(losas.len(), |i| losas[i].grupo);
    let vacio: Vec<usize> = Vec::new();
    (0..losas.len())
        .into_par_iter()
        .map(|i| {
            let Some(b) = rects[i] else {
                return ResultadoLosa::NoHecho(MotivoLosa::NoRectangular);
            };
            let grupo = losas[i].grupo;
            let mut datos = [DatosBorde::default(); 4];
            for (k, borde) in b.iter().enumerate() {
                let d = &mut datos[k];
                for v in vigas_de
                    .get(grupo)
                    .unwrap_or(&vacio)
                    .iter()
                    .map(|&j| &vigas[j])
                {
                    let s = borde.solape(v.p1, v.p2, tol);
                    if s > 0.0 {
                        d.apoyado += s;
                        d.vigas += s;
                        d.eib += v.e * v.b * v.h.powi(3) / 12.0 * s;
                        d.b = d.b.max(v.b);
                    }
                }
                for m in muros_de
                    .get(grupo)
                    .unwrap_or(&vacio)
                    .iter()
                    .map(|&j| &muros[j])
                {
                    let s = borde.solape(m.p1, m.p2, tol);
                    d.apoyado += s;
                    d.muro += s;
                }
                for &j in losas_de.get(grupo).unwrap_or(&vacio) {
                    if j == i || !cajas_se_tocan(&cajas[i], &cajas[j]) {
                        continue;
                    }
                    let Some(bj) = rects[j] else { continue };
                    for (q, otro) in bj.iter().enumerate() {
                        if prod(otro.u, borde.u) < 0.0 {
                            let fin = [
                                otro.a[0] + otro.largo * otro.u[0],
                                otro.a[1] + otro.largo * otro.u[1],
                            ];
                            if borde.solape(otro.a, fin, tol) >= 0.5 * borde.largo {
                                d.vecino = bj[(q + 1) % 4].largo;
                            }
                        }
                    }
                }
            }
            let apoyado: [bool; 4] = std::array::from_fn(|k| datos[k].apoyado >= 0.5 * b[k].largo);
            let continuo: [bool; 4] = std::array::from_fn(|k| datos[k].vecino > 0.0);
            let n_apoyos = apoyado.iter().filter(|x| **x).count();
            let corta = if b[0].largo <= b[1].largo { 0 } else { 1 };
            // Una dirección entre los bordes k y k + 2: la luz es el largo del lado contiguo.
            let una_direccion = |k: usize| {
                let ap = match (continuo[k], continuo[k + 2]) {
                    (true, true) => Apoyos::AmbosContinuos,
                    (false, false) => Apoyos::Simple,
                    _ => Apoyos::UnExtremoContinuo,
                };
                let luz = b[k + 1].largo;
                ResultadoLosa::Hecho {
                    tipo: TipoLosa::UnaDireccion(ap),
                    luz,
                    h: altura_minima_una_direccion(Elemento::Losa, ap, luz, fy),
                }
            };
            match n_apoyos {
                4 => {
                    let (lc, ll) = (b[corta].largo, b[1 - corta].largo);
                    // ACI 318-19 §8.10.2.3 y R8.3.1: con luz larga mayor que el doble
                    // de la corta, la losa trabaja en una dirección, la corta, que va
                    // entre los bordes largos.
                    if ll > 2.0 * lc {
                        return una_direccion(1 - corta);
                    }
                    pano_dos_direcciones(&b, &datos, &continuo, corta, losas[i].e, fy)
                }
                // Con tres bordes apoyados hay siempre un par opuesto: se toma como
                // una dirección entre ellos, sin el aporte del tercero (lado seguro).
                2 | 3 => {
                    if apoyado[0] && apoyado[2] {
                        una_direccion(0)
                    } else if apoyado[1] && apoyado[3] {
                        una_direccion(1)
                    } else {
                        ResultadoLosa::NoHecho(MotivoLosa::Apoyos)
                    }
                }
                1 => {
                    let k = apoyado.iter().position(|x| *x).unwrap_or(0);
                    let luz = b[(k + 1) % 4].largo;
                    ResultadoLosa::Hecho {
                        tipo: TipoLosa::Voladizo,
                        luz,
                        h: altura_minima_una_direccion(Elemento::Losa, Apoyos::Voladizo, luz, fy),
                    }
                }
                _ => ResultadoLosa::NoHecho(MotivoLosa::Apoyos),
            }
        })
        .collect()
}

/// Altura mínima del paño en dos direcciones `b` (rectángulo antihorario) con lo
/// que hay sobre cada borde. `corta`: índice (0 o 1) de un lado corto.
fn pano_dos_direcciones(
    b: &[Borde; 4],
    datos: &[DatosBorde; 4],
    continuo: &[bool; 4],
    corta: usize,
    e_losa: f64,
    fy: f64,
) -> ResultadoLosa {
    // Luces libres: entre caras de las vigas de los bordes opuestos.
    let larga = b[1 - corta].largo - 0.5 * (datos[corta].b + datos[corta + 2].b);
    let corta_libre = b[corta].largo - 0.5 * (datos[1 - corta].b + datos[3 - corta].b);
    // c_k = αf,k · h³ = 12 Ecb Ib / (Ecs ℓ2) con ℓ2 el ancho entre ejes de paños.
    let c: [f64; 4] = std::array::from_fn(|k| {
        let d = &datos[k];
        if d.muro >= 0.5 * b[k].largo {
            return f64::INFINITY;
        }
        if d.vigas <= 0.0 {
            return 0.0;
        }
        let l2 = 0.5 * (b[(k + 1) % 4].largo + d.vecino);
        12.0 * (d.eib / d.vigas) / (e_losa * l2)
    });
    let c_medio = if c.iter().any(|x| x.is_infinite()) {
        f64::INFINITY
    } else {
        c.iter().sum::<f64>() / 4.0
    };
    let mut pano = PanoDosDirecciones {
        luz_libre: larga,
        beta: larga / corta_libre,
        c: c_medio,
        borde_debil: false,
    };
    let debil = |h: f64| (0..4).any(|k| !continuo[k] && c[k] / (h * h * h) < 0.8);
    let Some(mut r) = altura_minima_dos_direcciones(&pano, fy) else {
        return ResultadoLosa::NoHecho(MotivoLosa::SinVigas);
    };
    if debil(r.h) {
        pano.borde_debil = true;
        match altura_minima_dos_direcciones(&pano, fy) {
            Some(r2) => r = r2,
            None => return ResultadoLosa::NoHecho(MotivoLosa::SinVigas),
        }
    }
    ResultadoLosa::Hecho {
        tipo: TipoLosa::DosDirecciones {
            beta: pano.beta,
            alfa_fm: r.alfa_fm,
        },
        luz: larga,
        h: r.h,
    }
}

// --- Vigas -----------------------------------------------------------------------

/// Columna que apoya los pisos `desde + 1 ..= hasta` (índices de piso ordenados de
/// abajo hacia arriba), con su eje en planta (m) y los datos de su material.
#[derive(Clone, Copy, Debug)]
pub struct ColumnaPredim {
    pub punto: P2,
    pub desde: usize,
    pub hasta: usize,
    /// Resistencia del hormigón, MPa.
    pub fc: f64,
}

impl ColumnaPredim {
    fn apoya(&self, piso: usize) -> bool {
        self.desde < piso && piso <= self.hasta
    }
}

/// Predimensionado de una viga.
#[derive(Clone, Copy, Debug, PartialEq)]
pub enum ResultadoViga {
    Hecho {
        apoyos: Apoyos,
        /// Luz (m): el largo de la viga entre sus extremos.
        luz: f64,
        /// Altura mínima, m.
        h: f64,
    },
    /// Ningún extremo apoyado.
    SinApoyos,
}

fn cerca(a: P2, b: P2, tol: f64) -> bool {
    largo(resta(a, b)) <= tol
}

/// Distancia del punto `p` al segmento `a b`.
fn distancia_segmento(p: P2, a: P2, b: P2) -> f64 {
    let ab = resta(b, a);
    let l2 = prod(ab, ab);
    let t = if l2 > 0.0 {
        (prod(resta(p, a), ab) / l2).clamp(0.0, 1.0)
    } else {
        0.0
    };
    largo(resta(p, [a[0] + t * ab[0], a[1] + t * ab[1]]))
}

/// Predimensiona cada viga como un tramo entre sus extremos. Un extremo está apoyado
/// si llega a una columna que apoya su piso, a un muro de su piso o a otra viga que
/// no sigue en su misma recta; es continuo si otra viga del piso sigue en su misma
/// recta desde ahí. Una viga con un solo extremo apoyado es un voladizo.
pub fn predimensionar_vigas(
    vigas: &[VigaPredim],
    columnas: &[ColumnaPredim],
    muros: &[MuroPredim],
    fy: f64,
    tol: f64,
) -> Vec<ResultadoViga> {
    let vigas_de = por_grupo(vigas.len(), |i| vigas[i].grupo);
    (0..vigas.len())
        .into_par_iter()
        .map(|i| {
            let v = vigas[i];
            let u = resta(v.p2, v.p1);
            let luz = largo(u);
            let extremo = |p: P2| -> (bool, bool) {
                let mut continuo = false;
                let mut apoyado = columnas
                    .iter()
                    .any(|c| c.apoya(v.grupo) && cerca(c.punto, p, tol))
                    || muros
                        .iter()
                        .any(|m| m.grupo == v.grupo && distancia_segmento(p, m.p1, m.p2) <= tol);
                for &j in &vigas_de[v.grupo] {
                    let w = &vigas[j];
                    if j == i {
                        continue;
                    }
                    let toca = cerca(w.p1, p, tol) || cerca(w.p2, p, tol);
                    if !toca && distancia_segmento(p, w.p1, w.p2) > tol {
                        continue;
                    }
                    let uw = resta(w.p2, w.p1);
                    let alineada = (cruz(u, uw) / (luz * largo(uw))).abs() * luz <= tol;
                    if alineada && toca {
                        continuo = true;
                    } else if !alineada {
                        apoyado = true;
                    }
                }
                (apoyado || continuo, continuo)
            };
            let (a1, c1) = extremo(v.p1);
            let (a2, c2) = extremo(v.p2);
            let apoyos = match (a1, a2) {
                (false, false) => return ResultadoViga::SinApoyos,
                (true, false) | (false, true) => Apoyos::Voladizo,
                _ => match (c1, c2) {
                    (true, true) => Apoyos::AmbosContinuos,
                    (false, false) => Apoyos::Simple,
                    _ => Apoyos::UnExtremoContinuo,
                },
            };
            ResultadoViga::Hecho {
                apoyos,
                luz,
                h: altura_minima_una_direccion(Elemento::Viga, apoyos, luz, fy),
            }
        })
        .collect()
}

// --- Columnas --------------------------------------------------------------------

/// Losa con sus cargas de superficie para el predimensionado de columnas.
#[derive(Clone, Debug)]
pub struct LosaCargada {
    pub grupo: usize,
    pub contorno: Vec<P2>,
    /// Cargas de superficie en kN/m²: `[D, L, Lr, S]` (permanente con el peso
    /// propio, sobrecarga, sobrecarga de cubierta y nieve).
    pub cargas: [f64; 4],
    /// Si su sobrecarga se puede reducir por área de influencia (ASCE 7-16 §4.7.3 a
    /// §4.7.6: no en lugares de reunión ni con más de 4,79 kN/m²).
    pub reducible: bool,
}

/// Opciones del predimensionado de columnas.
#[derive(Clone, Copy, Debug)]
pub struct OpcionesColumnas {
    /// Tensión de fluencia del acero, MPa.
    pub fy: f64,
    /// Cuantía supuesta `ρ = Ast / Ag` (entre 0,01 y 0,08, ACI 318-19 §10.6.1.1).
    pub cuantia: f64,
    /// Factor de reducción `φ` a compresión (0,65 con estribos, Tabla 21.2.2).
    pub phi: f64,
    /// Reducir la sobrecarga por área de influencia (§4.7.2).
    pub reducir: bool,
    /// `KLL` de la Tabla 4.7-1 (4 en columnas interiores y exteriores sin losas en
    /// voladizo).
    pub kll: f64,
    /// Distancia en planta (m) hasta la que una columna que nace donde termina otra
    /// se toma como su continuación (columnas apiladas, una por piso).
    pub tol: f64,
}

/// Lo que junta una columna desde arriba hasta un tramo.
#[derive(Clone, Copy, Debug, Default)]
struct Acumulado {
    area: f64,
    area_red: f64,
    pisos_red: usize,
    /// `[D, L reducible, L no reducible, Lr, S]`, kN.
    q: [f64; 5],
}

impl Acumulado {
    fn sumar(&mut self, o: &Acumulado) {
        self.area += o.area;
        self.area_red += o.area_red;
        self.pisos_red += o.pisos_red;
        for t in 0..5 {
            self.q[t] += o.q[t];
        }
    }
}

/// Tramo de columna debajo de un piso que apoya.
#[derive(Clone, Copy, Debug, Default, PartialEq)]
pub struct TramoColumna {
    /// Índice del piso que apoya el tramo desde abajo.
    pub piso: usize,
    /// Área de influencia en ese piso, m².
    pub area_piso: f64,
    /// Área de influencia acumulada de ese piso y los de arriba, m².
    pub area: f64,
    /// Cargas acumuladas sin mayorar `[D, L, Lr, S]`, kN.
    pub cargas: [f64; 4],
    /// Sobrecarga acumulada después de la reducción, kN.
    pub l_reducida: f64,
    /// Factor de reducción aplicado a la parte reducible.
    pub factor: f64,
    /// Carga axial mayorada, kN.
    pub pu: f64,
    /// Área bruta necesaria, m².
    pub ag: f64,
}

/// Carga axial mayorada con las combinaciones gravitatorias de ASCE 7-16 §2.3.1 (1)
/// a (3) (CIRSOC 201-2005 §9.2.1, ecuaciones (9-1) a (9-3) con `f1 = 1`):
/// `max(1,4 D; 1,2 D + 1,6 L + 0,5 max(Lr, S); 1,2 D + 1,6 max(Lr, S) + L)`.
pub fn axil_mayorado(d: f64, l: f64, lr: f64, s: f64) -> f64 {
    let techo = lr.max(s);
    (1.4 * d)
        .max(1.2 * d + 1.6 * l + 0.5 * techo)
        .max(1.2 * d + 1.6 * techo + l)
}

/// Área bruta necesaria (m²) para `pu` (kN) a compresión centrada con la tope de
/// ACI 318-19 §22.4.2.1 (columnas con estribos): `φ 0,80 Po ≥ Pu`, con
/// `Po = 0,85 f'c (Ag − Ast) + fy Ast` (§22.4.2.2) y `Ast = ρ Ag`.
pub fn area_necesaria(pu: f64, fc: f64, fy: f64, cuantia: f64, phi: f64) -> f64 {
    let tension = 0.85 * fc * (1.0 - cuantia) + fy * cuantia; // MPa = 1000 kN/m²
    pu / (phi * 0.80 * tension * 1000.0)
}

/// Celda de Voronoi de la columna `i` entre `puntos`, recortada a `marco`.
fn celda(i: usize, puntos: &[P2], marco: &[P2]) -> Vec<P2> {
    let pi = puntos[i];
    let mut r = marco.to_vec();
    for (j, pj) in puntos.iter().enumerate() {
        if j == i || r.is_empty() {
            continue;
        }
        // Más cerca de pi que de pj: (pj − pi)·p ≤ (|pj|² − |pi|²) / 2.
        let d = resta(*pj, pi);
        let k = 0.5 * (prod(*pj, *pj) - prod(pi, pi));
        r = crate::huecos::recortar(&r, |p| prod(d, p) - k);
    }
    r
}

/// Área de la parte de `poligono` (simple, cualquier orientación) dentro del
/// polígono convexo antihorario `convexo`.
fn area_dentro(poligono: &[P2], convexo: &[P2]) -> f64 {
    let mut r = poligono.to_vec();
    let n = convexo.len();
    for k in 0..n {
        let (a, b) = (convexo[k], convexo[(k + 1) % n]);
        r = crate::huecos::recortar(&r, |p| -cruz(resta(b, a), resta(p, a)));
        if r.is_empty() {
            return 0.0;
        }
    }
    area_con_signo(&r).abs()
}

/// Predimensiona las columnas por área de influencia. En cada piso `k`, cada punto
/// de losa carga a la columna más cercana de las que apoyan ese piso (celdas de
/// Voronoi recortadas a las losas: el área de las losas se reparte entera). Las
/// cargas se acumulan desde arriba; en el tramo debajo del piso `k`, la sobrecarga
/// reducible se reduce con el área acumulada de las losas reducibles y la cantidad
/// de pisos que aportan a ella. Una columna que nace en el piso donde termina otra y
/// en el mismo punto (columnas modeladas piso por piso) le baja lo que junta. Los muros y los huecos no se descuentan (del lado
/// seguro). Devuelve, por columna, sus tramos de abajo hacia arriba.
pub fn predimensionar_columnas(
    columnas: &[ColumnaPredim],
    losas: &[LosaCargada],
    pisos: usize,
    op: &OpcionesColumnas,
) -> Result<Vec<Vec<TramoColumna>>, ErrorNervi> {
    if !(0.0..1.0).contains(&op.cuantia) || op.phi.is_nan() || op.phi <= 0.0 {
        return Err(ErrorNervi::ModeloInvalido(
            "la cuantía va entre 0 y 1 y φ es positivo".into(),
        ));
    }
    if let Some(c) = columnas
        .iter()
        .find(|c| c.hasta >= pisos || c.desde >= c.hasta)
    {
        return Err(ErrorNervi::ModeloInvalido(format!(
            "columna con pisos fuera de orden: {} a {}",
            c.desde, c.hasta
        )));
    }
    // aportes[c][k] = (área, área reducible, [D, L reducible, L no reducible, Lr, S]).
    let mut aportes = vec![vec![(0.0, 0.0, [0.0; 5]); pisos]; columnas.len()];
    for k in 0..pisos {
        let ids: Vec<usize> = (0..columnas.len())
            .filter(|&c| columnas[c].apoya(k))
            .collect();
        let del_piso: Vec<&LosaCargada> = losas.iter().filter(|l| l.grupo == k).collect();
        if ids.is_empty() || del_piso.is_empty() {
            continue;
        }
        let puntos: Vec<P2> = ids.iter().map(|&c| columnas[c].punto).collect();
        let mut todos: Vec<P2> = puntos.clone();
        for l in &del_piso {
            todos.extend_from_slice(&l.contorno);
        }
        let [x0, y0, x1, y1] = caja(&todos);
        let m = (x1 - x0).max(y1 - y0).max(1.0);
        let marco = [
            [x0 - m, y0 - m],
            [x1 + m, y0 - m],
            [x1 + m, y1 + m],
            [x0 - m, y1 + m],
        ];
        let cajas: Vec<[f64; 4]> = del_piso.iter().map(|l| caja(&l.contorno)).collect();
        let por_columna: Vec<(f64, f64, [f64; 5])> = (0..ids.len())
            .into_par_iter()
            .map(|n| {
                let cel = celda(n, &puntos, &marco);
                let mut acc = (0.0, 0.0, [0.0; 5]);
                if cel.len() < 3 {
                    return acc;
                }
                let cc = caja(&cel);
                for (l, cl) in del_piso.iter().zip(&cajas) {
                    if !cajas_se_tocan(&cc, cl) {
                        continue;
                    }
                    let a = area_dentro(&l.contorno, &cel);
                    if a == 0.0 {
                        continue;
                    }
                    let [d, lv, lr, s] = l.cargas;
                    acc.0 += a;
                    acc.2[0] += a * d;
                    if l.reducible {
                        acc.1 += a;
                        acc.2[1] += a * lv;
                    } else {
                        acc.2[2] += a * lv;
                    }
                    acc.2[3] += a * lr;
                    acc.2[4] += a * s;
                }
                acc
            })
            .collect();
        for (n, &c) in ids.iter().enumerate() {
            aportes[c][k] = por_columna[n];
        }
    }
    // Columnas apiladas: una que nace en el piso donde termina otra, en el mismo punto
    // (a `tol`), le baja a esa lo que junta. Se recorren de arriba hacia abajo.
    let mut orden: Vec<usize> = (0..columnas.len()).collect();
    orden.sort_by(|&a, &b| columnas[b].desde.cmp(&columnas[a].desde));
    let mut base: Vec<Acumulado> = vec![Acumulado::default(); columnas.len()];
    let mut salida: Vec<Vec<TramoColumna>> = vec![Vec::new(); columnas.len()];
    for &c in &orden {
        let col = &columnas[c];
        let mut acc = Acumulado::default();
        for (d, otra) in columnas.iter().enumerate() {
            let p = resta(otra.punto, col.punto);
            if d != c && otra.desde == col.hasta && largo(p) <= op.tol {
                acc.sumar(&base[d]);
            }
        }
        let mut tramos = Vec::with_capacity(col.hasta - col.desde);
        for k in (col.desde + 1..=col.hasta).rev() {
            let (a, ar, qk) = aportes[c][k];
            acc.area += a;
            acc.area_red += ar;
            acc.pisos_red += usize::from(ar > 0.0);
            for t in 0..5 {
                acc.q[t] += qk[t];
            }
            let q = acc.q;
            let factor = if op.reducir {
                factor_reduccion_sobrecarga(op.kll, acc.area_red, acc.pisos_red)
            } else {
                1.0
            };
            let l_red = factor * q[1] + q[2];
            let pu = axil_mayorado(q[0], l_red, q[3], q[4]);
            tramos.push(TramoColumna {
                piso: k,
                area_piso: a,
                area: acc.area,
                cargas: [q[0], q[1] + q[2], q[3], q[4]],
                l_reducida: l_red,
                factor,
                pu,
                ag: area_necesaria(pu, col.fc, op.fy, op.cuantia, op.phi),
            });
        }
        tramos.reverse();
        base[c] = acc;
        salida[c] = tramos;
    }
    Ok(salida)
}
