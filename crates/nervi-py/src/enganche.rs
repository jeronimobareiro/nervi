// SPDX-License-Identifier: GPL-3.0-or-later
//! Puente PyO3 del enganche de puntos en planta (`nervi_core::enganche`). Lo usa
//! `nervi.enganche`; no es API pública.

use nervi_core::enganche::{IndiceEnganche as Indice, Opciones};
use numpy::PyReadonlyArray2;
use pyo3::exceptions::PyValueError;
use pyo3::prelude::*;
use pyo3::types::PyDict;

use crate::{error_a_python, verificar_forma};

/// Índice espacial de puntos y segmentos en planta para enganchar el cursor.
#[pyclass(module = "nervi._core", frozen)]
pub struct IndiceEnganche {
    indice: Indice,
}

#[pymethods]
impl IndiceEnganche {
    /// `puntos` (N×2) y `segmentos` (M×4, `x1 y1 x2 y2`).
    #[new]
    fn nuevo(
        py: Python<'_>,
        puntos: PyReadonlyArray2<'_, f64>,
        segmentos: PyReadonlyArray2<'_, f64>,
    ) -> PyResult<Self> {
        let p = puntos.as_array();
        let s = segmentos.as_array();
        verificar_forma("puntos", p.shape(), &[p.nrows(), 2])?;
        verificar_forma("segmentos", s.shape(), &[s.nrows(), 4])?;
        if p.iter().chain(s.iter()).any(|v| !v.is_finite()) {
            return Err(PyValueError::new_err("hay coordenadas que no son finitas"));
        }
        let pts: Vec<[f64; 2]> = (0..p.nrows()).map(|k| [p[[k, 0]], p[[k, 1]]]).collect();
        let segs: Vec<[[f64; 2]; 2]> = (0..s.nrows())
            .map(|k| [[s[[k, 0]], s[[k, 1]]], [s[[k, 2]], s[[k, 3]]]])
            .collect();
        let indice = py
            .detach(|| Indice::nuevo(pts, segs))
            .map_err(|e| error_a_python(py, e))?;
        Ok(Self { indice })
    }

    /// Engancha el cursor `(x, y)`. Devuelve un dict con `punto`, `tipo`,
    /// `elemento`, `otro` y `guia`.
    #[pyo3(signature = (
        x, y, radio, anterior=None, puntos=true, extremos=true, medios=true,
        cruces=true, perpendicular=true, cerca=true, paso_polar=90.0, orto=false,
        recientes=Vec::new(), paso_grilla=0.0, recorrer_todo=false
    ))]
    #[allow(clippy::too_many_arguments)]
    fn enganchar<'py>(
        &self,
        py: Python<'py>,
        x: f64,
        y: f64,
        radio: f64,
        anterior: Option<(f64, f64)>,
        puntos: bool,
        extremos: bool,
        medios: bool,
        cruces: bool,
        perpendicular: bool,
        cerca: bool,
        paso_polar: f64,
        orto: bool,
        recientes: Vec<usize>,
        paso_grilla: f64,
        recorrer_todo: bool,
    ) -> PyResult<Bound<'py, PyDict>> {
        if [radio, paso_grilla, paso_polar]
            .iter()
            .any(|v| v.is_nan() || *v < 0.0)
        {
            return Err(PyValueError::new_err(
                "radio, paso_grilla y paso_polar no pueden ser negativos",
            ));
        }
        let op = Opciones {
            radio,
            anterior: anterior.map(|(a, b)| [a, b]),
            puntos,
            extremos,
            medios,
            cruces,
            perpendicular,
            cerca,
            paso_polar,
            orto,
            recientes,
            paso_grilla,
        };
        let e = if recorrer_todo {
            self.indice.enganchar_sin_indice([x, y], &op)
        } else {
            self.indice.enganchar([x, y], &op)
        };
        let d = PyDict::new(py);
        d.set_item("punto", (e.punto[0], e.punto[1]))?;
        d.set_item("tipo", e.tipo.nombre())?;
        d.set_item("elemento", e.elemento)?;
        d.set_item("otro", e.otro)?;
        d.set_item("guia", e.guia.map(|[a, b]| ((a[0], a[1]), (b[0], b[1]))))?;
        Ok(d)
    }

    #[getter]
    fn cantidad(&self) -> (usize, usize) {
        (self.indice.puntos().len(), self.indice.segmentos().len())
    }
}

