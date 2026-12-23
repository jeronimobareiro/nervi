// SPDX-License-Identifier: GPL-3.0-or-later
//! Puente PyO3 del reparto de las cargas de las losas a sus apoyos
//! (`nervi_core::losas`). Contrato de datos de las losas, versión
//! [`VERSION_CONTRATO_LOSAS`]: ver `docs/contrato-datos.md` §Reparto de losas. Lo
//! usa `nervi.fisico`; no es API pública.

use nervi_core::losas::cargas::{repartir_cargas, CargaPlanta, FormaCarga, MotivoCarga};
use nervi_core::losas::{repartir_con_huecos, ApoyoReparto, HuecoReparto, LosaReparto, Motivo};
use numpy::ndarray::{Array1, Array2, Array3};
use numpy::{IntoPyArray, PyReadonlyArray1, PyReadonlyArray2};
use pyo3::exceptions::PyValueError;
use pyo3::prelude::*;
use pyo3::types::PyDict;

use crate::verificar_forma;

/// Versión del contrato de datos del reparto de losas.
pub const VERSION_CONTRATO_LOSAS: u32 = 3;

fn motivo(m: Motivo) -> &'static str {
    match m {
        Motivo::NoConvexa => "no_convexa",
        Motivo::SinApoyos => "sin_apoyos",
        Motivo::BordeParcial => "borde_parcial",
        Motivo::FueraDelBorde => "fuera_del_borde",
    }
}

fn indice(nombre: &str, v: i64) -> PyResult<usize> {
    usize::try_from(v)
        .map_err(|_| PyValueError::new_err(format!("'{nombre}' tiene un índice negativo")))
}

/// Losas, apoyos y huecos de la planta, leídos de los arreglos del contrato.
type Planta = (Vec<LosaReparto>, Vec<ApoyoReparto>, Vec<HuecoReparto>);

#[allow(clippy::too_many_arguments)]
fn leer_planta(
    vertices: &PyReadonlyArray2<'_, f64>,
    inicio: &PyReadonlyArray1<'_, i64>,
    grupos_losas: &PyReadonlyArray1<'_, i64>,
    apoyos: &PyReadonlyArray2<'_, f64>,
    grupos_apoyos: &PyReadonlyArray1<'_, i64>,
    huecos: &PyReadonlyArray2<'_, f64>,
    inicio_huecos: &PyReadonlyArray1<'_, i64>,
    grupos_huecos: &PyReadonlyArray1<'_, i64>,
) -> PyResult<Planta> {
    let vertices = vertices.as_array();
    let inicio = inicio.as_array();
    let grupos_losas = grupos_losas.as_array();
    let apoyos = apoyos.as_array();
    let grupos_apoyos = grupos_apoyos.as_array();
    let huecos = huecos.as_array();
    let inicio_huecos = inicio_huecos.as_array();
    let grupos_huecos = grupos_huecos.as_array();
    let n_losas = grupos_losas.len();
    verificar_forma("vertices", vertices.shape(), &[vertices.nrows(), 2])?;
    verificar_forma("inicio", inicio.shape(), &[n_losas + 1])?;
    verificar_forma("apoyos", apoyos.shape(), &[grupos_apoyos.len(), 4])?;
    verificar_forma("huecos", huecos.shape(), &[huecos.nrows(), 2])?;
    verificar_forma(
        "inicio_huecos",
        inicio_huecos.shape(),
        &[grupos_huecos.len() + 1],
    )?;
    let mut losas = Vec::with_capacity(n_losas);
    for k in 0..n_losas {
        let (a, b) = (
            indice("inicio", inicio[k])?,
            indice("inicio", inicio[k + 1])?,
        );
        if a > b || b > vertices.nrows() {
            return Err(PyValueError::new_err("'inicio' no está en orden"));
        }
        losas.push(LosaReparto {
            grupo: indice("grupos_losas", grupos_losas[k])?,
            contorno: (a..b)
                .map(|i| [vertices[[i, 0]], vertices[[i, 1]]])
                .collect(),
        });
    }
    let mut lista_huecos = Vec::with_capacity(grupos_huecos.len());
    for k in 0..grupos_huecos.len() {
        let (a, b) = (
            indice("inicio_huecos", inicio_huecos[k])?,
            indice("inicio_huecos", inicio_huecos[k + 1])?,
        );
        if a > b || b > huecos.nrows() {
            return Err(PyValueError::new_err("'inicio_huecos' no está en orden"));
        }
        lista_huecos.push(HuecoReparto {
            grupo: indice("grupos_huecos", grupos_huecos[k])?,
            contorno: (a..b).map(|i| [huecos[[i, 0]], huecos[[i, 1]]]).collect(),
        });
    }
    let lista_apoyos = (0..apoyos.nrows())
        .map(|k| {
            Ok(ApoyoReparto {
                grupo: indice("grupos_apoyos", grupos_apoyos[k])?,
                p1: [apoyos[[k, 0]], apoyos[[k, 1]]],
                p2: [apoyos[[k, 2]], apoyos[[k, 3]]],
            })
        })
        .collect::<PyResult<Vec<_>>>()?;
    Ok((losas, lista_apoyos, lista_huecos))
}

