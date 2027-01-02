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

    // --- Fundaciones (ver [`super::fundacion`]) --------------------------------

    /// `Vc` a cortante en una dirección de una base sin armadura de corte, N, con la
    /// cuantía `rho_w` de la armadura de flexión de esa dirección; `sin_tamano`
    /// desprecia el efecto de tamaño donde la norma lo permite.
    fn vc_fundacion(&self, lam: f64, rf: f64, rho_w: f64, b: f64, d: f64, sin_tamano: bool) -> f64;

    /// Tensión `vc` de punzonado, MPa, con `beta` (lado largo / lado corto de la
    /// columna), `alfa_s` (40, 30 o 20 según los lados del perímetro crítico), `b0`
    /// y `d` en mm.
    #[allow(clippy::too_many_arguments)] // una expresión de la norma con sus datos
    fn vc_punzonado(
        &self,
        lam: f64,
        rf: f64,
        beta: f64,
        alfa_s: f64,
        b0: f64,
        d: f64,
        sin_tamano: bool,
    ) -> f64;

    /// Cuantía mínima de flexión de una base de altura constante, sobre la sección
    /// bruta `b h`.
    fn cuantia_minima_fundacion(&self, fy: f64) -> f64;

    /// Separación máxima entre barras de flexión de una base de altura `h`, mm.
    fn separacion_maxima_fundacion(&self, h: f64, d_b: f64) -> f64;

    /// Altura útil mínima de una base sobre el suelo, mm.
    fn altura_util_minima_fundacion(&self) -> f64;

    /// Largo de anclaje recto de una barra inferior traccionada sin epoxi ni
    /// armadura transversal (`Ktr = 0`), mm; `cb` es la menor distancia del centro
    /// de la barra a la superficie o la mitad de la separación entre centros.
    fn largo_anclaje_recto(&self, fy: f64, fc: f64, lam: f64, d_b: f64, cb: f64) -> f64;

    /// Largo de anclaje con gancho normal a 90° de una barra traccionada sin epoxi
    /// ni armadura de confinamiento, medido hasta el exterior del gancho, mm;
    /// `recubrimiento` es el lateral, normal al plano del gancho, mm.
    fn largo_anclaje_gancho(&self, fy: f64, fc: f64, lam: f64, d_b: f64, recubrimiento: f64)
        -> f64;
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

    /// §13.2.6.2 permite despreciar `λs` en bases; sin estribos vale la opción c
    /// de la tabla §22.5.5.1, `0.66 λs λ ρw^(1/3) √f'c b d ≤ 0.42 λ √f'c b d`.
    #[inline(always)]
    fn vc_fundacion(&self, lam: f64, rf: f64, rho_w: f64, b: f64, d: f64, sin_tamano: bool) -> f64 {
        if sin_tamano {
            let vc = 0.66 * lam * rho_w.powf(1.0 / 3.0) * rf * b * d;
            vc.min(0.42 * lam * rf * b * d)
        } else {
            self.vc_sin_estribos(lam, rf, rho_w, b, d)
        }
    }

    /// Tabla §22.6.5.2: el menor de `0.33`, `0.17 (1 + 2/β)` y
    /// `0.083 (2 + αs d/b0)`, por `λs λ √f'c`; `λs` de §22.6.5.2 salvo que se
    /// desprecie (§13.2.6.2).
    #[inline(always)]
    fn vc_punzonado(
        &self,
        lam: f64,
        rf: f64,
        beta: f64,
        alfa_s: f64,
        b0: f64,
        d: f64,
        sin_tamano: bool,
    ) -> f64 {
        let ls = if sin_tamano {
            1.0
        } else {
            factor_tamano_aci318_19(d)
        };
        let k = 0.33_f64
            .min(0.17 * (1.0 + 2.0 / beta))
            .min(0.083 * (2.0 + alfa_s * d / b0));
        k * ls * lam * rf
    }

    /// §8.6.1.1, como losa en dos direcciones: `0.0018 Ag`.
    #[inline(always)]
    fn cuantia_minima_fundacion(&self, _fy: f64) -> f64 {
        0.0018
    }

    /// §8.7.2.2, como losa en dos direcciones: `min(2 h, 450 mm)` en las secciones
    /// críticas (del lado seguro frente a `min(3 h, 450 mm)` de §7.7.2.3).
    #[inline(always)]
    fn separacion_maxima_fundacion(&self, h: f64, _d_b: f64) -> f64 {
        (2.0 * h).min(450.0)
    }

    /// §13.3.1.2.
    #[inline(always)]
    fn altura_util_minima_fundacion(&self) -> f64 {
        150.0
    }

    /// §25.4.2.4: `fy ψt ψe ψs ψg / (1.1 λ √f'c (cb + Ktr)/db) db ≥ 300 mm`, con
    /// `(cb + Ktr)/db ≤ 2.5`, `√f'c ≤ 8.3 MPa` (§25.4.1.4), `ψt = ψe = 1`, `ψs`
    /// 0.8 hasta 20 mm y `ψg` por el grado (§25.4.2.5).
    #[inline(always)]
    fn largo_anclaje_recto(&self, fy: f64, fc: f64, lam: f64, d_b: f64, cb: f64) -> f64 {
        let ps = if d_b <= 20.0 { 0.8 } else { 1.0 };
        let pg = if fy <= 420.0 {
            1.0
        } else if fy <= 550.0 {
            1.15
        } else {
            1.3
        };
        let conf = (cb / d_b).min(2.5);
        let ld = fy * ps * pg / (1.1 * lam * fc.sqrt().min(8.3) * conf) * d_b;
        ld.max(300.0)
    }

    /// §25.4.3.1: `fy ψe ψr ψo ψc / (23 λ √f'c) db^1.5 ≥ max(8 db, 150 mm)`, con
    /// `ψr = 1.6` (sin confinamiento), `ψo = 1.0` si el recubrimiento lateral es al
    /// menos `6 db` y 1.25 si no, y `ψc = f'c/105 + 0.6` bajo 40 MPa (§25.4.3.2).
    #[inline(always)]
    fn largo_anclaje_gancho(
        &self,
        fy: f64,
        fc: f64,
        lam: f64,
        d_b: f64,
        recubrimiento: f64,
    ) -> f64 {
        let po = if recubrimiento >= 6.0 * d_b {
            1.0
        } else {
            1.25
        };
        let pc = if fc < 40.0 { fc / 105.0 + 0.6 } else { 1.0 };
        let ldh = fy * 1.6 * po * pc / (23.0 * lam * fc.sqrt().min(8.3)) * d_b.powf(1.5);
        ldh.max(8.0 * d_b).max(150.0)
    }
}

