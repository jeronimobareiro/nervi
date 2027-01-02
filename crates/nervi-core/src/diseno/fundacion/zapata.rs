// SPDX-License-Identifier: GPL-3.0-or-later
//! Zapatas aisladas rectangulares de altura constante.
//!
//! Con las combinaciones de **servicio** se verifica el suelo: tensión máxima de
//! contacto contra la admisible, con el peso de la base y del relleno, la
//! excentricidad en las dos direcciones y el despegue ([`super::suelo`]). Con las
//! **mayoradas** se dimensiona el hormigón con la presión neta que dejan las cargas
//! de la columna (el peso propio y el relleno, uniformes, no flexionan ni cortan la
//! base), también con despegue si lo hay:
//!
//! - **Flexión** en las caras de la columna, en todo el ancho (ACI 318-19 §13.2.7.1,
//!   CIRSOC 201-2005 §15.4.2), con la armadura mínima y la separación máxima de la
//!   norma. La armadura paralela al lado largo va abajo. En bases rectangulares la
//!   del lado corto se concentra en una banda central de ancho igual al lado corto
//!   con la fracción `γs = 2/(β + 1)` (ACI 318-19 §13.3.3.3, CIRSOC 201-2005
//!   §15.4.4.2).
//! - **Cortante en una dirección** a la distancia `d` de las caras (ACI 318-19
//!   §13.2.7.2 y §22.5, CIRSOC 201-2005 §15.5.2 y §11.1.3.1), sin armadura de corte.
//! - **Punzonado** en el perímetro a `d/2` de la columna (ACI 318-19 §22.6.4.1,
//!   CIRSOC 201-2005 §11.12.1.2), recortado por los bordes de la base (con
//!   `αs` = 40, 30 o 20 según queden 4, 3 o 2 lados), con la transferencia de
//!   momento por excentricidad del corte: `vu = Vu/Ac + γv Mu c/Jc` en cada
//!   dirección, `γv = 1 − 1/(1 + (2/3)√(b1/b2))` (ACI 318-19 §8.4.2.2 y §8.4.4.2,
//!   CIRSOC 201-2005 §13.5.3.2 y §11.12.6). El momento no equilibrado es el de la
//!   columna más el de su carga respecto del baricentro del perímetro, menos el de
//!   la presión del suelo dentro del perímetro. No se toma el brazo del corte
//!   horizontal de la columna dentro de la altura del bloque.
//! - **Anclaje** de las barras desde la cara de la columna hasta el extremo, con el
//!   recubrimiento: recto si alcanza; si no, con gancho normal; si tampoco, la base
//!   no cumple.
//! - **Altura útil** mínima de 150 mm (ACI 318-19 §13.3.1.2, CIRSOC 201-2005 §15.7).
//!
//! Lo que cambia de una norma a otra (`Vc` en una y dos direcciones, efecto de
//! tamaño, cuantía mínima, separación máxima, largos de anclaje) se pide a
//! [`NormaHormigon`]; `φ` de corte y de flexión y la flexión de la sección salen de
//! los mismos núcleos que las vigas ([`crate::diseno::viga`]).
//!
//! Unidades: geometría de la base en m, cargas en kN y kN·m, tensiones del suelo
//! en kPa; hormigón y armaduras en MPa y mm.
//!
//! **Experimental**: falta la revisión de un ingeniero estructural.

use super::suelo::{contacto, rectangulo, Contacto, ErrorSuelo, Punto};
use crate::diseno::norma::NormaHormigon;
use crate::diseno::viga::{armadura_simple, resistencia, MaterialViga};
use crate::numeros::piso_usize;

/// Reacción del análisis en el pie de la columna, sobre la cara superior de la
/// base: fuerza que el apoyo ejerce sobre la estructura en ejes globales (Z hacia
/// arriba), kN y kN·m. La columna carga la base con la opuesta.
#[derive(Clone, Copy, Debug, Default, PartialEq)]
pub struct Reaccion {
    pub fx: f64,
    pub fy: f64,
    pub fz: f64,
    pub mx: f64,
    pub my: f64,
}

/// Geometría de una zapata aislada, m. El origen es el centro de la base.
#[derive(Clone, Copy, Debug, PartialEq)]
pub struct Zapata {
    /// Lado sobre X.
    pub bx: f64,
    /// Lado sobre Y.
    pub by: f64,
    /// Altura total.
    pub h: f64,
    /// Lados de la columna (rectangular, de hormigón) sobre X y sobre Y.
    pub cx: f64,
    pub cy: f64,
    /// Centro de la columna respecto del centro de la base (bases excéntricas).
    pub x_col: f64,
    pub y_col: f64,
}

/// Materiales: `fc`, `fy` en MPa y `lam` (factor de hormigón liviano `λ`).
#[derive(Clone, Copy, Debug, PartialEq)]
pub struct MaterialZapata<N: NormaHormigon> {
    pub fc: f64,
    pub fy: f64,
    pub lam: f64,
    pub norma: N,
}