/// Reparte las losas a sus apoyos.
///
/// Entradas: `vertices` (V×2) con los contornos seguidos y `inicio` (L+1) con
/// dónde empieza cada uno; `grupos_losas` (L); `apoyos` (M×4, `x1 y1 x2 y2`);
/// `grupos_apoyos` (M); `cargas` (L×C, carga de superficie de cada losa en cada
/// caso), `huecos` (H×2 con los contornos de los huecos seguidos), `inicio_huecos`
/// (N+1), `grupos_huecos` (N) y `tol`. Devuelve `piezas` (K×6: losa, apoyo, a, b, ancho_a, ancho_b),
/// `cargas` (K×C×2: carga lineal en a y en b de cada caso), `regiones` (lista de
/// `(losa, [apoyos], vértices R×2)`), `avisos` (lista de `(losa, lado o None,
/// motivo)`), `repartida` (L booleanos) y `area_huecos` (L, área del contorno de
/// cada losa dentro de los huecos de su piso).
#[pyfunction]
#[allow(clippy::too_many_arguments)]
pub fn repartir_losas<'py>(
    py: Python<'py>,
    version: u32,
    vertices: PyReadonlyArray2<'py, f64>,
    inicio: PyReadonlyArray1<'py, i64>,
    grupos_losas: PyReadonlyArray1<'py, i64>,
    apoyos: PyReadonlyArray2<'py, f64>,
    grupos_apoyos: PyReadonlyArray1<'py, i64>,
    cargas: PyReadonlyArray2<'py, f64>,
    huecos: PyReadonlyArray2<'py, f64>,
    inicio_huecos: PyReadonlyArray1<'py, i64>,
    grupos_huecos: PyReadonlyArray1<'py, i64>,
    tol: f64,
) -> PyResult<Bound<'py, PyDict>> {
    if version != VERSION_CONTRATO_LOSAS {
        return Err(PyValueError::new_err(format!(
            "contrato de datos de las losas v{version} no soportado (el motor espera \
             v{VERSION_CONTRATO_LOSAS})"
        )));
    }
    let (losas, lista_apoyos, lista_huecos) = leer_planta(
        &vertices,
        &inicio,
        &grupos_losas,
        &apoyos,
        &grupos_apoyos,
        &huecos,
        &inicio_huecos,
        &grupos_huecos,
    )?;
    let cargas = cargas.as_array();
    let n_casos = cargas.ncols();
    verificar_forma("cargas", cargas.shape(), &[losas.len(), n_casos])?;
    let r = py
        .detach(|| repartir_con_huecos(&losas, &lista_apoyos, &lista_huecos, tol))
        .map_err(|e| PyValueError::new_err(e.to_string()))?;

    let k = r.piezas.len();
    let mut piezas = Array2::<f64>::zeros((k, 6));
    let mut lineales = Array3::<f64>::zeros((k, n_casos, 2));
    for (i, p) in r.piezas.iter().enumerate() {
        for (j, v) in [
            p.losa as f64,
            p.apoyo as f64,
            p.a,
            p.b,
            p.ancho_a,
            p.ancho_b,
        ]
        .into_iter()
        .enumerate()
        {
            piezas[[i, j]] = v;
        }
        for c in 0..n_casos {
            let q = cargas[[p.losa, c]];
            lineales[[i, c, 0]] = q * p.ancho_a;
            lineales[[i, c, 1]] = q * p.ancho_b;
        }
    }
    let regiones: Vec<(usize, Vec<usize>, Bound<'py, numpy::PyArray2<f64>>)> = r
        .regiones
        .iter()
        .map(|g| {
            let mut a = Array2::<f64>::zeros((g.poligono.len(), 2));
            for (i, p) in g.poligono.iter().enumerate() {
                a[[i, 0]] = p[0];
                a[[i, 1]] = p[1];
            }
            (g.losa, g.apoyos.clone(), a.into_pyarray(py))
        })
        .collect();
    let avisos: Vec<(usize, Option<usize>, &str)> = r
        .avisos
        .iter()
        .map(|a| (a.losa, a.lado, motivo(a.motivo)))
        .collect();
    let out = PyDict::new(py);
    out.set_item("piezas", piezas.into_pyarray(py))?;
    out.set_item("cargas", lineales.into_pyarray(py))?;
    out.set_item("regiones", regiones)?;
    out.set_item("avisos", avisos)?;
    out.set_item("repartida", Array1::from(r.repartida).into_pyarray(py))?;
    out.set_item("area_huecos", Array1::from(r.area_huecos).into_pyarray(py))?;
    Ok(out)
}