/// Factor de efecto de tamaño `λs` de ACI 318-19 §22.5.5.1.3, con `d` en mm.
#[inline(always)]
pub fn factor_tamano_aci318_19(d: f64) -> f64 {
    (2.0 / (1.0 + 0.004 * d)).sqrt().min(1.0)
}

/// CIRSOC 201-2005, *Reglamento Argentino de Estructuras de Hormigón* (INTI-CIRSOC).
///
/// Sigue el método de ACI 318-05; lo que difiere de [`Aci318_19`] es: `β1` baja
/// desde 30 MPa (§10.2.7.3); `φ` de transición entre el límite de compresión
/// controlada `fy/Es` (§10.3.3) y el de tracción controlada `0.005` (§10.3.4), con
/// 0.70 en columnas zunchadas (§9.3.2.2); `Vc = (1/6) √f'c bw d` sin el efecto de
/// tamaño (§11.3.1.1); `Vs ≤ (2/3) √f'c bw d` (§11.5.7.9); `Av,min` con `1/16` y
/// `1/3` (§11.5.6.3) y separación de estribos `d/2 ≤ 400 mm` o `d/4 ≤ 200 mm`
/// (§11.5.5.1 y §11.5.5.3).
///
/// Se implementa el método y se cita el artículo; no se transcribe el reglamento.
/// **Experimental**: falta la revisión de un ingeniero estructural.
#[derive(Clone, Copy, Debug, Default, PartialEq, Eq)]
pub struct Cirsoc201_2005;

