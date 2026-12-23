// SPDX-License-Identifier: GPL-3.0-or-later
//! Análisis de segundo orden del pórtico espacial (C6, issue #19): análisis
//! P-Δ por combinación, carga crítica de pandeo por autovalores y fuerzas de
//! corte de piso para el índice de estabilidad.
//!
//! ## Análisis P-Δ
//!
//! Cada combinación se resuelve aparte, porque el análisis deja de ser lineal y
//! no vale la superposición. Las cargas de la combinación se suman en un solo
//! caso ([`caso_combinado`]) y se resuelve `[K + Kg(N)] {u} = {P}` (McGuire,
//! Gallagher y Ziemian, *Matrix Structural Analysis*, 2.ª ed., Wiley 2000,
//! §8.2, ec. 8.3, con la carga entera en un solo paso) con la matriz
//! geométrica P-Δ de cada barra
//! ([`geometrica_pdelta_local`](crate::espacial::elemento::geometrica_pdelta_local),
//! ec. 9.9). Como `Kg` depende de los axiles `N` y los axiles de los
//! desplazamientos, se itera: el primer paso es el análisis lineal; cada paso
//! siguiente arma `Kg` con los axiles del anterior y vuelve a resolver, hasta
//! que ningún axil cambia más de [`TOLERANCIA_PDELTA`] por el mayor axil de la
//! estructura. Los resultados son los del último paso, con la `Kg` de los
//! axiles con que se armó (guardados en
//! [`ResultadosCaso3d::axiles_geometricos`]).
//!
//! Las fuerzas de extremo y las reacciones equilibran las cargas en la
//! geometría deformada (la cuerda de cada barra gira). Los diagramas se
//! calculan con las fuerzas referidas a la cuerda: los momentos de extremo son
//! los mismos y los cortantes del diagrama son los perpendiculares a la cuerda
//! (ver `Resultados3d::seccion`).
//!
//! Si la carga de una combinación supera la crítica, `K + Kg` deja de ser
//! definida positiva y el análisis devuelve [`ErrorNervi::Inestabilidad`].
//!
//! ## Carga crítica
//!
//! [`analizar_pandeo_3d`] resuelve `([K] + λ[Kg]) {Δ} = 0` (McGuire, op. cit.,
//! ec. 8.6) con los axiles de un análisis lineal de la combinación de
//! referencia: `λ` es el factor por el que hay que multiplicar esas cargas para
//! llegar a la crítica, y `{Δ}` la forma de pandeo. Con
//! [`MatrizGeometrica::Consistente`] usa la ec. 9.18, que converge a la carga de
//! Euler al dividir las barras; con [`MatrizGeometrica::PDelta`], la misma
//! matriz del análisis P-Δ (ec. 9.9). Se calcula con Lanczos sobre `K⁻¹ Kg`
//! con el producto interno de `K` (simétrico en ese producto), reortogonalización
//! completa y bloqueo, el mismo método del análisis modal (`dinamica`).

use faer::linalg::solvers::Solve;
use faer::sparse::{SparseColMat, Triplet};
use faer::{Mat, Side};
use rayon::prelude::*;

use crate::error::{ErrorNervi, Resultado};
use crate::espacial::analisis::{
    analizar_3d, analizar_con_barras, gdl_barra, rigidez_reducida, Resultados3d, ResultadosCaso3d,
};
use crate::espacial::dinamica::lanczos;
use crate::espacial::elemento::{
    geometrica_consistente_local, geometrica_pdelta_local, matriz_a_nudos, rigidez_a_global_3d,
    sumar_geometrica_brazos, BarraAnalisis3d, Mat12,
};
use crate::espacial::modelo::{CargaBarra3d, CasoCarga3d, Modelo3d, TipoCargaBarra3d};
use crate::espacial::restricciones::Restricciones;
use crate::solucion::resolver_sistema;

/// Cambio relativo máximo de los axiles entre dos pasos del análisis P-Δ para
/// darlo por convergido: `max |N_k+1 - N_k| ≤ TOLERANCIA_PDELTA · max |N|`.
/// Está a unas pocas veces el redondeo de los axiles calculados en doble
/// precisión: lo que queda después es ruido de redondeo, no un cambio de la
/// solución.
pub const TOLERANCIA_PDELTA: f64 = 1e-12;
/// Pasos máximos del análisis P-Δ. Lejos de la carga crítica la iteración
/// converge en pocos pasos (el axil apenas cambia por el segundo orden); el
/// máximo solo corta una iteración que no converge.
pub const MAX_ITERACIONES_PDELTA: usize = 100;

