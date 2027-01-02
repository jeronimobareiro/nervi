// SPDX-License-Identifier: GPL-3.0-or-later
//! Puente del análisis de segundo orden del pórtico espacial (C6): P-Δ por
//! combinación, carga crítica de pandeo e índice de estabilidad de los pisos. Contrato en
//! `docs/contrato-datos.md`.

use nervi_core::espacial::{
    analizar_3d, analizar_pandeo_3d, analizar_pdelta_3d, estabilidad_pisos, MatrizGeometrica, Piso,
    Seccion3d,
};
use nervi_core::ErrorNervi;
use numpy::ndarray::{Array1, Array2, Array3};
use numpy::{IntoPyArray, PyReadonlyArray1, PyReadonlyArray2};
use pyo3::exceptions::PyValueError;
use pyo3::prelude::*;
use pyo3::types::{PyDict, PyList};

use crate::{
    diagramas_a_python, envolvente_a_python, error_a_python, modelo_desde_dict, por_nudo,
    verificar_forma,
};

/// Versión del contrato de datos del análisis de segundo orden.
pub(crate) const VERSION_CONTRATO_SEGUNDO_ORDEN: u32 = 1;

fn verificar_version(version: u32) -> PyResult<()> {
    if version != VERSION_CONTRATO_SEGUNDO_ORDEN {
        return Err(PyValueError::new_err(format!(
            "versión de contrato de segundo orden {version} no soportada \
             (este motor usa la {VERSION_CONTRATO_SEGUNDO_ORDEN})"
        )));
    }
    Ok(())
}

/// Filas de factores (una por combinación, una columna por caso).
fn leer_factores(a: &PyReadonlyArray2<'_, f64>, n_casos: usize) -> PyResult<Vec<Vec<f64>>> {
    let a = a.as_array();
    if a.nrows() == 0 || a.ncols() != n_casos {
        return Err(PyValueError::new_err(format!(
            "'combinaciones' debe tener al menos una fila y {n_casos} columnas (una por caso), \
             tiene forma {:?}",
            a.shape()
        )));
    }
    if a.iter().any(|v| !v.is_finite()) {
        return Err(PyValueError::new_err(
            "'combinaciones' tiene factores que no son finitos",
        ));
    }
    Ok(a.rows().into_iter().map(|r| r.to_vec()).collect())
}

