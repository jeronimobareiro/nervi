// SPDX-License-Identifier: GPL-3.0-or-later
//! Perfiles I de doble simetría: propiedades geométricas a partir de las
//! dimensiones, con fórmulas cerradas (no se copian tablas de catálogos).
//!
//! Unidades coherentes cualesquiera (Nervi usa mm). Los perfiles laminados llevan
//! cuatro acuerdos de radio `r` entre alma y alas; los soldados, `r = 0`.
//!
//! Fuentes:
//! - Área, inercias y módulos: suma de rectángulos y de las cuatro enjutas de los
//!   acuerdos (cuadrado `r × r` menos un cuarto de círculo), con el teorema de Steiner.
//! - Torsión uniforme `J`: El Darwish y Johnston (1965), fórmula de AISC Design
//!   Guide 9 (Seaburg y Carter, 1997), con el término de la unión alma-ala.
//! - Alabeo `Cw = Iy ho² / 4` (AISC Design Guide 9, perfiles I de doble simetría).
//! - `rts² = √(Iy Cw) / Sx` (AISC 360-22, ec. F2-7).

use std::f64::consts::PI;
use std::fmt;

/// Cómo se fabrica el perfil: cambia los límites de esbeltez de las alas
/// (AISC 360-22, tablas B4.1a y B4.1b) y el factor de corte de G2.1(a).
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Fabricacion {
    /// Laminado en caliente (W, HE, IPE...), con acuerdos entre alma y alas.
    Laminado,
    /// Armado con chapas soldadas.
    Soldado,
}

/// Dimensiones de un perfil I de doble simetría.
#[derive(Clone, Copy, Debug, PartialEq)]
pub struct DimensionesI {
    /// Altura total `d`.
    pub d: f64,
    /// Ancho de las alas `bf`.
    pub bf: f64,
    /// Espesor de las alas `tf`.
    pub tf: f64,
    /// Espesor del alma `tw`.
    pub tw: f64,
    /// Radio del acuerdo entre alma y alas (0 en perfiles soldados).
    pub r: f64,
    pub fabricacion: Fabricacion,
}

/// Propiedades de la sección que usa la verificación según AISC 360-22.
///
/// Los campos son públicos: se pueden calcular con
/// [`PropiedadesI::desde_dimensiones`] o cargar las de un catálogo.
#[derive(Clone, Copy, Debug, PartialEq)]
pub struct PropiedadesI {
    pub d: f64,
    pub bf: f64,
    pub tf: f64,
    pub tw: f64,
    /// Altura del alma para la esbeltez y el corte: distancia libre entre alas
    /// menos los acuerdos en laminados (`d − 2k`), entre alas en soldados (B4.1).
    pub h: f64,
    /// Distancia entre baricentros de las alas, `d − tf`.
    pub ho: f64,
    pub a: f64,
    /// Inercia alrededor del eje fuerte (paralelo a las alas).
    pub ix: f64,
    /// Inercia alrededor del eje débil (paralelo al alma).
    pub iy: f64,
    pub sx: f64,
    pub sy: f64,
    pub zx: f64,
    pub zy: f64,
    pub rx: f64,
    pub ry: f64,
    pub j: f64,
    pub cw: f64,
    pub rts: f64,
    pub fabricacion: Fabricacion,
}

/// Dimensiones que no forman un perfil I.
#[derive(Clone, Debug, PartialEq)]
pub enum ErrorPerfil {
    /// Una dimensión no es un número positivo (`r` puede ser 0).
    Dimension { nombre: &'static str, valor: f64 },
    /// Las dimensiones no cierran (por ejemplo, alas que se tocan).
    Geometria(String),
}

impl fmt::Display for ErrorPerfil {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        match self {
            ErrorPerfil::Dimension { nombre, valor } => {
                write!(f, "la dimensión {nombre} = {valor} tiene que ser positiva")
            }
            ErrorPerfil::Geometria(m) => write!(f, "{m}"),
        }
    }
}

impl std::error::Error for ErrorPerfil {}

fn positiva(nombre: &'static str, valor: f64) -> Result<(), ErrorPerfil> {
    if valor.is_finite() && valor > 0.0 {
        Ok(())
    } else {
        Err(ErrorPerfil::Dimension { nombre, valor })
    }
}

/// Enjuta de un acuerdo de radio `r`: área, distancia del baricentro a cada una de
/// sus dos caras rectas e inercia baricéntrica respecto de un eje paralelo a ellas.
///
/// Cuadrado `r × r` menos un cuarto de círculo de radio `r`: área `(1 − π/4) r²`,
/// baricentro a `r (10 − 3π)/(12 − 3π)` de cada cara e inercia respecto de una cara
/// `r⁴ (1 − 5π/16)`.
fn enjuta(r: f64) -> (f64, f64, f64) {
    let area = (1.0 - PI / 4.0) * r * r;
    let u = r * (10.0 - 3.0 * PI) / (12.0 - 3.0 * PI);
    let i_cara = r.powi(4) * (1.0 - 5.0 * PI / 16.0);
    (area, u, i_cara - area * u * u)
}

