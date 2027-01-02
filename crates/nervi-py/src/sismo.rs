// SPDX-License-Identifier: GPL-3.0-or-later
//! Puente del espectro de respuesta y del sismo normativo del pórtico espacial
//! (Fase 2b y C11): espectro por puntos o de ASCE 7-16, respuesta por dirección,
//! coeficiente sísmico, escalado del cortante basal y sismo combinado entre
//! direcciones. Contrato de dinámica, versión 3 (`docs/contrato-datos.md`).

use nervi_core::espacial::{
    analizar_espectro_3d, coeficiente_sismico_asce7_16, escalado_asce7_16, CoeficienteSismico,
    CombinacionDireccional, CombinacionModal, ComponenteSismo, Espectro, EspectroAsce7_16,
    EspectroDiseno, MetodoModal, Modelo3d, ResultadosEspectro3d, ResultadosModal3d, Sismo3d,
};
use numpy::ndarray::{Array1, Array2};
use numpy::{IntoPyArray, PyReadonlyArray1, PyReadonlyArray2, PyReadonlyArray3};
use pyo3::exceptions::PyValueError;
use pyo3::prelude::*;
use pyo3::types::PyDict;

use crate::{
    diagramas_a_python, error_a_python, filas3, modelo_desde_dict, verificar_forma,
    verificar_version_dinamica,
};

/// Espectro de diseño que llega de Python: por puntos o el de una norma.
pub(crate) enum EspectroPy {
    Puntos(Espectro),
    Asce7_16(EspectroAsce7_16),
}

impl EspectroDiseno for EspectroPy {
    fn sa(&self, t: f64) -> f64 {
        match self {
            EspectroPy::Puntos(e) => e.sa(t),
            EspectroPy::Asce7_16(e) => EspectroDiseno::sa(e, t),
        }
    }
}

fn item<'py>(d: &Bound<'py, PyDict>, k: &str, que: &str) -> PyResult<Bound<'py, PyAny>> {
    d.get_item(k)?
        .ok_or_else(|| PyValueError::new_err(format!("falta '{k}' en {que}")))
}

fn asce7_16_desde_dict(py: Python<'_>, d: &Bound<'_, PyDict>) -> PyResult<EspectroAsce7_16> {
    let v = |k: &str| -> PyResult<f64> { item(d, k, "el espectro de ASCE 7-16")?.extract() };
    EspectroAsce7_16::new(
        v("SDS")?,
        v("SD1")?,
        v("TL")?,
        v("R")?,
        v("Cd")?,
        v("Ie")?,
        v("g")?,
    )
    .map_err(|e| error_a_python(py, e))
}

/// `{"tipo": "puntos", "periodos", "aceleraciones"}` o `{"tipo": "ASCE 7-16",
/// "SDS", "SD1", "TL", "R", "Cd", "Ie", "g"}`.
pub(crate) fn espectro_desde_dict(py: Python<'_>, d: &Bound<'_, PyDict>) -> PyResult<EspectroPy> {
    let tipo: String = item(d, "tipo", "el espectro")?.extract()?;
    match tipo.as_str() {
        "puntos" => {
            let p: PyReadonlyArray1<'_, f64> = item(d, "periodos", "el espectro")?.extract()?;
            let a: PyReadonlyArray1<'_, f64> =
                item(d, "aceleraciones", "el espectro")?.extract()?;
            Espectro::new(p.as_array().to_vec(), a.as_array().to_vec())
                .map(EspectroPy::Puntos)
                .map_err(|e| error_a_python(py, e))
        }
        "ASCE 7-16" => asce7_16_desde_dict(py, d).map(EspectroPy::Asce7_16),
        t => Err(PyValueError::new_err(format!(
            "espectro {t:?} desconocido ('puntos' o 'ASCE 7-16')"
        ))),
    }
}