/// Datos del suelo y del armado.
#[derive(Clone, Copy, Debug, PartialEq)]
pub struct CriteriosZapata<'a> {
    /// Tensión admisible del suelo con las combinaciones de servicio, kPa.
    pub q_adm: f64,
    /// Peso unitario del hormigón, kN/m³ (peso propio de la base en servicio).
    pub gamma_hormigon: f64,
    /// Carga permanente uniforme sobre la base en servicio (relleno, contrapiso),
    /// kPa.
    pub q_sobre: f64,
    /// Recubrimiento libre de las barras inferiores y en los bordes, mm.
    pub recubrimiento: f64,
    /// Diámetros de barra disponibles, mm.
    pub diametros: &'a [f64],
    /// Tamaño máximo del agregado, mm (separación libre mínima).
    pub d_agregado: f64,
    /// Separación entre centros mínima que se prefiere en obra, mm: entre los
    /// diámetros que la respetan se elige el de menor área; solo si ninguno la
    /// respeta se baja hasta la mínima de la norma.
    pub separacion_practica: f64,
    /// Despreciar el efecto de tamaño `λs` en el cortante de bases donde la norma
    /// lo permite (ACI 318-19 §13.2.6.2; CIRSOC 201-2005 no lo tiene).
    pub sin_tamano: bool,
}

/// Dirección de las barras: paralelas a X (toman la flexión de los voladizos
/// sobre X) o a Y.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Direccion {
    X,
    Y,
}

/// Cómo se ancla la barra desde la cara de la columna.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum TipoAnclaje {
    Recto,
    Gancho,
    Insuficiente,
}

/// Anclaje de las barras de una dirección, mm.
#[derive(Clone, Copy, Debug, PartialEq)]
pub struct Anclaje {
    pub tipo: TipoAnclaje,
    /// Largo disponible: del voladizo más corto menos el recubrimiento.
    pub disponible: f64,
    /// Largo de anclaje recto y con gancho normal.
    pub ld: f64,
    pub ldh: f64,
}

/// Banda central de la armadura del lado corto en bases rectangulares.
#[derive(Clone, Copy, Debug, PartialEq)]
pub struct Banda {
    /// `γs = 2/(β + 1)`, con `β` lado largo / lado corto de la base.
    pub gamma_s: f64,
    /// Ancho de la banda (el lado corto), mm.
    pub ancho: f64,
    /// Barras dentro de la banda y separaciones dentro y fuera de ella, mm.
    pub n_banda: usize,
    pub s_banda: f64,
    pub s_fuera: f64,
}

/// Armadura de flexión de una dirección.
#[derive(Clone, Copy, Debug, PartialEq)]
pub struct ArmaduraZapata {
    pub direccion: Direccion,
    /// Si va en la capa inferior.
    pub inferior: bool,
    pub diametro: f64,
    pub n: usize,
    /// Separación entre centros, mm.
    pub separacion: f64,
    /// Armadura colocada, requerida por resistencia y mínima, mm².
    pub area: f64,
    pub as_req: f64,
    pub as_min: f64,
    /// Altura útil, mm.
    pub d: f64,
    /// Momento último en la cara de la columna y resistencia de diseño, kN·m.
    pub mu: f64,
    pub phi_mn: f64,
    pub anclaje: Anclaje,
    pub banda: Option<Banda>,
}

/// Cortante en una dirección (secciones a `d` de las caras), kN.
#[derive(Clone, Copy, Debug, PartialEq)]
pub struct CortanteZapata {
    pub direccion: Direccion,
    pub vu: f64,
    pub phi_vc: f64,
    /// Combinación mayorada que manda.
    pub combinacion: usize,
}

/// Punzonado: tensiones en MPa, perímetro en mm.
#[derive(Clone, Copy, Debug, PartialEq)]
pub struct Punzonado {
    /// Corte que atraviesa el perímetro, kN.
    pub vu: f64,
    /// Tensión máxima con la transferencia de momento y tensión resistente `φ vc`.
    pub vu_max: f64,
    pub phi_vc: f64,
    pub b0: f64,
    pub d: f64,
    pub alfa_s: f64,
    pub combinacion: usize,
}

/// Verificación del suelo con una combinación de servicio.
#[derive(Clone, Copy, Debug, PartialEq)]
pub struct VerificacionSuelo {
    pub combinacion: usize,
    /// Carga vertical total con el peso propio y el relleno, kN.
    pub n: f64,
    pub ex: f64,
    pub ey: f64,
    /// Tensiones de contacto, kPa, y fracción de la base que apoya.
    pub q_max: f64,
    pub q_min: f64,
    pub fraccion: f64,
}

/// Lo que no cumple.
#[derive(Clone, Copy, Debug, PartialEq)]
pub enum Falla {
    /// La tensión de contacto de una combinación de servicio supera la admisible.
    Suelo {
        combinacion: usize,
    },
    /// Una combinación no tiene tensiones de contacto posibles (tracción o vuelco).
    Contacto {
        combinacion: usize,
        mayorada: bool,
        error: ErrorSuelo,
    },
    /// La altura útil es menor que la mínima.
    AlturaUtil,
    Punzonado,
    Cortante(Direccion),
    /// Ninguna armadura simple alcanza (hace falta más altura) o ningún diámetro
    /// entra con las separaciones de la norma.
    Flexion(Direccion),
    Anclaje(Direccion),
}

/// Resultado del diseño de una zapata.
#[derive(Clone, Debug, PartialEq)]
pub struct DisenoZapata {
    pub zapata: Zapata,
    pub suelo: Vec<VerificacionSuelo>,
    /// Razón `q_max / q_adm` de la combinación que manda.
    pub razon_suelo: f64,
    pub armadura_x: Option<ArmaduraZapata>,
    pub armadura_y: Option<ArmaduraZapata>,
    pub cortante_x: Option<CortanteZapata>,
    pub cortante_y: Option<CortanteZapata>,
    pub punzonado: Option<Punzonado>,
    pub fallas: Vec<Falla>,
}

impl DisenoZapata {
    /// Si la zapata cumple todas las verificaciones.
    pub fn cumple(&self) -> bool {
        self.fallas.is_empty()
    }
}

