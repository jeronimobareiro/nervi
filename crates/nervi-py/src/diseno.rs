// SPDX-License-Identifier: GPL-3.0-or-later
//! Puente PyO3 del diseño según norma (`nervi_core::diseno`).
//!
//! Contrato de datos del diseño, versión [`VERSION_CONTRATO_DISENO`]: ver
//! `docs/contrato-datos.md` §Diseño. Se versiona aparte de los contratos del
//! análisis. Lo usan `nervi.design.aci318.columna` y `nervi.design.aci318.flexion`;
//! no es API pública.

use nervi_core::diseno::columna::{
    capacidades, disenar_tramos, elegir_armadura, seccion_en, verificar, Candidata, FamiliaColumna,
    MaterialColumna, SeccionColumna, Solicitacion, TramoColumna,
};
use nervi_core::diseno::cortante::{
    armadura_cortante, elegir_estribos, separacion_maxima, ErrorCortante, MaterialCortante,
    ResultadoCortante,
};
use nervi_core::diseno::fundacion::zapata::{
    dimensionar_zapata, disenar_zapata, ArmaduraZapata, CriteriosZapata, Direccion, DisenoZapata,
    ErrorZapata, Falla, MaterialZapata, OpcionesDimensionado, Reaccion, TipoAnclaje, Zapata,
};
use nervi_core::diseno::norma::{Aci318_19, Cirsoc201_2005, NormaHormigon};
use nervi_core::diseno::viga::Disposicion;
use nervi_core::diseno::viga::{
    armadura_simple, elegir_barras, resistencia, MaterialViga, ResistenciaFlexion, SeccionViga,
};
use nervi_core::diseno::viga_continua::{
    disenar_vigas, BarraViga, CriteriosVigas, EntradaVigas, EnvolventeVigas, SeccionFlexion,
    VigaFisica,
};
use numpy::ndarray::{Array1, ArrayView2};
use numpy::{IntoPyArray, PyArray1, PyReadonlyArray1, PyReadonlyArray2, PyReadonlyArray3};
use pyo3::exceptions::PyValueError;
use pyo3::prelude::*;
use pyo3::types::PyDict;

use crate::verificar_forma;

/// Versión del contrato de datos del diseño.
pub const VERSION_CONTRATO_DISENO: u32 = 5;

/// Normas de hormigón que el motor sabe calcular (`NormaHormigon::ID`). Todas las
/// funciones de sección (vigas y columnas sueltas) y el diseño por lotes del
/// edificio (`vigas_continuas` y `columnas_tramos`) reciben el argumento `norma`
/// (por defecto ACI 318-19) y eligen el tipo con [`con_norma!`]; el armado barra
/// por barra (`armado_*`) sigue con ACI 318-19.
pub const NORMAS_HORMIGON: [&str; 2] = [Aci318_19::ID, Cirsoc201_2005::ID];

/// Norma de hormigón por defecto de las funciones con argumento `norma`.
const NORMA_POR_DEFECTO: &str = Aci318_19::ID;

/// Norma de hormigón elegida por su identificador.
#[derive(Clone, Copy)]
enum Norma {
    Aci318_19,
    Cirsoc201_2005,
}

fn norma(id: &str) -> PyResult<Norma> {
    match id {
        Aci318_19::ID => Ok(Norma::Aci318_19),
        Cirsoc201_2005::ID => Ok(Norma::Cirsoc201_2005),
        _ => Err(PyValueError::new_err(format!(
            "norma de hormigón {id:?} desconocida para el motor; disponibles: {NORMAS_HORMIGON:?}"
        ))),
    }
}

/// Evalúa `$cuerpo` con `$n` igual al tipo de la norma `$id` (despacho estático:
/// cada rama se compila con su norma, con la misma aritmética que antes).
macro_rules! con_norma {
    ($id:expr, $n:ident => $cuerpo:expr) => {
        match norma($id)? {
            Norma::Aci318_19 => {
                let $n = Aci318_19;
                $cuerpo
            }
            Norma::Cirsoc201_2005 => {
                let $n = Cirsoc201_2005;
                $cuerpo
            }
        }
    };
}

pub(crate) fn verificar_version(version: u32) -> PyResult<()> {
    if version != VERSION_CONTRATO_DISENO {
        return Err(PyValueError::new_err(format!(
            "contrato de datos del diseño v{version} no soportado (el motor espera \
             v{VERSION_CONTRATO_DISENO})"
        )));
    }
    Ok(())
}

fn puntos(nombre: &str, a: ArrayView2<'_, f64>) -> PyResult<Vec<[f64; 2]>> {
    verificar_forma(nombre, a.shape(), &[a.nrows(), 2])?;
    Ok(a.rows().into_iter().map(|f| [f[0], f[1]]).collect())
}

fn seccion(
    contorno: &PyReadonlyArray2<'_, f64>,
    barras: &PyReadonlyArray2<'_, f64>,
    areas: &PyReadonlyArray1<'_, f64>,
) -> PyResult<SeccionColumna> {
    let barras = puntos("barras", barras.as_array())?;
    let areas = areas.as_array().to_vec();
    verificar_forma("areas", &[areas.len()], &[barras.len()])?;
    let contorno = puntos("contorno", contorno.as_array())?;
    if contorno.len() < 3 {
        return Err(PyValueError::new_err(
            "el contorno necesita al menos 3 vértices",
        ));
    }
    Ok(SeccionColumna {
        contorno,
        barras,
        areas,
    })
}

fn solicitaciones(a: &PyReadonlyArray2<'_, f64>) -> PyResult<Vec<Solicitacion>> {
    let a = a.as_array();
    verificar_forma("solicitaciones", a.shape(), &[a.nrows(), 3])?;
    Ok(a.rows().into_iter().map(|f| [f[0], f[1], f[2]]).collect())
}

