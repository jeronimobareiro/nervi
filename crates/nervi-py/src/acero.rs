// SPDX-License-Identifier: GPL-3.0-or-later
//! Puente PyO3 de la verificación de barras de acero según AISC 360-22
//! (`nervi_core::diseno::acero`). Lo usa `nervi.design.aisc360`; no es API pública.
//!
//! Contrato de datos del diseño (`docs/contrato-datos.md` §Diseño de acero):
//! - perfil `(18,)`: `[d, bf, tf, tw, h, ho, A, Ix, Iy, Sx, Sy, Zx, Zy, rx, ry, J,
//!   Cw, rts]` y `soldado` (bool);
//! - material `(4,)`: `[Fy, Fu, E, G]`;
//! - datos `(7,)`: `[Lcx, Lcy, Lcz, Lb, Cb, An, U]`;
//! - solicitaciones `(m, 5)`: `[N, Mx, My, Vx, Vy]` con `N` positivo en tracción.
//!
//! Unidades coherentes (Nervi usa N, mm y MPa).

use nervi_core::diseno::acero::aisc360::{
    resistencias, verificar_barras, BarraAcero, DatosBarra, Esbeltez, Gobierna, MaterialAcero,
    Metodo, Resistencia, ResistenciasAcero,
};
use nervi_core::diseno::acero::perfil::{DimensionesI, Fabricacion, PropiedadesI};
use numpy::ndarray::Array1;
use numpy::{IntoPyArray, PyArray1, PyReadonlyArray1, PyReadonlyArray2};
use pyo3::exceptions::PyValueError;
use pyo3::prelude::*;
use pyo3::types::PyDict;

use crate::diseno::verificar_version;
use crate::verificar_forma;

/// Largo del vector de propiedades de un perfil.
const N_PERFIL: usize = 18;

fn metodo(m: &str) -> PyResult<Metodo> {
    match m {
        "LRFD" => Ok(Metodo::Lrfd),
        "ASD" => Ok(Metodo::Asd),
        _ => Err(PyValueError::new_err(format!(
            "método {m:?} desconocido; disponibles: \"LRFD\", \"ASD\""
        ))),
    }
}

fn fabricacion(soldado: bool) -> Fabricacion {
    if soldado {
        Fabricacion::Soldado
    } else {
        Fabricacion::Laminado
    }
}

fn perfil(v: &[f64], soldado: bool) -> PyResult<PropiedadesI> {
    let Ok([d, bf, tf, tw, h, ho, a, ix, iy, sx, sy, zx, zy, rx, ry, j, cw, rts]) =
        <[f64; N_PERFIL]>::try_from(v)
    else {
        return Err(PyValueError::new_err(format!(
            "el perfil tiene que tener {N_PERFIL} propiedades, tiene {}",
            v.len()
        )));
    };
    Ok(PropiedadesI {
        d,
        bf,
        tf,
        tw,
        h,
        ho,
        a,
        ix,
        iy,
        sx,
        sy,
        zx,
        zy,
        rx,
        ry,
        j,
        cw,
        rts,
        fabricacion: fabricacion(soldado),
    })
}

fn vector_perfil(p: &PropiedadesI) -> Vec<f64> {
    vec![
        p.d, p.bf, p.tf, p.tw, p.h, p.ho, p.a, p.ix, p.iy, p.sx, p.sy, p.zx, p.zy, p.rx, p.ry, p.j,
        p.cw, p.rts,
    ]
}

fn material(v: &[f64]) -> PyResult<MaterialAcero> {
    let Ok([fy, fu, e, g]) = <[f64; 4]>::try_from(v) else {
        return Err(PyValueError::new_err(
            "el material tiene que ser [Fy, Fu, E, G]",
        ));
    };
    Ok(MaterialAcero { fy, fu, e, g })
}

fn datos(v: &[f64]) -> PyResult<DatosBarra> {
    let Ok([lcx, lcy, lcz, lb, cb, an, u]) = <[f64; 7]>::try_from(v) else {
        return Err(PyValueError::new_err(
            "los datos de la barra tienen que ser [Lcx, Lcy, Lcz, Lb, Cb, An, U]",
        ));
    };
    Ok(DatosBarra {
        lcx,
        lcy,
        lcz,
        lb,
        cb,
        an,
        u,
    })
}

/// Propiedades de un perfil I a partir de `[d, bf, tf, tw, r]`: vector `(18,)` en el
/// orden del contrato.
#[pyfunction]
pub fn acero_perfil_i<'py>(
    py: Python<'py>,
    version: u32,
    dimensiones: PyReadonlyArray1<'py, f64>,
    soldado: bool,
) -> PyResult<Bound<'py, PyArray1<f64>>> {
    verificar_version(version)?;
    let v = dimensiones.as_slice()?;
    let Ok([d, bf, tf, tw, r]) = <[f64; 5]>::try_from(v) else {
        return Err(PyValueError::new_err(
            "las dimensiones tienen que ser [d, bf, tf, tw, r]",
        ));
    };
    let p = PropiedadesI::desde_dimensiones(&DimensionesI {
        d,
        bf,
        tf,
        tw,
        r,
        fabricacion: fabricacion(soldado),
    })
    .map_err(|e| PyValueError::new_err(e.to_string()))?;
    Ok(Array1::from(vector_perfil(&p)).into_pyarray(py))
}