fn segmentos(s: &PyReadonlyArray2<'_, f64>) -> PyResult<Vec<[[f64; 2]; 2]>> {
    let s = s.as_array();
    verificar_forma("segmentos", s.shape(), &[s.nrows(), 4])?;
    Ok((0..s.nrows())
        .map(|k| [[s[[k, 0]], s[[k, 1]]], [s[[k, 2]], s[[k, 3]]]])
        .collect())
}

/// El paño cerrado por los `segmentos` (M×4) que contiene `(x, y)`: lista de
/// vértices antihoraria, o `None`.
#[pyfunction]
pub fn pano_en(
    py: Python<'_>,
    segmentos_: PyReadonlyArray2<'_, f64>,
    x: f64,
    y: f64,
    tol: f64,
) -> PyResult<Option<Vec<(f64, f64)>>> {
    let s = segmentos(&segmentos_)?;
    let p = py.detach(|| nervi_core::planta::pano_en(&s, [x, y], tol));
    Ok(p.map(|v| v.into_iter().map(|q| (q[0], q[1])).collect()))
}

/// Cruces entre los `segmentos` (M×4), sin repetir.
#[pyfunction]
pub fn cruces(
    py: Python<'_>,
    segmentos_: PyReadonlyArray2<'_, f64>,
    tol: f64,
) -> PyResult<Vec<(f64, f64)>> {
    let s = segmentos(&segmentos_)?;
    let c = py.detach(|| nervi_core::planta::cruces(&s, tol));
    Ok(c.into_iter().map(|q| (q[0], q[1])).collect())
}

/// Parámetros donde partir el segmento `(x1, y1, x2, y2)` en los `puntos` (N×2).
#[pyfunction]
pub fn partir(
    segmento: (f64, f64, f64, f64),
    puntos: PyReadonlyArray2<'_, f64>,
    tol: f64,
) -> PyResult<Vec<f64>> {
    let p = puntos.as_array();
    verificar_forma("puntos", p.shape(), &[p.nrows(), 2])?;
    let pts: Vec<[f64; 2]> = (0..p.nrows()).map(|k| [p[[k, 0]], p[[k, 1]]]).collect();
    let (a, b, c, d) = segmento;
    Ok(nervi_core::planta::partir([[a, b], [c, d]], &pts, tol))
}

type Poligono = Vec<(f64, f64)>;

fn a_tuplas(p: Vec<[f64; 2]>) -> Poligono {
    p.into_iter().map(|q| (q[0], q[1])).collect()
}

/// Todos los paños cerrados por los `segmentos` (M×4), cada uno como `pano_en`.
#[pyfunction]
pub fn panos(
    py: Python<'_>,
    segmentos_: PyReadonlyArray2<'_, f64>,
    tol: f64,
) -> PyResult<Vec<Poligono>> {
    let s = segmentos(&segmentos_)?;
    let p = py.detach(|| nervi_core::planta::panos(&s, tol));
    Ok(p.into_iter().map(a_tuplas).collect())
}

fn poligonos(v: Vec<Vec<(f64, f64)>>) -> Vec<Vec<[f64; 2]>> {
    v.into_iter()
        .map(|p| p.into_iter().map(|(x, y)| [x, y]).collect())
        .collect()
}

/// Los paños de los `segmentos` (M×4) que no caen dentro de los polígonos `ocupados`
/// ni quedan tapados por los `huecos` del piso.
#[pyfunction]
#[pyo3(signature = (segmentos_, ocupados, tol, huecos=Vec::new()))]
pub fn panos_libres(
    py: Python<'_>,
    segmentos_: PyReadonlyArray2<'_, f64>,
    ocupados: Vec<Vec<(f64, f64)>>,
    tol: f64,
    huecos: Vec<Vec<(f64, f64)>>,
) -> PyResult<Vec<Poligono>> {
    let s = segmentos(&segmentos_)?;
    let o = poligonos(ocupados);
    let h = poligonos(huecos);
    if h.iter().flatten().flatten().any(|c| !c.is_finite()) {
        return Err(PyValueError::new_err(
            "hay huecos con coordenadas no finitas",
        ));
    }
    let p = py.detach(|| nervi_core::planta::panos_libres_con_huecos(&s, &o, &h, tol));
    Ok(p.into_iter().map(a_tuplas).collect())
}