/// Análisis P-Δ de cada combinación. `modelo` es el diccionario de arreglos del
/// contrato 3D y `combinaciones (n_comb, n_casos)` sus factores. Devuelve
/// `desplazamientos`, `reacciones (n_comb, n_nudos, 6)`, `fuerzas_extremo
/// (n_comb, n_barras, 12)`, `diagramas` (uno por combinación), `iteraciones
/// (n_comb,)`, `condicion` y, si se pide, `envolvente`. `grupos` (opcional) son listas
/// de índices de combinaciones, como en `resolver_portico_3d`: agrega
/// `envolventes_grupo`, la envolvente de segundo orden de cada grupo.
#[pyfunction]
#[pyo3(signature = (
    version, modelo, combinaciones, n_estaciones = 11, envolvente = false, grupos = None
))]
pub(crate) fn pdelta_3d<'py>(
    py: Python<'py>,
    version: u32,
    modelo: &Bound<'py, PyDict>,
    combinaciones: PyReadonlyArray2<'py, f64>,
    n_estaciones: usize,
    envolvente: bool,
    grupos: Option<Vec<Vec<usize>>>,
) -> PyResult<Bound<'py, PyDict>> {
    verificar_version(version)?;
    let modelo = modelo_desde_dict(modelo)?;
    let factores = leer_factores(&combinaciones, modelo.casos.len())?;
    let (n, m, nc) = (modelo.nudos.len(), modelo.barras.len(), factores.len());
    let grupos = grupos.unwrap_or_default();
    if grupos
        .iter()
        .any(|g| g.is_empty() || g.iter().any(|&k| k >= nc))
    {
        return Err(PyValueError::new_err(
            "cada grupo de 'grupos' lleva índices de las combinaciones",
        ));
    }
    let (r, diagramas, envolventes, por_grupo) = py
        .detach(|| -> Result<_, ErrorNervi> {
            let r = analizar_pdelta_3d(&modelo, &factores)?;
            let diagramas: Vec<Vec<Vec<Seccion3d>>> = (0..nc)
                .map(|c| r.resultados.diagramas_caso(c, n_estaciones))
                .collect();
            // Cada combinación es un caso propio: factores de la identidad.
            let identidad: Vec<Vec<f64>> = (0..nc)
                .map(|c| (0..nc).map(|k| if k == c { 1.0 } else { 0.0 }).collect())
                .collect();
            let envolventes =
                envolvente.then(|| r.resultados.envolventes(&identidad, n_estaciones));
            let por_grupo: Vec<_> = grupos
                .iter()
                .filter_map(|g| r.resultados.envolventes_de(&identidad, g, n_estaciones))
                .collect();
            Ok((r, diagramas, envolventes, por_grupo))
        })
        .map_err(|e| error_a_python(py, e))?;

    let casos = &r.resultados.casos;
    let out = PyDict::new(py);
    let despl = Array3::from_shape_fn((nc, n, 6), |(c, k, d)| casos[c].desplazamientos[k][d]);
    let reac = Array3::from_shape_fn((nc, n, 6), |(c, k, d)| casos[c].reacciones[k][d]);
    let fext = Array3::from_shape_fn((nc, m, 12), |(c, k, d)| casos[c].fuerzas_extremo[k][d]);
    out.set_item("desplazamientos", despl.into_pyarray(py))?;
    out.set_item("reacciones", reac.into_pyarray(py))?;
    out.set_item("fuerzas_extremo", fext.into_pyarray(py))?;
    let lista = PyList::empty(py);
    for por_barra in &diagramas {
        lista.append(diagramas_a_python(py, por_barra)?)?;
    }
    out.set_item("diagramas", lista)?;
    // Axiles de la matriz geométrica de cada combinación: con ellos la
    // deformada (`deformada_3d`) recupera los GDL liberados igual que el análisis.
    let axiles = Array2::from_shape_fn((nc, m), |(c, k)| {
        casos[c].axiles_geometricos.get(k).copied().unwrap_or(0.0)
    });
    out.set_item("axiles_geometricos", axiles.into_pyarray(py))?;
    out.set_item("iteraciones", r.iteraciones)?;
    out.set_item("condicion", r.resultados.condicion)?;
    if let Some(env) = envolventes {
        out.set_item("envolvente", envolvente_a_python(py, &env)?)?;
    }
    if !por_grupo.is_empty() {
        let lista = PyList::empty(py);
        for env in &por_grupo {
            lista.append(envolvente_a_python(py, env)?)?;
        }
        out.set_item("envolventes_grupo", lista)?;
    }
    Ok(out)
}

