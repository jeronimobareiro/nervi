// SPDX-License-Identifier: GPL-3.0-or-later
//! Vigas continuas del edificio: flexión y cortante de todas las secciones de
//! diseño de cada viga física, en un solo lote (C5, tanda 2b; issues #22 y #23).
//!
//! Cada viga física llega idealizada en barras (`nervi.idealizacion`), partidas
//! en cada nudo: columnas, muros u otras vigas. Las secciones de diseño son:
//!
//! - **Apoyos** (cada nudo de la viga, extremos incluidos): armadura superior
//!   para el momento negativo más grande en las caras que llegan al nudo (las
//!   estaciones de las barras empiezan y terminan en la cara de la columna,
//!   porque los brazos rígidos no tienen estaciones).
//! - **Tramos** (cada barra): armadura inferior para el momento positivo más
//!   grande del tramo, y estribos para el cortante en las secciones críticas a
//!   `d` de la cara de las columnas y muros (ACI 318-19 §9.4.3.2); en un nudo sin
//!   brazo (otra viga) la sección crítica es el nudo mismo.
//!
//! La flexión usa [`super::viga::elegir_barras`] y el cortante
//! [`super::cortante::elegir_estribos`], así que cada sección da lo mismo que esas
//! funciones con la misma demanda. Momentos en kN·m, cortantes en kN, abscisas en
//! m, secciones en mm y MPa. Las vigas se calculan en paralelo y el resultado no
//! depende de la cantidad de hilos.
//!
//! **Experimental**: falta la revisión de un ingeniero estructural.

use std::ops::Range;

use super::cortante::{
    armadura_cortante, elegir_estribos, ErrorCortante, Estribos, MaterialCortante,
    ResultadoCortante,
};
use super::norma::NormaHormigon;
use super::viga::{CandidatasViga, Disposicion, MaterialViga, SeccionViga};

/// Una viga física: su sección, su hormigón y sus barras (índices en
/// [`EntradaVigas::barras`], en el orden de su eje).
#[derive(Clone, Debug)]
pub struct VigaFisica {
    pub seccion: SeccionViga,
    pub fc: f64,
    pub barras: Range<usize>,
}

/// Una barra de la viga: sus estaciones (índices en la envolvente) y si sus
/// extremos `i` y `j` están en la cara de una columna o un muro.
#[derive(Clone, Debug, PartialEq)]
pub struct BarraViga {
    pub estaciones: Range<usize>,
    pub cara_i: bool,
    pub cara_j: bool,
}

/// La envolvente de todas las estaciones: `x` (m, desde el inicio de la parte
/// flexible de su barra), `Mz` (kN·m, positivo tracciona abajo) y `Vy` (kN).
#[derive(Clone, Copy, Debug)]
pub struct EnvolventeVigas<'a> {
    pub x: &'a [f64],
    pub mz_max: &'a [f64],
    pub mz_min: &'a [f64],
    pub vy_max: &'a [f64],
    pub vy_min: &'a [f64],
}

/// Todo lo que entra al lote.
#[derive(Clone, Debug)]
pub struct EntradaVigas<'a> {
    pub vigas: &'a [VigaFisica],
    pub barras: &'a [BarraViga],
    pub envolvente: EnvolventeVigas<'a>,
}

/// Criterios comunes a todas las vigas.
#[derive(Clone, Debug)]
pub struct CriteriosVigas<'a, N: NormaHormigon> {
    pub norma: N,
    pub fy: f64,
    pub fyt: f64,
    pub lam: f64,
    /// `εt` mínimo de la armadura a flexión.
    pub eps_t_min: f64,
    pub diametros: &'a [f64],
    pub max_capas: usize,
    pub max_barras: usize,
    pub diametros_estribo: &'a [u32],
    pub ramas: &'a [u32],
    pub s_min: f64,
    pub paso: f64,
    /// Si `false`, el cortante de diseño es el máximo en todo el tramo.
    pub seccion_critica_a_d: bool,
}

/// Demanda y armadura de una sección a flexión.
#[derive(Clone, Debug, PartialEq)]
pub struct SeccionFlexion {
    /// Momento de diseño con su signo (negativo en los apoyos), kN·m, y la
    /// estación de la envolvente donde está.
    pub mu: f64,
    pub estacion: usize,
    /// Si el momento de ese signo aparece (más que el redondeo).
    pub requerida: bool,
    /// Las barras elegidas; `None` si hacían falta y ninguna disposición cumple.
    pub disposicion: Option<Disposicion>,
}

