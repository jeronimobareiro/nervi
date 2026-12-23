// SPDX-License-Identifier: GPL-3.0-or-later
//! Puente PyO3 de los extremos sobre las combinaciones
//! (`nervi_core::espacial::resumen`). Lo usan `nervi.idealizacion` y
//! `nervi.modelo3d`; no es API pública. Ver `docs/contrato-datos.md` §Extremos sobre
//! las combinaciones.

use nervi_core::espacial::resumen::{
    extremos_por_valor as extremos_nucleo, resumir_elementos, Diagrama, Extremos,
};
use numpy::ndarray::Array2;
use numpy::{IntoPyArray, PyReadonlyArray1, PyReadonlyArray2};
use pyo3::exceptions::PyValueError;
use pyo3::prelude::*;
use pyo3::types::PyDict;

use crate::{error_a_python, indice_i64};

const NOMBRES: [&str; 6] = ["N", "Vy", "Vz", "T", "My", "Mz"];

fn extremos_a_python<'py>(
    py: Python<'py>,
    dic: &Bound<'py, PyDict>,
    nombre: &str,
    valores: impl Iterator<Item = Extremos> + Clone,
) -> PyResult<()> {
    let columna =
        |f: fn(&Extremos) -> f64| -> Vec<f64> { valores.clone().map(|e| f(&e)).collect() };
    let indices = |f: fn(&Extremos) -> usize| -> PyResult<Vec<i64>> {
        valores.clone().map(|e| indice_i64(f(&e))).collect()
    };
    dic.set_item(format!("{nombre}_max"), columna(|e| e.max).into_pyarray(py))?;
    dic.set_item(format!("{nombre}_min"), columna(|e| e.min).into_pyarray(py))?;
    dic.set_item(
        format!("{nombre}_max_comb"),
        indices(|e| e.comb_max)?.into_pyarray(py),
    )?;
    dic.set_item(
        format!("{nombre}_min_comb"),
        indices(|e| e.comb_min)?.into_pyarray(py),
    )
}

/// Esfuerzos de cada elemento físico sobre sus barras y sobre los `diagramas` (los
/// diccionarios de `resolver_portico_3d`, uno por combinación). `elemento (n_barras,)`
/// es la posición del elemento de cada barra (-1: no interesa) y `origen (n_barras,)`
/// la abscisa de su eje donde empieza la barra. Devuelve `estaciones (n,)` y, por cada
/// esfuerzo `E`, `E_i_*`, `E_j_*` (extremos del eje) y `E_*`, con `*` = `max`, `min`,
/// `max_comb` y `min_comb`; y `V_max` y `V_max_comb` del cortante resultante.
#[pyfunction]
pub fn resumir_elementos_3d<'py>(
    py: Python<'py>,
    diagramas: Vec<Bound<'py, PyDict>>,
    elemento: PyReadonlyArray1<'py, i64>,
    origen: PyReadonlyArray1<'py, f64>,
    n: usize,
) -> PyResult<Bound<'py, PyDict>> {
    let columna = |d: &Bound<'py, PyDict>, k: &str| -> PyResult<PyReadonlyArray1<'py, f64>> {
        d.get_item(k)?
            .ok_or_else(|| PyValueError::new_err(format!("falta '{k}' en los diagramas")))?
            .extract()
    };
    let mut leidos = Vec::with_capacity(diagramas.len());
    for d in &diagramas {
        let barra: PyReadonlyArray1<'py, i64> = d
            .get_item("barra")?
            .ok_or_else(|| PyValueError::new_err("falta 'barra' en los diagramas"))?
            .extract()?;
        let esfuerzos = NOMBRES
            .iter()
            .map(|k| columna(d, k))
            .collect::<PyResult<Vec<_>>>()?;
        leidos.push((barra, columna(d, "x")?, esfuerzos));
    }
    let mut vistas = Vec::with_capacity(leidos.len());
    for (barra, x, esfuerzos) in &leidos {
        let mut columnas: [&[f64]; 6] = [&[]; 6];
        for (destino, e) in columnas.iter_mut().zip(esfuerzos) {
            *destino = e.as_slice()?;
        }
        vistas.push(Diagrama {
            barra: barra.as_slice()?,
            x: x.as_slice()?,
            esfuerzos: columnas,
        });
    }
    let elemento: Vec<Option<usize>> = elemento
        .as_slice()?
        .iter()
        .map(|&e| usize::try_from(e).ok())
        .collect();
    let origen = origen.as_slice()?;
    let r = py
        .detach(|| resumir_elementos(&vistas, &elemento, origen, n))
        .map_err(|e| error_a_python(py, e))?;

    let dic = PyDict::new(py);
    let estaciones = r
        .iter()
        .map(|e| indice_i64(e.estaciones))
        .collect::<PyResult<Vec<_>>>()?;
    dic.set_item("estaciones", estaciones.into_pyarray(py))?;
    for (i, nombre) in NOMBRES.iter().enumerate() {
        extremos_a_python(
            py,
            &dic,
            &format!("{nombre}_i"),
            r.iter().map(|e| e.inicio[i]),
        )?;
        extremos_a_python(py, &dic, &format!("{nombre}_j"), r.iter().map(|e| e.fin[i]))?;
        extremos_a_python(py, &dic, nombre, r.iter().map(|e| e.eje[i]))?;
    }
    let v: Vec<f64> = r.iter().map(|e| e.cortante.max).collect();
    let comb = r
        .iter()
        .map(|e| indice_i64(e.cortante.comb_max))
        .collect::<PyResult<Vec<_>>>()?;
    dic.set_item("V_max", v.into_pyarray(py))?;
    dic.set_item("V_max_comb", comb.into_pyarray(py))?;
    Ok(dic)
}

