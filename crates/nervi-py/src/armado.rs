// SPDX-License-Identifier: GPL-3.0-or-later
//! Puente PyO3 del armado de vigas dado barra por barra
//! (`nervi_core::diseno::armado`, Idea 12). Lo usa `nervi.design.armado`; no es
//! API pública. Contrato del diseño, `docs/contrato-datos.md` §Diseño.
//!
//! Datos de la viga en un arreglo de 10 números: `b, h, recubrimiento,
//! d_estribo, d_agregado` (mm), `f'c, fy, fyt` (MPa), `λ` y `εt` mínimo.
//! Barras: `enteros` (n × 8: cara 0 inferior / 1 superior, cantidad, capa,
//! extremo i y extremo j 0 recto / 1 gancho, cantidad mínima y si se puede
//! acortar por el extremo i y por el j, 0 o 1) y `reales` (n × 3:
//! diámetro en mm, desde y hasta en m). Estribos: `reales` (m × 4: desde, hasta,
//! diámetro y separación) y `ramas`. Anclajes: k × 4 (diámetro en mm, recto
//! inferior, recto superior y gancho en m).

use nervi_core::diseno::armado::{
    optimizar, verificar, Anclaje, BarraArmado, Cara, Control, DatosViga, EnvolventeViga,
    ErrorArmado, Extremo, FlexionCapas, ResultadoArmado, ZonaEstribos,
};
use nervi_core::diseno::norma::Aci318_19;
use nervi_core::diseno::viga::SeccionViga;
use numpy::{IntoPyArray, PyReadonlyArray1, PyReadonlyArray2};
use pyo3::exceptions::PyValueError;
use pyo3::prelude::*;
use pyo3::types::PyDict;

use crate::diseno::VERSION_CONTRATO_DISENO;
use crate::verificar_forma;

fn verificar_version(version: u32) -> PyResult<()> {
    if version != VERSION_CONTRATO_DISENO {
        return Err(PyValueError::new_err(format!(
            "contrato de datos del diseño v{version} no soportado (el motor espera \
             v{VERSION_CONTRATO_DISENO})"
        )));
    }
    Ok(())
}

fn error(e: ErrorArmado) -> PyErr {
    PyValueError::new_err(e.to_string())
}

fn entero(nombre: &str, v: i64) -> PyResult<u32> {
    u32::try_from(v).map_err(|_| PyValueError::new_err(format!("'{nombre}' = {v} fuera de rango")))
}

fn extremo(v: i64) -> PyResult<Extremo> {
    match v {
        0 => Ok(Extremo::Recto),
        1 => Ok(Extremo::Gancho),
        _ => Err(PyValueError::new_err(format!(
            "extremo {v}: tiene que ser 0 (recto) o 1 (gancho)"
        ))),
    }
}

fn barras(
    enteros: &PyReadonlyArray2<'_, i64>,
    reales: &PyReadonlyArray2<'_, f64>,
) -> PyResult<Vec<BarraArmado>> {
    let (e, r) = (enteros.as_array(), reales.as_array());
    let n = e.nrows();
    verificar_forma("barras_enteros", e.shape(), &[n, 8])?;
    verificar_forma("barras_reales", r.shape(), &[n, 3])?;
    (0..n)
        .map(|k| {
            Ok(BarraArmado {
                cara: match e[[k, 0]] {
                    0 => Cara::Inferior,
                    1 => Cara::Superior,
                    v => {
                        return Err(PyValueError::new_err(format!(
                            "cara {v}: tiene que ser 0 (inferior) o 1 (superior)"
                        )))
                    }
                },
                cantidad: entero("cantidad", e[[k, 1]])?,
                capa: entero("capa", e[[k, 2]])?,
                extremo_i: extremo(e[[k, 3]])?,
                extremo_j: extremo(e[[k, 4]])?,
                cantidad_minima: entero("cantidad_minima", e[[k, 5]])?,
                acortable: [e[[k, 6]] != 0, e[[k, 7]] != 0],
                diametro: r[[k, 0]],
                desde: r[[k, 1]],
                hasta: r[[k, 2]],
            })
        })
        .collect()
}

fn estribos(reales: &PyReadonlyArray2<'_, f64>, ramas: &[u32]) -> PyResult<Vec<ZonaEstribos>> {
    let r = reales.as_array();
    let m = r.nrows();
    verificar_forma("estribos", r.shape(), &[m, 4])?;
    if ramas.len() != m {
        return Err(PyValueError::new_err(
            "'ramas' tiene que tener una entrada por zona de estribos",
        ));
    }
    Ok((0..m)
        .map(|k| ZonaEstribos {
            desde: r[[k, 0]],
            hasta: r[[k, 1]],
            diametro: r[[k, 2]],
            s: r[[k, 3]],
            ramas: ramas[k],
        })
        .collect())
}