/// Datos que impiden calcular.
#[derive(Clone, Copy, Debug, PartialEq)]
pub enum ErrorZapata {
    /// Medidas, materiales o criterios no válidos; el texto dice cuál.
    Datos(&'static str),
    /// No se encontró una base que cumpla dentro de los tamaños que se prueban.
    SinSolucion,
}

impl std::fmt::Display for ErrorZapata {
    fn fmt(&self, f: &mut std::fmt::Formatter<'_>) -> std::fmt::Result {
        match self {
            ErrorZapata::Datos(s) => write!(f, "datos de la zapata no válidos: {s}"),
            ErrorZapata::SinSolucion => {
                write!(
                    f,
                    "no se encontró una zapata que cumpla dentro de 20 m de lado y 5 m de altura"
                )
            }
        }
    }
}

impl std::error::Error for ErrorZapata {}

/// `(N, ∫x q, ∫y q)` que la reacción `r` pide al suelo, respecto del centro de la
/// base, con la carga permanente `w` (kN) centrada. La columna carga la base con
/// `−r` en `(x_col, y_col, h)`.
pub fn cargas_en_la_base(z: &Zapata, r: &Reaccion, w: f64) -> [f64; 3] {
    [
        r.fz + w,
        z.x_col * r.fz - z.h * r.fx - r.my,
        z.y_col * r.fz - z.h * r.fy + r.mx,
    ]
}

/// Tensiones de contacto de la reacción `r` con la carga permanente `w` (kN).
pub fn contacto_de(z: &Zapata, r: &Reaccion, w: f64) -> Result<Contacto, ErrorSuelo> {
    let [n, sx, sy] = cargas_en_la_base(z, r, w);
    contacto(z.bx, z.by, n, sx, sy)
}

/// Peso de la base y de lo que tiene encima en servicio, kN.
pub fn peso_permanente(z: &Zapata, c: &CriteriosZapata<'_>) -> f64 {
    (c.gamma_hormigon * z.h + c.q_sobre) * z.bx * z.by
}

/// Extremos de la columna sobre la dirección `dir`: `(cara negativa, cara
/// positiva, medio lado de la base)`.
fn caras(z: &Zapata, dir: Direccion) -> (f64, f64, f64) {
    match dir {
        Direccion::X => (z.x_col - z.cx / 2.0, z.x_col + z.cx / 2.0, z.bx / 2.0),
        Direccion::Y => (z.y_col - z.cy / 2.0, z.y_col + z.cy / 2.0, z.by / 2.0),
    }
}

/// Franja de la base entre las abscisas `a < b` de la dirección `dir`, en todo el
/// ancho.
fn franja(z: &Zapata, dir: Direccion, a: f64, b: f64) -> Vec<Punto> {
    match dir {
        Direccion::X => rectangulo(a, b, -z.by / 2.0, z.by / 2.0),
        Direccion::Y => rectangulo(-z.bx / 2.0, z.bx / 2.0, a, b),
    }
}

/// `(∫q, ∫s q)` en la franja `[a, b]`, con `s` la abscisa de la dirección.
fn integrales_franja(c: &Contacto, z: &Zapata, dir: Direccion, a: f64, b: f64) -> (f64, f64) {
    if b <= a {
        return (0.0, 0.0);
    }
    let i = c.integrales(&franja(z, dir, a, b));
    match dir {
        Direccion::X => (i[0], i[1]),
        Direccion::Y => (i[0], i[2]),
    }
}

/// Momento último en las caras de la columna para la dirección `dir`, kN·m: el
/// mayor de los dos voladizos, en todo el ancho de la base.
pub fn momento_caras(c: &Contacto, z: &Zapata, dir: Direccion) -> f64 {
    let (c0, c1, m) = caras(z, dir);
    let (q_pos, s_pos) = integrales_franja(c, z, dir, c1, m);
    let (q_neg, s_neg) = integrales_franja(c, z, dir, -m, c0);
    (s_pos - c1 * q_pos).max(c0 * q_neg - s_neg).max(0.0)
}

/// Cortante último en una dirección a la distancia `d` (m) de las caras, kN.
pub fn cortante_a_d(c: &Contacto, z: &Zapata, dir: Direccion, d: f64) -> f64 {
    let (c0, c1, m) = caras(z, dir);
    let (v_pos, _) = integrales_franja(c, z, dir, c1 + d, m);
    let (v_neg, _) = integrales_franja(c, z, dir, -m, c0 - d);
    v_pos.max(v_neg)
}

/// Tensiones de punzonado de una combinación mayorada con su contacto `c`.
/// `d` en m; devuelve `(Vu kN, vu_max kPa, b0 m, αs)`, o `None` si el perímetro
/// crítico cubre toda la base (no hay punzonado).
pub fn tension_punzonado(
    c: &Contacto,
    z: &Zapata,
    r: &Reaccion,
    d: f64,
) -> Option<(f64, f64, f64, f64)> {
    let (mx, my) = (z.bx / 2.0, z.by / 2.0);
    let (xa, xb) = (z.x_col - (z.cx + d) / 2.0, z.x_col + (z.cx + d) / 2.0);
    let (ya, yb) = (z.y_col - (z.cy + d) / 2.0, z.y_col + (z.cy + d) / 2.0);
    let (xa_r, xb_r) = (xa.max(-mx), xb.min(mx));
    let (ya_r, yb_r) = (ya.max(-my), yb.min(my));
    // Lados del perímetro que quedan dentro de la base: (paralelo a X, coordenada
    // fija, largo).
    let mut lados: Vec<(bool, f64, f64)> = Vec::with_capacity(4);
    if xa > -mx {
        lados.push((false, xa, yb_r - ya_r));
    }
    if xb < mx {
        lados.push((false, xb, yb_r - ya_r));
    }
    if ya > -my {
        lados.push((true, ya, xb_r - xa_r));
    }
    if yb < my {
        lados.push((true, yb, xb_r - xa_r));
    }
    if lados.is_empty() {
        return None;
    }
    let alfa_s = match lados.len() {
        4 => 40.0,
        3 => 30.0,
        _ => 20.0,
    };
    let b0: f64 = lados.iter().map(|l| l.2).sum();
    let (xm, ym) = ((xa_r + xb_r) / 2.0, (ya_r + yb_r) / 2.0);
    // Baricentro del perímetro.
    let xp = lados
        .iter()
        .map(|&(par_x, s, l)| l * if par_x { xm } else { s })
        .sum::<f64>()
        / b0;
    let yp = lados
        .iter()
        .map(|&(par_x, s, l)| l * if par_x { s } else { ym })
        .sum::<f64>()
        / b0;
    // Análogos del momento polar (ACI 318-19 R8.4.4.2.3): los lados paralelos a la
    // dirección de la variación suman su flexión propia; los perpendiculares, su
    // brazo.
    let mut jx = 0.0;
    let mut jy = 0.0;
    for &(par_x, s, l) in &lados {
        let propio = d * l.powi(3) / 12.0 + l * d.powi(3) / 12.0;
        if par_x {
            jx += propio + l * d * (xm - xp).powi(2);
            jy += l * d * (s - yp).powi(2);
        } else {
            jx += l * d * (s - xp).powi(2);
            jy += propio + l * d * (ym - yp).powi(2);
        }
    }
    let area = rectangulo(xa_r, xb_r, ya_r, yb_r);
    let i = c.integrales(&area);
    let vu = r.fz - i[0];
    // Momentos no equilibrados respecto del baricentro: ∫(x − xp) v dA y
    // ∫(y − yp) v dA que tiene que transmitir el perímetro.
    let m_x = (z.x_col - xp) * r.fz - (i[1] - xp * i[0]) - r.my;
    let m_y = (z.y_col - yp) * r.fz - (i[2] - yp * i[0]) + r.mx;
    let (b1, b2) = (xb_r - xa_r, yb_r - ya_r);
    let gv = |b1: f64, b2: f64| 1.0 - 1.0 / (1.0 + 2.0 / 3.0 * (b1 / b2).sqrt());
    let kx = if jx > 0.0 { gv(b1, b2) * m_x / jx } else { 0.0 };
    let ky = if jy > 0.0 { gv(b2, b1) * m_y / jy } else { 0.0 };
    let ac = b0 * d;
    let vu_max = [(xa_r, ya_r), (xb_r, ya_r), (xb_r, yb_r), (xa_r, yb_r)]
        .iter()
        .map(|&(x, y)| vu / ac + kx * (x - xp) + ky * (y - yp))
        .fold(f64::NEG_INFINITY, f64::max);
    Some((vu, vu_max, b0, alfa_s))
}

/// Cantidad entera `⌈x⌉` de barras (al menos `minimo`).
fn barras(x: f64, minimo: usize) -> usize {
    piso_usize(x.ceil()).max(minimo)
}

/// Armadura de una dirección con el diámetro `db`, o `None` si no entra con las
/// separaciones o si la flexión pide armadura doble.
#[allow(clippy::too_many_arguments)] // los datos de la sección y de la norma
fn armadura_con<N: NormaHormigon>(
    z: &Zapata,
    m: &MaterialZapata<N>,
    c: &CriteriosZapata<'_>,
    dir: Direccion,
    inferior: bool,
    d: f64,
    db: f64,
    mu: f64,
) -> Option<ArmaduraZapata> {
    let n_ = &m.norma;
    let ancho = match dir {
        Direccion::X => z.by * 1e3,
        Direccion::Y => z.bx * 1e3,
    };
    let h = z.h * 1e3;
    let rec = c.recubrimiento;
    let mat = MaterialViga {
        fc: m.fc,
        fy: m.fy,
        norma: m.norma,
    };
    // ACI 318-19 §7.3.3.1 y §8.3.3.1, CIRSOC 201-2005 §10.3.5: εt ≥ 0.004.
    let as_req = if mu > 0.0 {
        armadura_simple(mu, ancho, d, d, &mat, 0.004).simple?.as_req
    } else {
        0.0
    };
    let as_min = n_.cuantia_minima_fundacion(m.fy) * ancho * h;
    let as_nec = as_req.max(as_min);
    let ab = std::f64::consts::PI * db * db / 4.0;
    let util = ancho - 2.0 * rec - db; // entre centros de las barras extremas
    if util <= 0.0 {
        return None;
    }
    let s_max = n_.separacion_maxima_fundacion(h, db);
    let n = barras(as_nec / ab, 2).max(barras(util / s_max, 1) + 1);
    let n_f = f64::from(u32::try_from(n).ok()?);
    let s = util / (n_f - 1.0);
    if s - db < n_.separacion_libre_minima(db, c.d_agregado) {
        return None;
    }
    let area = n_f * ab;
    let phi_mn = resistencia(ancho, d, area, &mat, 0.0, 0.0, d).phi_mn;
    // Anclaje desde la cara de la columna: el voladizo más corto menos el
    // recubrimiento del extremo.
    let (c0, c1, medio) = caras(z, dir);
    let disponible = ((c0 + medio).min(medio - c1) * 1e3 - rec).max(0.0);
    let cb = (rec + db / 2.0).min(s / 2.0);
    let ld = n_.largo_anclaje_recto(m.fy, m.fc, m.lam, db, cb);
    let ldh = n_.largo_anclaje_gancho(m.fy, m.fc, m.lam, db, rec + db / 2.0);
    let tipo = if ld <= disponible {
        TipoAnclaje::Recto
    } else if ldh <= disponible {
        TipoAnclaje::Gancho
    } else {
        TipoAnclaje::Insuficiente
    };
    // Banda central del lado corto (barras paralelas al lado corto).
    let (largo_base, corto_base) = (z.bx.max(z.by), z.bx.min(z.by));
    let corta = match dir {
        Direccion::X => z.bx < z.by,
        Direccion::Y => z.by < z.bx,
    };
    let banda = if corta {
        let beta = largo_base / corto_base;
        let gamma_s = 2.0 / (beta + 1.0);
        let n_banda = barras(gamma_s * n_f, 1).min(n);
        let ancho_banda = corto_base * 1e3;
        let fuera = n - n_banda;
        let s_fuera = if fuera > 0 {
            (ancho - ancho_banda) / f64::from(u32::try_from(fuera).ok()?)
        } else {
            0.0
        };
        Some(Banda {
            gamma_s,
            ancho: ancho_banda,
            n_banda,
            s_banda: ancho_banda / f64::from(u32::try_from(n_banda).ok()?),
            s_fuera,
        })
    } else {
        None
    };
    Some(ArmaduraZapata {
        direccion: dir,
        inferior,
        diametro: db,
        n,
        separacion: s,
        area,
        as_req,
        as_min,
        d,
        mu,
        phi_mn,
        anclaje: Anclaje {
            tipo,
            disponible,
            ld,
            ldh,
        },
        banda,
    })
}

/// Mejor armadura de una dirección: la de menor área entre los diámetros que
/// entran, anclan y respetan la separación práctica; si no hay, se resigna primero
/// la separación práctica y después el anclaje. `d_de(db)` da la altura útil con
/// ese diámetro.
#[allow(clippy::too_many_arguments)] // los datos de la sección y de la norma
fn elegir_armadura<N: NormaHormigon>(
    z: &Zapata,
    m: &MaterialZapata<N>,
    c: &CriteriosZapata<'_>,
    dir: Direccion,
    inferior: bool,
    d_de: impl Fn(f64) -> f64,
    mu: f64,
) -> Option<ArmaduraZapata> {
    let mut mejor: Option<ArmaduraZapata> = None;
    for &db in c.diametros {
        let Some(a) = armadura_con(z, m, c, dir, inferior, d_de(db), db, mu) else {
            continue;
        };
        let reemplaza = match &mejor {
            None => true,
            Some(b) => {
                // Orden de preferencia: ancla, separación práctica, menor área.
                let clave = |x: &ArmaduraZapata| {
                    (
                        x.anclaje.tipo != TipoAnclaje::Insuficiente,
                        x.separacion >= c.separacion_practica,
                    )
                };
                let (ka, kb) = (clave(&a), clave(b));
                ka > kb || (ka == kb && a.area < b.area)
            }
        };
        if reemplaza {
            mejor = Some(a);
        }
    }
    mejor
}

fn validar<N: NormaHormigon>(
    z: &Zapata,
    m: &MaterialZapata<N>,
    c: &CriteriosZapata<'_>,
) -> Result<(), ErrorZapata> {
    let pos = |x: f64| x.is_finite() && x > 0.0;
    if !(pos(z.bx) && pos(z.by) && pos(z.h) && pos(z.cx) && pos(z.cy)) {
        return Err(ErrorZapata::Datos("las medidas tienen que ser positivas"));
    }
    if !(z.x_col.is_finite() && z.y_col.is_finite())
        || z.x_col.abs() + z.cx / 2.0 > z.bx / 2.0
        || z.y_col.abs() + z.cy / 2.0 > z.by / 2.0
    {
        return Err(ErrorZapata::Datos(
            "la columna tiene que quedar dentro de la base",
        ));
    }
    if !(pos(m.fc) && pos(m.fy) && pos(m.lam)) {
        return Err(ErrorZapata::Datos("f'c, fy y λ tienen que ser positivos"));
    }
    if !(pos(c.q_adm) && c.gamma_hormigon >= 0.0 && c.q_sobre.is_finite() && c.recubrimiento >= 0.0)
        || !c.d_agregado.is_finite()
        || !c.separacion_practica.is_finite()
    {
        return Err(ErrorZapata::Datos(
            "criterios del suelo o del recubrimiento",
        ));
    }
    if c.diametros.is_empty() || !c.diametros.iter().all(|&d| pos(d)) {
        return Err(ErrorZapata::Datos(
            "hace falta al menos un diámetro positivo",
        ));
    }
    Ok(())
}

/// Verifica y arma la zapata `z` con las combinaciones de servicio `servicio`
/// (suelo) y las mayoradas `mayoradas` (hormigón), dadas como reacciones del
/// análisis en el pie de la columna.
pub fn disenar_zapata<N: NormaHormigon>(
    z: &Zapata,
    m: &MaterialZapata<N>,
    c: &CriteriosZapata<'_>,
    servicio: &[Reaccion],
    mayoradas: &[Reaccion],
) -> Result<DisenoZapata, ErrorZapata> {
    validar(z, m, c)?;
    let mut fallas = Vec::new();

    // --- Suelo ---------------------------------------------------------------
    let w = peso_permanente(z, c);
    let mut suelo = Vec::with_capacity(servicio.len());
    let mut razon_suelo: f64 = 0.0;
    for (k, r) in servicio.iter().enumerate() {
        match contacto_de(z, r, w) {
            Ok(ct) => {
                razon_suelo = razon_suelo.max(ct.q_max / c.q_adm);
                if ct.q_max > c.q_adm {
                    fallas.push(Falla::Suelo { combinacion: k });
                }
                suelo.push(VerificacionSuelo {
                    combinacion: k,
                    n: r.fz + w,
                    ex: ct.ex,
                    ey: ct.ey,
                    q_max: ct.q_max,
                    q_min: ct.q_min,
                    fraccion: ct.fraccion,
                });
            }
            Err(error) => fallas.push(Falla::Contacto {
                combinacion: k,
                mayorada: false,
                error,
            }),
        }
    }

    // --- Presiones netas mayoradas -------------------------------------------
    let mut contactos: Vec<(usize, &Reaccion, Contacto)> = Vec::with_capacity(mayoradas.len());
    for (k, r) in mayoradas.iter().enumerate() {
        match contacto_de(z, r, 0.0) {
            Ok(ct) => contactos.push((k, r, ct)),
            Err(error) => fallas.push(Falla::Contacto {
                combinacion: k,
                mayorada: true,
                error,
            }),
        }
    }
    let mu_de = |dir| {
        contactos
            .iter()
            .map(|(_, _, ct)| momento_caras(ct, z, dir))
            .fold(0.0, f64::max)
    };
    let (mu_x, mu_y) = (mu_de(Direccion::X), mu_de(Direccion::Y));

    // --- Flexión y armado ----------------------------------------------------
    let h = z.h * 1e3;
    let rec = c.recubrimiento;
    let x_abajo = z.bx >= z.by;
    let (dir_inf, dir_sup, mu_inf, mu_sup) = if x_abajo {
        (Direccion::X, Direccion::Y, mu_x, mu_y)
    } else {
        (Direccion::Y, Direccion::X, mu_y, mu_x)
    };
    let inf = elegir_armadura(z, m, c, dir_inf, true, |db| h - rec - db / 2.0, mu_inf);
    let db_inf = inf.map_or_else(
        || c.diametros.iter().copied().fold(0.0, f64::max),
        |a| a.diametro,
    );
    let sup = elegir_armadura(
        z,
        m,
        c,
        dir_sup,
        false,
        |db| h - rec - db_inf - db / 2.0,
        mu_sup,
    );
    let (armadura_x, armadura_y) = if x_abajo { (inf, sup) } else { (sup, inf) };
    for (dir, a) in [(Direccion::X, &armadura_x), (Direccion::Y, &armadura_y)] {
        match a {
            None => fallas.push(Falla::Flexion(dir)),
            Some(a) if a.anclaje.tipo == TipoAnclaje::Insuficiente => {
                fallas.push(Falla::Anclaje(dir));
            }
            Some(_) => {}
        }
    }

    // Alturas útiles (con el diámetro elegido o, si no hay armadura, el mayor).
    let db_max = c.diametros.iter().copied().fold(0.0, f64::max);
    let d_dir = |a: &Option<ArmaduraZapata>, inferior: bool| {
        let sin_armadura = if inferior {
            h - rec - db_max / 2.0
        } else {
            h - rec - db_inf - db_max / 2.0
        };
        a.map_or(sin_armadura, |a| a.d)
    };
    let d_x = d_dir(&armadura_x, x_abajo);
    let d_y = d_dir(&armadura_y, !x_abajo);
    if d_x.min(d_y) < m.norma.altura_util_minima_fundacion() {
        fallas.push(Falla::AlturaUtil);
    }

    // --- Cortante en una dirección ---------------------------------------------
    let n_ = &m.norma;
    let rf = n_.raiz_fc_cortante(m.fc);
    let phi_v = n_.phi_cortante();
    let cortante = |dir: Direccion, a: &Option<ArmaduraZapata>, d: f64| {
        let ancho = match dir {
            Direccion::X => z.by * 1e3,
            Direccion::Y => z.bx * 1e3,
        };
        let area = a.map_or(0.0, |a| a.area);
        let rho = area / (ancho * d);
        let phi_vc = phi_v * n_.vc_fundacion(m.lam, rf, rho, ancho, d, c.sin_tamano) / 1e3;
        let mut peor: Option<CortanteZapata> = None;
        for (k, _, ct) in &contactos {
            let vu = cortante_a_d(ct, z, dir, d / 1e3);
            if peor.map_or(true, |p| vu > p.vu) {
                peor = Some(CortanteZapata {
                    direccion: dir,
                    vu,
                    phi_vc,
                    combinacion: *k,
                });
            }
        }
        peor
    };
    let cortante_x = cortante(Direccion::X, &armadura_x, d_x);
    let cortante_y = cortante(Direccion::Y, &armadura_y, d_y);
    for v in [cortante_x, cortante_y].into_iter().flatten() {
        if v.vu > v.phi_vc {
            fallas.push(Falla::Cortante(v.direccion));
        }
    }

    // --- Punzonado -------------------------------------------------------------
    let d_p = (d_x + d_y) / 2.0;
    let beta = z.cx.max(z.cy) / z.cx.min(z.cy);
    let mut punzonado: Option<Punzonado> = None;
    for (k, r, ct) in &contactos {
        let Some((vu, vu_max, b0, alfa_s)) = tension_punzonado(ct, z, r, d_p / 1e3) else {
            continue;
        };
        let (b0_mm, vu_max_mpa) = (b0 * 1e3, vu_max / 1e3);
        let phi_vc = phi_v * n_.vc_punzonado(m.lam, rf, beta, alfa_s, b0_mm, d_p, c.sin_tamano);
        let razon = vu_max_mpa / phi_vc;
        if punzonado.map_or(true, |p| razon > p.vu_max / p.phi_vc) {
            punzonado = Some(Punzonado {
                vu,
                vu_max: vu_max_mpa,
                phi_vc,
                b0: b0_mm,
                d: d_p,
                alfa_s,
                combinacion: *k,
            });
        }
    }
    if punzonado.is_some_and(|p| p.vu_max > p.phi_vc) {
        fallas.push(Falla::Punzonado);
    }

    Ok(DisenoZapata {
        zapata: *z,
        suelo,
        razon_suelo,
        armadura_x,
        armadura_y,
        cortante_x,
        cortante_y,
        punzonado,
        fallas,
    })
}

/// Opciones del dimensionado.
#[derive(Clone, Copy, Debug, PartialEq)]
pub struct OpcionesDimensionado {
    /// Relación `by / bx` de la base (1 = cuadrada).
    pub relacion: f64,
    /// Paso de las medidas, m (por ejemplo 0.05).
    pub paso: f64,
    /// Altura mínima, m.
    pub h_min: f64,
}

/// Cantidad de pasos que hacen falta para llegar a `x` (hacia arriba).
fn pasos(x: f64, paso: f64) -> u32 {
    u32::try_from(piso_usize((x / paso - 1e-9).ceil())).unwrap_or(u32::MAX)
}

/// `k` pasos, redondeado al milímetro para que las medidas sean las que se
/// escriben (sin el arrastre de sumar `paso` muchas veces).
fn medida(k: u32, paso: f64) -> f64 {
    (f64::from(k) * paso * 1e3).round() / 1e3
}

/// Si el suelo verifica con todas las combinaciones de servicio y hay contacto
/// con todas las mayoradas: lo mismo que miran las fallas `Suelo` y `Contacto` de
/// [`disenar_zapata`].
fn suelo_verifica(
    z: &Zapata,
    c: &CriteriosZapata<'_>,
    servicio: &[Reaccion],
    mayoradas: &[Reaccion],
) -> bool {
    let w = peso_permanente(z, c);
    servicio
        .iter()
        .all(|r| contacto_de(z, r, w).is_ok_and(|ct| ct.q_max <= c.q_adm))
        && mayoradas.iter().all(|r| contacto_de(z, r, 0.0).is_ok())
}

/// Pasos máximos de cada búsqueda (20 m de lado o 5 m de altura con 0.05 m).
const PASOS_MAX: usize = 400;

/// Dimensiona una zapata centrada bajo una columna `cx` × `cy` (m): la menor base
/// (con la relación y el paso de `o`) que verifica el suelo y, con ella, la menor
/// altura que cumple punzonado, cortante, flexión con armadura simple y altura útil
/// mínima. Si las barras no anclan ni con gancho se agranda la base.
pub fn dimensionar_zapata<N: NormaHormigon>(
    cx: f64,
    cy: f64,
    m: &MaterialZapata<N>,
    c: &CriteriosZapata<'_>,
    o: &OpcionesDimensionado,
    servicio: &[Reaccion],
    mayoradas: &[Reaccion],
) -> Result<DisenoZapata, ErrorZapata> {
    let pos = |x: f64| x.is_finite() && x > 0.0;
    if !(pos(o.relacion) && pos(o.paso) && pos(o.h_min)) {
        return Err(ErrorZapata::Datos("opciones del dimensionado"));
    }
    // Base mínima que contiene la columna.
    let mut kx = pasos(cx.max(cy / o.relacion), o.paso);
    let mut kh = pasos(o.h_min, o.paso);
    for _ in 0..PASOS_MAX {
        let bx = medida(kx, o.paso);
        let by = medida(pasos(bx * o.relacion, o.paso), o.paso);
        let z = Zapata {
            bx,
            by: by.max(cy),
            h: medida(kh, o.paso),
            cx,
            cy,
            x_col: 0.0,
            y_col: 0.0,
        };
        // Primero el suelo solo (mucho más barato que el diseño entero): si no
        // verifica, el diseño daría una falla de suelo o de contacto y también
        // agrandaría la base, así que el resultado es el mismo.
        if !suelo_verifica(&z, c, servicio, mayoradas) {
            kx += 1;
            continue;
        }
        let r = disenar_zapata(&z, m, c, servicio, mayoradas)?;
        if r.cumple() {
            return Ok(r);
        }
        let agrandar_base = r.fallas.iter().any(|f| {
            matches!(
                f,
                Falla::Suelo { .. } | Falla::Contacto { .. } | Falla::Anclaje(_)
            )
        });
        if agrandar_base {
            kx += 1;
        } else {
            kh += 1;
        }
    }
    Err(ErrorZapata::SinSolucion)
}

#[cfg(test)]
mod pruebas {
    use super::*;
    use crate::diseno::norma::{Aci318_19, Cirsoc201_2005};