/// Cortante de un tramo.
#[derive(Clone, Debug, PartialEq)]
pub struct CortanteTramo {
    /// Cortante de diseño (valor absoluto), kN, y su abscisa en la barra, m.
    pub vu: f64,
    pub x: f64,
    /// Estación de la envolvente de la que sale la combinación que manda y si
    /// es el máximo (`true`) o el mínimo de `Vy`.
    pub estacion: usize,
    pub de_maximo: bool,
    /// Altura útil (mm) y cuantía usadas.
    pub d: f64,
    pub rho_w: Option<f64>,
    /// Estribos elegidos (`None` si no hacen falta) o por qué no se puede.
    pub estribos: Result<Option<Estribos>, ErrorCortante>,
    /// Verificación de la sección sin estribos, cuando no hacen falta.
    pub sin_estribos: Option<ResultadoCortante>,
}

/// Resultado de una viga: un apoyo por nudo (`barras + 1`) y un tramo por barra.
#[derive(Clone, Debug, PartialEq)]
pub struct ResultadoVigaContinua {
    pub apoyos: Vec<SeccionFlexion>,
    pub inferior: Vec<SeccionFlexion>,
    pub cortante: Vec<CortanteTramo>,
}

/// Diseña todas las vigas, en paralelo y en el orden de `entrada.vigas`.
pub fn disenar_vigas<N: NormaHormigon>(
    entrada: &EntradaVigas<'_>,
    criterios: &CriteriosVigas<'_, N>,
) -> Vec<ResultadoVigaContinua> {
    use rayon::prelude::*;
    entrada
        .vigas
        .par_iter()
        .map(|v| disenar_viga(entrada, criterios, v))
        .collect()
}

fn disenar_viga<N: NormaHormigon>(
    e: &EntradaVigas<'_>,
    c: &CriteriosVigas<'_, N>,
    v: &VigaFisica,
) -> ResultadoVigaContinua {
    let env = &e.envolvente;
    let barras = &e.barras[v.barras.clone()];
    let mat = MaterialViga {
        fc: v.fc,
        fy: c.fy,
        norma: c.norma,
    };
    // Las disposiciones posibles dependen solo de la sección: se arman una vez
    // por viga y sirven para todas sus secciones (mismo resultado que
    // `elegir_barras` en cada una).
    let candidatas = CandidatasViga::new(
        &v.seccion,
        &mat,
        c.eps_t_min,
        c.diametros,
        c.max_capas,
        c.max_barras,
    );
    let elegir = |mu: f64| candidatas.elegir(mu);
    // Momentos del orden del redondeo (por ejemplo en un apoyo simple) no cuentan.
    let pico = barras
        .iter()
        .flat_map(|b| b.estaciones.clone())
        .map(|k| env.mz_max[k].abs().max(env.mz_min[k].abs()))
        .fold(1.0_f64, f64::max);
    let tol = 1e-9 * pico;

    // Apoyos: el momento más negativo en las caras que llegan a cada nudo.
    let n = barras.len();
    let apoyos: Vec<SeccionFlexion> = (0..=n)
        .map(|k| {
            let mut caras = Vec::with_capacity(2);
            if k > 0 {
                caras.push(barras[k - 1].estaciones.end - 1);
            }
            if k < n {
                caras.push(barras[k].estaciones.start);
            }
            let mut est = caras[0];
            for &i in &caras[1..] {
                if env.mz_min[i] < env.mz_min[est] {
                    est = i;
                }
            }
            let mu = env.mz_min[est];
            let requerida = mu < -tol;
            SeccionFlexion {
                mu,
                estacion: est,
                requerida,
                disposicion: if requerida { elegir(-mu) } else { None },
            }
        })
        .collect();

    // Tramos: el momento positivo más grande de cada barra.
    let inferior: Vec<SeccionFlexion> = barras
        .iter()
        .map(|b| {
            let mut est = b.estaciones.start;
            for i in b.estaciones.clone() {
                if env.mz_max[i] > env.mz_max[est] {
                    est = i;
                }
            }
            let mu = env.mz_max[est];
            let requerida = mu > tol;
            SeccionFlexion {
                mu,
                estacion: est,
                requerida,
                disposicion: if requerida { elegir(mu) } else { None },
            }
        })
        .collect();

    let mc = MaterialCortante {
        fc: v.fc,
        fyt: c.fyt,
        lam: c.lam,
        norma: c.norma,
    };
    let cortante = barras
        .iter()
        .enumerate()
        .map(|(k, b)| {
            // Altura útil y cuantía: las de la disposición más desfavorable de las
            // que tocan el tramo (conservador).
            let disp: Vec<&Disposicion> = [&inferior[k], &apoyos[k], &apoyos[k + 1]]
                .iter()
                .filter_map(|s| s.disposicion.as_ref())
                .collect();
            let (d, rho_w) = if disp.is_empty() {
                (
                    v.seccion.h - v.seccion.recubrimiento - v.seccion.d_estribo - 8.0,
                    None,
                )
            } else {
                let d = disp.iter().map(|x| x.d).fold(f64::INFINITY, f64::min);
                let a = disp.iter().map(|x| x.area).fold(f64::INFINITY, f64::min);
                (d, Some(a / (v.seccion.b * d)))
            };
            let (vu, x, estacion, de_maximo) = cortante_de_diseno(env, b, d, c.seccion_critica_a_d);
            let estribos = elegir_estribos(
                &mc,
                vu,
                v.seccion.b,
                d,
                rho_w,
                c.diametros_estribo,
                c.ramas,
                c.s_min,
                c.paso,
            );
            let sin_estribos = match estribos {
                Ok(None) => armadura_cortante(&mc, vu, v.seccion.b, d, rho_w).ok(),
                _ => None,
            };
            CortanteTramo {
                vu,
                x,
                estacion,
                de_maximo,
                d,
                rho_w,
                estribos,
                sin_estribos,
            }
        })
        .collect();
    ResultadoVigaContinua {
        apoyos,
        inferior,
        cortante,
    }
}

