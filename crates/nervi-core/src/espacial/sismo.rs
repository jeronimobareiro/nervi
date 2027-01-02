// SPDX-License-Identifier: GPL-3.0-or-later
//! Sismo normativo del pórtico espacial (tarea C11, issue #81, primera parte):
//! espectro de diseño de ASCE/SEI 7-16, coeficiente sísmico del método estático
//! equivalente, escalado del cortante basal del análisis modal espectral,
//! combinación de las direcciones de la excitación y el sismo como un caso más
//! de las combinaciones y las envolventes.
//!
//! **Espectro** ([`EspectroAsce7_16`]): espectro de respuesta de diseño de
//! ASCE 7-16 §11.4.6, ecuaciones (11.4-5) a (11.4-8), con `T0 = 0,2 SD1/SDS` y
//! `TS = SD1/SDS`, dividido por `R/Ie` para el análisis modal (§12.9.1.2) y
//! pasado a las unidades del modelo con la gravedad `g`. Se evalúa con la
//! fórmula cerrada, sin tabular. Los parámetros del sitio (`SDS`, `SD1`, `TL`)
//! y del sistema (`R`, `Cd`, `Ie`) los da quien proyecta: Nervi no trae los
//! mapas ni las tablas de la norma.
//!
//! **Coeficiente sísmico** ([`coeficiente_sismico_asce7_16`]): `Cs` de §12.8.1.1,
//! ecuaciones (12.8-2) a (12.8-6), para el cortante basal estático `V = Cs W`
//! (12.8-1) con el periodo `T` que indique quien proyecta (§12.8.2 lo acota con
//! `Cu Ta`).
//!
//! **Escalado** ([`escalado_asce7_16`]): si el cortante basal modal combinado
//! `Vt` es menor que `V`, las fuerzas se multiplican por `V/Vt` (§12.9.1.4.1); si
//! `Vt < Cs W` con el `Cs` de la ecuación (12.8-6), las derivas por `Cs W/Vt`
//! (§12.9.1.4.2). Los desplazamientos y las derivas del análisis con el
//! espectro dividido por `R/Ie` se multiplican además por `Cd/Ie` (§12.9.1.2).
//!
//! **Direcciones** ([`Sismo3d`], [`CombinacionDireccional`]): la respuesta de
//! cada dirección (ya combinada entre modos y escalada) se combina con la regla
//! del 100 % más el 30 % de la otra dirección (ASCE 7-16 §12.5.3.1(a), y
//! §12.5.4 para la categoría D en adelante), con otro porcentaje o con SRSS de
//! las direcciones (EN 1998-1 §4.3.3.5.1(2)(b)). Son valores absolutos.
//!
//! **Combinaciones** ([`Resultados3d::envolvente_barra_sismo`],
//! [`Resultados3d::diagrama_combinado_sismo`]): el sismo es un valor absoluto,
//! así que la combinación `Σ fc·casoc + fE·E` es el estado en que cada magnitud
//! suma `fE·|E|`: una combinación de la norma con `±E` entra como dos, una con
//! `+fE` y otra con `-fE`, y la envolvente toma de cada una el máximo y el
//! mínimo (es la práctica usual con la respuesta espectral, que no tiene signo).
//! Sin sismo (`fE = 0`) los números son los de [`Resultados3d::envolvente_barra`],
//! bit a bit.
//!
//! Fuentes: ASCE/SEI 7-16, *Minimum Design Loads and Associated Criteria for
//! Buildings and Other Structures*, §11.4.6, §12.5.3, §12.5.4, §12.8.1 y §12.9.1;
//! EN 1998-1:2004 §4.3.3.5.1. Se implementa el método y se citan los artículos,
//! sin transcribir la norma.

use crate::error::{ErrorNervi, Resultado};
#[cfg(doc)]
use crate::espacial::analisis::Resultados3d;
use crate::espacial::analisis::Seccion3d;
use crate::espacial::dinamica::{EspectroDiseno, ResultadosEspectro3d};

