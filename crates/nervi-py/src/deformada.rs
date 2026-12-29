// SPDX-License-Identifier: GPL-3.0-or-later
//! Puente de la deformada muestreada a lo largo de las barras del pórtico
//! espacial (Idea 13, ventana de deformada). Contrato en `docs/contrato-datos.md`
//! §Deformada 3D.

use nervi_core::espacial::deformada_3d as deformada_motor;
use numpy::ndarray::{Array1, Array2};
use numpy::{IntoPyArray, PyReadonlyArray1, PyReadonlyArray2};
use pyo3::exceptions::PyValueError;
use pyo3::prelude::*;
use pyo3::types::PyDict;

use crate::{error_a_python, modelo_desde_dict, verificar_forma, VERSION_CONTRATO_3D};

/// Deformada de todo el modelo (dict de `Modelo3D.arreglos()`) con los
/// desplazamientos de nudos `desplazamientos (n_nudos, 6)` en globales, las
/// cargas en el tramo de los casos por `factores (n_casos,)` (todos en cero
/// para un modo) y, en un análisis P-Δ, los `axiles (n_barras,)` de la matriz
/// geométrica. Devuelve `barra (P,)`, `x (P,)`, `posicion`, `desplazamiento` y
/// `giro (P, 3)` en globales, `valores (P, 6)` (`|U|, Ux, Uy, Uz, θz, deriva`),
/// `deriva (n_barras,)` (`NaN` si la barra no es columna) y `extremos (6, 2)`
/// (punto y valor del mayor valor absoluto de cada variable; `-1` y `NaN` si no
/// tiene), con `P = n_barras · (n_tramos + 1)`.
#[pyfunction]
#[pyo3(signature = (version, modelo, desplazamientos, factores, n_tramos = 12, axiles = None))]
pub(crate) fn deformada_3d<'py>(
    py: Python<'py>,
    version: u32,
    modelo: &Bound<'py, PyDict>,
    desplazamientos: PyReadonlyArray2<'py, f64>,
    factores: PyReadonlyArray1<'py, f64>,
    n_tramos: usize,
    axiles: Option<PyReadonlyArray1<'py, f64>>,
) -> PyResult<Bound<'py, PyDict>> {
    if version != VERSION_CONTRATO_3D {
        return Err(PyValueError::new_err(format!(
            "versión de contrato 3D {version} no soportada (este motor usa la {VERSION_CONTRATO_3D})"
        )));
    }
    let modelo = modelo_desde_dict(modelo)?;
    let n = modelo.nudos.len();
    let u = desplazamientos.as_array();
    verificar_forma("desplazamientos", u.shape(), &[n, 6])?;
    let u: Vec<[f64; 6]> = (0..n).map(|k| std::array::from_fn(|d| u[[k, d]])).collect();
    let factores = factores.as_array().to_vec();
    let axiles = axiles.map(|a| a.as_array().to_vec());
    let d = py
        .detach(|| deformada_motor(&modelo, &u, &factores, axiles.as_deref(), n_tramos))
        .map_err(|e| error_a_python(py, e))?;

    let p = d.barra.len();
    let tres = |v: &[[f64; 3]]| Array2::from_shape_fn((p, 3), |(i, k)| v[i][k]);
    let mut extremos = Array2::<f64>::from_elem((6, 2), f64::NAN);
    for (var, e) in d.extremos.iter().enumerate() {
        extremos[[var, 0]] = -1.0;
        if let Some((punto, valor)) = e {
            extremos[[var, 0]] = f64::from(
                u32::try_from(*punto)
                    .map_err(|_| PyValueError::new_err("la deformada tiene demasiados puntos"))?,
            );
            extremos[[var, 1]] = *valor;
        }
    }
    let barra: Vec<i64> = d
        .barra
        .iter()
        .map(|&b| i64::try_from(b))
        .collect::<Result<_, _>>()
        .map_err(|_| PyValueError::new_err("índice de barra fuera de rango"))?;
    let out = PyDict::new(py);
    out.set_item("n_tramos", d.n_tramos)?;
    out.set_item("barra", Array1::from(barra).into_pyarray(py))?;
    out.set_item("x", Array1::from(d.x.clone()).into_pyarray(py))?;
    out.set_item("posicion", tres(&d.posicion).into_pyarray(py))?;
    out.set_item("desplazamiento", tres(&d.desplazamiento).into_pyarray(py))?;
    out.set_item("giro", tres(&d.giro).into_pyarray(py))?;
    out.set_item(
        "valores",
        Array2::from_shape_fn((p, 6), |(i, k)| d.valores[i][k]).into_pyarray(py),
    )?;
    out.set_item("deriva", Array1::from(d.deriva.clone()).into_pyarray(py))?;
    out.set_item("extremos", extremos.into_pyarray(py))?;
    Ok(out)
}
