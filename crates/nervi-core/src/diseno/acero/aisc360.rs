// SPDX-License-Identifier: GPL-3.0-or-later
//! Verificación de barras de acero de sección I de doble simetría según
//! ANSI/AISC 360-22 (*Specification for Structural Steel Buildings*).
//!
//! Se implementa el método de cada artículo y se cita; no se transcribe la norma.
//!
//! - Clasificación de los elementos de la sección: B4.1, tablas B4.1a
//!   (compresión) y B4.1b (flexión).
//! - Tracción: D2 (fluencia de la sección bruta y rotura de la neta, `Ae = U An`).
//! - Compresión: E3 (pandeo flexional), E4 (pandeo torsional de doble simetría) y
//!   E7 (elementos esbeltos, ancho efectivo con `Fn`).
//! - Flexión alrededor del eje fuerte: F2 (alma y alas compactas), F3 (alas no
//!   compactas o esbeltas), F4 (alma no compacta) y F5 (alma esbelta), con pandeo
//!   lateral-torsional y el factor `Cb` dado.
//! - Flexión alrededor del eje débil: F6.
//! - Corte: G2.1 (alma, sin rigidizadores, `kv = 5.34`) y G6 (alas, eje débil).
//! - Interacción de axil y flexión: H1.1 (compresión) y H1.2 (tracción, sin el
//!   aumento de `Cb` que esa sección permite, del lado seguro).
//!
//! Unidades coherentes cualesquiera (Nervi usa N, mm y MPa). Resistencias
//! disponibles con LRFD (`φ Rn`) o ASD (`Rn / Ω`), B3.1 y B3.2.
//!
//! **Experimental**: falta la revisión de un ingeniero estructural.

use super::perfil::{ErrorPerfil, Fabricacion, PropiedadesI};
use std::f64::consts::PI;
use std::fmt;

/// Acero de la barra.
#[derive(Clone, Copy, Debug, PartialEq)]
pub struct MaterialAcero {
    /// Tensión de fluencia mínima especificada `Fy`.
    pub fy: f64,
    /// Resistencia a tracción mínima especificada `Fu`.
    pub fu: f64,
    /// Módulo de elasticidad `E`.
    pub e: f64,
    /// Módulo de corte `G`.
    pub g: f64,
}

/// Método de diseño (AISC 360-22 B3.1 y B3.2).
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Metodo {
    /// Factores de carga y resistencia: disponible `φ Rn`.
    Lrfd,
    /// Tensiones admisibles: disponible `Rn / Ω`.
    Asd,
}

impl Metodo {
    fn disponible(self, rn: f64, phi: f64, omega: f64) -> f64 {
        match self {
            Metodo::Lrfd => phi * rn,
            Metodo::Asd => rn / omega,
        }
    }
}

/// Datos de la barra que no son de la sección ni del material.
#[derive(Clone, Copy, Debug, PartialEq)]
pub struct DatosBarra {
    /// Longitud efectiva de pandeo alrededor del eje fuerte `Lcx = Kx Lx`.
    pub lcx: f64,
    /// Longitud efectiva de pandeo alrededor del eje débil `Lcy`.
    pub lcy: f64,
    /// Longitud efectiva de pandeo torsional `Lcz`.
    pub lcz: f64,
    /// Longitud sin arriostrar del ala comprimida `Lb`.
    pub lb: f64,
    /// Factor de momento uniforme equivalente `Cb` (F1).
    pub cb: f64,
    /// Área neta `An` para la rotura en tracción (D3).
    pub an: f64,
    /// Factor de retraso de corte `U` (tabla D3.1).
    pub u: f64,
}

/// Esbeltez de un elemento de la sección (B4.1).
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Esbeltez {
    Compacta,
    NoCompacta,
    Esbelta,
}

/// Esbeltez de un elemento: relación ancho-espesor y sus límites.
#[derive(Clone, Copy, Debug, PartialEq)]
pub struct Elemento {
    /// `λ` = b/t (ala: `bf / 2tf`; alma: `h / tw`).
    pub lambda: f64,
    /// `λp`, límite compacto / no compacto. En compresión no hay elementos
    /// compactos: vale `λr` y la clase es [`Esbeltez::NoCompacta`] (no esbelto) o
    /// [`Esbeltez::Esbelta`].
    pub lambda_p: f64,
    /// `λr`, límite no compacto / esbelto.
    pub lambda_r: f64,
    pub clase: Esbeltez,
}

impl Elemento {
    /// Elemento en compresión uniforme (tabla B4.1a): esbelto o no esbelto.
    fn compresion(lambda: f64, lambda_r: f64) -> Self {
        let clase = if lambda <= lambda_r {
            Esbeltez::NoCompacta
        } else {
            Esbeltez::Esbelta
        };
        Elemento {
            lambda,
            lambda_p: lambda_r,
            lambda_r,
            clase,
        }
    }