/// Modos ya calculados (`omegas (n_modos,)`, `modos` e `inercias (n_modos,
/// n_nudos, 6)`) como resultados modales para el espectro.
pub(crate) fn modal_desde_arreglos(
    omegas: &PyReadonlyArray1<'_, f64>,
    modos: &PyReadonlyArray3<'_, f64>,
    inercias: &PyReadonlyArray3<'_, f64>,
    n: usize,
) -> PyResult<ResultadosModal3d> {
    let omegas = omegas.as_array();
    let modos = modos.as_array();
    let inercias = inercias.as_array();
    let nm = omegas.len();
    verificar_forma("modos", modos.shape(), &[nm, n, 6])?;
    verificar_forma("inercias", inercias.shape(), &[nm, n, 6])?;
    let leer = |a: &numpy::ndarray::ArrayView3<'_, f64>| -> Vec<Vec<[f64; 6]>> {
        (0..nm)
            .map(|k| {
                (0..n)
                    .map(|i| std::array::from_fn(|d| a[[k, i, d]]))
                    .collect()
            })
            .collect()
    };
    Ok(ResultadosModal3d {
        omegas: omegas.to_vec(),
        periodos: omegas
            .iter()
            .map(|w| 2.0 * std::f64::consts::PI / w)
            .collect(),
        frecuencias: omegas
            .iter()
            .map(|w| w / (2.0 * std::f64::consts::PI))
            .collect(),
        modos: leer(&modos),
        inercias: leer(&inercias),
        factores_participacion: Vec::new(),
        masas_efectivas: Vec::new(),
        masa_total: [0.0; 3],
        gdl_sin_rigidez: Vec::new(),
        n_gdl_masa: 0,
        metodo: MetodoModal::Automatico,
        diafragmas: Vec::new(),
        // El espectro no la usa: los modos vienen ya calculados.
        condicion: f64::NAN,
    })
}

fn combinacion_modal(c: u8) -> PyResult<CombinacionModal> {
    match c {
        0 => Ok(CombinacionModal::Srss),
        1 => Ok(CombinacionModal::Cqc),
        t => Err(PyValueError::new_err(format!(
            "combinación {t} desconocida (0 = SRSS, 1 = CQC)"
        ))),
    }
}

/// Cortante basal combinado en la dirección de la excitación: la proyección
/// del cortante de cada modo sobre la dirección unitaria, combinada entre modos.
fn cortante_en_direccion(r: &ResultadosEspectro3d, direccion: [f64; 3]) -> f64 {
    let norma = direccion.iter().map(|v| v * v).sum::<f64>().sqrt();
    let proy: Vec<f64> = r
        .cortante_basal_modal
        .iter()
        .map(|v| (0..3).map(|d| v[d] * direccion[d]).sum::<f64>() / norma)
        .collect();
    r.combinar(&proy)
}