/// Espectro de respuesta de diseño de ASCE 7-16 §11.4.6 para el análisis modal
/// espectral (§12.9.1.2).
#[derive(Clone, Copy, Debug, PartialEq)]
pub struct EspectroAsce7_16 {
    /// Aceleración espectral de diseño para periodo corto, en `g` (§11.4.5).
    pub sds: f64,
    /// Aceleración espectral de diseño para 1 s, en `g` (§11.4.5).
    pub sd1: f64,
    /// Periodo de transición de periodo largo `TL`, en s (§11.4.6).
    pub tl: f64,
    /// Coeficiente de modificación de respuesta `R` (tabla 12.2-1).
    pub r: f64,
    /// Factor de amplificación de desplazamientos `Cd` (tabla 12.2-1).
    pub cd: f64,
    /// Factor de importancia sísmica `Ie` (§11.5.1).
    pub ie: f64,
    /// Aceleración de la gravedad en las unidades del modelo (9,80665 en m/s²).
    pub g: f64,
}

impl EspectroAsce7_16 {
    /// Valida los parámetros: todos finitos y positivos.
    pub fn new(sds: f64, sd1: f64, tl: f64, r: f64, cd: f64, ie: f64, g: f64) -> Resultado<Self> {
        for (nombre, v) in [
            ("SDS", sds),
            ("SD1", sd1),
            ("TL", tl),
            ("R", r),
            ("Cd", cd),
            ("Ie", ie),
            ("g", g),
        ] {
            if !(v.is_finite() && v > 0.0) {
                return Err(ErrorNervi::ModeloInvalido(format!(
                    "el espectro de ASCE 7-16 necesita {nombre} finito y positivo (vale {v})"
                )));
            }
        }
        Ok(EspectroAsce7_16 {
            sds,
            sd1,
            tl,
            r,
            cd,
            ie,
            g,
        })
    }

    /// `T0 = 0,2 SD1/SDS` (§11.4.6).
    pub fn t0(&self) -> f64 {
        0.2 * self.sd1 / self.sds
    }

    /// `TS = SD1/SDS` (§11.4.6).
    pub fn ts(&self) -> f64 {
        self.sd1 / self.sds
    }

    /// Aceleración espectral de diseño `Sa(T)` en `g`, sin dividir por `R/Ie`
    /// (§11.4.6, ecuaciones 11.4-5 a 11.4-8).
    pub fn sa_elastica(&self, t: f64) -> f64 {
        let (t0, ts) = (self.t0(), self.ts());
        if t < t0 {
            // (11.4-5)
            self.sds * (0.4 + 0.6 * t / t0)
        } else if t <= ts {
            self.sds
        } else if t <= self.tl {
            // (11.4-7)
            self.sd1 / t
        } else {
            // (11.4-8)
            self.sd1 * self.tl / (t * t)
        }
    }

    /// Factor que pasa los desplazamientos del análisis con el espectro
    /// dividido por `R/Ie` a los de diseño: `Cd/Ie` (§12.9.1.2).
    pub fn factor_desplazamientos(&self) -> f64 {
        self.cd / self.ie
    }
}

impl EspectroDiseno for EspectroAsce7_16 {
    /// `Sa(T)·g·Ie/R`, en las unidades del modelo (§12.9.1.2).
    fn sa(&self, t: f64) -> f64 {
        self.sa_elastica(t) * self.g * self.ie / self.r
    }
}

/// Ecuación de ASCE 7-16 §12.8.1.1 que da el coeficiente sísmico.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum EcuacionCs {
    /// (12.8-2): `SDS/(R/Ie)`.
    Meseta,
    /// (12.8-3): `SD1/(T R/Ie)`, tope para `T ≤ TL`.
    TopeVelocidad,
    /// (12.8-4): `SD1 TL/(T² R/Ie)`, tope para `T > TL`.
    TopeDesplazamiento,
    /// (12.8-5): `0,044 SDS Ie ≥ 0,01`.
    Minimo,
    /// (12.8-6): `0,5 S1/(R/Ie)`, mínimo con `S1 ≥ 0,6 g`.
    MinimoCampoCercano,
}

impl EcuacionCs {
    /// Número de la ecuación en la norma.
    pub fn cita(self) -> &'static str {
        match self {
            EcuacionCs::Meseta => "12.8-2",
            EcuacionCs::TopeVelocidad => "12.8-3",
            EcuacionCs::TopeDesplazamiento => "12.8-4",
            EcuacionCs::Minimo => "12.8-5",
            EcuacionCs::MinimoCampoCercano => "12.8-6",
        }
    }
}