impl PropiedadesI {
    /// Propiedades a partir de las dimensiones.
    pub fn desde_dimensiones(dim: &DimensionesI) -> Result<Self, ErrorPerfil> {
        let DimensionesI {
            d,
            bf,
            tf,
            tw,
            r,
            fabricacion,
        } = *dim;
        positiva("d", d)?;
        positiva("bf", bf)?;
        positiva("tf", tf)?;
        positiva("tw", tw)?;
        if !(r.is_finite() && r >= 0.0) {
            return Err(ErrorPerfil::Dimension {
                nombre: "r",
                valor: r,
            });
        }
        let hw = d - 2.0 * tf; // alma entre alas
        let k = tf + r;
        if d - 2.0 * k <= 0.0 {
            return Err(ErrorPerfil::Geometria(format!(
                "las alas y los acuerdos (2·(tf + r) = {}) no dejan alma en d = {d}",
                2.0 * k
            )));
        }
        if tw + 2.0 * r >= bf {
            return Err(ErrorPerfil::Geometria(format!(
                "el alma y los acuerdos (tw + 2r = {}) no caben en bf = {bf}",
                tw + 2.0 * r
            )));
        }
        let (af, u, ic) = enjuta(r);
        let yf = d / 2.0 - tf; // cara interior del ala
        let xf = tw / 2.0; // cara del alma

        let a = 2.0 * bf * tf + hw * tw + 4.0 * af;
        let y_ala = d / 2.0 - tf / 2.0;
        let ix = 2.0 * (bf * tf.powi(3) / 12.0 + bf * tf * y_ala * y_ala)
            + tw * hw.powi(3) / 12.0
            + 4.0 * (ic + af * (yf - u) * (yf - u));
        let iy = 2.0 * tf * bf.powi(3) / 12.0
            + hw * tw.powi(3) / 12.0
            + 4.0 * (ic + af * (xf + u) * (xf + u));
        // Módulos plásticos: dos veces el momento estático de media sección.
        let zx = 2.0 * (bf * tf * y_ala + tw * yf * yf / 2.0 + 2.0 * af * (yf - u));
        let zy = 2.0 * (tf * bf * bf / 4.0 + hw * tw * tw / 8.0 + 2.0 * af * (xf + u));

        // Torsión uniforme (AISC Design Guide 9, El Darwish y Johnston).
        let j_ala = bf
            * tf.powi(3)
            * (1.0 / 3.0 - 0.21 * tf / bf * (1.0 - tf.powi(4) / (12.0 * bf.powi(4))));
        let j_alma = hw * tw.powi(3) / 3.0;
        let (t, t1) = if tf < tw { (tf, tw) } else { (tw, tf) };
        let alfa = t / t1 * (0.15 + 0.10 * r / t);
        let dd = ((tf + r).powi(2) + tw * (r + tw / 4.0)) / (2.0 * r + tf);
        let j = 2.0 * j_ala + j_alma + 2.0 * alfa * dd.powi(4);

        let ho = d - tf;
        let cw = iy * ho * ho / 4.0;
        let sx = 2.0 * ix / d;
        let h = match fabricacion {
            Fabricacion::Laminado => d - 2.0 * k,
            Fabricacion::Soldado => hw,
        };
        Ok(PropiedadesI {
            d,
            bf,
            tf,
            tw,
            h,
            ho,
            a,
            ix,
            iy,
            sx,
            sy: 2.0 * iy / bf,
            zx,
            zy,
            rx: (ix / a).sqrt(),
            ry: (iy / a).sqrt(),
            j,
            cw,
            rts: ((iy * cw).sqrt() / sx).sqrt(),
            fabricacion,
        })
    }

    /// Revisa que las propiedades (calculadas o cargadas de un catálogo) sean
    /// números positivos y coherentes.
    pub fn validar(&self) -> Result<(), ErrorPerfil> {
        for (nombre, v) in [
            ("d", self.d),
            ("bf", self.bf),
            ("tf", self.tf),
            ("tw", self.tw),
            ("h", self.h),
            ("ho", self.ho),
            ("A", self.a),
            ("Ix", self.ix),
            ("Iy", self.iy),
            ("Sx", self.sx),
            ("Sy", self.sy),
            ("Zx", self.zx),
            ("Zy", self.zy),
            ("rx", self.rx),
            ("ry", self.ry),
            ("J", self.j),
            ("Cw", self.cw),
            ("rts", self.rts),
        ] {
            positiva(nombre, v)?;
        }
        if 2.0 * self.tf >= self.d {
            return Err(ErrorPerfil::Geometria(format!(
                "las alas (2·tf = {}) ocupan toda la altura d = {}",
                2.0 * self.tf,
                self.d
            )));
        }
        Ok(())
    }
}