fn motivo_carga(m: MotivoCarga) -> &'static str {
    match m {
        MotivoCarga::FueraDeLosas => "fuera_de_losas",
        MotivoCarga::LosaSinRepartir => "losa_sin_repartir",
    }
}

/// Reparte las cargas dibujadas en la planta (U19) a los apoyos de su piso.
///
/// Entradas: la planta como en [`repartir_losas`] (sin las cargas de las losas) y
/// las cargas: `tipos` (N: 0 puntual, 1 lineal, 2 zona), `puntos` (P×2 con los
/// puntos de cada carga seguidos: 1, 2 o el contorno), `inicio_puntos` (N+1),
/// `grupos_cargas` (N), `valores` (N×2: kN; kN/m en p1 y p2; kN/m²), `metros` (largo
/// en metros de la unidad de las coordenadas) y `tol`. Devuelve `piezas` (K×6:
/// carga, apoyo, a, b, q_a, q_b en kN/m), `puntuales` (Q×4: carga, apoyo, s, P en
/// kN), `sin_repartir` (N, kN que no llegan a ningún apoyo) y `avisos` (lista de
/// `(carga, motivo)`).
#[pyfunction]
#[allow(clippy::too_many_arguments)]
pub fn repartir_cargas_planta<'py>(
    py: Python<'py>,
    version: u32,
    vertices: PyReadonlyArray2<'py, f64>,
    inicio: PyReadonlyArray1<'py, i64>,
    grupos_losas: PyReadonlyArray1<'py, i64>,
    apoyos: PyReadonlyArray2<'py, f64>,
    grupos_apoyos: PyReadonlyArray1<'py, i64>,
    huecos: PyReadonlyArray2<'py, f64>,
    inicio_huecos: PyReadonlyArray1<'py, i64>,
    grupos_huecos: PyReadonlyArray1<'py, i64>,
    tipos: PyReadonlyArray1<'py, i64>,
    puntos: PyReadonlyArray2<'py, f64>,
    inicio_puntos: PyReadonlyArray1<'py, i64>,
    grupos_cargas: PyReadonlyArray1<'py, i64>,
    valores: PyReadonlyArray2<'py, f64>,
    metros: f64,
    tol: f64,
) -> PyResult<Bound<'py, PyDict>> {
    if version != VERSION_CONTRATO_LOSAS {
        return Err(PyValueError::new_err(format!(
            "contrato de datos de las losas v{version} no soportado (el motor espera \
             v{VERSION_CONTRATO_LOSAS})"
        )));
    }
    let (losas, lista_apoyos, lista_huecos) = leer_planta(
        &vertices,
        &inicio,
        &grupos_losas,
        &apoyos,
        &grupos_apoyos,
        &huecos,
        &inicio_huecos,
        &grupos_huecos,
    )?;
    let tipos = tipos.as_array();
    let puntos = puntos.as_array();
    let inicio_puntos = inicio_puntos.as_array();
    let grupos_cargas = grupos_cargas.as_array();
    let valores = valores.as_array();
    let n = tipos.len();
    verificar_forma("puntos", puntos.shape(), &[puntos.nrows(), 2])?;
    verificar_forma("inicio_puntos", inicio_puntos.shape(), &[n + 1])?;
    verificar_forma("grupos_cargas", grupos_cargas.shape(), &[n])?;
    verificar_forma("valores", valores.shape(), &[n, 2])?;
    let mut cargas = Vec::with_capacity(n);
    for k in 0..n {
        let (a, b) = (
            indice("inicio_puntos", inicio_puntos[k])?,
            indice("inicio_puntos", inicio_puntos[k + 1])?,
        );
        if a > b || b > puntos.nrows() {
            return Err(PyValueError::new_err("'inicio_puntos' no está en orden"));
        }
        let pts: Vec<[f64; 2]> = (a..b).map(|i| [puntos[[i, 0]], puntos[[i, 1]]]).collect();
        let forma = match (tipos[k], pts.as_slice()) {
            (0, [p]) => FormaCarga::Puntual(*p),
            (1, [p1, p2]) => FormaCarga::Lineal(*p1, *p2),
            (2, z) if z.len() >= 3 => FormaCarga::Zona(pts.clone()),
            _ => {
                return Err(PyValueError::new_err(format!(
                    "la carga {k} no tiene la cantidad de puntos de su tipo"
                )))
            }
        };
        cargas.push(CargaPlanta {
            grupo: indice("grupos_cargas", grupos_cargas[k])?,
            forma,
            valor: [valores[[k, 0]], valores[[k, 1]]],
        });
    }
    let r = py
        .detach(|| repartir_cargas(&losas, &lista_apoyos, &lista_huecos, &cargas, metros, tol))
        .map_err(|e| PyValueError::new_err(e.to_string()))?;
    let mut piezas = Array2::<f64>::zeros((r.piezas.len(), 6));
    for (i, p) in r.piezas.iter().enumerate() {
        for (j, v) in [p.carga as f64, p.apoyo as f64, p.a, p.b, p.q_a, p.q_b]
            .into_iter()
            .enumerate()
        {
            piezas[[i, j]] = v;
        }
    }
    let mut puntuales = Array2::<f64>::zeros((r.puntuales.len(), 4));
    for (i, p) in r.puntuales.iter().enumerate() {
        for (j, v) in [p.carga as f64, p.apoyo as f64, p.s, p.p]
            .into_iter()
            .enumerate()
        {
            puntuales[[i, j]] = v;
        }
    }
    let avisos: Vec<(usize, &str)> = r
        .avisos
        .iter()
        .map(|a| (a.carga, motivo_carga(a.motivo)))
        .collect();
    let out = PyDict::new(py);
    out.set_item("piezas", piezas.into_pyarray(py))?;
    out.set_item("puntuales", puntuales.into_pyarray(py))?;
    out.set_item(
        "sin_repartir",
        Array1::from(r.sin_repartir).into_pyarray(py),
    )?;
    out.set_item("avisos", avisos)?;
    Ok(out)
}