/// Matriz geométrica para el análisis de pandeo.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum MatrizGeometrica {
    /// Ec. 9.9 de McGuire: giro de la cuerda (P-Δ), la del análisis de segundo
    /// orden.
    PDelta,
    /// Ec. 9.18 de McGuire: flexión con funciones cúbicas, axil y torsión
    /// (incluye P-δ). En las barras con liberaciones se usa la P-Δ (ver
    /// [`analizar_pandeo_3d`]).
    Consistente,
}

/// Resultados del análisis P-Δ de varias combinaciones.
#[derive(Clone, Debug)]
pub struct ResultadosPDelta3d {
    /// Un caso por combinación, en el orden dado. Sus diagramas, envolventes y
    /// secciones se piden como los de cualquier caso; `barras` son las del
    /// análisis lineal (la parte geométrica de cada combinación está en
    /// `axiles_geometricos` de cada caso).
    pub resultados: Resultados3d,
    /// Pasos que hicieron falta en cada combinación, contando el lineal.
    pub iteraciones: Vec<usize>,
}

/// Resultados del análisis de pandeo de una combinación de referencia.
#[derive(Clone, Debug)]
pub struct ResultadosPandeo3d {
    /// Factores de carga crítica `λ`, de menor a mayor (solo los positivos).
    pub factores: Vec<f64>,
    /// Forma de pandeo de cada factor, por nudo `[ux, uy, uz, rx, ry, rz]`,
    /// escalada para que la mayor traslación valga 1 (con signo positivo).
    pub modos: Vec<Vec<[f64; 6]>>,
    /// Axil de cada barra de la combinación de referencia (positivo en
    /// tracción), con el que se armó `Kg`.
    pub axiles: Vec<f64>,
    /// Número de condición de `K` (ver [`crate::solucion`]).
    pub condicion: f64,
}

/// Un caso con las cargas de la combinación `Σ factores[c] · caso c` (cargas
/// nodales, de barra y desplazamientos impuestos multiplicados por su factor).
pub fn caso_combinado(modelo: &Modelo3d, factores: &[f64], nombre: &str) -> CasoCarga3d {
    let mut caso = CasoCarga3d::new(nombre);
    for (c, &f) in factores.iter().enumerate().take(modelo.casos.len()) {
        if f == 0.0 {
            continue;
        }
        let origen = &modelo.casos[c];
        caso.nodales
            .extend(origen.nodales.iter().map(|(n, v)| (*n, v.map(|x| f * x))));
        caso.en_barras
            .extend(origen.en_barras.iter().map(|cb| escalar_carga(cb, f)));
        caso.desplazamientos_impuestos.extend(
            origen
                .desplazamientos_impuestos
                .iter()
                .map(|(n, v)| (*n, v.map(|x| f * x))),
        );
    }
    caso
}

fn escalar_carga(cb: &CargaBarra3d, f: f64) -> CargaBarra3d {
    let tipo = match cb.tipo {
        TipoCargaBarra3d::Uniforme { q } => TipoCargaBarra3d::Uniforme {
            q: q.map(|x| f * x),
        },
        TipoCargaBarra3d::Puntual { a, p } => TipoCargaBarra3d::Puntual {
            a,
            p: p.map(|x| f * x),
        },
        TipoCargaBarra3d::Trapezoidal { a, b, q1, q2 } => TipoCargaBarra3d::Trapezoidal {
            a,
            b,
            q1: q1.map(|x| f * x),
            q2: q2.map(|x| f * x),
        },
    };
    CargaBarra3d { tipo, ..*cb }
}

/// Axil medio de la parte flexible de cada barra, positivo en tracción:
/// `(Fx_j - Fx_i) / 2` con las fuerzas de extremo sobre la barra.
fn axiles(rc: &ResultadosCaso3d) -> Vec<f64> {
    rc.fuerzas_extremo
        .iter()
        .map(|f| 0.5 * (f[6] - f[0]))
        .collect()
}

