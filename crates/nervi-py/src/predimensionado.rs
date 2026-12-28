// SPDX-License-Identifier: GPL-3.0-or-later
//! Puente PyO3 del predimensionado y la reducción de la sobrecarga
//! (`nervi_core::predimensionado`, C8). Contrato de datos, versión
//! [`VERSION_CONTRATO_PREDIMENSIONADO`]: ver `docs/contrato-datos.md`
//! §Predimensionado. Lo usa `nervi.predimensionado`; no es API pública.
//!
//! Las entradas van como listas de tuplas (longitudes en m, módulos y
//! resistencias en MPa, cargas en kN/m²); las salidas, como listas de tuplas.

use nervi_core::predimensionado::{
    self as pd, Apoyos, ColumnaPredim, LosaCargada, LosaPredim, MotivoLosa, MuroPredim,
    OpcionesColumnas, ResultadoLosa, ResultadoViga, TipoLosa, VigaPredim,
};
use pyo3::exceptions::PyValueError;
use pyo3::prelude::*;

use crate::error_a_python;

/// Versión del contrato de datos del predimensionado.
pub const VERSION_CONTRATO_PREDIMENSIONADO: u32 = 1;

type P = (f64, f64);
/// Viga: `(piso, x1, y1, x2, y2, b, h, E)`.
type VigaPy = (usize, f64, f64, f64, f64, f64, f64, f64);
/// Muro: `(piso, x1, y1, x2, y2)`.
type MuroPy = (usize, f64, f64, f64, f64);
/// Losa cargada: `(piso, contorno, D, L, Lr, S, reducible)`.
type LosaCargadaPy = (usize, Vec<P>, f64, f64, f64, f64, bool);
/// Salida de una losa: `(estado, tipo, apoyos, luz, h, β, αfm)`.
type LosaSalida = (&'static str, &'static str, &'static str, f64, f64, f64, f64);
/// Salida de un tramo de columna: `(piso, área del piso, área, D, L, Lr, S,
/// L reducida, factor, Pu, Ag)`.
type TramoPy = (usize, f64, f64, f64, f64, f64, f64, f64, f64, f64, f64);

fn finitos(valores: impl IntoIterator<Item = f64>) -> PyResult<()> {
    if valores.into_iter().all(f64::is_finite) {
        Ok(())
    } else {
        Err(PyValueError::new_err(
            "hay datos que no son números finitos",
        ))
    }
}

fn apoyos(a: Apoyos) -> &'static str {
    match a {
        Apoyos::Simple => "simple",
        Apoyos::UnExtremoContinuo => "un_extremo_continuo",
        Apoyos::AmbosContinuos => "ambos_continuos",
        Apoyos::Voladizo => "voladizo",
    }
}

fn vigas_de(v: &[VigaPy]) -> PyResult<Vec<VigaPredim>> {
    finitos(v.iter().flat_map(|x| [x.1, x.2, x.3, x.4, x.5, x.6, x.7]))?;
    Ok(v.iter()
        .map(|x| VigaPredim {
            grupo: x.0,
            p1: [x.1, x.2],
            p2: [x.3, x.4],
            b: x.5,
            h: x.6,
            e: x.7,
        })
        .collect())
}

fn muros_de(m: &[MuroPy]) -> PyResult<Vec<MuroPredim>> {
    finitos(m.iter().flat_map(|x| [x.1, x.2, x.3, x.4]))?;
    Ok(m.iter()
        .map(|x| MuroPredim {
            grupo: x.0,
            p1: [x.1, x.2],
            p2: [x.3, x.4],
        })
        .collect())
}

fn contorno(c: &[P]) -> PyResult<Vec<[f64; 2]>> {
    finitos(c.iter().flat_map(|p| [p.0, p.1]))?;
    Ok(c.iter().map(|p| [p.0, p.1]).collect())
}

/// Altura mínima de las losas. `losas`: `(piso, contorno, E)`. Devuelve por losa
/// `(estado, tipo, apoyos, luz, h, β, αfm)`: `estado` es `"hecho"` o el motivo
/// (`"no_rectangular"`, `"apoyos"`, `"sin_vigas"`); `tipo`, `"una_direccion"`,
/// `"voladizo"` o `"dos_direcciones"`.
#[pyfunction]
pub fn predimensionar_losas(
    py: Python<'_>,
    losas: Vec<(usize, Vec<P>, f64)>,
    vigas: Vec<VigaPy>,
    muros: Vec<MuroPy>,
    fy: f64,
    tol: f64,
) -> PyResult<Vec<LosaSalida>> {
    let ls = losas
        .iter()
        .map(|(g, c, e)| {
            finitos([*e])?;
            Ok(LosaPredim {
                grupo: *g,
                contorno: contorno(c)?,
                e: *e,
            })
        })
        .collect::<PyResult<Vec<_>>>()?;
    let vs = vigas_de(&vigas)?;
    let ms = muros_de(&muros)?;
    let r = py.detach(|| pd::predimensionar_losas(&ls, &vs, &ms, fy, tol));
    Ok(r.into_iter()
        .map(|x| match x {
            ResultadoLosa::Hecho { tipo, luz, h } => match tipo {
                TipoLosa::UnaDireccion(a) => {
                    ("hecho", "una_direccion", apoyos(a), luz, h, 0.0, 0.0)
                }
                TipoLosa::Voladizo => ("hecho", "voladizo", "voladizo", luz, h, 0.0, 0.0),
                TipoLosa::DosDirecciones { beta, alfa_fm } => {
                    ("hecho", "dos_direcciones", "", luz, h, beta, alfa_fm)
                }
            },
            ResultadoLosa::NoHecho(m) => {
                let motivo = match m {
                    MotivoLosa::NoRectangular => "no_rectangular",
                    MotivoLosa::Apoyos => "apoyos",
                    MotivoLosa::SinVigas => "sin_vigas",
                };
                (motivo, "", "", 0.0, 0.0, 0.0, 0.0)
            }
        })
        .collect())
}