/// Módulo de elasticidad del acero de armar, MPa (CIRSOC 201-2005 §8.5.2).
pub const ES_CIRSOC201_2005: f64 = 200_000.0;
/// Deformación última del hormigón (CIRSOC 201-2005 §10.2.3).
pub const EPS_CU_CIRSOC201_2005: f64 = 0.003;
/// Deformación de tracción controlada (CIRSOC 201-2005 §10.3.4).
pub const EPS_TRACCION_CONTROLADA_CIRSOC201_2005: f64 = 0.005;

impl Cirsoc201_2005 {
    /// Fracción de la zona de transición de `φ` (§9.3.2.2): 0 con `εt` en el
    /// límite de compresión controlada `fy/Es` (§10.3.3) y 1 en el de tracción
    /// controlada (§10.3.4). Se usa `fy/Es` y no el 0.002 que el reglamento
    /// permite para `fy = 420 MPa`, que daría un `φ` algo mayor.
    #[inline(always)]
    fn transicion(fy: f64, eps_t: f64) -> f64 {
        let eps_y = fy / ES_CIRSOC201_2005;
        ((eps_t - eps_y) / (EPS_TRACCION_CONTROLADA_CIRSOC201_2005 - eps_y)).clamp(0.0, 1.0)
    }
}

impl NormaHormigon for Cirsoc201_2005 {
    const ID: &'static str = "CIRSOC 201-2005";

    #[inline(always)]
    fn es(&self) -> f64 {
        ES_CIRSOC201_2005
    }

    #[inline(always)]
    fn eps_cu(&self) -> f64 {
        EPS_CU_CIRSOC201_2005
    }

    /// `0.85 f'c` (§10.2.7.1).
    #[inline(always)]
    fn alfa1(&self, _fc: f64) -> f64 {
        0.85
    }

    /// §10.2.7.3: 0.85 hasta 30 MPa, 0.05 menos cada 7 MPa, nunca menos de 0.65.
    #[inline(always)]
    fn beta1(&self, fc: f64) -> f64 {
        if fc <= 30.0 {
            0.85
        } else {
            (0.85 - 0.05 * (fc - 30.0) / 7.0).max(0.65)
        }
    }

    /// §9.3.2.1 y §9.3.2.2: 0.90 con tracción controlada, 0.65 con compresión
    /// controlada (sin zunchos) y lineal en la transición.
    #[inline(always)]
    fn phi_flexion(&self, fy: f64, eps_t: f64) -> f64 {
        0.65 + 0.25 * Self::transicion(fy, eps_t)
    }

    /// §9.3.2.2: 0.70 con zunchos en espiral y 0.65 con estribos cerrados, hasta
    /// 0.90 con tracción controlada.
    #[inline(always)]
    fn phi_flexocompresion(&self, fy: f64, eps_t: f64, zunchada: bool) -> f64 {
        let phi_c = if zunchada { 0.70 } else { 0.65 };
        phi_c + (0.90 - phi_c) * Self::transicion(fy, eps_t)
    }

    /// §10.5.1: `max(√f'c / (4 fy), 1.4 / fy) bw d`.
    #[inline(always)]
    fn armadura_minima_viga(&self, fc: f64, fy: f64, b: f64, d: f64) -> f64 {
        (0.25 * fc.sqrt() / fy).max(1.4 / fy) * b * d
    }

    /// §7.6.1 (`db` y 25 mm) y §3.3.2 (4/3 del agregado máximo).
    #[inline(always)]
    fn separacion_libre_minima(&self, d_b: f64, d_agregado: f64) -> f64 {
        25.0_f64.max(d_b).max(4.0 / 3.0 * d_agregado)
    }