/// Respuesta por espectro en una dirección (contrato de dinámica, versión 3).
///
/// Toma los modos de `resolver_modal_3d` (`omegas (n_modos,)`, `modos` e
/// `inercias (n_modos, n_nudos, 6)`) y el `espectro` (diccionario, ver
/// `espectro_desde_dict`). `combinacion` 0 = SRSS, 1 = CQC. Devuelve las
/// magnitudes combinadas (valores absolutos) `desplazamientos, reacciones
/// (n_nudos, 6)`, `fuerzas_extremo (n_barras, 12)`, `cortante_basal (3,)`,
/// `cortante_basal_direccion` (el de la dirección de la excitación),
/// `diagramas` (como un caso de `resolver_portico_3d`, en estaciones
/// equidistantes), y por modo `aceleraciones`, `factores`,
/// `cortante_basal_modal (n_modos, 3)` y `correlacion (n_modos, n_modos)`.
#[pyfunction]
#[pyo3(signature = (
    version, modelo, omegas, modos, inercias, espectro, direccion, amortiguamiento,
    combinacion, n_estaciones = 11
))]
#[allow(clippy::too_many_arguments)]
pub(crate) fn espectro_3d<'py>(
    py: Python<'py>,
    version: u32,
    modelo: &Bound<'py, PyDict>,
    omegas: PyReadonlyArray1<'py, f64>,
    modos: PyReadonlyArray3<'py, f64>,
    inercias: PyReadonlyArray3<'py, f64>,
    espectro: &Bound<'py, PyDict>,
    direccion: PyReadonlyArray1<'py, f64>,
    amortiguamiento: f64,
    combinacion: u8,
    n_estaciones: usize,
) -> PyResult<Bound<'py, PyDict>> {
    verificar_version_dinamica(version)?;
    let modelo = modelo_desde_dict(modelo)?;
    let (n, m) = (modelo.nudos.len(), modelo.barras.len());
    let modal = modal_desde_arreglos(&omegas, &modos, &inercias, n)?;
    let direccion = direccion.as_array();
    verificar_forma("direccion", direccion.shape(), &[3])?;
    let espectro = espectro_desde_dict(py, espectro)?;
    let combinacion = combinacion_modal(combinacion)?;
    let dir = [direccion[0], direccion[1], direccion[2]];
    let r = py
        .detach(|| {
            analizar_espectro_3d(
                &modelo,
                &modal,
                &espectro,
                dir,
                amortiguamiento,
                combinacion,
            )
        })
        .map_err(|e| error_a_python(py, e))?;
    let nm = modal.omegas.len();
    let out = PyDict::new(py);
    out.set_item(
        "desplazamientos",
        Array2::from_shape_fn((n, 6), |(i, d)| r.desplazamientos[i][d]).into_pyarray(py),
    )?;
    out.set_item(
        "reacciones",
        Array2::from_shape_fn((n, 6), |(i, d)| r.reacciones[i][d]).into_pyarray(py),
    )?;
    out.set_item(
        "fuerzas_extremo",
        Array2::from_shape_fn((m, 12), |(i, d)| r.fuerzas_extremo[i][d]).into_pyarray(py),
    )?;
    out.set_item(
        "cortante_basal",
        Array1::from(r.cortante_basal.to_vec()).into_pyarray(py),
    )?;
    out.set_item("cortante_basal_direccion", cortante_en_direccion(&r, dir))?;
    out.set_item(
        "cortante_basal_modal",
        filas3(&r.cortante_basal_modal).into_pyarray(py),
    )?;
    out.set_item(
        "aceleraciones",
        Array1::from(r.aceleraciones.clone()).into_pyarray(py),
    )?;
    out.set_item(
        "factores",
        Array1::from(r.factores.clone()).into_pyarray(py),
    )?;
    out.set_item(
        "correlacion",
        Array2::from_shape_fn((nm, nm), |(i, j)| r.correlacion[i][j]).into_pyarray(py),
    )?;
    let diagramas: Vec<_> = (0..m).map(|k| r.diagrama(k, n_estaciones)).collect();
    out.set_item("diagramas", diagramas_a_python(py, &diagramas)?)?;
    Ok(out)
}

/// El sismo de las combinaciones: `sismo` (el diccionario de [`sismo_desde_dict`]) y
/// `factores_sismo (n_combinaciones,)`, opcionales y juntos.
pub(crate) fn sismo_con_factores(
    py: Python<'_>,
    modelo: &Modelo3d,
    sismo: Option<Bound<'_, PyDict>>,
    factores_sismo: Option<PyReadonlyArray1<'_, f64>>,
    n_combinaciones: usize,
) -> PyResult<Option<(Sismo3d, Vec<f64>)>> {
    match (sismo, factores_sismo) {
        (None, None) => Ok(None),
        (Some(d), Some(f)) => {
            let f = f.as_array().to_vec();
            if f.len() != n_combinaciones {
                return Err(PyValueError::new_err(format!(
                    "'factores_sismo' debe tener un factor por combinación ({n_combinaciones}), \
                     tiene {}",
                    f.len()
                )));
            }
            if f.iter().any(|v| !v.is_finite()) {
                return Err(PyValueError::new_err(
                    "'factores_sismo' tiene valores que no son finitos",
                ));
            }
            Ok(Some((sismo_desde_dict(py, modelo, &d)?, f)))
        }
        _ => Err(PyValueError::new_err(
            "'sismo' y 'factores_sismo' se dan juntos",
        )),
    }
}