fn anclajes(a: &PyReadonlyArray2<'_, f64>) -> PyResult<Vec<Anclaje>> {
    let a = a.as_array();
    verificar_forma("anclajes", a.shape(), &[a.nrows(), 4])?;
    Ok(a.rows()
        .into_iter()
        .map(|f| Anclaje {
            diametro: f[0],
            recto_inferior: f[1],
            recto_superior: f[2],
            gancho: f[3],
        })
        .collect())
}

fn datos<'a>(
    viga: &[f64],
    anclajes: &'a [Anclaje],
    caras: &'a [(f64, bool)],
    seccion_critica_a_d: bool,
) -> PyResult<DatosViga<'a, Aci318_19>> {
    let [b, h, rec, de, dag, fc, fy, fyt, lam, eps] = viga else {
        return Err(PyValueError::new_err("'viga' tiene que tener 10 números"));
    };
    Ok(DatosViga {
        seccion: SeccionViga {
            b: *b,
            h: *h,
            recubrimiento: *rec,
            d_estribo: *de,
            d_agregado: *dag,
        },
        fc: *fc,
        fy: *fy,
        fyt: *fyt,
        lam: *lam,
        norma: Aci318_19,
        eps_t_min: *eps,
        anclajes,
        caras,
        seccion_critica_a_d,
    })
}

type Envolvente<'py> = (
    PyReadonlyArray1<'py, f64>,
    PyReadonlyArray1<'py, f64>,
    PyReadonlyArray1<'py, f64>,
    PyReadonlyArray1<'py, f64>,
    PyReadonlyArray1<'py, f64>,
);

fn control(c: &Option<Control>) -> Option<(f64, usize, f64, f64)> {
    c.map(|c| (c.relacion, c.estacion, c.solicitacion, c.resistencia))
}

fn resultado<'py>(py: Python<'py>, r: &ResultadoArmado) -> PyResult<Bound<'py, PyDict>> {
    let out = PyDict::new(py);
    let col = |f: &dyn Fn(&FlexionCapas) -> f64, pos: bool| -> Vec<f64> {
        r.estaciones
            .iter()
            .map(|e| f(if pos { &e.positivo } else { &e.negativo }))
            .collect()
    };
    for (sufijo, pos) in [("pos", true), ("neg", false)] {
        out.set_item(
            format!("phi_mn_{sufijo}"),
            col(&|f| f.phi_mn, pos).into_pyarray(py),
        )?;
        out.set_item(format!("mn_{sufijo}"), col(&|f| f.mn, pos).into_pyarray(py))?;
        out.set_item(
            format!("phi_{sufijo}"),
            col(&|f| f.phi, pos).into_pyarray(py),
        )?;
        out.set_item(format!("c_{sufijo}"), col(&|f| f.c, pos).into_pyarray(py))?;
        out.set_item(
            format!("eps_t_{sufijo}"),
            col(&|f| f.eps_t, pos).into_pyarray(py),
        )?;
        out.set_item(
            format!("as_{sufijo}"),
            col(&|f| f.area, pos).into_pyarray(py),
        )?;
        out.set_item(format!("d_{sufijo}"), col(&|f| f.d, pos).into_pyarray(py))?;
    }
    let est = |f: &dyn Fn(&nervi_core::diseno::armado::Estacion) -> f64| -> Vec<f64> {
        r.estaciones.iter().map(f).collect()
    };
    out.set_item("av_s", est(&|e| e.av_s).into_pyarray(py))?;
    out.set_item("phi_vn", est(&|e| e.phi_vn).into_pyarray(py))?;
    out.set_item(
        "vu_max_seccion",
        est(&|e| e.vu_max_seccion).into_pyarray(py),
    )?;
    out.set_item("d_cortante", est(&|e| e.d_cortante).into_pyarray(py))?;
    let v = &r.verificaciones;
    let ver = PyDict::new(py);
    for (nombre, c) in [
        ("flexion_positiva", &v.flexion_positiva),
        ("flexion_negativa", &v.flexion_negativa),
        ("eps_t_positiva", &v.eps_t_positiva),
        ("eps_t_negativa", &v.eps_t_negativa),
        ("minima_positiva", &v.minima_positiva),
        ("minima_negativa", &v.minima_negativa),
        ("cortante", &v.cortante),
        ("seccion_cortante", &v.seccion_cortante),
        ("estribos_minimos", &v.estribos_minimos),
        ("separacion_estribos", &v.separacion_estribos),
        ("separacion_libre", &v.separacion_libre),
        ("fisuracion", &v.fisuracion),
        ("anclaje", &v.anclaje),
    ] {
        ver.set_item(nombre, control(c))?;
    }
    out.set_item("verificaciones", ver)?;
    out.set_item("peso_barras", r.peso_barras)?;
    out.set_item("peso_estribos", r.peso_estribos)?;
    Ok(out)
}