    /// §7.6.2.
    #[inline(always)]
    fn separacion_entre_capas(&self) -> f64 {
        25.0
    }

    /// §9.3.2.3.
    #[inline(always)]
    fn phi_cortante(&self) -> f64 {
        0.75
    }

    /// §11.5.2: 420 MPa para barras (el reglamento admite más solo en mallas
    /// soldadas, que Nervi todavía no arma).
    #[inline(always)]
    fn fyt_max_cortante(&self) -> f64 {
        420.0
    }

    /// §11.1.2: `√f'c ≤ 8.3 MPa`.
    #[inline(always)]
    fn raiz_fc_cortante(&self, fc: f64) -> f64 {
        fc.sqrt().min(8.3)
    }

    /// §11.3.1.1: `(1/6) √f'c bw d`, con `λ` para el hormigón liviano.
    #[inline(always)]
    fn vc_con_estribos(&self, lam: f64, rf: f64, b: f64, d: f64) -> f64 {
        lam * rf * b * d / 6.0
    }

    /// §11.5.7.9: `(2/3) √f'c bw d`.
    #[inline(always)]
    fn vs_tope_seccion(&self, rf: f64, b: f64, d: f64) -> f64 {
        2.0 * rf * b * d / 3.0
    }

    /// §11.5.6.1: estribos mínimos si `Vu > φ Vc / 2`, es decir `φ (1/12) √f'c bw d`.
    #[inline(always)]
    fn coef_estribos_minimos(&self) -> f64 {
        1.0 / 12.0
    }

    /// §11.3.1.1: el mismo `Vc` simplificado (no se usa la expresión detallada de
    /// §11.3.2.1, que pide `Vu d / Mu` en cada sección).
    #[inline(always)]
    fn vc_sin_estribos(&self, lam: f64, rf: f64, _rho_w: f64, b: f64, d: f64) -> f64 {
        self.vc_con_estribos(lam, rf, b, d)
    }

    /// §11.5.6.3: `max(√f'c / 16, 1/3) bw / fyt`.
    #[inline(always)]
    fn av_s_minima(&self, rf: f64, b: f64, fyt: f64) -> f64 {
        (rf / 16.0).max(1.0 / 3.0) * b / fyt
    }

    /// §11.5.5.1: `min(d/2, 400)`; §11.5.5.3: `min(d/4, 200)` si
    /// `Vs > (1/3) √f'c bw d`.
    #[inline(always)]
    fn separacion_maxima_estribos(&self, vs: f64, rf: f64, b: f64, d: f64) -> f64 {
        if vs <= rf * b * d / 3.0 {
            (d / 2.0).min(400.0)
        } else {
            (d / 4.0).min(200.0)
        }
    }

    /// §15.5.2 remite al capítulo 11: `(1/6) λ √f'c b d` (§11.3.1.1), sin efecto
    /// de tamaño.
    #[inline(always)]
    fn vc_fundacion(&self, lam: f64, rf: f64, _rho_w: f64, b: f64, d: f64, _sin: bool) -> f64 {
        self.vc_con_estribos(lam, rf, b, d)
    }

    /// §11.12.2.1: el menor de `(1 + 2/β)/6`, `(αs d/b0 + 2)/12` y `1/3`, por
    /// `λ √f'c`.
    #[inline(always)]
    fn vc_punzonado(
        &self,
        lam: f64,
        rf: f64,
        beta: f64,
        alfa_s: f64,
        b0: f64,
        d: f64,
        _sin_tamano: bool,
    ) -> f64 {
        let k = ((1.0 + 2.0 / beta) / 6.0)
            .min((alfa_s * d / b0 + 2.0) / 12.0)
            .min(1.0 / 3.0);
        k * lam * rf
    }