/// Arma el sismo de diseño de un diccionario: `omegas`, `modos`, `inercias`
/// (los modos del modelo), `espectro`, `direcciones (k, 3)`,
/// `factores_fuerzas (k,)`, `factores_desplazamientos (k,)`,
/// `amortiguamiento`, `combinacion` (0 = SRSS, 1 = CQC) y `regla` (0 = SRSS
/// de direcciones, 1 = porcentaje) con su `porcentaje`.
pub(crate) fn sismo_desde_dict(
    py: Python<'_>,
    modelo: &Modelo3d,
    d: &Bound<'_, PyDict>,
) -> PyResult<Sismo3d> {
    let que = "el sismo";
    let modal = modal_desde_arreglos(
        &item(d, "omegas", que)?.extract()?,
        &item(d, "modos", que)?.extract()?,
        &item(d, "inercias", que)?.extract()?,
        modelo.nudos.len(),
    )?;
    let espectro = espectro_desde_dict(py, item(d, "espectro", que)?.cast::<PyDict>()?)?;
    let direcciones: PyReadonlyArray2<'_, f64> = item(d, "direcciones", que)?.extract()?;
    let direcciones = direcciones.as_array();
    let k = direcciones.nrows();
    verificar_forma("direcciones", direcciones.shape(), &[k, 3])?;
    let ff: PyReadonlyArray1<'_, f64> = item(d, "factores_fuerzas", que)?.extract()?;
    let fd: PyReadonlyArray1<'_, f64> = item(d, "factores_desplazamientos", que)?.extract()?;
    let (ff, fd) = (ff.as_array(), fd.as_array());
    verificar_forma("factores_fuerzas", ff.shape(), &[k])?;
    verificar_forma("factores_desplazamientos", fd.shape(), &[k])?;
    let amortiguamiento: f64 = item(d, "amortiguamiento", que)?.extract()?;
    let combinacion = combinacion_modal(item(d, "combinacion", que)?.extract()?)?;
    let regla = match item(d, "regla", que)?.extract::<u8>()? {
        0 => CombinacionDireccional::Srss,
        1 => CombinacionDireccional::Porcentaje(item(d, "porcentaje", que)?.extract()?),
        t => {
            return Err(PyValueError::new_err(format!(
                "regla de direcciones {t} desconocida (0 = SRSS, 1 = porcentaje)"
            )))
        }
    };
    let dirs: Vec<[f64; 3]> = (0..k)
        .map(|i| std::array::from_fn(|j| direcciones[[i, j]]))
        .collect();
    let (ff, fd) = (ff.to_vec(), fd.to_vec());
    py.detach(|| {
        let componentes = dirs
            .iter()
            .zip(ff.iter().zip(&fd))
            .map(|(dir, (&f, &u))| {
                Ok(ComponenteSismo {
                    respuesta: analizar_espectro_3d(
                        modelo,
                        &modal,
                        &espectro,
                        *dir,
                        amortiguamiento,
                        combinacion,
                    )?,
                    factor_fuerzas: f,
                    factor_desplazamientos: u,
                })
            })
            .collect::<Result<Vec<_>, nervi_core::ErrorNervi>>()?;
        Sismo3d::new(componentes, regla)
    })
    .map_err(|e| error_a_python(py, e))
}

/// Sismo de diseño combinado entre direcciones (contrato de dinámica,
/// versión 3). `sismo` es el diccionario de `sismo_desde_dict`. Devuelve
/// `desplazamientos, reacciones (n_nudos, 6)`, `fuerzas_extremo (n_barras,
/// 12)` y `diagramas` combinados (valores absolutos) y `cortante_basal (k, 3)`,
/// el de cada dirección ya escalado.
#[pyfunction]
#[pyo3(signature = (version, modelo, sismo, n_estaciones = 11))]
pub(crate) fn sismo_3d<'py>(
    py: Python<'py>,
    version: u32,
    modelo: &Bound<'py, PyDict>,
    sismo: &Bound<'py, PyDict>,
    n_estaciones: usize,
) -> PyResult<Bound<'py, PyDict>> {
    verificar_version_dinamica(version)?;
    let modelo = modelo_desde_dict(modelo)?;
    let (n, m) = (modelo.nudos.len(), modelo.barras.len());
    let s = sismo_desde_dict(py, &modelo, sismo)?;
    let diagramas = py.detach(|| s.diagramas(n_estaciones));
    let out = PyDict::new(py);
    out.set_item(
        "desplazamientos",
        Array2::from_shape_fn((n, 6), |(i, d)| s.desplazamientos[i][d]).into_pyarray(py),
    )?;
    out.set_item(
        "reacciones",
        Array2::from_shape_fn((n, 6), |(i, d)| s.reacciones[i][d]).into_pyarray(py),
    )?;
    out.set_item(
        "fuerzas_extremo",
        Array2::from_shape_fn((m, 12), |(i, d)| s.fuerzas_extremo[i][d]).into_pyarray(py),
    )?;
    out.set_item("cortante_basal", filas3(&s.cortante_basal).into_pyarray(py))?;
    out.set_item("diagramas", diagramas_a_python(py, &diagramas)?)?;
    Ok(out)
}