/// Factores de carga crítica y formas de pandeo de una combinación de
/// referencia `factores (n_casos,)`. `matriz` 0 = P-Δ, 1 = consistente. Devuelve
/// `factores (k,)` de menor a mayor (`k ≤ n_modos`, solo los positivos), `modos
/// (k, n_nudos, 6)`, `axiles (n_barras,)` y `condicion`.
#[pyfunction]
pub(crate) fn pandeo_3d<'py>(
    py: Python<'py>,
    version: u32,
    modelo: &Bound<'py, PyDict>,
    factores: PyReadonlyArray1<'py, f64>,
    n_modos: usize,
    matriz: u8,
) -> PyResult<Bound<'py, PyDict>> {
    verificar_version(version)?;
    let modelo = modelo_desde_dict(modelo)?;
    let factores = factores.as_array().to_vec();
    if factores.len() != modelo.casos.len() || factores.iter().any(|v| !v.is_finite()) {
        return Err(PyValueError::new_err(format!(
            "'factores' debe tener {} valores finitos (uno por caso)",
            modelo.casos.len()
        )));
    }
    let matriz = match matriz {
        0 => MatrizGeometrica::PDelta,
        1 => MatrizGeometrica::Consistente,
        t => {
            return Err(PyValueError::new_err(format!(
                "matriz geométrica {t} desconocida (0 = P-Δ, 1 = consistente)"
            )))
        }
    };
    let r = py
        .detach(|| analizar_pandeo_3d(&modelo, &factores, n_modos, matriz))
        .map_err(|e| error_a_python(py, e))?;
    let out = PyDict::new(py);
    out.set_item(
        "modos",
        por_nudo(&r.modos, modelo.nudos.len()).into_pyarray(py),
    )?;
    out.set_item("factores", Array1::from(r.factores).into_pyarray(py))?;
    out.set_item("axiles", Array1::from(r.axiles).into_pyarray(py))?;
    out.set_item("condicion", r.condicion)?;
    Ok(out)
}

/// Índice de estabilidad de los pisos (`nervi_core::espacial::estabilidad_pisos`).
/// `combinaciones (n_comb + 2, n_casos)`: las dos últimas filas son las cargas
/// laterales en X y en Y. `maestros`, `cotas` y `alturas (n_pisos,)`, de abajo
/// hacia arriba. Devuelve `carga_vertical (n_comb, n_pisos)`, `flexibilidad
/// (n_pisos, 2)` e `indice (n_comb, n_pisos, 2)`.
#[pyfunction]
pub(crate) fn estabilidad_pisos_3d<'py>(
    py: Python<'py>,
    version: u32,
    modelo: &Bound<'py, PyDict>,
    combinaciones: PyReadonlyArray2<'py, f64>,
    maestros: PyReadonlyArray1<'py, i64>,
    cotas: PyReadonlyArray1<'py, f64>,
    alturas: PyReadonlyArray1<'py, f64>,
) -> PyResult<Bound<'py, PyDict>> {
    verificar_version(version)?;
    let modelo = modelo_desde_dict(modelo)?;
    let mut factores = leer_factores(&combinaciones, modelo.casos.len())?;
    let (Some(ly), Some(lx)) = (factores.pop(), factores.pop()) else {
        return Err(PyValueError::new_err(
            "'combinaciones' debe terminar con las filas de carga lateral en X y en Y",
        ));
    };
    let (maestros, cotas, alturas) = (maestros.as_array(), cotas.as_array(), alturas.as_array());
    let np = maestros.len();
    verificar_forma("cotas", cotas.shape(), &[np])?;
    verificar_forma("alturas", alturas.shape(), &[np])?;
    let pisos = (0..np)
        .map(|k| {
            let maestro = usize::try_from(maestros[k])
                .ok()
                .filter(|&m| m < modelo.nudos.len())
                .ok_or_else(|| {
                    PyValueError::new_err(format!("maestro {} inválido", maestros[k]))
                })?;
            if !(cotas[k].is_finite() && alturas[k].is_finite() && alturas[k] > 0.0) {
                return Err(PyValueError::new_err(
                    "las cotas y las alturas de piso deben ser finitas, y las alturas positivas",
                ));
            }
            Ok(Piso {
                maestro,
                z: cotas[k],
                altura: alturas[k],
            })
        })
        .collect::<PyResult<Vec<_>>>()?;
    let r = py
        .detach(|| -> Result<_, ErrorNervi> {
            let res = analizar_3d(&modelo)?;
            estabilidad_pisos(&modelo, &res, &factores, &[lx, ly], &pisos)
        })
        .map_err(|e| error_a_python(py, e))?;
    let nc = factores.len();
    let out = PyDict::new(py);
    out.set_item(
        "carga_vertical",
        Array2::from_shape_fn((nc, np), |(c, k)| r.carga_vertical[c][k]).into_pyarray(py),
    )?;
    out.set_item(
        "flexibilidad",
        Array2::from_shape_fn((np, 2), |(k, d)| r.flexibilidad[k][d]).into_pyarray(py),
    )?;
    out.set_item(
        "indice",
        Array3::from_shape_fn((nc, np, 2), |(c, k, d)| r.indice[c][k][d]).into_pyarray(py),
    )?;
    Ok(out)
}