/// Altura mínima de las vigas. `columnas`: `(x, y, desde, hasta)`. Devuelve por
/// viga `(apoyos, luz, h)`, con `apoyos` vacío si ningún extremo apoya.
#[pyfunction]
pub fn predimensionar_vigas(
    py: Python<'_>,
    vigas: Vec<VigaPy>,
    columnas: Vec<(f64, f64, usize, usize)>,
    muros: Vec<MuroPy>,
    fy: f64,
    tol: f64,
) -> PyResult<Vec<(&'static str, f64, f64)>> {
    let vs = vigas_de(&vigas)?;
    let ms = muros_de(&muros)?;
    finitos(columnas.iter().flat_map(|c| [c.0, c.1]))?;
    let cs: Vec<ColumnaPredim> = columnas
        .iter()
        .map(|c| ColumnaPredim {
            punto: [c.0, c.1],
            desde: c.2,
            hasta: c.3,
            fc: 0.0,
        })
        .collect();
    let r = py.detach(|| pd::predimensionar_vigas(&vs, &cs, &ms, fy, tol));
    Ok(r.into_iter()
        .map(|x| match x {
            ResultadoViga::Hecho { apoyos: a, luz, h } => (apoyos(a), luz, h),
            ResultadoViga::SinApoyos => ("", 0.0, 0.0),
        })
        .collect())
}

/// Predimensionado de columnas por área de influencia. `columnas`: `(x, y, desde,
/// hasta, f'c)`; `losas`: `(piso, contorno, D, L, Lr, S, reducible)`; `pisos`:
/// cantidad de pisos; opciones `fy`, `cuantia`, `phi`, `reducir`, `kll` y `tol`
/// (columnas apiladas).
/// Devuelve por columna sus tramos de abajo hacia arriba.
#[pyfunction]
#[allow(clippy::too_many_arguments)]
#[pyo3(signature = (columnas, losas, pisos, *, fy, cuantia, phi, reducir, kll, tol))]
pub fn predimensionar_columnas(
    py: Python<'_>,
    columnas: Vec<(f64, f64, usize, usize, f64)>,
    losas: Vec<LosaCargadaPy>,
    pisos: usize,
    fy: f64,
    cuantia: f64,
    phi: f64,
    reducir: bool,
    kll: f64,
    tol: f64,
) -> PyResult<Vec<Vec<TramoPy>>> {
    finitos(columnas.iter().flat_map(|c| [c.0, c.1, c.4]))?;
    finitos([fy, cuantia, phi, kll])?;
    let cs: Vec<ColumnaPredim> = columnas
        .iter()
        .map(|c| ColumnaPredim {
            punto: [c.0, c.1],
            desde: c.2,
            hasta: c.3,
            fc: c.4,
        })
        .collect();
    let ls = losas
        .iter()
        .map(|l| {
            finitos([l.2, l.3, l.4, l.5])?;
            Ok(LosaCargada {
                grupo: l.0,
                contorno: contorno(&l.1)?,
                cargas: [l.2, l.3, l.4, l.5],
                reducible: l.6,
            })
        })
        .collect::<PyResult<Vec<_>>>()?;
    let op = OpcionesColumnas {
        fy,
        cuantia,
        phi,
        reducir,
        kll,
        tol,
    };
    let r = py
        .detach(|| pd::predimensionar_columnas(&cs, &ls, pisos, &op))
        .map_err(|e| error_a_python(py, e))?;
    Ok(r.into_iter()
        .map(|tramos| {
            tramos
                .into_iter()
                .map(|t| {
                    (
                        t.piso,
                        t.area_piso,
                        t.area,
                        t.cargas[0],
                        t.cargas[1],
                        t.cargas[2],
                        t.cargas[3],
                        t.l_reducida,
                        t.factor,
                        t.pu,
                        t.ag,
                    )
                })
                .collect()
        })
        .collect())
}

/// Factor `L / L0` de reducción de la sobrecarga (ASCE 7-16 §4.7.2).
#[pyfunction]
pub fn factor_reduccion_sobrecarga(kll: f64, area: f64, pisos: usize) -> f64 {
    pd::factor_reduccion_sobrecarga(kll, area, pisos)
}