    fn nuevo(lambda: f64, lambda_p: f64, lambda_r: f64) -> Self {
        let clase = if lambda <= lambda_p {
            Esbeltez::Compacta
        } else if lambda <= lambda_r {
            Esbeltez::NoCompacta
        } else {
            Esbeltez::Esbelta
        };
        Elemento {
            lambda,
            lambda_p,
            lambda_r,
            clase,
        }
    }
}

/// Clasificación de la sección (B4.1).
#[derive(Clone, Copy, Debug, PartialEq)]
pub struct Clasificacion {
    /// Ala con compresión uniforme (tabla B4.1a, casos 1 y 2): solo esbelta o no.
    pub ala_compresion: Elemento,
    /// Alma con compresión uniforme (tabla B4.1a, caso 5).
    pub alma_compresion: Elemento,
    /// Ala en flexión (tabla B4.1b, casos 10 y 11).
    pub ala_flexion: Elemento,
    /// Alma en flexión (tabla B4.1b, caso 15).
    pub alma_flexion: Elemento,
    /// `kc = 4/√(h/tw)` entre 0.35 y 0.76 (tabla B4.1a, nota a).
    pub kc: f64,
}

/// Estado límite que da una resistencia, con su artículo.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum EstadoLimite {
    FluenciaBruta,
    RoturaNeta,
    PandeoFlexionalX,
    PandeoFlexionalY,
    PandeoTorsional,
    /// Momento plástico (F2.1, F6.1).
    Plastificacion,
    /// Fluencia del ala comprimida (F4.1, F5.1).
    FluenciaAlaComprimida,
    PandeoLateralTorsional,
    PandeoLocalAla,
    FluenciaCorte,
    PandeoCorte,
}

impl EstadoLimite {
    /// Nombre corto en español.
    pub fn nombre(self) -> &'static str {
        match self {
            EstadoLimite::FluenciaBruta => "fluencia de la sección bruta",
            EstadoLimite::RoturaNeta => "rotura de la sección neta",
            EstadoLimite::PandeoFlexionalX => "pandeo flexional alrededor de x",
            EstadoLimite::PandeoFlexionalY => "pandeo flexional alrededor de y",
            EstadoLimite::PandeoTorsional => "pandeo torsional",
            EstadoLimite::Plastificacion => "plastificación",
            EstadoLimite::FluenciaAlaComprimida => "fluencia del ala comprimida",
            EstadoLimite::PandeoLateralTorsional => "pandeo lateral-torsional",
            EstadoLimite::PandeoLocalAla => "pandeo local del ala",
            EstadoLimite::FluenciaCorte => "fluencia por corte",
            EstadoLimite::PandeoCorte => "pandeo del alma por corte",
        }
    }
}

/// Una resistencia: nominal, disponible (`φ Rn` o `Rn/Ω`), el estado límite que la
/// da y el artículo de AISC 360-22.
#[derive(Clone, Copy, Debug, PartialEq)]
pub struct Resistencia {
    pub nominal: f64,
    pub disponible: f64,
    pub estado: EstadoLimite,
    pub articulo: &'static str,
}

/// Detalle del pandeo lateral-torsional (F2, F4 o F5).
#[derive(Clone, Copy, Debug, PartialEq)]
pub struct DetallePlt {
    pub lp: f64,
    pub lr: f64,
    /// `Mp` (F2) o el momento de fluencia del ala comprimida afectado (`Rpc Myc`
    /// en F4, `Rpg Fy Sxc` en F5).
    pub m_tope: f64,
}

/// Detalle de la compresión.
#[derive(Clone, Copy, Debug, PartialEq)]
pub struct DetalleCompresion {
    /// Tensión crítica elástica menor `Fe` (E3-4 o E4-2).
    pub fe: f64,
    /// Tensión de pandeo `Fn` (E3-2 o E3-3).
    pub fn_: f64,
    /// Área efectiva `Ae` (E7; igual a `Ag` sin elementos esbeltos).
    pub ae: f64,
}

/// Resistencias disponibles de una barra.
#[derive(Clone, Copy, Debug, PartialEq)]
pub struct ResistenciasAcero {
    pub metodo: Metodo,
    pub clasificacion: Clasificacion,
    pub traccion: Resistencia,
    pub compresion: Resistencia,
    pub compresion_detalle: DetalleCompresion,
    /// Flexión alrededor del eje fuerte (momento `Mx`).
    pub flexion_x: Resistencia,
    pub plt: DetallePlt,
    /// Flexión alrededor del eje débil (momento `My`).
    pub flexion_y: Resistencia,
    /// Corte paralelo al alma (G2.1).
    pub corte_alma: Resistencia,
    /// Corte paralelo a las alas (G6).
    pub corte_alas: Resistencia,
    /// `Cv1` del alma (G2.1).
    pub cv1: f64,
}

