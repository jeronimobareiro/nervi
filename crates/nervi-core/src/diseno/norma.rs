// SPDX-License-Identifier: GPL-3.0-or-later
//! Norma de hormigón armado intercambiable.
//!
//! Los núcleos numéricos de [`super::viga`] y [`super::columna`] (equilibrio por
//! bisección, búsqueda del eje neutro, elección de barras) son los mismos para
//! cualquier norma que use secciones planas y un bloque de tensiones; lo que cambia
//! de una norma a otra (factores `φ`, bloque, deformación última, armadura mínima,
//! separaciones) se pide a un tipo que implementa [`NormaHormigon`].
//!
//! Las funciones son genéricas sobre la norma: Rust las compila una vez por norma
//! (despacho estático), sin costo en tiempo y con la misma aritmética. Con
//! [`Aci318_19`] dan exactamente los mismos números que antes de existir este
//! módulo (`scripts/medir_diseno.py --comparar`).
//!
//! Para sumar una norma: un tipo nuevo que implemente el trait con sus artículos
//! citados, su nombre en [`NormaHormigon::ID`] (el mismo que usa `nervi.normas` en
//! Python) y su entrada en `NORMAS_HORMIGON` de `nervi-py` (`diseno.rs`).

/// Lo que una norma de hormigón armado decide en el cálculo de secciones.
///
/// Unidades: MPa y mm.
pub trait NormaHormigon: Copy + Send + Sync {
    /// Identificador de la norma, igual al de `nervi.normas` (por ejemplo `"ACI 318-19"`).
    const ID: &'static str;

    /// Módulo de elasticidad del acero de armar, MPa.
    fn es(&self) -> f64;

    /// Deformación última del hormigón a compresión.
    fn eps_cu(&self) -> f64;

    /// Factor de la tensión del bloque rectangular equivalente (`α1` en `α1 f'c`).
    fn alfa1(&self, fc: f64) -> f64;

    /// Profundidad relativa del bloque: `a = β1 c`.
    fn beta1(&self, fc: f64) -> f64;

    /// Factor de reducción `φ` a flexión según la deformación `εt` de la capa más
    /// traccionada.
    fn phi_flexion(&self, fy: f64, eps_t: f64) -> f64;

    /// Factor de reducción `φ` a flexocompresión según `εt`; `zunchada` indica
    /// armadura transversal en espiral.
    fn phi_flexocompresion(&self, fy: f64, eps_t: f64, zunchada: bool) -> f64;

    /// Armadura mínima de tracción de una viga rectangular `b` × `d`, mm².
    fn armadura_minima_viga(&self, fc: f64, fy: f64, b: f64, d: f64) -> f64;

    /// Separación libre mínima entre barras paralelas de una capa, mm.
    fn separacion_libre_minima(&self, d_b: f64, d_agregado: f64) -> f64;

    /// Separación libre mínima entre capas de barras, mm.
    fn separacion_entre_capas(&self) -> f64;

    // --- Cortante en vigas (ver [`super::cortante`]) ---------------------------
    // Cada método devuelve una expresión entera de la norma, para que el orden de
    // las operaciones (y con él cada bit del resultado) quede fijo.

    /// Factor de reducción `φ` a cortante.
    fn phi_cortante(&self) -> f64;

    /// Fluencia máxima de la armadura de cortante, MPa.
    fn fyt_max_cortante(&self) -> f64;

    /// `√f'c` que se usa en las fórmulas de cortante, MPa.
    fn raiz_fc_cortante(&self, fc: f64) -> f64;

    /// `Vc` con estribos de al menos la armadura mínima, N (`rf` es
    /// [`Self::raiz_fc_cortante`]; `b` y `d` en mm).
    fn vc_con_estribos(&self, lam: f64, rf: f64, b: f64, d: f64) -> f64;

    /// `Vs` máximo que admite la sección, N.
    fn vs_tope_seccion(&self, rf: f64, b: f64, d: f64) -> f64;

    /// Coeficiente `k` del umbral `φ k λ √f'c b d` por encima del cual hacen
    /// falta estribos mínimos.
    fn coef_estribos_minimos(&self) -> f64;

    /// `Vc` sin estribos con la cuantía `rho_w` de la armadura traccionada, N.
    fn vc_sin_estribos(&self, lam: f64, rf: f64, rho_w: f64, b: f64, d: f64) -> f64;

    /// Armadura mínima de cortante `Av,min / s`, mm²/mm.
    fn av_s_minima(&self, rf: f64, b: f64, fyt: f64) -> f64;

    /// Separación máxima de estribos verticales, mm, con `vs` en N.
    fn separacion_maxima_estribos(&self, vs: f64, rf: f64, b: f64, d: f64) -> f64;
}

/// ACI 318-19, *Building Code Requirements for Structural Concrete*.
///
/// Se implementa el método y se cita el artículo; no se transcribe la norma.
#[derive(Clone, Copy, Debug, Default, PartialEq, Eq)]
pub struct Aci318_19;

/// Módulo de elasticidad del acero, MPa (ACI 318-19 §20.2.2.2).
pub const ES_ACI318_19: f64 = 200_000.0;
/// Deformación última del hormigón (ACI 318-19 §22.2.2.1).
pub const EPS_CU_ACI318_19: f64 = 0.003;

impl NormaHormigon for Aci318_19 {
    const ID: &'static str = "ACI 318-19";

    #[inline(always)]
    fn es(&self) -> f64 {
        ES_ACI318_19
    }

    #[inline(always)]
    fn eps_cu(&self) -> f64 {
        EPS_CU_ACI318_19
    }