/// Coeficiente sísmico del método estático equivalente.
#[derive(Clone, Copy, Debug, PartialEq)]
pub struct CoeficienteSismico {
    /// `Cs` que rige.
    pub cs: f64,
    /// Ecuación que lo da.
    pub ecuacion: EcuacionCs,
    /// `Cs` de la ecuación (12.8-6) si `S1 ≥ 0,6 g`, y cero si no: el que usa
    /// §12.9.1.4.2 para escalar las derivas.
    pub cs_campo_cercano: f64,
}

/// `Cs` de ASCE 7-16 §12.8.1.1 para el periodo `t` (s) y la aceleración
/// espectral del sismo máximo considerado a 1 s `s1` (en `g`, §11.4.2).
pub fn coeficiente_sismico_asce7_16(
    espectro: &EspectroAsce7_16,
    t: f64,
    s1: f64,
) -> Resultado<CoeficienteSismico> {
    if !(t.is_finite() && t > 0.0) {
        return Err(ErrorNervi::ModeloInvalido(format!(
            "el periodo del coeficiente sísmico debe ser positivo (vale {t})"
        )));
    }
    if !(s1.is_finite() && s1 >= 0.0) {
        return Err(ErrorNervi::ModeloInvalido(format!(
            "S1 debe ser finito y no negativo (vale {s1})"
        )));
    }
    let r_ie = espectro.r / espectro.ie;
    let mut cs = espectro.sds / r_ie;
    let mut ecuacion = EcuacionCs::Meseta;
    let (tope, ec_tope) = if t <= espectro.tl {
        (espectro.sd1 / (t * r_ie), EcuacionCs::TopeVelocidad)
    } else {
        (
            espectro.sd1 * espectro.tl / (t * t * r_ie),
            EcuacionCs::TopeDesplazamiento,
        )
    };
    if tope < cs {
        cs = tope;
        ecuacion = ec_tope;
    }
    let minimo = (0.044 * espectro.sds * espectro.ie).max(0.01);
    if minimo > cs {
        cs = minimo;
        ecuacion = EcuacionCs::Minimo;
    }
    let cs_campo_cercano = if s1 >= 0.6 { 0.5 * s1 / r_ie } else { 0.0 };
    if cs_campo_cercano > cs {
        cs = cs_campo_cercano;
        ecuacion = EcuacionCs::MinimoCampoCercano;
    }
    Ok(CoeficienteSismico {
        cs,
        ecuacion,
        cs_campo_cercano,
    })
}

/// Escalado del análisis modal espectral a la norma (ASCE 7-16 §12.9.1.4).
#[derive(Clone, Copy, Debug, PartialEq)]
pub struct EscaladoCortante {
    /// Cortante basal estático `V = Cs W` (12.8-1).
    pub v_estatico: f64,
    /// Cortante basal modal combinado `Vt` en la dirección.
    pub v_modal: f64,
    /// Factor de las fuerzas: `V/Vt` si `Vt < V`, y 1 si no (§12.9.1.4.1).
    pub factor_fuerzas: f64,
    /// Factor de las derivas: `Cs W/Vt` con el `Cs` de (12.8-6) si es mayor que
    /// `Vt`, y 1 si no (§12.9.1.4.2).
    pub factor_derivas: f64,
    /// Factor de los desplazamientos y las derivas de diseño:
    /// `Cd/Ie · factor_derivas` (§12.9.1.2 y §12.9.1.4.2).
    pub factor_desplazamientos: f64,
}

/// Escalado de una dirección: `cs` del método estático, `peso` sísmico
/// efectivo `W` (§12.7.2, en unidades de fuerza) y cortante basal modal
/// combinado `v_modal` en esa dirección.
pub fn escalado_asce7_16(
    espectro: &EspectroAsce7_16,
    cs: &CoeficienteSismico,
    peso: f64,
    v_modal: f64,
) -> Resultado<EscaladoCortante> {
    if !(peso.is_finite() && peso > 0.0) {
        return Err(ErrorNervi::ModeloInvalido(format!(
            "el peso sísmico W debe ser positivo (vale {peso})"
        )));
    }
    if !(v_modal.is_finite() && v_modal > 0.0) {
        return Err(ErrorNervi::ModeloInvalido(format!(
            "el cortante basal modal debe ser positivo para escalarlo (vale {v_modal}): \
             la dirección no moviliza masa"
        )));
    }
    let v_estatico = cs.cs * peso;
    let factor_fuerzas = if v_modal < v_estatico {
        v_estatico / v_modal
    } else {
        1.0
    };
    let v_derivas = cs.cs_campo_cercano * peso;
    let factor_derivas = if v_modal < v_derivas {
        v_derivas / v_modal
    } else {
        1.0
    };
    Ok(EscaladoCortante {
        v_estatico,
        v_modal,
        factor_fuerzas,
        factor_derivas,
        factor_desplazamientos: espectro.factor_desplazamientos() * factor_derivas,
    })
}