/// La parte de cada polígono de `poligonos_` (losas) que queda fuera de los
/// `huecos`, como lista de polígonos convexos por losa (para dibujarla; #148).
#[pyfunction]
pub fn restar_huecos(
    py: Python<'_>,
    poligonos_: Vec<Vec<(f64, f64)>>,
    huecos: Vec<Vec<(f64, f64)>>,
    tol: f64,
) -> PyResult<Vec<Vec<Poligono>>> {
    let p = poligonos(poligonos_);
    let h = poligonos(huecos);
    if p.iter()
        .chain(&h)
        .flatten()
        .flatten()
        .any(|c| !c.is_finite())
    {
        return Err(PyValueError::new_err("hay coordenadas que no son finitas"));
    }
    let r = py.detach(|| {
        let t: Vec<nervi_core::huecos::HuecoTriangulado> = h
            .iter()
            .map(|x| nervi_core::huecos::HuecoTriangulado::new(x))
            .collect();
        p.iter()
            .map(|x| nervi_core::huecos::restar(x, &t, tol))
            .collect::<Vec<_>>()
    });
    Ok(r.into_iter()
        .map(|piezas| piezas.into_iter().map(a_tuplas).collect())
        .collect())
}

/// Área (positiva) de cada polígono de `poligonos_` que cae dentro de los `huecos`
/// (polígonos simples que no se superponen entre sí; issue #148).
#[pyfunction]
pub fn areas_en_huecos(
    py: Python<'_>,
    poligonos_: Vec<Vec<(f64, f64)>>,
    huecos: Vec<Vec<(f64, f64)>>,
) -> PyResult<Vec<f64>> {
    let p = poligonos(poligonos_);
    let h = poligonos(huecos);
    if p.iter()
        .chain(&h)
        .flatten()
        .flatten()
        .any(|c| !c.is_finite())
    {
        return Err(PyValueError::new_err("hay coordenadas que no son finitas"));
    }
    Ok(py.detach(|| {
        let t: Vec<nervi_core::huecos::HuecoTriangulado> = h
            .iter()
            .map(|x| nervi_core::huecos::HuecoTriangulado::new(x))
            .collect();
        p.iter()
            .map(|x| nervi_core::huecos::area_quitada(x, &t))
            .collect()
    }))
}

/// Vigas sobre los `ejes` (M×4) entre `columnas` (N×2) consecutivas, salvo donde ya
/// hay una de las `existentes` (K×4). Devuelve los tramos `(x1, y1, x2, y2)`.
#[pyfunction]
pub fn vigas_entre_columnas(
    py: Python<'_>,
    ejes: PyReadonlyArray2<'_, f64>,
    columnas: PyReadonlyArray2<'_, f64>,
    existentes: PyReadonlyArray2<'_, f64>,
    tol: f64,
) -> PyResult<Vec<(f64, f64, f64, f64)>> {
    let e = segmentos(&ejes)?;
    let v = segmentos(&existentes)?;
    let c = columnas.as_array();
    verificar_forma("columnas", c.shape(), &[c.nrows(), 2])?;
    let pts: Vec<[f64; 2]> = (0..c.nrows()).map(|k| [c[[k, 0]], c[[k, 1]]]).collect();
    let r = py.detach(|| nervi_core::planta::vigas_entre_columnas(&e, &pts, &v, tol));
    Ok(r.into_iter()
        .map(|[a, b]| (a[0], a[1], b[0], b[1]))
        .collect())
}

fn puntos(p: &PyReadonlyArray2<'_, f64>, nombre: &str) -> PyResult<Vec<[f64; 2]>> {
    let p = p.as_array();
    verificar_forma(nombre, p.shape(), &[p.nrows(), 2])?;
    Ok((0..p.nrows()).map(|k| [p[[k, 0]], p[[k, 1]]]).collect())
}

/// Pares de `puntos` (N×2) a una distancia entre 0 (sin incluir) y `tol`.
#[pyfunction]
pub fn nudos_cercanos(
    py: Python<'_>,
    puntos_: PyReadonlyArray2<'_, f64>,
    tol: f64,
) -> PyResult<Vec<(usize, usize)>> {
    let p = puntos(&puntos_, "puntos")?;
    Ok(py.detach(|| nervi_core::planta::nudos_cercanos(&p, tol)))
}