/// Valor lineal de `y` en `xc` entre las estaciones `k - 1` y `k` (`x` crece y
/// `x[k - 1] < xc ≤ x[k]`); en un salto (dos estaciones en la misma `x`) vale el
/// de la estación `k`.
fn interpolar(x: &[f64], y: &[f64], k: usize, xc: f64) -> f64 {
    let (x0, x1) = (x[k - 1], x[k]);
    if x1 <= x0 || xc >= x1 {
        return y[k];
    }
    y[k - 1] + (y[k] - y[k - 1]) * (xc - x0) / (x1 - x0)
}

/// Cortante de diseño de una barra: el mayor en valor absoluto entre las
/// secciones críticas, con las estaciones que caen entre ellas y los valores
/// interpolados en ellas. Devuelve `(Vu, x, estación, de_maximo)`.
fn cortante_de_diseno(
    env: &EnvolventeVigas<'_>,
    b: &BarraViga,
    d: f64,
    a_d: bool,
) -> (f64, f64, usize, bool) {
    let r = b.estaciones.clone();
    let x = &env.x[r.clone()];
    let vmax = &env.vy_max[r.clone()];
    let vmin = &env.vy_min[r.clone()];
    let largo = x[x.len() - 1];
    let mut xi = if a_d && b.cara_i { d / 1000.0 } else { x[0] };
    let mut xj = if a_d && b.cara_j {
        largo - d / 1000.0
    } else {
        largo
    };
    if xi >= xj {
        xi = 0.5 * (x[0] + largo);
        xj = xi;
    }
    let mut mejor: Option<(f64, f64, usize, bool)> = None;
    let mut considerar = |v: f64, xx: f64, k: usize, de_max: bool| {
        if mejor.map_or(true, |m| v > m.0) {
            mejor = Some((v, xx, r.start + k, de_max));
        }
    };
    for k in 0..x.len() {
        if xi <= x[k] && x[k] <= xj {
            let de_max = vmax[k].abs() >= vmin[k].abs();
            considerar(vmax[k].abs().max(vmin[k].abs()), x[k], k, de_max);
        }
    }
    if x.len() > 1 {
        for xc in [xi, xj] {
            let k = x.partition_point(|&s| s < xc).clamp(1, x.len() - 1);
            let a = interpolar(x, vmax, k, xc);
            let bb = interpolar(x, vmin, k, xc);
            if a.abs() >= bb.abs() {
                considerar(a.abs(), xc, k, true);
            } else {
                considerar(bb.abs(), xc, k, false);
            }
        }
    } else {
        // Una sola estación: no hay tramo para interpolar, vale esa (si ya estaba
        // entre las secciones críticas, considerarla otra vez no cambia nada).
        let de_max = vmax[0].abs() >= vmin[0].abs();
        considerar(vmax[0].abs().max(vmin[0].abs()), x[0], 0, de_max);
    }
    // Con una estación o más siempre hay un candidato: el `else` de arriba o la
    // interpolación en `xi` y `xj`. El valor de respaldo no se usa.
    mejor.unwrap_or((0.0, x[0], r.start, true))
}