/// Cómo se combinan las respuestas de las direcciones de la excitación.
#[derive(Clone, Copy, Debug, PartialEq)]
pub enum CombinacionDireccional {
    /// `√(Σ rᵢ²)` (EN 1998-1 §4.3.3.5.1(2)(b)).
    Srss,
    /// `máxᵢ (rᵢ + p Σⱼ≠ᵢ rⱼ)`; con `p = 0,3`, la regla del 100 % + 30 % de
    /// ASCE 7-16 §12.5.3.1(a).
    Porcentaje(f64),
}

impl CombinacionDireccional {
    /// Combina valores absolutos de cada dirección.
    pub fn combinar(self, r: &[f64]) -> f64 {
        match self {
            CombinacionDireccional::Srss => r.iter().map(|v| v * v).sum::<f64>().sqrt(),
            CombinacionDireccional::Porcentaje(p) => {
                let mut max = 0.0_f64;
                for (i, ri) in r.iter().enumerate() {
                    let mut resto = 0.0;
                    for (j, rj) in r.iter().enumerate() {
                        if j != i {
                            resto += rj;
                        }
                    }
                    max = max.max(ri + p * resto);
                }
                max
            }
        }
    }
}

/// Respuesta espectral de una dirección con sus factores de escala.
#[derive(Clone, Debug)]
pub struct ComponenteSismo {
    /// Respuesta de la dirección, ya combinada entre modos.
    pub respuesta: ResultadosEspectro3d,
    /// Multiplica esfuerzos, fuerzas de extremo, reacciones y cortante basal.
    pub factor_fuerzas: f64,
    /// Multiplica desplazamientos y giros.
    pub factor_desplazamientos: f64,
}

/// Sismo de diseño: la respuesta de una o varias direcciones, escalada y
/// combinada entre direcciones. Todas las magnitudes son valores absolutos.
#[derive(Clone, Debug)]
pub struct Sismo3d {
    pub componentes: Vec<ComponenteSismo>,
    pub regla: CombinacionDireccional,
    /// Desplazamientos de nudos combinados.
    pub desplazamientos: Vec<[f64; 6]>,
    /// Reacciones combinadas.
    pub reacciones: Vec<[f64; 6]>,
    /// Fuerzas de extremo combinadas, en ejes locales.
    pub fuerzas_extremo: Vec<[f64; 12]>,
    /// Cortante basal `[Vx, Vy, Vz]` combinado de cada componente (ya escalado):
    /// el de la dirección de la excitación es el que se compara con la norma.
    pub cortante_basal: Vec<[f64; 3]>,
}