    /// `0.85 f'c` (§22.2.2.4.1).
    #[inline(always)]
    fn alfa1(&self, _fc: f64) -> f64 {
        0.85
    }

    /// §22.2.2.4.3.
    #[inline(always)]
    fn beta1(&self, fc: f64) -> f64 {
        if fc <= 28.0 {
            0.85
        } else if fc >= 55.0 {
            0.65
        } else {
            0.85 - 0.05 * (fc - 28.0) / 7.0
        }
    }

    /// Momento sin pretensado (§21.2.2).
    #[inline(always)]
    fn phi_flexion(&self, fy: f64, eps_t: f64) -> f64 {
        let eps_ty = fy / ES_ACI318_19;
        if eps_t >= eps_ty + 0.003 {
            0.90
        } else if eps_t <= eps_ty {
            0.65
        } else {
            0.65 + 0.25 * (eps_t - eps_ty) / 0.003
        }
    }

    /// Flexocompresión sin pretensado (§21.2.2).
    #[inline(always)]
    fn phi_flexocompresion(&self, fy: f64, eps_t: f64, zunchada: bool) -> f64 {
        let phi_c = if zunchada { 0.75 } else { 0.65 };
        let t = ((eps_t - fy / ES_ACI318_19) / 0.003).clamp(0.0, 1.0);
        phi_c + (0.90 - phi_c) * t
    }

    /// Vigas no pretensadas (§9.6.1.2).
    #[inline(always)]
    fn armadura_minima_viga(&self, fc: f64, fy: f64, b: f64, d: f64) -> f64 {
        (0.25 * fc.sqrt() / fy).max(1.4 / fy) * b * d
    }

    /// §25.2.1.
    #[inline(always)]
    fn separacion_libre_minima(&self, d_b: f64, d_agregado: f64) -> f64 {
        25.0_f64.max(d_b).max(4.0 / 3.0 * d_agregado)
    }

    /// §25.2.2.
    #[inline(always)]
    fn separacion_entre_capas(&self) -> f64 {
        25.0
    }

    /// §21.2.1.
    #[inline(always)]
    fn phi_cortante(&self) -> f64 {
        0.75
    }

    /// §20.2.2.4.
    #[inline(always)]
    fn fyt_max_cortante(&self) -> f64 {
        420.0
    }

    /// §22.5.3.1: `√f'c ≤ 8.3 MPa`.
    #[inline(always)]
    fn raiz_fc_cortante(&self, fc: f64) -> f64 {
        fc.sqrt().min(8.3)
    }

    /// §22.5.5.1, opción a: `0.17 λ √f'c bw d`.
    #[inline(always)]
    fn vc_con_estribos(&self, lam: f64, rf: f64, b: f64, d: f64) -> f64 {
        0.17 * lam * rf * b * d
    }

    /// §22.5.1.2: `0.66 √f'c bw d`.
    #[inline(always)]
    fn vs_tope_seccion(&self, rf: f64, b: f64, d: f64) -> f64 {
        0.66 * rf * b * d
    }

    /// §9.6.3.1: `φ 0.083 λ √f'c bw d`.
    #[inline(always)]
    fn coef_estribos_minimos(&self) -> f64 {
        0.083
    }

    /// §22.5.5.1, opción c, con el factor de tamaño `λs` de §22.5.5.1.3 y el
    /// tope `0.42 λ √f'c bw d` de §22.5.5.1.1. Sin carga axial.
    #[inline(always)]
    fn vc_sin_estribos(&self, lam: f64, rf: f64, rho_w: f64, b: f64, d: f64) -> f64 {
        let vc = 0.66 * factor_tamano_aci318_19(d) * lam * rho_w.powf(1.0 / 3.0) * rf * b * d;
        vc.min(0.42 * lam * rf * b * d)
    }

    /// §9.6.3.4: `max(0.062 √f'c, 0.35) bw / fyt`.
    #[inline(always)]
    fn av_s_minima(&self, rf: f64, b: f64, fyt: f64) -> f64 {
        (0.062 * rf).max(0.35) * b / fyt
    }

    /// §9.7.6.2.2: `min(d/2, 600)`, o `min(d/4, 300)` si `Vs > 0.33 √f'c bw d`.
    #[inline(always)]
    fn separacion_maxima_estribos(&self, vs: f64, rf: f64, b: f64, d: f64) -> f64 {
        if vs <= 0.33 * rf * b * d {
            (d / 2.0).min(600.0)
        } else {
            (d / 4.0).min(300.0)
        }
    }
}

/// Factor de efecto de tamaño `λs` de ACI 318-19 §22.5.5.1.3, con `d` en mm.
#[inline(always)]
pub fn factor_tamano_aci318_19(d: f64) -> f64 {
    (2.0 / (1.0 + 0.004 * d)).sqrt().min(1.0)
}

#[cfg(test)]
mod pruebas {
    use super::*;

    #[test]
    fn aci318_19_valores_de_referencia() {
        let n = Aci318_19;
        assert_eq!(Aci318_19::ID, "ACI 318-19");
        assert_eq!(n.beta1(25.0), 0.85);
        assert_eq!(n.beta1(60.0), 0.65);
        assert!((n.beta1(35.0) - 0.80).abs() < 1e-15);
        // εt ≥ εty + 0.003: tracción controlada; εt ≤ εty: compresión controlada.
        assert_eq!(n.phi_flexion(420.0, 0.0051), 0.90);
        assert_eq!(n.phi_flexion(420.0, 0.002), 0.65);
        assert_eq!(n.phi_flexocompresion(420.0, 0.0, true), 0.75);
        assert_eq!(n.separacion_libre_minima(20.0, 19.0), 25.333333333333332);
    }
}