/// Análisis P-Δ de cada combinación (`combinaciones[k]` son los factores de la
/// combinación `k`, uno por caso del modelo). Las combinaciones se resuelven en
/// paralelo; el resultado no depende de la cantidad de hilos.
pub fn analizar_pdelta_3d(
    modelo: &Modelo3d,
    combinaciones: &[Vec<f64>],
) -> Resultado<ResultadosPDelta3d> {
    modelo.validar()?;
    let geometria = modelo
        .barras
        .iter()
        .map(|b| Ok((modelo.longitud(b), modelo.ejes_barra(b)?)))
        .collect::<Resultado<Vec<_>>>()?;
    let barras_con = |n: &[f64]| -> Resultado<Vec<BarraAnalisis3d>> {
        modelo
            .barras
            .iter()
            .zip(&geometria)
            .zip(n)
            .map(|((b, (l, ejes)), &nk)| BarraAnalisis3d::con_axil_geometrico(b, *l, *ejes, nk))
            .collect()
    };
    let lineales = barras_con(&vec![0.0; modelo.barras.len()])?;
    let por_combinacion = combinaciones
        .par_iter()
        .enumerate()
        .map(|(k, factores)| -> Resultado<(Resultados3d, usize)> {
            let mut m = Modelo3d {
                casos: Vec::new(),
                ..modelo.clone()
            };
            m.casos.push(caso_combinado(
                modelo,
                factores,
                &format!("combinación {k}"),
            ));
            // Paso 1: análisis lineal.
            let mut res = analizar_con_barras(&m, lineales.clone())?;
            let mut n_usado = vec![0.0; modelo.barras.len()];
            let mut n = axiles(&res.casos[0]);
            for paso in 2..=MAX_ITERACIONES_PDELTA {
                res = analizar_con_barras(&m, barras_con(&n)?).map_err(|e| match e {
                    // Con la matriz geométrica, un GDL cargado puede quedar sin rigidez
                    // (diagonal nula o negativa): también es la carga sobre la crítica.
                    ErrorNervi::Mecanismo(_)
                    | ErrorNervi::MalCondicionada { .. }
                    | ErrorNervi::CargaSinRigidez { .. } => ErrorNervi::Inestabilidad(format!(
                        "con las cargas de la combinación {k}, la rigidez con el efecto \
                             P-Δ no es definida positiva: la carga supera la crítica de pandeo \
                             de la estructura (o está muy cerca); revisar la rigidez lateral"
                    )),
                    otro => otro,
                })?;
                n_usado.clone_from(&n);
                let nuevo = axiles(&res.casos[0]);
                let escala = nuevo.iter().fold(0.0_f64, |a, v| a.max(v.abs()));
                let cambio = nuevo
                    .iter()
                    .zip(&n)
                    .fold(0.0_f64, |a, (x, y)| a.max((x - y).abs()));
                if !cambio.is_finite() {
                    break;
                }
                if cambio <= TOLERANCIA_PDELTA * escala {
                    res.casos[0].axiles_geometricos = n_usado;
                    return Ok((res, paso));
                }
                n = nuevo;
            }
            Err(ErrorNervi::Numerico(format!(
                "el análisis P-Δ de la combinación {k} no convergió en \
                 {MAX_ITERACIONES_PDELTA} pasos: la carga está muy cerca de la crítica"
            )))
        })
        .collect::<Resultado<Vec<_>>>()?;
    let mut casos = Vec::with_capacity(combinaciones.len());
    let mut iteraciones = Vec::with_capacity(combinaciones.len());
    let mut condicion: f64 = 1.0;
    let mut gdl_sin_rigidez = Vec::new();
    for (mut r, pasos) in por_combinacion {
        condicion = condicion.max(r.condicion);
        if gdl_sin_rigidez.is_empty() {
            gdl_sin_rigidez = std::mem::take(&mut r.gdl_sin_rigidez);
        }
        casos.extend(r.casos);
        iteraciones.push(pasos);
    }
    Ok(ResultadosPDelta3d {
        resultados: Resultados3d {
            casos,
            gdl_sin_rigidez,
            barras: lineales,
            condicion,
        },
        iteraciones,
    })
}