    fn cerca(a: f64, b: f64, tol: f64) -> bool {
        (a - b).abs() <= tol * b.abs().max(1.0)
    }

    const DIAMETROS: [f64; 5] = [10.0, 12.0, 16.0, 20.0, 25.0];

    fn criterios() -> CriteriosZapata<'static> {
        CriteriosZapata {
            q_adm: 250.0,
            gamma_hormigon: 24.0,
            q_sobre: 0.0,
            recubrimiento: 50.0,
            diametros: &DIAMETROS,
            d_agregado: 19.0,
            separacion_practica: 100.0,
            sin_tamano: false,
        }
    }

    fn zapata(b: f64, h: f64) -> Zapata {
        Zapata {
            bx: b,
            by: b,
            h,
            cx: 0.4,
            cy: 0.4,
            x_col: 0.0,
            y_col: 0.0,
        }
    }

    #[test]
    fn reaccion_a_cargas_en_la_base() {
        let z = Zapata {
            x_col: 0.2,
            y_col: -0.1,
            ..zapata(2.0, 0.5)
        };
        let r = Reaccion {
            fx: 10.0,
            fy: -20.0,
            fz: 500.0,
            mx: 30.0,
            my: -40.0,
        };
        let [n, sx, sy] = cargas_en_la_base(&z, &r, 48.0);
        assert_eq!(n, 548.0);
        // ∫x q = x_col Rz − h Rx − My; ∫y q = y_col Rz − h Ry + Mx.
        assert!(cerca(sx, 0.2 * 500.0 - 0.5 * 10.0 + 40.0, 1e-15));
        assert!(cerca(sy, -0.1 * 500.0 + 0.5 * 20.0 + 30.0, 1e-15));
    }