fn material_con<N: NormaHormigon>(
    fc: f64,
    fy: f64,
    zunchada: bool,
    norma: N,
) -> PyResult<MaterialColumna<N>> {
    if !(fc > 0.0 && fy > 0.0) {
        return Err(PyValueError::new_err("f'c y fy tienen que ser positivos"));
    }
    Ok(MaterialColumna {
        fc,
        fy,
        zunchada,
        norma,
    })
}

fn arreglo<'py>(py: Python<'py>, v: Vec<f64>) -> Bound<'py, PyArray1<f64>> {
    Array1::from(v).into_pyarray(py)
}

/// Resultantes nominales para los ejes neutros `(theta[i], c[i])`: diccionario con
/// `pn` (N), `mz`, `my` (N·mm), `eps_t` y `phi`.
#[pyfunction]
#[pyo3(signature = (version, contorno, barras, areas, fc, fy, zunchada, theta, c, norma=NORMA_POR_DEFECTO))]
#[allow(clippy::too_many_arguments)]
pub fn columna_seccion_en<'py>(
    py: Python<'py>,
    version: u32,
    contorno: PyReadonlyArray2<'py, f64>,
    barras: PyReadonlyArray2<'py, f64>,
    areas: PyReadonlyArray1<'py, f64>,
    fc: f64,
    fy: f64,
    zunchada: bool,
    theta: PyReadonlyArray1<'py, f64>,
    c: PyReadonlyArray1<'py, f64>,
    norma: &str,
) -> PyResult<Bound<'py, PyDict>> {
    verificar_version(version)?;
    let sec = seccion(&contorno, &barras, &areas)?;
    let (theta, c) = (theta.as_array(), c.as_array());
    verificar_forma("c", c.shape(), &[theta.len()])?;
    let r: Vec<_> = con_norma!(norma, n => {
        let mat = material_con(fc, fy, zunchada, n)?;
        theta
            .iter()
            .zip(c.iter())
            .map(|(&t, &c)| seccion_en(&sec, &mat, t, c))
            .collect()
    });
    let out = PyDict::new(py);
    out.set_item("pn", arreglo(py, r.iter().map(|x| x.pn).collect()))?;
    out.set_item("mz", arreglo(py, r.iter().map(|x| x.mz).collect()))?;
    out.set_item("my", arreglo(py, r.iter().map(|x| x.my).collect()))?;
    out.set_item("eps_t", arreglo(py, r.iter().map(|x| x.eps_t).collect()))?;
    out.set_item("phi", arreglo(py, r.iter().map(|x| x.phi).collect()))?;
    Ok(out)
}

/// Resistencia de diseño con `φPn = p_obj[i]` (N) en la dirección `alfa[i]`:
/// `(phi_mn (N·mm), theta, c, ok)`.
#[pyfunction]
#[pyo3(signature = (version, contorno, barras, areas, fc, fy, zunchada, p_obj, alfa, norma=NORMA_POR_DEFECTO))]
#[allow(clippy::too_many_arguments)]
#[allow(clippy::type_complexity)]
pub fn columna_capacidad<'py>(
    py: Python<'py>,
    version: u32,
    contorno: PyReadonlyArray2<'py, f64>,
    barras: PyReadonlyArray2<'py, f64>,
    areas: PyReadonlyArray1<'py, f64>,
    fc: f64,
    fy: f64,
    zunchada: bool,
    p_obj: PyReadonlyArray1<'py, f64>,
    alfa: PyReadonlyArray1<'py, f64>,
    norma: &str,
) -> PyResult<(
    Bound<'py, PyArray1<f64>>,
    Bound<'py, PyArray1<f64>>,
    Bound<'py, PyArray1<f64>>,
    Bound<'py, PyArray1<bool>>,
)> {
    verificar_version(version)?;
    let sec = seccion(&contorno, &barras, &areas)?;
    let pares: Vec<(f64, f64)> = p_obj
        .as_array()
        .iter()
        .copied()
        .zip(alfa.as_array().iter().copied())
        .collect();
    verificar_forma("alfa", &[alfa.as_array().len()], &[p_obj.as_array().len()])?;
    let r = con_norma!(norma, n => {
        let mat = material_con(fc, fy, zunchada, n)?;
        py.detach(|| capacidades(&sec, &mat, &pares))
    });
    Ok((
        arreglo(py, r.iter().map(|x| x.phi_mn).collect()),
        arreglo(py, r.iter().map(|x| x.theta).collect()),
        arreglo(py, r.iter().map(|x| x.c).collect()),
        Array1::from(r.iter().map(|x| x.ok).collect::<Vec<_>>()).into_pyarray(py),
    ))
}

/// Razones demanda/capacidad de `solicitaciones (m, 3)` = `(Pu, Mz, My)` en kN y
/// kN·m: `(phi_mn (kN·m), razon_momento, razon_axial, razon)`.
#[pyfunction]
#[pyo3(signature = (version, contorno, barras, areas, fc, fy, zunchada, solicitaciones_kn, phi_pn_max, phi_pnt, norma=NORMA_POR_DEFECTO))]
#[allow(clippy::too_many_arguments)]
#[allow(clippy::type_complexity)]
pub fn columna_razones<'py>(
    py: Python<'py>,
    version: u32,
    contorno: PyReadonlyArray2<'py, f64>,
    barras: PyReadonlyArray2<'py, f64>,
    areas: PyReadonlyArray1<'py, f64>,
    fc: f64,
    fy: f64,
    zunchada: bool,
    solicitaciones_kn: PyReadonlyArray2<'py, f64>,
    phi_pn_max: f64,
    phi_pnt: f64,
    norma: &str,
) -> PyResult<(
    Bound<'py, PyArray1<f64>>,
    Bound<'py, PyArray1<f64>>,
    Bound<'py, PyArray1<f64>>,
    Bound<'py, PyArray1<f64>>,
)> {
    verificar_version(version)?;
    let sec = seccion(&contorno, &barras, &areas)?;
    let s = solicitaciones(&solicitaciones_kn)?;
    let r = con_norma!(norma, n => {
        let mat = material_con(fc, fy, zunchada, n)?;
        py.detach(|| verificar(&sec, &mat, &s, phi_pn_max, phi_pnt))
    });
    Ok((
        arreglo(py, r.iter().map(|x| x.phi_mn).collect()),
        arreglo(py, r.iter().map(|x| x.momento).collect()),
        arreglo(py, r.iter().map(|x| x.axial).collect()),
        arreglo(py, r.iter().map(|x| x.razon).collect()),
    ))
}