/// Matriz geométrica de la barra en ejes globales, referida a los nudos.
fn geometrica_global(
    ba: &BarraAnalisis3d,
    modelo: &Modelo3d,
    barra: usize,
    n: f64,
    matriz: MatrizGeometrica,
) -> Resultado<Mat12> {
    // La P-Δ solo toca los desplazamientos transversales: con los giros (o el
    // axil o la torsión) liberados, condensar K + λKg es lo mismo que condensar
    // K y sumar λKg. La consistente toca los giros, y con giros liberados la
    // condensación dependería de λ: en esas barras se usa la P-Δ.
    if ba.liberados.iter().any(|d| matches!(d % 6, 1 | 2)) {
        return Err(ErrorNervi::ModeloInvalido(format!(
            "la barra {barra} tiene liberado un cortante: el análisis de pandeo no lo admite"
        )));
    }
    let b = &modelo.barras[barra];
    let kg = match matriz {
        MatrizGeometrica::Consistente if ba.liberados.is_empty() => {
            geometrica_consistente_local(n, ba.l, b.a, b.iy + b.iz)
        }
        _ => geometrica_pdelta_local(n, ba.l),
    };
    let mut kg = matriz_a_nudos(&ba.brazos, &rigidez_a_global_3d(&ba.ejes, &kg));
    sumar_geometrica_brazos(&mut kg, &ba.brazos, &ba.ejes, n);
    Ok(kg)
}

/// Factores de carga crítica y formas de pandeo de la combinación de referencia
/// `factores` (uno por caso), los `n_modos` menores.
pub fn analizar_pandeo_3d(
    modelo: &Modelo3d,
    factores: &[f64],
    n_modos: usize,
    matriz: MatrizGeometrica,
) -> Resultado<ResultadosPandeo3d> {
    if n_modos == 0 {
        return Err(ErrorNervi::ModeloInvalido(
            "hay que pedir al menos un modo de pandeo".into(),
        ));
    }
    modelo.validar()?;
    let mut m = Modelo3d {
        casos: Vec::new(),
        ..modelo.clone()
    };
    m.casos.push(caso_combinado(modelo, factores, "referencia"));
    let lineal = analizar_3d(&m)?;
    let n_axil = axiles(&lineal.casos[0]);
    let barras = &lineal.barras;
    let n_gdl = modelo.n_gdl();
    let rest = Restricciones::new(modelo);

    // GDL libres: los mismos del análisis lineal (sin los que no tienen rigidez).
    let mut restringido = vec![false; n_gdl];
    for g in 0..n_gdl {
        restringido[g] = rest.dependiente[g] || modelo.restringido(g / 6, g % 6);
    }
    for (nudo, gdl) in &lineal.gdl_sin_rigidez {
        restringido[6 * nudo + gdl.indice_3d()] = true;
    }
    let mut libre_idx = vec![usize::MAX; n_gdl];
    let mut gdl_global = Vec::new();
    for g in 0..n_gdl {
        if !restringido[g] {
            libre_idx[g] = gdl_global.len();
            gdl_global.push(g);
        }
    }
    let n_libres = gdl_global.len();
    if n_libres == 0 {
        return Err(ErrorNervi::ModeloInvalido(
            "el modelo no tiene grados de libertad libres".into(),
        ));
    }

    // Rigidez elástica y geométrica (cambiada de signo) en los GDL libres.
    let mut filas_k: Vec<Vec<(usize, f64)>> = vec![Vec::new(); n_libres];
    let mut tripletas = Vec::new();
    for (a, b, v) in rigidez_reducida(modelo, barras, &rest) {
        let (la, lb) = (libre_idx[a], libre_idx[b]);
        if la != usize::MAX && lb != usize::MAX {
            filas_k[la].push((lb, v));
            if lb <= la {
                tripletas.push(Triplet::new(la, lb, v));
            }
        }
    }
    let mut filas_g: Vec<Vec<(usize, f64)>> = vec![Vec::new(); n_libres];
    for (k, ba) in barras.iter().enumerate() {
        if n_axil[k] == 0.0 {
            continue;
        }
        let kg = geometrica_global(ba, modelo, k, n_axil[k], matriz)?;
        let gdl = gdl_barra(modelo, k);
        for p in 0..12 {
            for q in 0..12 {
                let v = kg[p][q];
                if v != 0.0 {
                    rest.transformar(gdl[p], gdl[q], -v, &mut |a, b, x| {
                        let (la, lb) = (libre_idx[a], libre_idx[b]);
                        if x != 0.0 && la != usize::MAX && lb != usize::MAX {
                            filas_g[la].push((lb, x));
                        }
                    });
                }
            }
        }
    }

    // Diagnóstico de mecanismo y número de condición de K, como en el lineal.
    let mut prueba = Mat::<f64>::zeros(n_libres, 1);
    for i in 0..n_libres {
        prueba[(i, 0)] = 1.0;
    }
    let condicion = resolver_sistema(&tripletas, prueba, &gdl_global, 6)?.condicion;
    let k_ff = SparseColMat::<usize, f64>::try_new_from_triplets(n_libres, n_libres, &tripletas)
        .map_err(|e| ErrorNervi::Numerico(format!("no se pudo armar la matriz: {e:?}")))?;
    let llt = k_ff
        .sp_cholesky(Side::Lower)
        .map_err(|_| ErrorNervi::Numerico("la matriz de rigidez no es definida positiva".into()))?;
    let producto = |filas: &[Vec<(usize, f64)>], v: &[f64]| -> Vec<f64> {
        filas
            .iter()
            .map(|fila| fila.iter().map(|&(q, x)| x * v[q]).sum())
            .collect()
    };
    let resolver_k = |v: &[f64]| -> Vec<f64> {
        let mut x = Mat::<f64>::from_fn(n_libres, 1, |i, _| v[i]);
        llt.solve_in_place(x.as_mut());
        (0..n_libres).map(|i| x[(i, 0)]).collect()
    };
    // Lanczos sobre A = K⁻¹ G (G = -Kg) con el producto interno de K: el
    // algoritmo pide `resolver(K q) = A q`, o sea `resolver(y) = K⁻¹ G K⁻¹ y`.
    let resolver = |y: &[f64]| -> Vec<f64> { resolver_k(&producto(&filas_g, &resolver_k(y))) };
    let producto_k = |v: &[f64]| -> Vec<f64> { producto(&filas_k, v) };
    let pares = lanczos(n_libres, n_libres, n_modos, &resolver, &producto_k)?;

    // μ = 1/λ: los positivos, de mayor a menor (λ de menor a mayor).
    let mu_max = pares.iter().fold(0.0_f64, |a, p| a.max(p.0.abs()));
    let mut factores_criticos = Vec::new();
    let mut modos = Vec::new();
    for (mu, phi, _) in pares {
        if factores_criticos.len() == n_modos {
            break;
        }
        if mu.is_nan() || mu <= 1e-12 * mu_max {
            continue;
        }
        let mut u = vec![0.0; n_gdl];
        for (i, &g) in gdl_global.iter().enumerate() {
            u[g] = phi[i];
        }
        rest.expandir(&mut u);
        let mut mayor = (0.0_f64, 1.0);
        for (g, &v) in u.iter().enumerate() {
            if g % 6 < 3 && v.abs() > mayor.0 {
                mayor = (v.abs(), v.signum());
            }
        }
        let escala = if mayor.0 > 0.0 {
            mayor.1 / mayor.0
        } else {
            1.0
        };
        let modo = (0..modelo.nudos.len())
            .map(|nudo| std::array::from_fn(|d| escala * u[6 * nudo + d]))
            .collect();
        factores_criticos.push(1.0 / mu);
        modos.push(modo);
    }
    Ok(ResultadosPandeo3d {
        factores: factores_criticos,
        modos,
        axiles: n_axil,
        condicion,
    })
}