    #[test]
    fn carga_centrada_estatica_cerrada() {
        let z = zapata(2.5, 0.6);
        let r = Reaccion {
            fz: 1000.0,
            ..Reaccion::default()
        };
        let ct = contacto_de(&z, &r, 0.0).unwrap();
        let q = 1000.0 / 6.25;
        let vol = (2.5 - 0.4) / 2.0;
        assert!(cerca(
            momento_caras(&ct, &z, Direccion::X),
            q * 2.5 * vol * vol / 2.0,
            1e-13
        ));
        assert!(cerca(
            cortante_a_d(&ct, &z, Direccion::Y, 0.5),
            q * 2.5 * (vol - 0.5),
            1e-13
        ));
        let (vu, vmax, b0, a) = tension_punzonado(&ct, &z, &r, 0.5).unwrap();
        assert!(cerca(vu, 1000.0 - q * 0.9 * 0.9, 1e-13));
        assert!(cerca(b0, 3.6, 1e-15));
        assert!(cerca(vmax, vu / (3.6 * 0.5), 1e-12));
        assert_eq!(a, 40.0);
    }

    #[test]
    fn punzonado_con_momento_de_la_columna() {
        // Con la presión del suelo lineal, el momento que transmite el perímetro es
        // el de la columna menos el del suelo dentro del perímetro.
        let z = zapata(3.0, 0.7);
        let (p, mom) = (1500.0, 200.0);
        let r = Reaccion {
            fz: p,
            my: -mom,
            ..Reaccion::default()
        };
        let ct = contacto_de(&z, &r, 0.0).unwrap();
        let d = 0.6;
        let (vu, vmax, b0, _) = tension_punzonado(&ct, &z, &r, d).unwrap();
        let b1 = 0.4 + d;
        let q0 = p / 9.0;
        let k = 12.0 * mom / 3.0f64.powi(4);
        assert!(cerca(vu, p - q0 * b1 * b1, 1e-12));
        let m_suelo = k * b1 * b1.powi(3) / 12.0;
        let m_unb = mom - m_suelo;
        let jc = d * b1.powi(3) / 6.0 + b1 * d.powi(3) / 6.0 + d * b1 * b1 * b1 / 2.0;
        let gv = 1.0 - 1.0 / (1.0 + 2.0 / 3.0);
        let esperado = vu / (b0 * d) + gv * m_unb * (b1 / 2.0) / jc;
        assert!(cerca(vmax, esperado, 1e-12), "{vmax} vs {esperado}");
    }