/// Índice de la primera armadura candidata que resiste todas las solicitaciones,
/// o `None`. `barras (K, n, 2)` y `areas (K, n)` traen las K candidatas completadas
/// con barras de área nula; `phi_pn_max` y `phi_pnt` (K,) en kN.
#[pyfunction]
#[pyo3(signature = (version, contorno, barras, areas, phi_pn_max, phi_pnt, fc, fy, zunchada, solicitaciones_kn, norma=NORMA_POR_DEFECTO))]
#[allow(clippy::too_many_arguments)]
pub fn columna_elegir_armadura(
    py: Python<'_>,
    version: u32,
    contorno: PyReadonlyArray2<'_, f64>,
    barras: PyReadonlyArray3<'_, f64>,
    areas: PyReadonlyArray2<'_, f64>,
    phi_pn_max: PyReadonlyArray1<'_, f64>,
    phi_pnt: PyReadonlyArray1<'_, f64>,
    fc: f64,
    fy: f64,
    zunchada: bool,
    solicitaciones_kn: PyReadonlyArray2<'_, f64>,
    norma: &str,
) -> PyResult<Option<usize>> {
    verificar_version(version)?;
    let contorno = puntos("contorno", contorno.as_array())?;
    let candidatas = candidatas(&contorno, &barras, &areas, &phi_pn_max, &phi_pnt)?;
    let s = solicitaciones(&solicitaciones_kn)?;
    Ok(con_norma!(norma, n => {
        let mat = material_con(fc, fy, zunchada, n)?;
        py.detach(|| elegir_armadura(&candidatas, &mat, &s))
    }))
}

/// Candidatas `(K, n)` completadas con barras de área nula, como en
/// [`columna_elegir_armadura`].
fn candidatas(
    contorno: &[[f64; 2]],
    barras: &PyReadonlyArray3<'_, f64>,
    areas: &PyReadonlyArray2<'_, f64>,
    phi_pn_max: &PyReadonlyArray1<'_, f64>,
    phi_pnt: &PyReadonlyArray1<'_, f64>,
) -> PyResult<Vec<Candidata>> {
    let (barras, areas) = (barras.as_array(), areas.as_array());
    let (pmax, pnt) = (phi_pn_max.as_array(), phi_pnt.as_array());
    let (k, n) = (areas.nrows(), areas.ncols());
    verificar_forma("barras", barras.shape(), &[k, n, 2])?;
    verificar_forma("phi_pn_max", pmax.shape(), &[k])?;
    verificar_forma("phi_pnt", pnt.shape(), &[k])?;
    Ok((0..k)
        .map(|i| Candidata {
            seccion: SeccionColumna {
                contorno: contorno.to_vec(),
                barras: (0..n)
                    .map(|j| [barras[[i, j, 0]], barras[[i, j, 1]]])
                    .collect(),
                areas: areas.row(i).to_vec(),
            },
            phi_pn_max: pmax[i],
            phi_pnt: pnt[i],
        })
        .collect())
}

type FamiliaPy<'py> = (
    PyReadonlyArray2<'py, f64>,
    PyReadonlyArray3<'py, f64>,
    PyReadonlyArray2<'py, f64>,
    PyReadonlyArray1<'py, f64>,
    PyReadonlyArray1<'py, f64>,
    f64,
    f64,
    bool,
);