/// Fuerza que la parte de la estructura por encima de la cota `z` le hace a la
/// parte de abajo, en ejes globales `[Fx, Fy, Fz]`, para la combinación
/// `factores` de los casos de `res` (análisis lineal).
///
/// Se corta cada barra que cruza la cota (un extremo abajo y otro arriba) en la
/// sección de esa cota, interpolada sobre la parte flexible (si la cota cae en
/// un brazo rígido, en el extremo de la parte flexible), y se suman sus
/// esfuerzos llevados a globales. Con cargas solo arriba del corte, la fuerza
/// horizontal es el cortante del piso (`Vus` de ACI 318-19 §6.6.4.4.1) y
/// `-Fz` la carga vertical total que baja por el piso (`ΣPu`).
pub fn fuerza_corte_piso(
    modelo: &Modelo3d,
    res: &Resultados3d,
    factores: &[f64],
    z: f64,
) -> [f64; 3] {
    let mut total = [0.0; 3];
    for (k, b) in modelo.barras.iter().enumerate() {
        let ba = &res.barras[k];
        let (zi, zj) = (modelo.nudos[b.nudo_i][2], modelo.nudos[b.nudo_j][2]);
        let (abajo, arriba) = (zi.min(zj), zi.max(zj));
        if !(abajo < z && z < arriba) {
            continue;
        }
        let ci = zi + ba.brazos[0][2];
        let cj = zj + ba.brazos[1][2];
        let x = if cj != ci {
            (ba.l * (z - ci) / (cj - ci)).clamp(0.0, ba.l)
        } else {
            0.0
        };
        let s = res.seccion_combinada(factores, k, x, false);
        // Acción de [x, L] sobre [0, x] en locales: N en x, -Vy en y (Vy =
        // dMz/dx) y Vz en z (Vz = dMy/dx).
        let local = [s.n, -s.vy, s.vz];
        let signo = if zi < zj { 1.0 } else { -1.0 };
        for (d, t) in total.iter_mut().enumerate() {
            *t += signo * (0..3).map(|e| ba.ejes[e][d] * local[e]).sum::<f64>();
        }
    }
    total
}