    /// §10.5.4 remite a §7.12.2.1: 0.0020 con `fy` bajo 420 MPa, 0.0018 con 420 y
    /// `0.0018 · 420 / fy ≥ 0.0014` por encima.
    #[inline(always)]
    fn cuantia_minima_fundacion(&self, fy: f64) -> f64 {
        if fy < 420.0 {
            0.0020
        } else {
            (0.0018 * 420.0 / fy).max(0.0014)
        }
    }

    /// §10.5.4 y §7.12.2.2, como los aplican los *Ejemplos de aplicación* de
    /// INTI-CIRSOC (capítulo 7, bases): `min(2.5 h, 25 db, 300 mm)`.
    #[inline(always)]
    fn separacion_maxima_fundacion(&self, h: f64, d_b: f64) -> f64 {
        (2.5 * h).min(25.0 * d_b).min(300.0)
    }

    /// §15.7.
    #[inline(always)]
    fn altura_util_minima_fundacion(&self) -> f64 {
        150.0
    }

    /// §12.2.3: `(9/10) fy ψt ψe ψs λ / (√f'c (cb + Ktr)/db) db ≥ 300 mm`, con
    /// `(cb + Ktr)/db ≤ 2.5`, `√f'c ≤ 8.3 MPa` (§12.1.2), `ψt = ψe = 1`, `ψs` 0.8
    /// hasta 16 mm y `λ = 1.3` en hormigón liviano (§12.2.4).
    #[inline(always)]
    fn largo_anclaje_recto(&self, fy: f64, fc: f64, lam: f64, d_b: f64, cb: f64) -> f64 {
        let ps = if d_b <= 16.0 { 0.8 } else { 1.0 };
        let l = if lam < 1.0 { 1.3 } else { 1.0 };
        let conf = (cb / d_b).min(2.5);
        let ld = 9.0 / 10.0 * fy * ps * l / (fc.sqrt().min(8.3) * conf) * d_b;
        ld.max(300.0)
    }

    /// §12.5.2: `0.24 ψe λ fy / √f'c db ≥ max(8 db, 150 mm)`, por 0.7 con
    /// recubrimiento lateral de al menos 60 mm (§12.5.3.1).
    #[inline(always)]
    fn largo_anclaje_gancho(
        &self,
        fy: f64,
        fc: f64,
        lam: f64,
        d_b: f64,
        recubrimiento: f64,
    ) -> f64 {
        let l = if lam < 1.0 { 1.3 } else { 1.0 };
        let f = if recubrimiento >= 60.0 { 0.7 } else { 1.0 };
        let ldh = 0.24 * l * fy / fc.sqrt().min(8.3) * d_b * f;
        ldh.max(8.0 * d_b).max(150.0)
    }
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

    #[test]
    fn cirsoc201_2005_valores_de_referencia() {
        let n = Cirsoc201_2005;
        assert_eq!(Cirsoc201_2005::ID, "CIRSOC 201-2005");
        // §10.2.7.3: el umbral es 30 MPa (ACI 318-19 usa 28).
        assert_eq!(n.beta1(30.0), 0.85);
        assert!((n.beta1(37.0) - 0.80).abs() < 1e-15);
        assert_eq!(n.beta1(80.0), 0.65);
        // §9.3.2: tracción controlada desde 0.005, compresión hasta fy/Es.
        assert_eq!(n.phi_flexion(420.0, 0.005), 0.90);
        assert_eq!(n.phi_flexion(420.0, 0.0021), 0.65);
        assert_eq!(n.phi_flexocompresion(420.0, 0.0, true), 0.70);
        assert_eq!(n.phi_flexocompresion(420.0, 0.0, false), 0.65);
        assert!((n.phi_flexion(420.0, 0.0021 + 0.0029 / 2.0) - 0.775).abs() < 1e-12);
        // §11.5.5: separación máxima de estribos.
        assert_eq!(n.separacion_maxima_estribos(0.0, 5.0, 200.0, 900.0), 400.0);
        assert_eq!(n.separacion_maxima_estribos(1e9, 5.0, 200.0, 900.0), 200.0);
    }
}
