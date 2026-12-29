// SPDX-License-Identifier: GPL-3.0-or-later
//! Puente PyO3 del predimensionado y la reducción de la sobrecarga
//! (`nervi_core::predimensionado`, C8). Contrato de datos, versión
//! [`VERSION_CONTRATO_PREDIMENSIONADO`]: ver `docs/contrato-datos.md`
//! §Predimensionado. Lo usa `nervi.predimensionado`; no es API pública.
//!
//! Las entradas van como listas de tuplas (longitudes en m, módulos y
//! resistencias en MPa, cargas en kN/m²); las salidas, como listas de tuplas.

use nervi_core::predimensionado::{
    self as pd, Apoyos, Carga, ColumnaPredim, DistribuidaViga, LosaPredim, MotivoLosa, MuroPredim,
    OpcionesColumnas, ResultadoLosa, ResultadoViga, TipoLosa, VigaCargada, VigaPredim, COMPONENTES,
};
use numpy::ndarray::ArrayView1;
use numpy::{PyReadonlyArray1, PyReadonlyArray2};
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
            peso: 0.0,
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

/// Los [`COMPONENTES`] de `fila` desde la columna `desde`.
fn carga_de(fila: ArrayView1<'_, f64>, desde: usize) -> Carga {
    let mut q = [0.0; COMPONENTES];
    for (d, x) in q.iter_mut().zip(fila.iter().skip(desde)) {
        *d = *x;
    }
    q
}

fn indice_viga(v: i64, n: usize) -> PyResult<usize> {
    usize::try_from(v)
        .ok()
        .filter(|&i| i < n)
        .ok_or_else(|| PyValueError::new_err("índice de viga fuera de rango"))
}

/// Salida de las columnas: por columna sus tramos, lo que va a muros, lo que no
/// llega a ningún apoyo y las vigas sin apoyo.
type ColumnasSalida = (Vec<Vec<TramoPy>>, Vec<f64>, Vec<f64>, Vec<usize>);

/// Predimensionado de columnas con las cargas que les llegan por las vigas.
///
/// `columnas`: `(x, y, desde, hasta, f'c, peso por metro)`; `vigas`: `(piso, x1, y1,
/// x2, y2, peso por metro)`; `piezas_viga` (K) y `piezas` (K×(2 + 2C)): viga, `a`,
/// `b` y las [`COMPONENTES`] `C` de [`Carga`] por metro en `a` y en `b` (las
/// zonas tributarias y cargas en planta que da el reparto); `puntuales_viga` (P) y
/// `puntuales` (P×(1 + C)): viga, `s` y la carga; `muros`: `(piso, x1, y1, x2, y2)`;
/// `niveles`: cotas de los pisos de abajo hacia arriba (m); opciones `fy`,
/// `cuantia`, `phi`, `reducir`, `kll` y `tol`. Devuelve `(tramos, a_muros,
/// sin_apoyo, vigas_sin_apoyo)`.
#[pyfunction]
#[allow(clippy::too_many_arguments)]
#[pyo3(signature = (
    columnas, vigas, piezas_viga, piezas, puntuales_viga, puntuales, muros, niveles,
    *, fy, cuantia, phi, reducir, kll, tol
))]
pub fn predimensionar_columnas(
    py: Python<'_>,
    columnas: Vec<(f64, f64, usize, usize, f64, f64)>,
    vigas: Vec<(usize, f64, f64, f64, f64, f64)>,
    piezas_viga: PyReadonlyArray1<'_, i64>,
    piezas: PyReadonlyArray2<'_, f64>,
    puntuales_viga: PyReadonlyArray1<'_, i64>,
    puntuales: PyReadonlyArray2<'_, f64>,
    muros: Vec<MuroPy>,
    niveles: Vec<f64>,
    fy: f64,
    cuantia: f64,
    phi: f64,
    reducir: bool,
    kll: f64,
    tol: f64,
) -> PyResult<ColumnasSalida> {
    finitos(columnas.iter().flat_map(|c| [c.0, c.1, c.4, c.5]))?;
    finitos(vigas.iter().flat_map(|v| [v.1, v.2, v.3, v.4, v.5]))?;
    finitos([fy, cuantia, phi, kll, tol])?;
    finitos(niveles.iter().copied())?;
    let (piezas_viga, piezas) = (piezas_viga.as_array(), piezas.as_array());
    let (puntuales_viga, puntuales) = (puntuales_viga.as_array(), puntuales.as_array());
    if piezas.shape() != [piezas_viga.len(), 2 + 2 * COMPONENTES]
        || puntuales.shape() != [puntuales_viga.len(), 1 + COMPONENTES]
    {
        return Err(PyValueError::new_err(
            "las piezas o las fuerzas de las vigas no tienen la forma del contrato",
        ));
    }
    finitos(piezas.iter().copied())?;
    finitos(puntuales.iter().copied())?;
    let cs: Vec<ColumnaPredim> = columnas
        .iter()
        .map(|c| ColumnaPredim {
            punto: [c.0, c.1],
            desde: c.2,
            hasta: c.3,
            fc: c.4,
            peso: c.5,
        })
        .collect();
    let mut vs: Vec<VigaCargada> = vigas
        .iter()
        .map(|v| {
            let largo = (v.3 - v.1).hypot(v.4 - v.2);
            let mut peso = [0.0; COMPONENTES];
            peso[2] = v.5;
            VigaCargada {
                grupo: v.0,
                p1: [v.1, v.2],
                p2: [v.3, v.4],
                distribuidas: vec![DistribuidaViga {
                    a: 0.0,
                    b: largo,
                    q1: peso,
                    q2: peso,
                }],
                puntuales: Vec::new(),
            }
        })
        .collect();
    let n = vs.len();
    for (k, fila) in piezas.outer_iter().enumerate() {
        let i = indice_viga(piezas_viga[k], n)?;
        vs[i].distribuidas.push(DistribuidaViga {
            a: fila[0],
            b: fila[1],
            q1: carga_de(fila, 2),
            q2: carga_de(fila, 2 + COMPONENTES),
        });
    }
    for (k, fila) in puntuales.outer_iter().enumerate() {
        let i = indice_viga(puntuales_viga[k], n)?;
        vs[i].puntuales.push((fila[0], carga_de(fila, 1)));
    }
    let ms = muros_de(&muros)?;
    let op = OpcionesColumnas {
        fy,
        cuantia,
        phi,
        reducir,
        kll,
        tol,
    };
    let r = py
        .detach(|| pd::predimensionar_columnas(&cs, &vs, &ms, &niveles, &op))
        .map_err(|e| error_a_python(py, e))?;
    let tramos = r
        .tramos
        .into_iter()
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
        .collect();
    Ok((
        tramos,
        r.a_muros.to_vec(),
        r.sin_apoyo.to_vec(),
        r.vigas_sin_apoyo,
    ))
}

/// Factor `L / L0` de reducción de la sobrecarga (ASCE 7-16 §4.7.2).
#[pyfunction]
pub fn factor_reduccion_sobrecarga(kll: f64, area: f64, pisos: usize) -> f64 {
    pd::factor_reduccion_sobrecarga(kll, area, pisos)
}