/// Piso para el índice de estabilidad: el maestro de su diafragma, la cota y la
/// altura `lc` hasta el piso de abajo (o hasta la base, en el primero).
#[derive(Clone, Copy, Debug, PartialEq)]
pub struct Piso {
    pub maestro: usize,
    pub z: f64,
    pub altura: f64,
}

/// Índice de estabilidad de los pisos ([`estabilidad_pisos`]).
#[derive(Clone, Debug)]
pub struct EstabilidadPisos {
    /// `ΣPu` por combinación y piso.
    pub carga_vertical: Vec<Vec<f64>>,
    /// `Δo/Vus` por piso, en X y en Y.
    pub flexibilidad: Vec<[f64; 2]>,
    /// `Q = ΣPu·Δo/(Vus·lc)` por combinación y piso, en X y en Y.
    pub indice: Vec<Vec<[f64; 2]>>,
}

/// Índice de estabilidad `Q = ΣPu·Δo/(Vus·lc)` de cada piso (ACI 318-19
/// §6.6.4.4.1; la relación entre la rigidez lateral que quita la carga vertical
/// por el efecto P-Δ y la del piso) para cada una de las `combinaciones`.
///
/// `ΣPu` sale del corte a media altura del piso en la combinación, y `Δo/Vus` del
/// análisis lineal de `laterales[0]` (dirección X) y `laterales[1]` (Y): deriva
/// entre los maestros de los dos pisos sobre el cortante del mismo corte.
/// `pisos` van de abajo hacia arriba; el primero se mide contra la base, sin
/// desplazamiento.
pub fn estabilidad_pisos(
    modelo: &Modelo3d,
    res: &Resultados3d,
    combinaciones: &[Vec<f64>],
    laterales: &[Vec<f64>; 2],
    pisos: &[Piso],
) -> Resultado<EstabilidadPisos> {
    let mitad = |p: &Piso| p.z - 0.5 * p.altura;
    let mut flexibilidad = vec![[0.0; 2]; pisos.len()];
    for (d, factores) in laterales.iter().enumerate() {
        let u = res.combinar_extremos(factores).desplazamientos;
        let mut debajo = 0.0;
        for (k, p) in pisos.iter().enumerate() {
            let cortante = fuerza_corte_piso(modelo, res, factores, mitad(p));
            let mayor = cortante.iter().fold(0.0_f64, |a, v| a.max(v.abs()));
            let encima = u[p.maestro][d];
            if cortante[d].abs() <= 1e-9 * mayor || mayor == 0.0 {
                return Err(ErrorNervi::ModeloInvalido(format!(
                    "la carga lateral en {} no da cortante en el piso de cota {}: no se puede \
                     calcular su índice de estabilidad",
                    ["X", "Y"][d],
                    p.z
                )));
            }
            flexibilidad[k][d] = (encima - debajo) / cortante[d];
            debajo = encima;
        }
    }
    let carga_vertical: Vec<Vec<f64>> = combinaciones
        .par_iter()
        .map(|f| {
            pisos
                .iter()
                .map(|p| -fuerza_corte_piso(modelo, res, f, mitad(p))[2])
                .collect()
        })
        .collect();
    let indice = carga_vertical
        .iter()
        .map(|fila| {
            fila.iter()
                .zip(pisos)
                .zip(&flexibilidad)
                .map(|((pu, p), fl)| fl.map(|x| pu * x / p.altura))
                .collect()
        })
        .collect();
    Ok(EstabilidadPisos {
        carga_vertical,
        flexibilidad,
        indice,
    })
}