/// Envolvente de las `barras (k,)` con los casos `laterales (n_casos,)` (0 o 1)
/// multiplicados, en cada combinación y barra, por `amplificacion (n_comb, k)`
/// (`Resultados3d::envolventes_amplificadas`). Devuelve las columnas de la
/// `envolvente` del contrato 3D, con `barra` como posición en `barras`. Con
/// `sismo` y `factores_sismo` (los del contrato 3D) el sismo se suma a cada
/// combinación y, como es una carga lateral, también se amplifica.
#[pyfunction]
#[pyo3(signature = (
    version, modelo, combinaciones, laterales, barras, amplificacion, n_estaciones = 11,
    sismo = None, factores_sismo = None
))]
#[allow(clippy::too_many_arguments)]
pub(crate) fn envolvente_amplificada_3d<'py>(
    py: Python<'py>,
    version: u32,
    modelo: &Bound<'py, PyDict>,
    combinaciones: PyReadonlyArray2<'py, f64>,
    laterales: PyReadonlyArray1<'py, bool>,
    barras: PyReadonlyArray1<'py, i64>,
    amplificacion: PyReadonlyArray2<'py, f64>,
    n_estaciones: usize,
    sismo: Option<Bound<'py, PyDict>>,
    factores_sismo: Option<PyReadonlyArray1<'py, f64>>,
) -> PyResult<Bound<'py, PyDict>> {
    verificar_version(version)?;
    let modelo = modelo_desde_dict(modelo)?;
    let nc = modelo.casos.len();
    let factores = leer_factores(&combinaciones, nc)?;
    let sismo =
        crate::sismo::sismo_con_factores(py, &modelo, sismo, factores_sismo, factores.len())?;
    verificar_forma("laterales", laterales.as_array().shape(), &[nc])?;
    let laterales = laterales.as_array().to_vec();
    let barras = barras
        .as_array()
        .iter()
        .map(|&b| {
            usize::try_from(b)
                .ok()
                .filter(|&b| b < modelo.barras.len())
                .ok_or_else(|| PyValueError::new_err(format!("barra {b} inválida")))
        })
        .collect::<PyResult<Vec<_>>>()?;
    let amplificacion = amplificacion.as_array();
    verificar_forma(
        "amplificacion",
        amplificacion.shape(),
        &[factores.len(), barras.len()],
    )?;
    if amplificacion.iter().any(|v| !v.is_finite()) {
        return Err(PyValueError::new_err(
            "'amplificacion' tiene valores que no son finitos",
        ));
    }
    let amplificacion: Vec<Vec<f64>> = amplificacion
        .rows()
        .into_iter()
        .map(|f| f.to_vec())
        .collect();
    let env = py
        .detach(|| -> Result<_, ErrorNervi> {
            let res = analizar_3d(&modelo)?;
            match &sismo {
                None => Ok(res.envolventes_amplificadas(
                    &factores,
                    &laterales,
                    &barras,
                    &amplificacion,
                    n_estaciones,
                )),
                Some((s, f)) => res.envolventes_amplificadas_sismo(
                    &factores,
                    &laterales,
                    (f, s),
                    &barras,
                    &amplificacion,
                    n_estaciones,
                ),
            }
        })
        .map_err(|e| error_a_python(py, e))?;
    envolvente_a_python(py, &env)
}