/// Representante de cada punto (N×2) al fusionar los que están a menos de `tol`.
#[pyfunction]
pub fn agrupar(
    py: Python<'_>,
    puntos_: PyReadonlyArray2<'_, f64>,
    tol: f64,
) -> PyResult<Vec<usize>> {
    let p = puntos(&puntos_, "puntos")?;
    Ok(py.detach(|| nervi_core::planta::agrupar(&p, tol)))
}

/// Pares de `segmentos` (M×4) del mismo `grupo` que se superponen, con el largo.
#[pyfunction]
pub fn superpuestos(
    py: Python<'_>,
    segmentos_: PyReadonlyArray2<'_, f64>,
    grupo: Vec<i64>,
    tol: f64,
) -> PyResult<Vec<(usize, usize, f64)>> {
    let s = segmentos(&segmentos_)?;
    if grupo.len() != s.len() {
        return Err(PyValueError::new_err(
            "grupo tiene que tener un valor por segmento",
        ));
    }
    Ok(py.detach(|| nervi_core::planta::superpuestos(&s, &grupo, tol)))
}

/// Lados del `contorno` (N×2) sin viga ni muro de `apoyos` (M×4) debajo.
#[pyfunction]
pub fn lados_sin_apoyo(
    contorno: PyReadonlyArray2<'_, f64>,
    apoyos: PyReadonlyArray2<'_, f64>,
    tol: f64,
) -> PyResult<Vec<usize>> {
    let c = puntos(&contorno, "contorno")?;
    let a = segmentos(&apoyos)?;
    Ok(nervi_core::planta::lados_sin_apoyo(&c, &a, tol))
}

/// `puntos` (N×2) sin ningún punto de `apoyos` (K×2) ni segmento (M×4) debajo.
#[pyfunction]
pub fn puntos_sin_apoyo(
    py: Python<'_>,
    puntos_: PyReadonlyArray2<'_, f64>,
    apoyos: PyReadonlyArray2<'_, f64>,
    segmentos_: PyReadonlyArray2<'_, f64>,
    tol: f64,
) -> PyResult<Vec<usize>> {
    let p = puntos(&puntos_, "puntos")?;
    let a = puntos(&apoyos, "apoyos")?;
    let s = segmentos(&segmentos_)?;
    Ok(py.detach(|| nervi_core::planta::puntos_sin_apoyo(&p, &a, &s, tol)))
}

/// [`lados_sin_apoyo`] de varios `contornos` con los mismos `apoyos` (M×4).
#[pyfunction]
pub fn losas_sin_apoyo(
    py: Python<'_>,
    contornos: Vec<Vec<(f64, f64)>>,
    apoyos: PyReadonlyArray2<'_, f64>,
    tol: f64,
) -> PyResult<Vec<Vec<usize>>> {
    let c: Vec<Vec<[f64; 2]>> = contornos
        .into_iter()
        .map(|p| p.into_iter().map(|(x, y)| [x, y]).collect())
        .collect();
    let a = segmentos(&apoyos)?;
    Ok(py.detach(|| nervi_core::planta::losas_sin_apoyo(&c, &a, tol)))
}

/// Índices de las `formas` (listas de puntos; `cerradas` dice cuáles son contornos)
/// que elige el rectángulo `(x0, y0, x1, y1)`: todas sus puntas dentro, o con `cruce`,
/// las que lo tocan (Idea 5, M1).
#[pyfunction]
pub fn en_rectangulo(
    py: Python<'_>,
    formas: Vec<Vec<(f64, f64)>>,
    cerradas: Vec<bool>,
    rect: (f64, f64, f64, f64),
    cruce: bool,
) -> PyResult<Vec<usize>> {
    if cerradas.len() != formas.len() {
        return Err(PyValueError::new_err(
            "cerradas tiene que tener un valor por forma",
        ));
    }
    let f: Vec<Vec<[f64; 2]>> = formas
        .into_iter()
        .map(|p| p.into_iter().map(|(x, y)| [x, y]).collect())
        .collect();
    let r = [rect.0, rect.1, rect.2, rect.3];
    Ok(py.detach(|| nervi_core::planta::en_rectangulo(&f, &cerradas, r, cruce)))
}