/// Capacidad del armado en cada estación y sus verificaciones. Ver
/// `nervi.design.armado.verificar_armado`.
#[pyfunction]
#[allow(clippy::too_many_arguments)]
pub fn armado_verificar<'py>(
    py: Python<'py>,
    version: u32,
    viga: Vec<f64>,
    anclajes_: PyReadonlyArray2<'py, f64>,
    caras: Vec<(f64, bool)>,
    seccion_critica_a_d: bool,
    barras_enteros: PyReadonlyArray2<'py, i64>,
    barras_reales: PyReadonlyArray2<'py, f64>,
    extra: Vec<f64>,
    estribos_reales: PyReadonlyArray2<'py, f64>,
    ramas: Vec<u32>,
    envolvente: Envolvente<'py>,
) -> PyResult<Bound<'py, PyDict>> {
    verificar_version(version)?;
    let anc = anclajes(&anclajes_)?;
    let d = datos(&viga, &anc, &caras, seccion_critica_a_d)?;
    let bs = barras(&barras_enteros, &barras_reales)?;
    if extra.len() != bs.len() {
        return Err(PyValueError::new_err(
            "'extra' tiene que tener una entrada por barra",
        ));
    }
    let es = estribos(&estribos_reales, &ramas)?;
    let (s, mz_max, mz_min, vy_max, vy_min) = envolvente;
    let env = EnvolventeViga {
        s: s.as_slice()?,
        mz_max: mz_max.as_slice()?,
        mz_min: mz_min.as_slice()?,
        vy_max: vy_max.as_slice()?,
        vy_min: vy_min.as_slice()?,
    };
    let r = py
        .detach(|| verificar(&d, &bs, &extra, &es, &env))
        .map_err(error)?;
    resultado(py, &r)
}

/// Armado de menos acero que sigue cumpliendo. Devuelve las barras (enteros n × 8
/// y reales n × 3, como entran), el peso antes y el peso después. Ver
/// `nervi.design.armado.optimizar_armado`.
#[pyfunction]
#[allow(clippy::too_many_arguments)]
#[allow(clippy::type_complexity)]
pub fn armado_optimizar<'py>(
    py: Python<'py>,
    version: u32,
    viga: Vec<f64>,
    anclajes_: PyReadonlyArray2<'py, f64>,
    caras: Vec<(f64, bool)>,
    seccion_critica_a_d: bool,
    barras_enteros: PyReadonlyArray2<'py, i64>,
    barras_reales: PyReadonlyArray2<'py, f64>,
    extra: Vec<f64>,
    estribos_reales: PyReadonlyArray2<'py, f64>,
    ramas: Vec<u32>,
    envolvente: Envolvente<'py>,
    diametros: Vec<f64>,
    paso: f64,
) -> PyResult<(Vec<[i64; 8]>, Vec<[f64; 3]>, f64, f64)> {
    verificar_version(version)?;
    let anc = anclajes(&anclajes_)?;
    let d = datos(&viga, &anc, &caras, seccion_critica_a_d)?;
    let bs = barras(&barras_enteros, &barras_reales)?;
    if extra.len() != bs.len() {
        return Err(PyValueError::new_err(
            "'extra' tiene que tener una entrada por barra",
        ));
    }
    let es = estribos(&estribos_reales, &ramas)?;
    let (s, mz_max, mz_min, vy_max, vy_min) = envolvente;
    let env = EnvolventeViga {
        s: s.as_slice()?,
        mz_max: mz_max.as_slice()?,
        mz_min: mz_min.as_slice()?,
        vy_max: vy_max.as_slice()?,
        vy_min: vy_min.as_slice()?,
    };
    let o = py
        .detach(|| optimizar(&d, &bs, &extra, &es, &env, &diametros, paso))
        .map_err(error)?;
    let enteros = o
        .barras
        .iter()
        .map(|b| {
            [
                i64::from(b.cara == Cara::Superior),
                i64::from(b.cantidad),
                i64::from(b.capa),
                i64::from(b.extremo_i == Extremo::Gancho),
                i64::from(b.extremo_j == Extremo::Gancho),
                i64::from(b.cantidad_minima),
                i64::from(b.acortable[0]),
                i64::from(b.acortable[1]),
            ]
        })
        .collect();
    let reales = o
        .barras
        .iter()
        .map(|b| [b.diametro, b.desde, b.hasta])
        .collect();
    Ok((enteros, reales, o.peso_antes, o.peso_despues))
}
