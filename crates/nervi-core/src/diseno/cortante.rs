// SPDX-License-Identifier: GPL-3.0-or-later
//! Cortante en vigas no pretensadas: estribos verticales necesarios y elección de
//! diámetro, ramas y separación (issue #23).
//!
//! Unidades: MPa y mm; cortantes de entrada y salida en kN. Lo que depende de la
//! norma (`φ`, `Vc`, tope de la sección, armadura mínima, separación máxima) se
//! pide a [`NormaHormigon`]; con [`super::norma::Aci318_19`] es el método de
//! ACI 318-19 §22.5 y §9.6.3, §9.7.6.2.2, y da bit a bit los mismos números que
//! la versión anterior en Python (`nervi.design.aci318.cortante`).
//!
//! **Experimental**: falta la revisión de un ingeniero estructural.

use super::norma::NormaHormigon;

/// Materiales para cortante: `fc`, `fyt` en MPa y `lam` (factor de hormigón
/// liviano `λ`).
#[derive(Clone, Copy, Debug, PartialEq)]
pub struct MaterialCortante<N: NormaHormigon> {
    pub fc: f64,
    pub fyt: f64,
    pub lam: f64,
    pub norma: N,
}

/// Estribos necesarios para un `Vu`. Fuerzas en kN, `Av/s` en mm²/mm.
#[derive(Clone, Copy, Debug, PartialEq)]
pub struct ResultadoCortante {
    pub vu: f64,
    pub phi: f64,
    pub vc: f64,
    /// `Vs` necesario por resistencia (0 si alcanza el hormigón).
    pub vs_req: f64,
    pub av_s_req: f64,
    pub av_s_min: f64,
    /// El mayor de los dos anteriores.
    pub av_s: f64,
    pub requiere_estribos: bool,
    /// Separación máxima con el `Vs` requerido, mm.
    pub s_max: f64,
    /// `φ (Vc + Vs,tope)`, kN.
    pub vu_max_seccion: f64,
}

/// Por qué no se puede armar a cortante.
#[derive(Clone, Copy, Debug, PartialEq)]
pub enum ErrorCortante {
    /// `fyt` supera el máximo de la norma para cortante.
    Fyt { fyt: f64, maximo: f64 },
    /// `Vu` supera el tope de la sección (kN): hay que agrandarla.
    Seccion { vu: f64, vu_max: f64 },
    /// Ningún estribo de los dados cumple con la separación mínima.
    SinEstribo,
}

/// Separación máxima de estribos verticales, mm, con `vs` en kN.
pub fn separacion_maxima<N: NormaHormigon>(
    m: &MaterialCortante<N>,
    vs: f64,
    b: f64,
    d: f64,
) -> f64 {
    let rf = m.norma.raiz_fc_cortante(m.fc);
    m.norma.separacion_maxima_estribos(vs * 1e3, rf, b, d)
}