/// Elige y verifica la armadura de todos los tramos de columna del edificio en
/// un solo lote (C5, tanda 3; `nervi_core::diseno::columna::disenar_tramos`).
///
/// `familias` son tuplas `(contorno, barras (K, n, 2), areas (K, n), phi_pn_max
/// (K), phi_pnt (K), fc, fy, zunchada)` como en [`columna_elegir_armadura`];
/// el tramo `t` usa la familia `familia[t]` y las solicitaciones
/// `solicitaciones[inicio[t]..inicio[t + 1]]` (kN, kN·m). Devuelve `elegida`
/// (T,), con −1 si ninguna candidata alcanza, y `phi_mn`, `momento`, `axial` y
/// `razon` (P,) con la candidata elegida (NaN en los tramos sin candidata).
/// `norma` es la norma de hormigón de todas las familias (por defecto ACI 318-19).
#[pyfunction]
#[pyo3(signature = (version, familias, familia, inicio, solicitaciones_kn, norma=NORMA_POR_DEFECTO))]
#[allow(clippy::type_complexity)]
pub fn columnas_tramos<'py>(
    py: Python<'py>,
    version: u32,
    familias: Vec<FamiliaPy<'py>>,
    familia: PyReadonlyArray1<'py, i64>,
    inicio: PyReadonlyArray1<'py, i64>,
    solicitaciones_kn: PyReadonlyArray2<'py, f64>,
    norma: &str,
) -> PyResult<(
    Bound<'py, PyArray1<i64>>,
    Bound<'py, PyArray1<f64>>,
    Bound<'py, PyArray1<f64>>,
    Bound<'py, PyArray1<f64>>,
    Bound<'py, PyArray1<f64>>,
)> {
    verificar_version(version)?;
    let s = solicitaciones(&solicitaciones_kn)?;
    let (familia, inicio) = (familia.as_array(), inicio.as_array());
    let t = familia.len();
    verificar_forma("inicio", inicio.shape(), &[t + 1])?;
    let mut tramos = Vec::with_capacity(t);
    for k in 0..t {
        let (f, a, b) = (familia[k], inicio[k], inicio[k + 1]);
        let f = usize::try_from(f)
            .ok()
            .filter(|&f| f < familias.len())
            .ok_or_else(|| PyValueError::new_err(format!("familia {f} fuera de rango")))?;
        let rango = match (usize::try_from(a), usize::try_from(b)) {
            (Ok(a), Ok(b)) if a <= b && b <= s.len() => a..b,
            _ => {
                return Err(PyValueError::new_err(format!(
                    "solicitaciones {a}..{b} del tramo {k} fuera de rango"
                )))
            }
        };
        tramos.push(TramoColumna {
            familia: f,
            solicitaciones: rango,
        });
    }
    let r = con_norma!(norma, n => {
        let fams = familias
            .iter()
            .map(|(c, b, a, pmax, pnt, fc, fy, z)| {
                let contorno = puntos("contorno", c.as_array())?;
                Ok(FamiliaColumna {
                    candidatas: candidatas(&contorno, b, a, pmax, pnt)?,
                    mat: material_con(*fc, *fy, *z, n)?,
                })
            })
            .collect::<PyResult<Vec<_>>>()?;
        py.detach(|| disenar_tramos(&fams, &tramos, &s))
    });
    let p = s.len();
    let (mut phi_mn, mut momento, mut axial, mut razon) = (
        vec![f64::NAN; p],
        vec![f64::NAN; p],
        vec![f64::NAN; p],
        vec![f64::NAN; p],
    );
    let mut elegida = Vec::with_capacity(t);
    for (tr, res) in tramos.iter().zip(&r) {
        elegida.push(res.elegida.map_or(Ok(-1), crate::indice_i64)?);
        for (i, x) in tr.solicitaciones.clone().zip(&res.razones) {
            phi_mn[i] = x.phi_mn;
            momento[i] = x.momento;
            axial[i] = x.axial;
            razon[i] = x.razon;
        }
    }
    Ok((
        Array1::from(elegida).into_pyarray(py),
        arreglo(py, phi_mn),
        arreglo(py, momento),
        arreglo(py, axial),
        arreglo(py, razon),
    ))
}

// --- Vigas: flexión ----------------------------------------------------------------

type Resistencia8 = (f64, f64, f64, f64, f64, f64, f64, f64);

fn tupla(r: &ResistenciaFlexion) -> Resistencia8 {
    (r.mn, r.phi, r.phi_mn, r.c, r.a, r.eps_t, r.fs, r.fs_comp)
}

/// Resistencia a flexión de una sección rectangular (mm, mm², MPa):
/// `(Mn, φ, φMn, c, a, εt, fs, fs_comp)` con los momentos en kN·m.
#[pyfunction]
#[pyo3(signature = (version, b, d, as_, fc, fy, as_comp, d_comp, dt, norma=NORMA_POR_DEFECTO))]
#[allow(clippy::too_many_arguments)]
pub fn viga_resistencia(
    version: u32,
    b: f64,
    d: f64,
    as_: f64,
    fc: f64,
    fy: f64,
    as_comp: f64,
    d_comp: f64,
    dt: f64,
    norma: &str,
) -> PyResult<Resistencia8> {
    verificar_version(version)?;
    con_norma!(norma, n => {
        let mat = material_viga(fc, fy, n)?;
        Ok(tupla(&resistencia(b, d, as_, &mat, as_comp, d_comp, dt)))
    })
}

/// Armadura simple para `mu` (kN·m) con `εt ≥ lim`: `(As_lim, c_lim, resistencia
/// límite, simple)`, donde `simple` es `None` o `(As_req, As, resistencia)`.
#[pyfunction]
#[pyo3(signature = (version, mu, b, d, dt, fc, fy, lim, norma=NORMA_POR_DEFECTO))]
#[allow(clippy::too_many_arguments)]
#[allow(clippy::type_complexity)]
pub fn viga_armadura_simple(
    version: u32,
    mu: f64,
    b: f64,
    d: f64,
    dt: f64,
    fc: f64,
    fy: f64,
    lim: f64,
    norma: &str,
) -> PyResult<(f64, f64, Resistencia8, Option<(f64, f64, Resistencia8)>)> {
    verificar_version(version)?;
    let f = con_norma!(norma, n => {
        let mat = material_viga(fc, fy, n)?;
        armadura_simple(mu, b, d, dt, &mat, lim)
    });
    Ok((
        f.as_lim,
        f.c_lim,
        tupla(&f.limite),
        f.simple
            .map(|s| (s.as_req, s.as_dis, tupla(&s.resistencia))),
    ))
}