/// Datos fuera del alcance o mal formados.
#[derive(Clone, Debug, PartialEq)]
pub enum ErrorAcero {
    Perfil(ErrorPerfil),
    /// Un dato del material o de la barra no es válido.
    Dato {
        nombre: &'static str,
        valor: f64,
    },
    /// El alma es más esbelta que lo que admite F13.2 sin rigidizadores.
    AlmaFueraDeAlcance {
        h_tw: f64,
        limite: f64,
    },
}

impl fmt::Display for ErrorAcero {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        match self {
            ErrorAcero::Perfil(e) => write!(f, "{e}"),
            ErrorAcero::Dato { nombre, valor } => {
                write!(f, "dato {nombre} = {valor} fuera de rango")
            }
            ErrorAcero::AlmaFueraDeAlcance { h_tw, limite } => write!(
                f,
                "alma demasiado esbelta: h/tw = {h_tw:.1} > {limite:.1} (AISC 360-22 F13.2, \
                 sin rigidizadores)"
            ),
        }
    }
}

impl std::error::Error for ErrorAcero {}

impl From<ErrorPerfil> for ErrorAcero {
    fn from(e: ErrorPerfil) -> Self {
        ErrorAcero::Perfil(e)
    }
}

fn dato(nombre: &'static str, valor: f64, cero_vale: bool) -> Result<(), ErrorAcero> {
    let ok = valor.is_finite() && (valor > 0.0 || (cero_vale && valor == 0.0));
    if ok {
        Ok(())
    } else {
        Err(ErrorAcero::Dato { nombre, valor })
    }
}

// Factores de resistencia (LRFD) y de seguridad (ASD).
const PHI_T_FLUENCIA: f64 = 0.90; // D2(a)
const OMEGA_T_FLUENCIA: f64 = 1.67;
const PHI_T_ROTURA: f64 = 0.75; // D2(b)
const OMEGA_T_ROTURA: f64 = 2.00;
const PHI_C: f64 = 0.90; // E1
const OMEGA_C: f64 = 1.67;
const PHI_B: f64 = 0.90; // F1
const OMEGA_B: f64 = 1.67;
const PHI_V: f64 = 0.90; // G1
const OMEGA_V: f64 = 1.67;
const PHI_V_LAMINADO: f64 = 1.00; // G2.1(a)
const OMEGA_V_LAMINADO: f64 = 1.50;

/// `kc = 4/√(h/tw)`, entre 0.35 y 0.76 (tabla B4.1a, nota a).
fn kc(p: &PropiedadesI) -> f64 {
    (4.0 / (p.h / p.tw).sqrt()).clamp(0.35, 0.76)
}

/// Clasificación de la sección (B4.1).
pub fn clasificar(p: &PropiedadesI, m: &MaterialAcero) -> Clasificacion {
    let r = (m.e / m.fy).sqrt();
    let kc = kc(p);
    let lam_ala = p.bf / (2.0 * p.tf);
    let lam_alma = p.h / p.tw;
    // Tabla B4.1a: caso 1 (laminados) y caso 2 (armados) para las alas; caso 5 alma.
    let lr_ala_c = match p.fabricacion {
        Fabricacion::Laminado => 0.56 * r,
        Fabricacion::Soldado => 0.64 * (kc * m.e / m.fy).sqrt(),
    };
    let lr_alma_c = 1.49 * r;
    // Tabla B4.1b: casos 10 y 11 alas (FL = 0.7 Fy en doble simetría, F4-6a), 15 alma.
    let lp_ala = 0.38 * r;
    let lr_ala = match p.fabricacion {
        Fabricacion::Laminado => 1.0 * r,
        Fabricacion::Soldado => 0.95 * (kc * m.e / (0.7 * m.fy)).sqrt(),
    };
    Clasificacion {
        ala_compresion: Elemento::compresion(lam_ala, lr_ala_c),
        alma_compresion: Elemento::compresion(lam_alma, lr_alma_c),
        ala_flexion: Elemento::nuevo(lam_ala, lp_ala, lr_ala),
        alma_flexion: Elemento::nuevo(lam_alma, 3.76 * r, 5.70 * r),
        kc,
    }
}

/// Tracción (D2).
fn traccion(p: &PropiedadesI, m: &MaterialAcero, b: &DatosBarra, met: Metodo) -> Resistencia {
    let fluencia = m.fy * p.a; // D2-1
    let rotura = m.fu * b.u * b.an; // D2-2, Ae = U An (D3-1)
    let df = met.disponible(fluencia, PHI_T_FLUENCIA, OMEGA_T_FLUENCIA);
    let dr = met.disponible(rotura, PHI_T_ROTURA, OMEGA_T_ROTURA);
    if df <= dr {
        Resistencia {
            nominal: fluencia,
            disponible: df,
            estado: EstadoLimite::FluenciaBruta,
            articulo: "AISC 360-22 D2(a)",
        }
    } else {
        Resistencia {
            nominal: rotura,
            disponible: dr,
            estado: EstadoLimite::RoturaNeta,
            articulo: "AISC 360-22 D2(b)",
        }
    }
}