/// Estribos verticales necesarios para el cortante último `vu` (kN) en una
/// sección `b` × `d` (mm). Con `rho_w` (cuantía de la armadura traccionada) se
/// verifica además la sección sin estribos; sin ella, siempre se piden al menos
/// los mínimos.
pub fn armadura_cortante<N: NormaHormigon>(
    m: &MaterialCortante<N>,
    vu: f64,
    b: f64,
    d: f64,
    rho_w: Option<f64>,
) -> Result<ResultadoCortante, ErrorCortante> {
    let n = &m.norma;
    let fyt = m.fyt;
    if fyt > n.fyt_max_cortante() {
        return Err(ErrorCortante::Fyt {
            fyt,
            maximo: n.fyt_max_cortante(),
        });
    }
    let vu_n = vu.abs() * 1e3; // N
    let phi = n.phi_cortante();
    let rf = n.raiz_fc_cortante(m.fc);
    let vc_a = n.vc_con_estribos(m.lam, rf, b, d);
    let vu_max = phi * (vc_a + n.vs_tope_seccion(rf, b, d));
    if vu_n > vu_max * (1.0 + 1e-12) {
        return Err(ErrorCortante::Seccion {
            vu: vu_n / 1e3,
            vu_max: vu_max / 1e3,
        });
    }
    let umbral = phi * n.coef_estribos_minimos() * m.lam * rf * b * d;
    if let Some(rho) = rho_w {
        if vu_n <= umbral {
            let vc_c = n.vc_sin_estribos(m.lam, rf, rho, b, d);
            if vu_n <= phi * vc_c {
                return Ok(ResultadoCortante {
                    vu,
                    phi,
                    vc: vc_c / 1e3,
                    vs_req: 0.0,
                    av_s_req: 0.0,
                    av_s_min: 0.0,
                    av_s: 0.0,
                    requiere_estribos: false,
                    s_max: n.separacion_maxima_estribos(0.0, rf, b, d),
                    vu_max_seccion: vu_max / 1e3,
                });
            }
        }
    }
    let vs_req = (vu_n / phi - vc_a).max(0.0);
    let av_s_req = vs_req / (fyt * d);
    let av_s_min = n.av_s_minima(rf, b, fyt);
    Ok(ResultadoCortante {
        vu,
        phi,
        vc: vc_a / 1e3,
        vs_req: vs_req / 1e3,
        av_s_req,
        av_s_min,
        av_s: av_s_req.max(av_s_min),
        requiere_estribos: true,
        s_max: separacion_maxima(m, vs_req / 1e3, b, d),
        vu_max_seccion: vu_max / 1e3,
    })
}

/// Estribos elegidos por [`elegir_estribos`].
#[derive(Clone, Copy, Debug, PartialEq)]
pub struct Estribos {
    pub diametro: u32,
    pub ramas: u32,
    /// Separación, mm.
    pub s: f64,
    /// Área de las ramas, mm², y `Av/s` provisto, mm²/mm.
    pub av: f64,
    pub av_s: f64,
    /// `Vs` provisto y `φVn`, kN.
    pub vs: f64,
    pub phi_vn: f64,
    pub requerido: ResultadoCortante,
}

/// Área nominal de una barra, mm².
fn area_barra(diametro: u32) -> f64 {
    let db = diametro as f64;
    std::f64::consts::PI * (db * db) / 4.0
}

/// Elige diámetro, ramas y separación de estribos para `vu` (kN): la separación
/// se redondea hacia abajo a múltiplos de `paso` sin bajar de `s_min`, y se
/// queda la opción de menor `Av/s` y, a igualdad, la de mayor separación.
/// `Ok(None)` si no hacen falta estribos.
#[allow(clippy::too_many_arguments)]
pub fn elegir_estribos<N: NormaHormigon>(
    m: &MaterialCortante<N>,
    vu: f64,
    b: f64,
    d: f64,
    rho_w: Option<f64>,
    diametros: &[u32],
    ramas: &[u32],
    s_min: f64,
    paso: f64,
) -> Result<Option<Estribos>, ErrorCortante> {
    let req = armadura_cortante(m, vu, b, d, rho_w)?;
    if !req.requiere_estribos {
        return Ok(None);
    }
    let fyt = m.fyt;
    let mut mejor: Option<Estribos> = None;
    for &db in diametros {
        for &nr in ramas {
            let av = nr as f64 * area_barra(db);
            let s_lim = if req.av_s > 0.0 {
                av / req.av_s
            } else {
                f64::INFINITY
            };
            let mut s = (s_lim.min(req.s_max) / paso + 1e-9).floor() * paso;
            // La separación máxima depende del Vs provisto.
            while s >= s_min && s > separacion_maxima(m, av * fyt * d / s / 1e3, b, d) {
                s -= paso;
            }
            if s < s_min {
                continue;
            }
            let vs = av * fyt * d / s / 1e3;
            let cand = Estribos {
                diametro: db,
                ramas: nr,
                s,
                av,
                av_s: av / s,
                vs,
                phi_vn: req.phi * (req.vc + vs),
                requerido: req,
            };
            let mejora = match &mejor {
                None => true,
                Some(a) => (cand.av_s, -cand.s) < (a.av_s, -a.s),
            };
            if mejora {
                mejor = Some(cand);
            }
        }
    }
    mejor.map(Some).ok_or(ErrorCortante::SinEstribo)
}