impl Sismo3d {
    /// Arma el sismo con las `componentes` (al menos una, todas del mismo
    /// modelo y con factores positivos) y la `regla` de direcciones.
    pub fn new(
        componentes: Vec<ComponenteSismo>,
        regla: CombinacionDireccional,
    ) -> Resultado<Self> {
        let inv = |m: String| Err(ErrorNervi::ModeloInvalido(m));
        let Some(primera) = componentes.first() else {
            return inv("el sismo necesita al menos una dirección".into());
        };
        let (n_nudos, n_barras) = (
            primera.respuesta.desplazamientos.len(),
            primera.respuesta.fuerzas_extremo.len(),
        );
        if componentes.iter().any(|c| {
            c.respuesta.desplazamientos.len() != n_nudos
                || c.respuesta.fuerzas_extremo.len() != n_barras
                || c.respuesta.modal.barras.len() != n_barras
        }) {
            return inv("las direcciones del sismo no son del mismo modelo".into());
        }
        if componentes.iter().any(|c| {
            !(c.factor_fuerzas.is_finite()
                && c.factor_fuerzas > 0.0
                && c.factor_desplazamientos.is_finite()
                && c.factor_desplazamientos > 0.0)
        }) {
            return inv("los factores de escala del sismo deben ser positivos".into());
        }
        if let CombinacionDireccional::Porcentaje(p) = regla {
            if !(p.is_finite() && (0.0..=1.0).contains(&p)) {
                return inv(format!(
                    "el porcentaje de la otra dirección debe estar en [0, 1] (vale {p})"
                ));
            }
        }
        let comb = |f: &dyn Fn(&ComponenteSismo) -> f64| -> f64 {
            let v: Vec<f64> = componentes.iter().map(f).collect();
            regla.combinar(&v)
        };
        let desplazamientos = (0..n_nudos)
            .map(|n| {
                std::array::from_fn(|d| {
                    comb(&|c| c.factor_desplazamientos * c.respuesta.desplazamientos[n][d])
                })
            })
            .collect();
        let reacciones = (0..n_nudos)
            .map(|n| {
                std::array::from_fn(|d| comb(&|c| c.factor_fuerzas * c.respuesta.reacciones[n][d]))
            })
            .collect();
        let fuerzas_extremo = (0..n_barras)
            .map(|b| {
                std::array::from_fn(|d| {
                    comb(&|c| c.factor_fuerzas * c.respuesta.fuerzas_extremo[b][d])
                })
            })
            .collect();
        let cortante_basal = componentes
            .iter()
            .map(|c| c.respuesta.cortante_basal.map(|v| c.factor_fuerzas * v))
            .collect();
        Ok(Sismo3d {
            componentes,
            regla,
            desplazamientos,
            reacciones,
            fuerzas_extremo,
            cortante_basal,
        })
    }

    /// Cantidad de barras del modelo.
    pub fn n_barras(&self) -> usize {
        self.fuerzas_extremo.len()
    }

    /// Esfuerzos y desplazamientos combinados (valores absolutos) en la sección
    /// `x` de una barra: cada dirección combinada entre modos
    /// ([`ResultadosEspectro3d::seccion`]), escalada y combinada entre
    /// direcciones.
    pub fn seccion(&self, barra: usize, x: f64) -> Seccion3d {
        let ss: Vec<Seccion3d> = self
            .componentes
            .iter()
            .map(|c| c.respuesta.seccion(barra, x))
            .collect();
        let comb = |f: fn(&Seccion3d) -> f64, fuerza: bool| -> f64 {
            let v: Vec<f64> = ss
                .iter()
                .zip(&self.componentes)
                .map(|(s, c)| {
                    let k = if fuerza {
                        c.factor_fuerzas
                    } else {
                        c.factor_desplazamientos
                    };
                    k * f(s)
                })
                .collect();
            self.regla.combinar(&v)
        };
        Seccion3d {
            x,
            n: comb(|s| s.n, true),
            vy: comb(|s| s.vy, true),
            vz: comb(|s| s.vz, true),
            t: comb(|s| s.t, true),
            my: comb(|s| s.my, true),
            mz: comb(|s| s.mz, true),
            u: comb(|s| s.u, false),
            v: comb(|s| s.v, false),
            w: comb(|s| s.w, false),
            rx: comb(|s| s.rx, false),
        }
    }

    /// Diagrama combinado en `n_estaciones` puntos equidistantes (mínimo 2).
    pub fn diagrama(&self, barra: usize, n_estaciones: usize) -> Vec<Seccion3d> {
        let Some(c) = self.componentes.first() else {
            return Vec::new();
        };
        let l = c.respuesta.modal.barras[barra].l;
        let n = n_estaciones.max(2);
        (0..n)
            .map(|k| self.seccion(barra, l * k as f64 / (n - 1) as f64))
            .collect()
    }

    /// Diagramas de todas las barras ([`Self::diagrama`]), en paralelo por barra
    /// y en el orden de las barras.
    pub fn diagramas(&self, n_estaciones: usize) -> Vec<Vec<Seccion3d>> {
        use rayon::prelude::*;
        (0..self.n_barras())
            .into_par_iter()
            .map(|k| self.diagrama(k, n_estaciones))
            .collect()
    }
}