/// `π² E / (Lc/r)²` (E3-4); infinita si no hay longitud de pandeo.
fn fe_flexional(e: f64, lc: f64, r: f64) -> f64 {
    if lc > 0.0 {
        PI * PI * e / ((lc / r) * (lc / r))
    } else {
        f64::INFINITY
    }
}

/// Tensión de pandeo `Fn` a partir de `Fe` (E3-2 y E3-3).
fn fn_pandeo(fy: f64, fe: f64) -> f64 {
    if fy / fe <= 2.25 {
        0.658_f64.powf(fy / fe) * fy
    } else {
        0.877 * fe
    }
}

/// Ancho efectivo de un elemento esbelto en compresión (E7.1, ec. E7-2 y E7-3,
/// con `c1`, `c2` de la tabla E7.1).
fn ancho_efectivo(b: f64, lambda: f64, lambda_r: f64, fy: f64, fn_: f64, c1: f64, c2: f64) -> f64 {
    if lambda <= lambda_r * (fy / fn_).sqrt() {
        return b;
    }
    let fel = (c2 * lambda_r / lambda).powi(2) * fy;
    let raiz = (fel / fn_).sqrt();
    b * (1.0 - c1 * raiz) * raiz
}

/// Compresión (E3, E4 y E7).
fn compresion(
    p: &PropiedadesI,
    m: &MaterialAcero,
    b: &DatosBarra,
    c: &Clasificacion,
    met: Metodo,
) -> (Resistencia, DetalleCompresion) {
    let fex = fe_flexional(m.e, b.lcx, p.rx);
    let fey = fe_flexional(m.e, b.lcy, p.ry);
    // E4-2 (doble simetría): (π² E Cw / Lcz² + G J) / (Ix + Iy).
    let fez = if b.lcz > 0.0 {
        (PI * PI * m.e * p.cw / (b.lcz * b.lcz) + m.g * p.j) / (p.ix + p.iy)
    } else {
        f64::INFINITY
    };
    let (fe, estado, articulo) = if fez < fex.min(fey) {
        (fez, EstadoLimite::PandeoTorsional, "AISC 360-22 E4")
    } else if fex < fey {
        (fex, EstadoLimite::PandeoFlexionalX, "AISC 360-22 E3")
    } else {
        (fey, EstadoLimite::PandeoFlexionalY, "AISC 360-22 E3")
    };
    let fn_ = fn_pandeo(m.fy, fe);
    // E7: alas (no rigidizadas, c1 = 0.22, c2 = 1.49) y alma (rigidizada, 0.18 y 1.31).
    let mut ae = p.a;
    let mut articulo = articulo;
    let ala = &c.ala_compresion;
    if ala.clase == Esbeltez::Esbelta {
        let b_ala = p.bf / 2.0;
        let be = ancho_efectivo(b_ala, ala.lambda, ala.lambda_r, m.fy, fn_, 0.22, 1.49);
        if be < b_ala {
            ae -= 4.0 * (b_ala - be) * p.tf;
            articulo = "AISC 360-22 E7";
        }
    }
    let alma = &c.alma_compresion;
    if alma.clase == Esbeltez::Esbelta {
        let be = ancho_efectivo(p.h, alma.lambda, alma.lambda_r, m.fy, fn_, 0.18, 1.31);
        if be < p.h {
            ae -= (p.h - be) * p.tw;
            articulo = "AISC 360-22 E7";
        }
    }
    let pn = fn_ * ae; // E3-1 o E7-1
    (
        Resistencia {
            nominal: pn,
            disponible: met.disponible(pn, PHI_C, OMEGA_C),
            estado,
            articulo,
        },
        DetalleCompresion { fe, fn_, ae },
    )
}

/// `√(1 + 0.078 J c/(S ho) (Lb/r)²)` de F2-4 y F4-5.
fn raiz_plt(j: f64, s: f64, ho: f64, lb_r: f64) -> f64 {
    (1.0 + 0.078 * j / (s * ho) * lb_r * lb_r).sqrt()
}

/// `Lr` de F2-6 y F4-8: `1.95 r (E/FL) √(J/(S ho) + √((J/(S ho))² + 6.76 (FL/E)²))`.
fn lr_plt(r: f64, e: f64, fl: f64, j: f64, s: f64, ho: f64) -> f64 {
    let jsh = j / (s * ho);
    1.95 * r * (e / fl) * (jsh + (jsh * jsh + 6.76 * (fl / e) * (fl / e)).sqrt()).sqrt()
}