    #[test]
    fn perimetro_recortado_en_base_medianera() {
        // Columna contra el borde: quedan 3 lados y αs = 30.
        let z = Zapata {
            x_col: 1.0 - 0.2,
            ..zapata(2.0, 0.5)
        };
        let r = Reaccion {
            fz: 400.0,
            ..Reaccion::default()
        };
        let ct = contacto_de(&z, &r, 0.0).unwrap();
        let (_, _, b0, a) = tension_punzonado(&ct, &z, &r, 0.4).unwrap();
        assert_eq!(a, 30.0);
        assert!(cerca(b0, 0.8 + 2.0 * 0.6, 1e-14));
    }

    #[test]
    fn disena_y_dimensiona_con_las_dos_normas() {
        let c = criterios();
        let serv = [Reaccion {
            fz: 900.0,
            my: 40.0,
            ..Reaccion::default()
        }];
        let may = [Reaccion {
            fz: 1250.0,
            my: 60.0,
            ..Reaccion::default()
        }];
        let o = OpcionesDimensionado {
            relacion: 1.0,
            paso: 0.05,
            h_min: 0.3,
        };
        let aci = MaterialZapata {
            fc: 25.0,
            fy: 420.0,
            lam: 1.0,
            norma: Aci318_19,
        };
        let cir = MaterialZapata {
            fc: 25.0,
            fy: 420.0,
            lam: 1.0,
            norma: Cirsoc201_2005,
        };
        let ra = dimensionar_zapata(0.4, 0.4, &aci, &c, &o, &serv, &may).unwrap();
        let rc = dimensionar_zapata(0.4, 0.4, &cir, &c, &o, &serv, &may).unwrap();
        for r in [&ra, &rc] {
            assert!(r.cumple(), "{:?}", r.fallas);
            assert!(r.razon_suelo <= 1.0);
            let ax = r.armadura_x.unwrap();
            assert!(ax.phi_mn >= ax.mu);
            assert!(ax.area >= ax.as_req.max(ax.as_min));
        }
        // Con la base de ACI, CIRSOC (sin efecto de tamaño) pide a lo sumo la misma altura.
        assert!(rc.zapata.h <= ra.zapata.h + 1e-12);
    }
}