/// Disposición de barras para `mu` (kN·m), o `None`: `(capas, As, d, dt, b_nec,
/// s_libre, As_req, resistencia)`, con las capas como listas de índices en
/// `diametros`.
#[pyfunction]
#[pyo3(signature = (version, mu, b, h, recubrimiento, d_estribo, d_agregado, fc, fy, lim, diametros, max_capas, max_barras, norma=NORMA_POR_DEFECTO))]
#[allow(clippy::too_many_arguments)]
#[allow(clippy::type_complexity)]
pub fn viga_elegir_barras(
    py: Python<'_>,
    version: u32,
    mu: f64,
    b: f64,
    h: f64,
    recubrimiento: f64,
    d_estribo: f64,
    d_agregado: f64,
    fc: f64,
    fy: f64,
    lim: f64,
    diametros: PyReadonlyArray1<'_, f64>,
    max_capas: usize,
    max_barras: usize,
    norma: &str,
) -> PyResult<Option<(Vec<Vec<usize>>, f64, f64, f64, f64, f64, f64, Resistencia8)>> {
    verificar_version(version)?;
    let diametros = diametros.as_array().to_vec();
    if diametros.is_empty() || diametros.iter().any(|&x| x.is_nan() || x <= 0.0) {
        return Err(PyValueError::new_err(
            "los diámetros tienen que ser positivos",
        ));
    }
    let seccion = SeccionViga {
        b,
        h,
        recubrimiento,
        d_estribo,
        d_agregado,
    };
    let r = con_norma!(norma, n => {
        let mat = material_viga(fc, fy, n)?;
        py.detach(|| elegir_barras(mu, &seccion, &mat, lim, &diametros, max_capas, max_barras))
    });
    Ok(r.map(|x| {
        (
            x.capas,
            x.area,
            x.d,
            x.dt,
            x.b_nec,
            x.s_libre,
            x.as_req,
            tupla(&x.resistencia),
        )
    }))
}

fn material_viga<N: NormaHormigon>(fc: f64, fy: f64, norma: N) -> PyResult<MaterialViga<N>> {
    if !(fc > 0.0 && fy > 0.0) {
        return Err(PyValueError::new_err("f'c y fy tienen que ser positivos"));
    }
    Ok(MaterialViga { fc, fy, norma })
}

// --- Cortante de vigas (`nervi_core::diseno::cortante`) -------------------------

/// `(Vu, φ, Vc, Vs_req, Av/s_req, Av/s_min, Av/s, requiere_estribos, s_max,
/// Vu_max_seccion)`, en el orden de `ResultadoCortante` de Python.
type TuplaCortante = (f64, f64, f64, f64, f64, f64, f64, bool, f64, f64);

fn tupla_cortante(r: &ResultadoCortante) -> TuplaCortante {
    (
        r.vu,
        r.phi,
        r.vc,
        r.vs_req,
        r.av_s_req,
        r.av_s_min,
        r.av_s,
        r.requiere_estribos,
        r.s_max,
        r.vu_max_seccion,
    )
}

fn material_cortante<N: NormaHormigon>(
    fc: f64,
    fyt: f64,
    lam: f64,
    norma: N,
) -> PyResult<MaterialCortante<N>> {
    if !(fc > 0.0 && fyt > 0.0 && lam > 0.0) {
        return Err(PyValueError::new_err(
            "f'c, fyt y λ tienen que ser positivos",
        ));
    }
    Ok(MaterialCortante {
        fc,
        fyt,
        lam,
        norma,
    })
}

/// El error de cortante como `ValueError((tipo, a, b))`; el mensaje lo arma
/// Python, que es quien conoce los artículos que cita.
fn error_cortante(e: ErrorCortante) -> PyErr {
    match e {
        ErrorCortante::Fyt { fyt, maximo } => PyValueError::new_err(("fyt", fyt, maximo)),
        ErrorCortante::Seccion { vu, vu_max } => PyValueError::new_err(("seccion", vu, vu_max)),
        ErrorCortante::SinEstribo => PyValueError::new_err(("sin_estribo", 0.0, 0.0)),
    }
}

/// Estribos necesarios para `vu` (kN) en una sección `b` × `d` (mm).
#[pyfunction]
#[pyo3(signature = (version, vu, b, d, fc, fyt, lam, rho_w=None, norma=NORMA_POR_DEFECTO))]
#[allow(clippy::too_many_arguments)]
pub fn viga_armadura_cortante(
    version: u32,
    vu: f64,
    b: f64,
    d: f64,
    fc: f64,
    fyt: f64,
    lam: f64,
    rho_w: Option<f64>,
    norma: &str,
) -> PyResult<TuplaCortante> {
    verificar_version(version)?;
    con_norma!(norma, n => {
        let m = material_cortante(fc, fyt, lam, n)?;
        armadura_cortante(&m, vu, b, d, rho_w)
            .map(|r| tupla_cortante(&r))
            .map_err(error_cortante)
    })
}

/// Estribos elegidos: `None` si no hacen falta, o `(diámetro, ramas, s, Av,
/// Av/s, Vs, φVn, requerido)`.
#[pyfunction]
#[pyo3(signature = (version, vu, b, d, fc, fyt, lam, rho_w, diametros, ramas, s_min, paso, norma=NORMA_POR_DEFECTO))]
#[allow(clippy::too_many_arguments)]
#[allow(clippy::type_complexity)]
pub fn viga_elegir_estribos(
    version: u32,
    vu: f64,
    b: f64,
    d: f64,
    fc: f64,
    fyt: f64,
    lam: f64,
    rho_w: Option<f64>,
    diametros: Vec<u32>,
    ramas: Vec<u32>,
    s_min: f64,
    paso: f64,
    norma: &str,
) -> PyResult<Option<(u32, u32, f64, f64, f64, f64, f64, TuplaCortante)>> {
    verificar_version(version)?;
    if paso.is_nan() || paso <= 0.0 {
        return Err(PyValueError::new_err(
            "el paso de los estribos tiene que ser positivo",
        ));
    }
    let r = con_norma!(norma, n => {
        let m = material_cortante(fc, fyt, lam, n)?;
        elegir_estribos(&m, vu, b, d, rho_w, &diametros, &ramas, s_min, paso)
            .map_err(error_cortante)?
    });
    Ok(r.map(|e| {
        (
            e.diametro,
            e.ramas,
            e.s,
            e.av,
            e.av_s,
            e.vs,
            e.phi_vn,
            tupla_cortante(&e.requerido),
        )
    }))
}