/// Menor de dos candidatos `(Mn, estado, artículo)`.
fn menor(
    a: (f64, EstadoLimite, &'static str),
    b: Option<(f64, EstadoLimite, &'static str)>,
) -> (f64, EstadoLimite, &'static str) {
    match b {
        Some(b) if b.0 < a.0 => b,
        _ => a,
    }
}

/// Flexión alrededor del eje fuerte (F2 a F5).
fn flexion_x(
    p: &PropiedadesI,
    m: &MaterialAcero,
    b: &DatosBarra,
    c: &Clasificacion,
) -> ((f64, EstadoLimite, &'static str), DetallePlt) {
    let (e, fy) = (m.e, m.fy);
    let r = (e / fy).sqrt();
    let ala = &c.ala_flexion;
    let alma = &c.alma_flexion;
    let lb = b.lb;
    let cb = b.cb;
    match alma.clase {
        Esbeltez::Compacta => {
            // F2 (alas compactas) y F3 (alas no compactas o esbeltas).
            let mp = fy * p.zx; // F2-1
            let lp = 1.76 * p.ry * r; // F2-5
            let lr = lr_plt(p.rts, e, 0.7 * fy, p.j, p.sx, p.ho); // F2-6, c = 1
            let art_y = if ala.clase == Esbeltez::Compacta {
                "AISC 360-22 F2.1"
            } else {
                "AISC 360-22 F3"
            };
            let plast = (mp, EstadoLimite::Plastificacion, art_y);
            let plt = if lb <= lp {
                None
            } else if lb <= lr {
                // F2-2
                let mn = cb * (mp - (mp - 0.7 * fy * p.sx) * (lb - lp) / (lr - lp));
                Some((
                    mn.min(mp),
                    EstadoLimite::PandeoLateralTorsional,
                    "AISC 360-22 F2.2",
                ))
            } else {
                // F2-3 y F2-4
                let lb_r = lb / p.rts;
                let fcr = cb * PI * PI * e / (lb_r * lb_r) * raiz_plt(p.j, p.sx, p.ho, lb_r);
                Some((
                    (fcr * p.sx).min(mp),
                    EstadoLimite::PandeoLateralTorsional,
                    "AISC 360-22 F2.2",
                ))
            };
            let pla = match ala.clase {
                Esbeltez::Compacta => None,
                Esbeltez::NoCompacta => Some((
                    // F3-1
                    mp - (mp - 0.7 * fy * p.sx) * (ala.lambda - ala.lambda_p)
                        / (ala.lambda_r - ala.lambda_p),
                    EstadoLimite::PandeoLocalAla,
                    "AISC 360-22 F3.2",
                )),
                Esbeltez::Esbelta => Some((
                    // F3-2
                    0.9 * e * c.kc * p.sx / (ala.lambda * ala.lambda),
                    EstadoLimite::PandeoLocalAla,
                    "AISC 360-22 F3.2",
                )),
            };
            let mn = menor(menor(plast, plt), pla);
            (mn, DetallePlt { lp, lr, m_tope: mp })
        }
        Esbeltez::NoCompacta => {
            // F4, doble simetría: Sxc = Sxt = Sx, Iyc/Iy = 0.5 > 0.23, FL = 0.7 Fy.
            let myc = fy * p.sx; // F4-1 (Myc = Fy Sxc)
            let mp = (fy * p.zx).min(1.6 * fy * p.sx);
            // F4-9b (hc/tw > λpw por estar en este caso).
            let rpc = (mp / myc
                - (mp / myc - 1.0) * (alma.lambda - alma.lambda_p)
                    / (alma.lambda_r - alma.lambda_p))
                .min(mp / myc);
            let fl = 0.7 * fy;
            let aw = p.h * p.tw / (p.bf * p.tf); // F4-12
            let rt = p.bf / (12.0 * (1.0 + aw / 6.0)).sqrt(); // F4-11
            let lp = 1.1 * rt * r; // F4-7
            let lr = lr_plt(rt, e, fl, p.j, p.sx, p.ho); // F4-8
            let tope = rpc * myc;
            let cfy = (
                tope,
                EstadoLimite::FluenciaAlaComprimida,
                "AISC 360-22 F4.1",
            );
            let plt = if lb <= lp {
                None
            } else if lb <= lr {
                // F4-2
                let mn = cb * (tope - (tope - fl * p.sx) * (lb - lp) / (lr - lp));
                Some((
                    mn.min(tope),
                    EstadoLimite::PandeoLateralTorsional,
                    "AISC 360-22 F4.2",
                ))
            } else {
                // F4-3 y F4-5
                let lb_r = lb / rt;
                let fcr = cb * PI * PI * e / (lb_r * lb_r) * raiz_plt(p.j, p.sx, p.ho, lb_r);
                Some((
                    (fcr * p.sx).min(tope),
                    EstadoLimite::PandeoLateralTorsional,
                    "AISC 360-22 F4.2",
                ))
            };
            let pla = match ala.clase {
                Esbeltez::Compacta => None,
                Esbeltez::NoCompacta => Some((
                    // F4-13
                    tope - (tope - fl * p.sx) * (ala.lambda - ala.lambda_p)
                        / (ala.lambda_r - ala.lambda_p),
                    EstadoLimite::PandeoLocalAla,
                    "AISC 360-22 F4.3",
                )),
                Esbeltez::Esbelta => Some((
                    // F4-14
                    0.9 * e * c.kc * p.sx / (ala.lambda * ala.lambda),
                    EstadoLimite::PandeoLocalAla,
                    "AISC 360-22 F4.3",
                )),
            };
            let mn = menor(menor(cfy, plt), pla);
            (
                mn,
                DetallePlt {
                    lp,
                    lr,
                    m_tope: tope,
                },
            )
        }
        Esbeltez::Esbelta => {
            // F5, doble simetría.
            let aw = (p.h * p.tw / (p.bf * p.tf)).min(10.0); // F4-12, aw ≤ 10
                                                             // F5-6
            let rpg = (1.0 - aw / (1200.0 + 300.0 * aw) * (alma.lambda - 5.7 * r)).min(1.0);
            let rt = p.bf / (12.0 * (1.0 + aw / 6.0)).sqrt(); // F4-11
            let lp = 1.1 * rt * r; // F4-7
            let lr = PI * rt * (e / (0.7 * fy)).sqrt(); // F5-5
            let tope = rpg * fy * p.sx;
            let cfy = (
                tope,
                EstadoLimite::FluenciaAlaComprimida,
                "AISC 360-22 F5.1",
            );
            let plt = if lb <= lp {
                None
            } else {
                let fcr = if lb <= lr {
                    cb * (fy - 0.3 * fy * (lb - lp) / (lr - lp)) // F5-3
                } else {
                    cb * PI * PI * e / ((lb / rt) * (lb / rt)) // F5-4
                };
                Some((
                    rpg * fcr.min(fy) * p.sx,
                    EstadoLimite::PandeoLateralTorsional,
                    "AISC 360-22 F5.2",
                ))
            };
            let pla = match ala.clase {
                Esbeltez::Compacta => None,
                Esbeltez::NoCompacta => Some((
                    // F5-7 y F5-8
                    rpg * (fy
                        - 0.3 * fy * (ala.lambda - ala.lambda_p) / (ala.lambda_r - ala.lambda_p))
                        * p.sx,
                    EstadoLimite::PandeoLocalAla,
                    "AISC 360-22 F5.3",
                )),
                Esbeltez::Esbelta => Some((
                    // F5-9
                    rpg * 0.9 * e * c.kc / (ala.lambda * ala.lambda) * p.sx,
                    EstadoLimite::PandeoLocalAla,
                    "AISC 360-22 F5.3",
                )),
            };
            let mn = menor(menor(cfy, plt), pla);
            (
                mn,
                DetallePlt {
                    lp,
                    lr,
                    m_tope: tope,
                },
            )
        }
    }
}

/// Flexión alrededor del eje débil (F6).
fn flexion_y(
    p: &PropiedadesI,
    m: &MaterialAcero,
    c: &Clasificacion,
) -> (f64, EstadoLimite, &'static str) {
    let mp = (m.fy * p.zy).min(1.6 * m.fy * p.sy); // F6-1
    let ala = &c.ala_flexion;
    let pla = match ala.clase {
        Esbeltez::Compacta => None,
        Esbeltez::NoCompacta => Some((
            // F6-2
            mp - (mp - 0.7 * m.fy * p.sy) * (ala.lambda - ala.lambda_p)
                / (ala.lambda_r - ala.lambda_p),
            EstadoLimite::PandeoLocalAla,
            "AISC 360-22 F6.2",
        )),
        Esbeltez::Esbelta => {
            let fcr = 0.70 * m.e / (ala.lambda * ala.lambda); // F6-4
            Some((fcr * p.sy, EstadoLimite::PandeoLocalAla, "AISC 360-22 F6.2"))
        }
    };
    menor((mp, EstadoLimite::Plastificacion, "AISC 360-22 F6.1"), pla)
}

/// Corte del alma (G2.1): resistencia y `Cv1`.
fn corte_alma(p: &PropiedadesI, m: &MaterialAcero, met: Metodo) -> (Resistencia, f64) {
    let aw = p.d * p.tw; // G2.1
    let h_tw = p.h / p.tw;
    let r = (m.e / m.fy).sqrt();
    if p.fabricacion == Fabricacion::Laminado && h_tw <= 2.24 * r {
        // G2.1(a): Cv1 = 1, φv = 1.00, Ωv = 1.50.
        let vn = 0.6 * m.fy * aw;
        return (
            Resistencia {
                nominal: vn,
                disponible: met.disponible(vn, PHI_V_LAMINADO, OMEGA_V_LAMINADO),
                estado: EstadoLimite::FluenciaCorte,
                articulo: "AISC 360-22 G2.1(a)",
            },
            1.0,
        );
    }
    // G2.1(b), sin rigidizadores transversales: kv = 5.34 (G2-5).
    let kv = 5.34;
    let lim = 1.10 * (kv * m.e / m.fy).sqrt();
    let (cv1, estado) = if h_tw <= lim {
        (1.0, EstadoLimite::FluenciaCorte) // G2-3
    } else {
        (lim / h_tw, EstadoLimite::PandeoCorte) // G2-4
    };
    let vn = 0.6 * m.fy * aw * cv1; // G2-1
    (
        Resistencia {
            nominal: vn,
            disponible: met.disponible(vn, PHI_V, OMEGA_V),
            estado,
            articulo: "AISC 360-22 G2.1(b)",
        },
        cv1,
    )
}

/// Corte paralelo a las alas (G6): `Vn = 0.6 Fy bf tf Cv2` por ala, `kv = 1.2`.
fn corte_alas(p: &PropiedadesI, m: &MaterialAcero, met: Metodo) -> Resistencia {
    let kv = 1.2;
    let bt = p.bf / (2.0 * p.tf);
    let raiz = (kv * m.e / m.fy).sqrt();
    // G2-9 a G2-11 con h/tw → bf/(2tf).
    let (cv2, estado) = if bt <= 1.10 * raiz {
        (1.0, EstadoLimite::FluenciaCorte)
    } else if bt <= 1.37 * raiz {
        (1.10 * raiz / bt, EstadoLimite::PandeoCorte)
    } else {
        (
            1.51 * kv * m.e / (bt * bt * m.fy),
            EstadoLimite::PandeoCorte,
        )
    };
    let vn = 2.0 * 0.6 * m.fy * p.bf * p.tf * cv2; // G6-1, dos alas
    Resistencia {
        nominal: vn,
        disponible: met.disponible(vn, PHI_V, OMEGA_V),
        estado,
        articulo: "AISC 360-22 G6",
    }
}

fn validar(p: &PropiedadesI, m: &MaterialAcero, b: &DatosBarra) -> Result<(), ErrorAcero> {
    p.validar()?;
    dato("Fy", m.fy, false)?;
    dato("Fu", m.fu, false)?;
    dato("E", m.e, false)?;
    dato("G", m.g, false)?;
    dato("Lcx", b.lcx, true)?;
    dato("Lcy", b.lcy, true)?;
    dato("Lcz", b.lcz, true)?;
    dato("Lb", b.lb, true)?;
    dato("Cb", b.cb, false)?;
    dato("An", b.an, false)?;
    dato("U", b.u, false)?;
    if b.u > 1.0 {
        return Err(ErrorAcero::Dato {
            nombre: "U",
            valor: b.u,
        });
    }
    // F13.2: alma sin rigidizadores (a/h > 1.5) con h/tw ≤ 0.40 E/Fy (F13-4).
    let limite = 0.40 * m.e / m.fy;
    let h_tw = p.h / p.tw;
    if h_tw > limite {
        return Err(ErrorAcero::AlmaFueraDeAlcance { h_tw, limite });
    }
    Ok(())
}

/// Resistencias disponibles de una barra I de doble simetría.
pub fn resistencias(
    p: &PropiedadesI,
    m: &MaterialAcero,
    b: &DatosBarra,
    met: Metodo,
) -> Result<ResistenciasAcero, ErrorAcero> {
    validar(p, m, b)?;
    let c = clasificar(p, m);
    let (compresion, compresion_detalle) = compresion(p, m, b, &c, met);
    let ((mnx, ex, ax), plt) = flexion_x(p, m, b, &c);
    let (mny, ey, ay) = flexion_y(p, m, &c);
    let (corte_alma, cv1) = corte_alma(p, m, met);
    Ok(ResistenciasAcero {
        metodo: met,
        clasificacion: c,
        traccion: traccion(p, m, b, met),
        compresion,
        compresion_detalle,
        flexion_x: Resistencia {
            nominal: mnx,
            disponible: met.disponible(mnx, PHI_B, OMEGA_B),
            estado: ex,
            articulo: ax,
        },
        plt,
        flexion_y: Resistencia {
            nominal: mny,
            disponible: met.disponible(mny, PHI_B, OMEGA_B),
            estado: ey,
            articulo: ay,
        },
        corte_alma,
        corte_alas: corte_alas(p, m, met),
        cv1,
    })
}

/// Solicitaciones requeridas en una sección: `N` (tracción positiva, como en el
/// resto de Nervi), `Mx` (eje fuerte), `My` (eje débil), `Vx` (paralelo al alma) y
/// `Vy` (paralelo a las alas). Los signos de momentos y cortes no importan.
pub type SolicitacionAcero = [f64; 5];

/// Verificación que gobierna en una sección.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Gobierna {
    /// H1-1a (`Pr/Pc ≥ 0.2`).
    H1a,
    /// H1-1b (`Pr/Pc < 0.2`).
    H1b,
    CorteAlma,
    CorteAlas,
}

impl Gobierna {
    /// Artículo de la verificación; `traccion` elige H1.2 en lugar de H1.1.
    pub fn articulo(self, traccion: bool) -> &'static str {
        match (self, traccion) {
            (Gobierna::H1a, false) => "AISC 360-22 H1.1 (H1-1a)",
            (Gobierna::H1b, false) => "AISC 360-22 H1.1 (H1-1b)",
            (Gobierna::H1a, true) => "AISC 360-22 H1.2 (H1-1a)",
            (Gobierna::H1b, true) => "AISC 360-22 H1.2 (H1-1b)",
            (Gobierna::CorteAlma, _) => "AISC 360-22 G2.1",
            (Gobierna::CorteAlas, _) => "AISC 360-22 G6",
        }
    }
}

/// Resultado de verificar una sección.
#[derive(Clone, Copy, Debug, PartialEq)]
pub struct VerificacionAcero {
    /// Relación de interacción de H1 (≤ 1 cumple).
    pub razon_h1: f64,
    /// `true` si se usó H1-1a.
    pub h1a: bool,
    pub razon_corte_alma: f64,
    pub razon_corte_alas: f64,
    /// La mayor de las tres.
    pub razon: f64,
    pub gobierna: Gobierna,
    /// `true` si el axil es de tracción (H1.2).
    pub traccion: bool,
}

/// Verifica una sección con sus solicitaciones (H1.1, H1.2, G2.1 y G6).
pub fn verificar(r: &ResistenciasAcero, s: &SolicitacionAcero) -> VerificacionAcero {
    let [n, mx, my, vx, vy] = *s;
    let traccion = n > 0.0;
    let pc = if traccion {
        r.traccion.disponible
    } else {
        r.compresion.disponible
    };
    let pr_pc = n.abs() / pc;
    let mm = mx.abs() / r.flexion_x.disponible + my.abs() / r.flexion_y.disponible;
    let h1a = pr_pc >= 0.2;
    let razon_h1 = if h1a {
        pr_pc + 8.0 / 9.0 * mm // H1-1a
    } else {
        pr_pc / 2.0 + mm // H1-1b
    };
    let razon_corte_alma = vx.abs() / r.corte_alma.disponible;
    let razon_corte_alas = vy.abs() / r.corte_alas.disponible;
    let (mut razon, mut gobierna) = (razon_h1, if h1a { Gobierna::H1a } else { Gobierna::H1b });
    if razon_corte_alma > razon {
        razon = razon_corte_alma;
        gobierna = Gobierna::CorteAlma;
    }
    if razon_corte_alas > razon {
        razon = razon_corte_alas;
        gobierna = Gobierna::CorteAlas;
    }
    VerificacionAcero {
        razon_h1,
        h1a,
        razon_corte_alma,
        razon_corte_alas,
        razon,
        gobierna,
        traccion,
    }
}

/// Una barra para la verificación por lotes.
#[derive(Clone, Copy, Debug, PartialEq)]
pub struct BarraAcero {
    pub perfil: PropiedadesI,
    pub material: MaterialAcero,
    pub datos: DatosBarra,
}

/// La sección más exigida de una barra.
#[derive(Clone, Copy, Debug, PartialEq)]
pub struct PeorSeccion {
    /// Fila de las solicitaciones de la barra (en el orden dado) que gobierna.
    pub fila: usize,
    pub verificacion: VerificacionAcero,
}

/// Resultado de una barra en [`verificar_barras`].
#[derive(Clone, Copy, Debug, PartialEq)]
pub struct ResultadoBarra {
    pub resistencias: ResistenciasAcero,
    /// `None` si la barra no tiene solicitaciones.
    pub peor: Option<PeorSeccion>,
}

/// Verifica muchas barras con todas sus solicitaciones (estaciones × combinaciones).
///
/// `solicitaciones[i]` son las filas de la barra `i`. Las resistencias se calculan
/// una vez por barra. Devuelve, por barra, sus resistencias y la fila con la mayor
/// relación (la primera si hay empate). Un error lleva el índice de la barra.
pub fn verificar_barras(
    barras: &[BarraAcero],
    solicitaciones: &[&[SolicitacionAcero]],
    met: Metodo,
) -> Result<Vec<ResultadoBarra>, (usize, ErrorAcero)> {
    barras
        .iter()
        .zip(solicitaciones)
        .enumerate()
        .map(|(i, (b, filas))| {
            let r = resistencias(&b.perfil, &b.material, &b.datos, met).map_err(|e| (i, e))?;
            let mut peor: Option<PeorSeccion> = None;
            for (fila, s) in filas.iter().enumerate() {
                let v = verificar(&r, s);
                let mejora = match peor {
                    None => true,
                    Some(p) => v.razon > p.verificacion.razon,
                };
                if mejora {
                    peor = Some(PeorSeccion {
                        fila,
                        verificacion: v,
                    });
                }
            }
            Ok(ResultadoBarra {
                resistencias: r,
                peor,
            })
        })
        .collect()
}