/// `Sa(T)·g·Ie/R` del espectro de ASCE 7-16 (unidades del modelo) y `Sa(T)` en
/// `g` sin dividir por `R/Ie`, para cada periodo.
#[pyfunction]
pub(crate) fn espectro_asce7_16_sa<'py>(
    py: Python<'py>,
    parametros: &Bound<'py, PyDict>,
    periodos: PyReadonlyArray1<'py, f64>,
) -> PyResult<Bound<'py, PyDict>> {
    let e = asce7_16_desde_dict(py, parametros)?;
    let t = periodos.as_array();
    if t.iter().any(|v| !(v.is_finite() && *v >= 0.0)) {
        return Err(PyValueError::new_err(
            "los periodos deben ser finitos y no negativos",
        ));
    }
    let out = PyDict::new(py);
    out.set_item("sa", t.mapv(|v| EspectroDiseno::sa(&e, v)).into_pyarray(py))?;
    out.set_item("sa_elastica", t.mapv(|v| e.sa_elastica(v)).into_pyarray(py))?;
    out.set_item("T0", e.t0())?;
    out.set_item("TS", e.ts())?;
    Ok(out)
}

fn coeficiente_a_python<'py>(
    py: Python<'py>,
    c: &CoeficienteSismico,
) -> PyResult<Bound<'py, PyDict>> {
    let out = PyDict::new(py);
    out.set_item("Cs", c.cs)?;
    out.set_item("ecuacion", c.ecuacion.cita())?;
    out.set_item("Cs_campo_cercano", c.cs_campo_cercano)?;
    Ok(out)
}

/// Coeficiente sísmico `Cs` de ASCE 7-16 §12.8.1.1 para el `periodo` y `S1`.
#[pyfunction]
#[pyo3(name = "coeficiente_sismico_asce7_16")]
pub(crate) fn coeficiente_sismico_asce7_16_py<'py>(
    py: Python<'py>,
    parametros: &Bound<'py, PyDict>,
    periodo: f64,
    s1: f64,
) -> PyResult<Bound<'py, PyDict>> {
    let e = asce7_16_desde_dict(py, parametros)?;
    let c = coeficiente_sismico_asce7_16(&e, periodo, s1).map_err(|er| error_a_python(py, er))?;
    coeficiente_a_python(py, &c)
}

/// Escalado de ASCE 7-16 §12.9.1.4 de una dirección, con el `Cs` del `periodo`
/// y `S1`, el `peso` sísmico `W` y el cortante basal modal `v_modal`.
#[pyfunction]
#[pyo3(name = "escalado_asce7_16")]
pub(crate) fn escalado_asce7_16_py<'py>(
    py: Python<'py>,
    parametros: &Bound<'py, PyDict>,
    periodo: f64,
    s1: f64,
    peso: f64,
    v_modal: f64,
) -> PyResult<Bound<'py, PyDict>> {
    let e = asce7_16_desde_dict(py, parametros)?;
    let c = coeficiente_sismico_asce7_16(&e, periodo, s1).map_err(|er| error_a_python(py, er))?;
    let s = escalado_asce7_16(&e, &c, peso, v_modal).map_err(|er| error_a_python(py, er))?;
    let out = coeficiente_a_python(py, &c)?;
    out.set_item("V", s.v_estatico)?;
    out.set_item("Vt", s.v_modal)?;
    out.set_item("factor_fuerzas", s.factor_fuerzas)?;
    out.set_item("factor_derivas", s.factor_derivas)?;
    out.set_item("factor_desplazamientos", s.factor_desplazamientos)?;
    Ok(out)
}

/// Registra las funciones del módulo.
pub(crate) fn registrar(m: &Bound<'_, PyModule>) -> PyResult<()> {
    m.add_function(wrap_pyfunction!(espectro_3d, m)?)?;
    m.add_function(wrap_pyfunction!(sismo_3d, m)?)?;
    m.add_function(wrap_pyfunction!(espectro_asce7_16_sa, m)?)?;
    m.add_function(wrap_pyfunction!(coeficiente_sismico_asce7_16_py, m)?)?;
    m.add_function(wrap_pyfunction!(escalado_asce7_16_py, m)?)?;
    Ok(())
}