/// Separación máxima de estribos verticales, mm, con `vs` en kN.
#[pyfunction]
#[pyo3(signature = (version, vs, b, d, fc, norma=NORMA_POR_DEFECTO))]
pub fn viga_separacion_maxima(
    version: u32,
    vs: f64,
    b: f64,
    d: f64,
    fc: f64,
    norma: &str,
) -> PyResult<f64> {
    verificar_version(version)?;
    con_norma!(norma, n => {
        let m = material_cortante(fc, 1.0, 1.0, n)?;
        Ok(separacion_maxima(&m, vs, b, d))
    })
}

// --- Vigas continuas del edificio (`nervi_core::diseno::viga_continua`) ----------

type TuplaDisposicion = (Vec<Vec<usize>>, f64, f64, f64, f64, f64, f64, Resistencia8);

fn tupla_disposicion(x: &Disposicion) -> TuplaDisposicion {
    (
        x.capas.clone(),
        x.area,
        x.d,
        x.dt,
        x.b_nec,
        x.s_libre,
        x.as_req,
        tupla(&x.resistencia),
    )
}

fn rangos(nombre: &str, offsets: &[i64], total: usize) -> PyResult<Vec<std::ops::Range<usize>>> {
    let extremos = || {
        PyValueError::new_err(format!(
            "'{nombre}' tiene que empezar en 0 y terminar en {total}"
        ))
    };
    let (Some(&primero), Some(&ultimo)) = (offsets.first(), offsets.last()) else {
        return Err(extremos());
    };
    if primero != 0 || usize::try_from(ultimo).ok() != Some(total) {
        return Err(extremos());
    }
    offsets
        .windows(2)
        .map(|w| match (usize::try_from(w[0]), usize::try_from(w[1])) {
            // Empieza en 0 y crece estrictamente: ningún extremo es negativo.
            (Ok(a), Ok(b)) if b > a => Ok(a..b),
            _ => Err(PyValueError::new_err(format!(
                "'{nombre}' tiene que crecer estrictamente"
            ))),
        })
        .collect()
}

/// Diseña en un lote las vigas continuas del edificio. Ver
/// `nervi.design.edificio.disenar_vigas`, que es quien la usa. `norma` es la norma
/// de hormigón (por defecto ACI 318-19).
#[pyfunction]
#[pyo3(signature = (version, b, h, fc, barras_de_viga, estaciones_de_barra, cara_i, cara_j, x, mz_max, mz_min, vy_max, vy_min, recubrimiento, d_estribo, d_agregado, fy, fyt, lam, eps_t_min, diametros, max_capas, max_barras, diametros_estribo, ramas, s_min, paso, seccion_critica_a_d, norma=NORMA_POR_DEFECTO))]
#[allow(clippy::too_many_arguments)]
pub fn vigas_continuas<'py>(
    py: Python<'py>,
    version: u32,
    b: PyReadonlyArray1<'py, f64>,
    h: PyReadonlyArray1<'py, f64>,
    fc: PyReadonlyArray1<'py, f64>,
    barras_de_viga: PyReadonlyArray1<'py, i64>,
    estaciones_de_barra: PyReadonlyArray1<'py, i64>,
    cara_i: PyReadonlyArray1<'py, bool>,
    cara_j: PyReadonlyArray1<'py, bool>,
    x: PyReadonlyArray1<'py, f64>,
    mz_max: PyReadonlyArray1<'py, f64>,
    mz_min: PyReadonlyArray1<'py, f64>,
    vy_max: PyReadonlyArray1<'py, f64>,
    vy_min: PyReadonlyArray1<'py, f64>,
    recubrimiento: f64,
    d_estribo: f64,
    d_agregado: f64,
    fy: f64,
    fyt: f64,
    lam: f64,
    eps_t_min: f64,
    diametros: PyReadonlyArray1<'py, f64>,
    max_capas: usize,
    max_barras: usize,
    diametros_estribo: Vec<u32>,
    ramas: Vec<u32>,
    s_min: f64,
    paso: f64,
    seccion_critica_a_d: bool,
    norma: &str,
) -> PyResult<Bound<'py, pyo3::types::PyList>> {
    verificar_version(version)?;
    let (b, h, fc) = (b.as_slice()?, h.as_slice()?, fc.as_slice()?);
    let nv = b.len();
    if h.len() != nv || fc.len() != nv {
        return Err(PyValueError::new_err(
            "'b', 'h' y 'fc' tienen que tener el mismo largo",
        ));
    }
    let (cara_i, cara_j) = (cara_i.as_slice()?, cara_j.as_slice()?);
    let nb = cara_i.len();
    if cara_j.len() != nb {
        return Err(PyValueError::new_err(
            "'cara_i' y 'cara_j' tienen que tener el mismo largo",
        ));
    }
    let env = EnvolventeVigas {
        x: x.as_slice()?,
        mz_max: mz_max.as_slice()?,
        mz_min: mz_min.as_slice()?,
        vy_max: vy_max.as_slice()?,
        vy_min: vy_min.as_slice()?,
    };
    let ne = env.x.len();
    if [env.mz_max, env.mz_min, env.vy_max, env.vy_min]
        .iter()
        .any(|a| a.len() != ne)
    {
        return Err(PyValueError::new_err(
            "la envolvente tiene arreglos de largos distintos",
        ));
    }
    let rv = rangos("barras_de_viga", barras_de_viga.as_slice()?, nb)?;
    let re = rangos("estaciones_de_barra", estaciones_de_barra.as_slice()?, ne)?;
    if rv.len() != nv || re.len() != nb {
        return Err(PyValueError::new_err(
            "la cantidad de vigas o de barras no coincide",
        ));
    }
    if b.iter().chain(h).chain(fc).any(|&v| v.is_nan() || v <= 0.0) {
        return Err(PyValueError::new_err("b, h y f'c tienen que ser positivos"));
    }
    let diametros = diametros.as_array().to_vec();
    if diametros.is_empty() || diametros.iter().any(|&v| v.is_nan() || v <= 0.0) {
        return Err(PyValueError::new_err(
            "los diámetros tienen que ser positivos",
        ));
    }
    if paso.is_nan() || paso <= 0.0 {
        return Err(PyValueError::new_err(
            "el paso de los estribos tiene que ser positivo",
        ));
    }
    let vigas: Vec<VigaFisica> = (0..nv)
        .map(|k| VigaFisica {
            seccion: SeccionViga {
                b: b[k],
                h: h[k],
                recubrimiento,
                d_estribo,
                d_agregado,
            },
            fc: fc[k],
            barras: rv[k].clone(),
        })
        .collect();
    let barras: Vec<BarraViga> = (0..nb)
        .map(|k| BarraViga {
            estaciones: re[k].clone(),
            cara_i: cara_i[k],
            cara_j: cara_j[k],
        })
        .collect();
    let entrada = EntradaVigas {
        vigas: &vigas,
        barras: &barras,
        envolvente: env,
    };
    let resultados = con_norma!(norma, n => {
        let criterios = CriteriosVigas {
            norma: n,
            fy,
        fyt,
        lam,
        eps_t_min,
        diametros: &diametros,
        max_capas,
        max_barras,
        diametros_estribo: &diametros_estribo,
        ramas: &ramas,
        s_min,
        paso,
        seccion_critica_a_d,
        };
        py.detach(|| disenar_vigas(&entrada, &criterios))
    });
    let salida = pyo3::types::PyList::empty(py);
    for r in resultados {
        let flex = |s: &SeccionFlexion| {
            (
                s.mu,
                s.estacion,
                s.requerida,
                s.disposicion.as_ref().map(tupla_disposicion),
            )
        };
        let apoyos: Vec<_> = r.apoyos.iter().map(flex).collect();
        let inferior: Vec<_> = r.inferior.iter().map(flex).collect();
        let cortante = pyo3::types::PyList::empty(py);
        for c in &r.cortante {
            let estribos = match &c.estribos {
                Ok(Some(e)) => (
                    "estribos",
                    Some((
                        e.diametro,
                        e.ramas,
                        e.s,
                        e.av,
                        e.av_s,
                        e.vs,
                        e.phi_vn,
                        tupla_cortante(&e.requerido),
                    )),
                    None,
                ),
                Ok(None) => ("ninguno", None, c.sin_estribos.as_ref().map(tupla_cortante)),
                Err(ErrorCortante::Seccion { vu, vu_max }) => (
                    "seccion",
                    None,
                    Some((*vu, 0.0, *vu_max, 0.0, 0.0, 0.0, 0.0, false, 0.0, 0.0)),
                ),
                Err(ErrorCortante::Fyt { .. }) => ("fyt", None, None),
                Err(ErrorCortante::SinEstribo) => ("sin_estribo", None, None),
            };
            cortante.append((c.vu, c.x, c.estacion, c.de_maximo, c.d, c.rho_w, estribos))?;
        }
        salida.append((apoyos, inferior, cortante))?;
    }
    Ok(salida)
}