fn clase(e: Esbeltez) -> &'static str {
    match e {
        Esbeltez::Compacta => "compacta",
        Esbeltez::NoCompacta => "no compacta",
        Esbeltez::Esbelta => "esbelta",
    }
}

fn dict_resistencia<'py>(py: Python<'py>, r: &Resistencia) -> PyResult<Bound<'py, PyDict>> {
    let d = PyDict::new(py);
    d.set_item("nominal", r.nominal)?;
    d.set_item("disponible", r.disponible)?;
    d.set_item("estado", r.estado.nombre())?;
    d.set_item("articulo", r.articulo)?;
    Ok(d)
}

fn dict_resistencias<'py>(py: Python<'py>, r: &ResistenciasAcero) -> PyResult<Bound<'py, PyDict>> {
    let d = PyDict::new(py);
    d.set_item("traccion", dict_resistencia(py, &r.traccion)?)?;
    d.set_item("compresion", dict_resistencia(py, &r.compresion)?)?;
    d.set_item("flexion_x", dict_resistencia(py, &r.flexion_x)?)?;
    d.set_item("flexion_y", dict_resistencia(py, &r.flexion_y)?)?;
    d.set_item("corte_alma", dict_resistencia(py, &r.corte_alma)?)?;
    d.set_item("corte_alas", dict_resistencia(py, &r.corte_alas)?)?;
    let c = &r.compresion_detalle;
    d.set_item("fe", c.fe)?;
    d.set_item("fn", c.fn_)?;
    d.set_item("ae", c.ae)?;
    d.set_item("lp", r.plt.lp)?;
    d.set_item("lr", r.plt.lr)?;
    d.set_item("cv1", r.cv1)?;
    let k = &r.clasificacion;
    let el = |e: &nervi_core::diseno::acero::aisc360::Elemento| {
        (e.lambda, e.lambda_p, e.lambda_r, clase(e.clase))
    };
    let cl = PyDict::new(py);
    cl.set_item("ala_compresion", el(&k.ala_compresion))?;
    cl.set_item("alma_compresion", el(&k.alma_compresion))?;
    cl.set_item("ala_flexion", el(&k.ala_flexion))?;
    cl.set_item("alma_flexion", el(&k.alma_flexion))?;
    cl.set_item("kc", k.kc)?;
    d.set_item("clasificacion", cl)?;
    Ok(d)
}

/// Resistencias disponibles de una barra: diccionario con `traccion`,
/// `compresion`, `flexion_x`, `flexion_y`, `corte_alma`, `corte_alas` (cada uno con
/// `nominal`, `disponible`, `estado` y `articulo`), `fe`, `fn`, `ae`, `lp`, `lr`,
/// `cv1` y `clasificacion`.
#[pyfunction]
pub fn acero_resistencias<'py>(
    py: Python<'py>,
    version: u32,
    perfil_: PyReadonlyArray1<'py, f64>,
    soldado: bool,
    material_: PyReadonlyArray1<'py, f64>,
    datos_: PyReadonlyArray1<'py, f64>,
    metodo_: &str,
) -> PyResult<Bound<'py, PyDict>> {
    verificar_version(version)?;
    let p = perfil(perfil_.as_slice()?, soldado)?;
    let m = material(material_.as_slice()?)?;
    let b = datos(datos_.as_slice()?)?;
    let r = resistencias(&p, &m, &b, metodo(metodo_)?)
        .map_err(|e| PyValueError::new_err(e.to_string()))?;
    dict_resistencias(py, &r)
}

fn codigo(g: Gobierna) -> i64 {
    match g {
        Gobierna::H1a => 0,
        Gobierna::H1b => 1,
        Gobierna::CorteAlma => 2,
        Gobierna::CorteAlas => 3,
    }
}