/// Máximo y mínimo de cada valor sobre las combinaciones: `valores` lleva un arreglo
/// `(filas, columnas)` por combinación, todos con la misma forma. Devuelve `max`,
/// `min`, `max_comb` y `min_comb`, con esa forma.
#[pyfunction]
pub fn extremos_por_valor<'py>(
    py: Python<'py>,
    valores: Vec<PyReadonlyArray2<'py, f64>>,
) -> PyResult<Bound<'py, PyDict>> {
    let forma = valores.first().map_or((0, 0), |v| v.as_array().dim());
    if valores.iter().any(|v| v.as_array().dim() != forma) {
        return Err(PyValueError::new_err(
            "los valores de las combinaciones tienen formas distintas",
        ));
    }
    let filas = valores
        .iter()
        .map(|v| v.as_slice())
        .collect::<Result<Vec<_>, _>>()?;
    let r = extremos_nucleo(&filas).map_err(|e| error_a_python(py, e))?;
    let columna = |v: Vec<f64>| Array2::from_shape_vec(forma, v);
    let indices = |f: fn(&Extremos) -> usize| -> PyResult<Vec<i64>> {
        r.iter().map(|e| indice_i64(f(e))).collect()
    };
    let mal = |e: numpy::ndarray::ShapeError| PyValueError::new_err(e.to_string());
    let dic = PyDict::new(py);
    let max = columna(r.iter().map(|e| e.max).collect()).map_err(mal)?;
    let min = columna(r.iter().map(|e| e.min).collect()).map_err(mal)?;
    dic.set_item("max", max.into_pyarray(py))?;
    dic.set_item("min", min.into_pyarray(py))?;
    let cmax = Array2::from_shape_vec(forma, indices(|e| e.comb_max)?).map_err(mal)?;
    let cmin = Array2::from_shape_vec(forma, indices(|e| e.comb_min)?).map_err(mal)?;
    dic.set_item("max_comb", cmax.into_pyarray(py))?;
    dic.set_item("min_comb", cmin.into_pyarray(py))?;
    Ok(dic)
}