// --- Zapatas aisladas (`nervi_core::diseno::fundacion`) -------------------------

/// Reacciones `(n, 5)` con columnas `[Rx, Ry, Rz, Mx, My]` (kN, kN·m).
fn reacciones(nombre: &str, a: &PyReadonlyArray2<'_, f64>) -> PyResult<Vec<Reaccion>> {
    let a = a.as_array();
    verificar_forma(nombre, a.shape(), &[a.nrows(), 5])?;
    Ok(a.rows()
        .into_iter()
        .map(|f| Reaccion {
            fx: f[0],
            fy: f[1],
            fz: f[2],
            mx: f[3],
            my: f[4],
        })
        .collect())
}

fn nombre_direccion(d: Direccion) -> &'static str {
    match d {
        Direccion::X => "x",
        Direccion::Y => "y",
    }
}

fn dict_armadura<'py>(py: Python<'py>, a: &ArmaduraZapata) -> PyResult<Bound<'py, PyDict>> {
    let out = PyDict::new(py);
    out.set_item("direccion", nombre_direccion(a.direccion))?;
    out.set_item("inferior", a.inferior)?;
    out.set_item("diametro", a.diametro)?;
    out.set_item("n", a.n)?;
    out.set_item("separacion", a.separacion)?;
    out.set_item("area", a.area)?;
    out.set_item("as_req", a.as_req)?;
    out.set_item("as_min", a.as_min)?;
    out.set_item("d", a.d)?;
    out.set_item("mu", a.mu)?;
    out.set_item("phi_mn", a.phi_mn)?;
    let tipo = match a.anclaje.tipo {
        TipoAnclaje::Recto => "recto",
        TipoAnclaje::Gancho => "gancho",
        TipoAnclaje::Insuficiente => "insuficiente",
    };
    out.set_item(
        "anclaje",
        (tipo, a.anclaje.disponible, a.anclaje.ld, a.anclaje.ldh),
    )?;
    out.set_item(
        "banda",
        a.banda
            .map(|b| (b.gamma_s, b.ancho, b.n_banda, b.s_banda, b.s_fuera)),
    )?;
    Ok(out)
}