/// Verifica un lote de barras. `inicio (n+1,)` reparte las filas de
/// `solicitaciones (m, 5)` entre las barras (no decreciente, de 0 a `m`). Devuelve
/// un diccionario con, por barra: `razon`, `fila` (relativa a su primera fila, -1
/// sin filas), `gobierna` (0 H1-1a, 1 H1-1b, 2 corte del alma, 3 corte de las alas;
/// -1 sin filas), `traccion` (0/1), `razon_h1`, `razon_corte_alma`,
/// `razon_corte_alas` y `disponibles (n, 6)`: `[tracción, compresión, Mx, My, V alma,
/// V alas]`.
#[pyfunction]
#[allow(clippy::too_many_arguments)]
pub fn acero_verificar_barras<'py>(
    py: Python<'py>,
    version: u32,
    perfiles: PyReadonlyArray2<'py, f64>,
    soldados: PyReadonlyArray1<'py, bool>,
    materiales: PyReadonlyArray2<'py, f64>,
    datos_: PyReadonlyArray2<'py, f64>,
    solicitaciones: PyReadonlyArray2<'py, f64>,
    inicio: PyReadonlyArray1<'py, i64>,
    metodo_: &str,
) -> PyResult<Bound<'py, PyDict>> {
    verificar_version(version)?;
    let met = metodo(metodo_)?;
    let perfiles = perfiles.as_array();
    let n = perfiles.nrows();
    verificar_forma("perfiles", perfiles.shape(), &[n, N_PERFIL])?;
    let soldados = soldados.as_array();
    verificar_forma("soldados", soldados.shape(), &[n])?;
    let materiales = materiales.as_array();
    verificar_forma("materiales", materiales.shape(), &[n, 4])?;
    let datos_a = datos_.as_array();
    verificar_forma("datos", datos_a.shape(), &[n, 7])?;
    let sol = solicitaciones.as_array();
    let m = sol.nrows();
    verificar_forma("solicitaciones", sol.shape(), &[m, 5])?;
    let inicio = inicio.as_array();
    verificar_forma("inicio", inicio.shape(), &[n + 1])?;

    let mut barras = Vec::with_capacity(n);
    for i in 0..n {
        let fila = |a: numpy::ndarray::ArrayView1<'_, f64>| a.iter().copied().collect::<Vec<f64>>();
        barras.push(BarraAcero {
            perfil: perfil(&fila(perfiles.row(i)), soldados[i])?,
            material: material(&fila(materiales.row(i)))?,
            datos: datos(&fila(datos_a.row(i)))?,
        });
    }
    let filas: Vec<[f64; 5]> = sol
        .rows()
        .into_iter()
        .map(|f| [f[0], f[1], f[2], f[3], f[4]])
        .collect();
    let mut tramos: Vec<&[[f64; 5]]> = Vec::with_capacity(n);
    for i in 0..n {
        let (a, b) = match (usize::try_from(inicio[i]), usize::try_from(inicio[i + 1])) {
            (Ok(a), Ok(b)) if a <= b && b <= m => (a, b),
            _ => {
                return Err(PyValueError::new_err(
                    "'inicio' tiene que ser no decreciente, de 0 a la cantidad de filas",
                ))
            }
        };
        tramos.push(&filas[a..b]);
    }
    if inicio.first().copied() != Some(0) || inicio.last().copied() != Some(crate::indice_i64(m)?) {
        return Err(PyValueError::new_err(
            "'inicio' tiene que empezar en 0 y terminar en la cantidad de filas",
        ));
    }

    let res = verificar_barras(&barras, &tramos, met)
        .map_err(|(i, e)| PyValueError::new_err(format!("barra {i}: {e}")))?;

    let mut razon = Vec::with_capacity(n);
    let mut fila = Vec::with_capacity(n);
    let mut gobierna = Vec::with_capacity(n);
    let mut traccion = Vec::with_capacity(n);
    let mut razon_h1 = Vec::with_capacity(n);
    let mut razon_alma = Vec::with_capacity(n);
    let mut razon_alas = Vec::with_capacity(n);
    let mut disp = Vec::with_capacity(6 * n);
    for r in &res {
        match r.peor {
            Some(p) => {
                let v = p.verificacion;
                razon.push(v.razon);
                fila.push(crate::indice_i64(p.fila)?);
                gobierna.push(codigo(v.gobierna));
                traccion.push(i64::from(v.traccion));
                razon_h1.push(v.razon_h1);
                razon_alma.push(v.razon_corte_alma);
                razon_alas.push(v.razon_corte_alas);
            }
            None => {
                razon.push(0.0);
                fila.push(-1);
                gobierna.push(-1);
                traccion.push(0);
                razon_h1.push(0.0);
                razon_alma.push(0.0);
                razon_alas.push(0.0);
            }
        }
        let s = &r.resistencias;
        disp.extend([
            s.traccion.disponible,
            s.compresion.disponible,
            s.flexion_x.disponible,
            s.flexion_y.disponible,
            s.corte_alma.disponible,
            s.corte_alas.disponible,
        ]);
    }
    let out = PyDict::new(py);
    out.set_item("razon", Array1::from(razon).into_pyarray(py))?;
    out.set_item("fila", Array1::from(fila).into_pyarray(py))?;
    out.set_item("gobierna", Array1::from(gobierna).into_pyarray(py))?;
    out.set_item("traccion", Array1::from(traccion).into_pyarray(py))?;
    out.set_item("razon_h1", Array1::from(razon_h1).into_pyarray(py))?;
    out.set_item(
        "razon_corte_alma",
        Array1::from(razon_alma).into_pyarray(py),
    )?;
    out.set_item(
        "razon_corte_alas",
        Array1::from(razon_alas).into_pyarray(py),
    )?;
    let disp = numpy::ndarray::Array2::from_shape_vec((n, 6), disp)
        .map_err(|e| PyValueError::new_err(e.to_string()))?;
    out.set_item("disponibles", disp.into_pyarray(py))?;
    Ok(out)
}