/// El diseño como diccionario; lo lee `nervi.design.zapatas`.
fn dict_zapata<'py>(py: Python<'py>, r: &DisenoZapata) -> PyResult<Bound<'py, PyDict>> {
    let z = &r.zapata;
    let out = PyDict::new(py);
    out.set_item("zapata", (z.bx, z.by, z.h, z.cx, z.cy, z.x_col, z.y_col))?;
    let suelo: Vec<_> = r
        .suelo
        .iter()
        .map(|s| (s.combinacion, s.n, s.ex, s.ey, s.q_max, s.q_min, s.fraccion))
        .collect();
    out.set_item("suelo", suelo)?;
    out.set_item("razon_suelo", r.razon_suelo)?;
    for (clave, a) in [("armadura_x", &r.armadura_x), ("armadura_y", &r.armadura_y)] {
        match a {
            Some(a) => out.set_item(clave, dict_armadura(py, a)?)?,
            None => out.set_item(clave, py.None())?,
        }
    }
    for (clave, v) in [("cortante_x", &r.cortante_x), ("cortante_y", &r.cortante_y)] {
        out.set_item(clave, v.map(|v| (v.vu, v.phi_vc, v.combinacion)))?;
    }
    out.set_item(
        "punzonado",
        r.punzonado
            .map(|p| (p.vu, p.vu_max, p.phi_vc, p.b0, p.d, p.alfa_s, p.combinacion)),
    )?;
    let fallas: Vec<(String, String, usize)> = r
        .fallas
        .iter()
        .map(|f| match f {
            Falla::Suelo { combinacion } => ("suelo".into(), String::new(), *combinacion),
            Falla::Contacto {
                combinacion,
                mayorada,
                error,
            } => (
                if *mayorada {
                    "contacto_mayorada".into()
                } else {
                    "contacto_servicio".into()
                },
                error.to_string(),
                *combinacion,
            ),
            Falla::AlturaUtil => ("altura_util".into(), String::new(), 0),
            Falla::Punzonado => ("punzonado".into(), String::new(), 0),
            Falla::Cortante(d) => ("cortante".into(), nombre_direccion(*d).into(), 0),
            Falla::Flexion(d) => ("flexion".into(), nombre_direccion(*d).into(), 0),
            Falla::Anclaje(d) => ("anclaje".into(), nombre_direccion(*d).into(), 0),
        })
        .collect();
    out.set_item("fallas", fallas)?;
    Ok(out)
}

/// `(q_adm, γ_hormigón, q_sobre, recubrimiento, d_agregado, separación práctica,
/// sin efecto de tamaño)`.
type TuplaCriterios = (f64, f64, f64, f64, f64, f64, bool);

fn criterios_zapata(c: TuplaCriterios, diametros: &[f64]) -> CriteriosZapata<'_> {
    CriteriosZapata {
        q_adm: c.0,
        gamma_hormigon: c.1,
        q_sobre: c.2,
        recubrimiento: c.3,
        diametros,
        d_agregado: c.4,
        separacion_practica: c.5,
        sin_tamano: c.6,
    }
}

fn error_zapata(e: ErrorZapata) -> PyErr {
    PyValueError::new_err(e.to_string())
}

/// Verifica y arma una zapata aislada `(bx, by, h, cx, cy, x_col, y_col)` (m) con
/// las reacciones de servicio (suelo) y mayoradas (hormigón).
#[pyfunction]
#[pyo3(signature = (version, zapata, fc, fy, lam, criterios, diametros, servicio, mayoradas, norma=NORMA_POR_DEFECTO))]
#[allow(clippy::too_many_arguments)]
pub fn zapata_disenar<'py>(
    py: Python<'py>,
    version: u32,
    zapata: (f64, f64, f64, f64, f64, f64, f64),
    fc: f64,
    fy: f64,
    lam: f64,
    criterios: TuplaCriterios,
    diametros: Vec<f64>,
    servicio: PyReadonlyArray2<'py, f64>,
    mayoradas: PyReadonlyArray2<'py, f64>,
    norma: &str,
) -> PyResult<Bound<'py, PyDict>> {
    verificar_version(version)?;
    let (bx, by, h, cx, cy, x_col, y_col) = zapata;
    let z = Zapata {
        bx,
        by,
        h,
        cx,
        cy,
        x_col,
        y_col,
    };
    let c = criterios_zapata(criterios, &diametros);
    let (s, m) = (
        reacciones("servicio", &servicio)?,
        reacciones("mayoradas", &mayoradas)?,
    );
    let r = con_norma!(norma, n => {
        let mat = MaterialZapata { fc, fy, lam, norma: n };
        disenar_zapata(&z, &mat, &c, &s, &m)
    })
    .map_err(error_zapata)?;
    dict_zapata(py, &r)
}

/// Dimensiona una zapata centrada bajo una columna `cx` × `cy` (m): la menor base
/// con la relación `by/bx` y el paso dados que verifica el suelo y la menor altura
/// que cumple el hormigón.
#[pyfunction]
#[pyo3(signature = (version, cx, cy, fc, fy, lam, criterios, diametros, relacion, paso, h_min, servicio, mayoradas, norma=NORMA_POR_DEFECTO))]
#[allow(clippy::too_many_arguments)]
pub fn zapata_dimensionar<'py>(
    py: Python<'py>,
    version: u32,
    cx: f64,
    cy: f64,
    fc: f64,
    fy: f64,
    lam: f64,
    criterios: TuplaCriterios,
    diametros: Vec<f64>,
    relacion: f64,
    paso: f64,
    h_min: f64,
    servicio: PyReadonlyArray2<'py, f64>,
    mayoradas: PyReadonlyArray2<'py, f64>,
    norma: &str,
) -> PyResult<Bound<'py, PyDict>> {
    verificar_version(version)?;
    let c = criterios_zapata(criterios, &diametros);
    let o = OpcionesDimensionado {
        relacion,
        paso,
        h_min,
    };
    let (s, m) = (
        reacciones("servicio", &servicio)?,
        reacciones("mayoradas", &mayoradas)?,
    );
    let r = con_norma!(norma, n => {
        let mat = MaterialZapata { fc, fy, lam, norma: n };
        dimensionar_zapata(cx, cy, &mat, &c, &o, &s, &m)
    })
    .map_err(error_zapata)?;
    dict_zapata(py, &r)
}
