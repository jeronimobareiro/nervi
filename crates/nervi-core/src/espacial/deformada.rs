// SPDX-License-Identifier: GPL-3.0-or-later
//! Deformada del pórtico espacial muestreada a lo largo de las barras (Idea 13,
//! ventana de deformada).
//!
//! Cada barra se divide en `n_tramos` tramos iguales sobre su parte flexible y en
//! cada punto se evalúa la elástica exacta del elemento: la interpolación de
//! Hermite de los desplazamientos de extremo (con los de los GDL liberados, por
//! condensación) más la flecha de la barra biempotrada bajo sus cargas en el
//! tramo ([`crate::elemento::flecha_biempotrada`]), igual que los diagramas
//! ([`crate::espacial::Resultados3d::seccion`]). Los giros salen de la derivada
//! exacta de esa misma elástica ([`crate::elemento::giro_biempotrada`]); el de
//! torsión es lineal, porque no hay momentos torsores repartidos.
//!
//! La deformada depende solo de los desplazamientos de los nudos y de las
//! cargas en el tramo, así que sirve igual para un caso, una combinación (por
//! superposición o P-Δ, con los axiles de su matriz geométrica) o un modo (sin
//! cargas en el tramo). Junto con la deformada se calculan las variables que
//! colorea la ventana ([`VARIABLES`]), sus extremos y la deriva de cada columna.

use crate::elemento::{flecha_biempotrada, giro_biempotrada, CargaLocal};
use crate::error::{ErrorNervi, Resultado};
use crate::espacial::elemento::{
    carga_a_local_3d, cargas_equivalentes_3d, plano_xy, plano_xz, BarraAnalisis3d, CargaLocal3d,
    Vec12,
};
use crate::espacial::modelo::Modelo3d;

/// Variables de cada punto, en este orden: `|U|`, `Ux`, `Uy`, `Uz` (globales),
/// giro `θz` alrededor del eje vertical global y deriva de la columna (`NaN` en
/// las barras que no son columnas).
pub const VARIABLES: [&str; 6] = ["U", "Ux", "Uy", "Uz", "Rz", "D"];

/// Deformada de todo el modelo: `n_tramos + 1` puntos por barra, en el orden de
/// las barras.
#[derive(Clone, Debug)]
pub struct Deformada3d {
    pub n_tramos: usize,
    /// Barra de cada punto.
    pub barra: Vec<usize>,
    /// Abscisa del punto sobre la parte flexible, desde la cara `i`.
    pub x: Vec<f64>,
    /// Posición sin deformar en globales.
    pub posicion: Vec<[f64; 3]>,
    /// Desplazamiento `[ux, uy, uz]` en globales.
    pub desplazamiento: Vec<[f64; 3]>,
    /// Giro `[rx, ry, rz]` en globales.
    pub giro: Vec<[f64; 3]>,
    /// Valor de cada una de las [`VARIABLES`] en cada punto.
    pub valores: Vec<[f64; 6]>,
    /// Deriva de cada barra: `√(Δux² + Δuy²) / |Δz|` entre sus nudos si es una
    /// columna (su proyección vertical supera a la horizontal); `NaN` si no.
    pub deriva: Vec<f64>,
    /// Por variable, el punto de mayor valor absoluto (el primero, si hay
    /// empate) y su valor con signo; `None` si la variable no tiene valores
    /// (la deriva de un modelo sin columnas).
    pub extremos: [Option<(usize, f64)>; 6],
}

/// Un punto muestreado de una barra.
struct Punto {
    x: f64,
    posicion: [f64; 3],
    desplazamiento: [f64; 3],
    giro: [f64; 3],
    valores: [f64; 6],
}

/// Desplazamiento transversal y giro `(v, dv/dx)` de la barra plana equivalente
/// en `x`: Hermite de los extremos `[_, v, θ]` más la flecha de sus cargas.
fn elastica_plana(
    l: f64,
    ea: f64,
    ei: f64,
    ue: &[f64; 6],
    cargas: &[(f64, CargaLocal)],
    x: f64,
) -> (f64, f64, f64) {
    let xi = x / l;
    let (xi2, xi3) = (xi * xi, xi * xi * xi);
    // Funciones de forma cúbicas de Hermite y sus derivadas respecto de x
    // (McGuire, Gallagher y Ziemian, Matrix Structural Analysis, 2.ª ed., §4.3).
    let h = [
        1.0 - 3.0 * xi2 + 2.0 * xi3,
        l * (xi - 2.0 * xi2 + xi3),
        3.0 * xi2 - 2.0 * xi3,
        l * (-xi2 + xi3),
    ];
    let dh = [
        (-6.0 * xi + 6.0 * xi2) / l,
        1.0 - 4.0 * xi + 3.0 * xi2,
        (6.0 * xi - 6.0 * xi2) / l,
        -2.0 * xi + 3.0 * xi2,
    ];
    let mut u = (1.0 - xi) * ue[0] + xi * ue[3];
    let mut v = h[0] * ue[1] + h[1] * ue[2] + h[2] * ue[4] + h[3] * ue[5];
    let mut t = dh[0] * ue[1] + dh[1] * ue[2] + dh[2] * ue[4] + dh[3] * ue[5];
    for (f, carga) in cargas {
        let (du, dv) = flecha_biempotrada(l, ea, ei, carga, x);
        u += f * du;
        v += f * dv;
        t += f * giro_biempotrada(l, ea, ei, carga, x);
    }
    (u, v, t)
}

/// Deformada del modelo con desplazamientos de nudos `desplazamientos`
/// (`[ux, uy, uz, rx, ry, rz]` en globales, uno por nudo) y las cargas en el
/// tramo de los casos multiplicadas por `factores` (uno por caso; los que
/// faltan valen cero: todos en cero para un modo). `axiles` (opcional, uno por
/// barra, positivo en tracción) son los de la matriz geométrica de un análisis
/// P-Δ: cambian los desplazamientos de los GDL liberados. `n_tramos` va de 1 a
/// 1000.
pub fn deformada_3d(
    modelo: &Modelo3d,
    desplazamientos: &[[f64; 6]],
    factores: &[f64],
    axiles: Option<&[f64]>,
    n_tramos: usize,
) -> Resultado<Deformada3d> {
    modelo.validar()?;
    let inv = |m: String| Err(ErrorNervi::ModeloInvalido(m));
    let (n_nudos, n_barras) = (modelo.nudos.len(), modelo.barras.len());
    if desplazamientos.len() != n_nudos {
        return inv(format!(
            "la deformada necesita {n_nudos} desplazamientos de nudo, tiene {}",
            desplazamientos.len()
        ));
    }
    if desplazamientos.iter().flatten().any(|v| !v.is_finite()) {
        return inv("hay desplazamientos que no son finitos".into());
    }
    if factores.len() > modelo.casos.len() || factores.iter().any(|f| !f.is_finite()) {
        return inv(format!(
            "los factores de la deformada son a lo sumo {} valores finitos (uno por caso)",
            modelo.casos.len()
        ));
    }
    if let Some(a) = axiles {
        if a.len() != n_barras || a.iter().any(|v| !v.is_finite()) {
            return inv(format!(
                "los axiles de la deformada son {n_barras} valores finitos (uno por barra)"
            ));
        }
    }
    if !(1..=1000).contains(&n_tramos) {
        return inv(format!(
            "la deformada va de 1 a 1000 tramos por barra (pidió {n_tramos})"
        ));
    }

    let barras: Vec<BarraAnalisis3d> = modelo
        .barras
        .iter()
        .enumerate()
        .map(|(k, b)| {
            let n = axiles.map_or(0.0, |a| a[k]);
            BarraAnalisis3d::con_axil_geometrico(b, modelo.longitud(b), modelo.ejes_barra(b)?, n)
        })
        .collect::<Resultado<_>>()?;

    // Cargas en el tramo de cada barra con su factor, y sus fuerzas de
    // empotramiento sumadas (para los GDL liberados).
    let mut cargas: Vec<Vec<(f64, CargaLocal3d)>> = vec![Vec::new(); n_barras];
    let mut feq: Vec<Vec12> = vec![[0.0; 12]; n_barras];
    for (caso, &f) in modelo.casos.iter().zip(factores) {
        if f == 0.0 {
            continue;
        }
        for cb in &caso.en_barras {
            let ba = &barras[cb.barra];
            let cl = carga_a_local_3d(&ba.ejes, cb);
            let fe = cargas_equivalentes_3d(ba.l, ba.ea, ba.eiy, ba.eiz, &cl);
            for d in 0..12 {
                feq[cb.barra][d] += f * fe[d];
            }
            cargas[cb.barra].push((f, cl));
        }
    }

    // Cada barra se muestrea por separado y en paralelo (como los diagramas);
    // el orden de los puntos es el de las barras.
    use rayon::prelude::*;
    let tramos_f = n_tramos as f64;
    let por_barra: Vec<(f64, Vec<Punto>)> = barras
        .par_iter()
        .enumerate()
        .map(|(k, ba)| {
            let b = &modelo.barras[k];
            let ug: Vec12 = std::array::from_fn(|d| {
                desplazamientos[if d < 6 { b.nudo_i } else { b.nudo_j }][d % 6]
            });
            let ul = ba.completar_desplazamientos(&ba.nudos_a_local(&ug), &feq[k]);
            let xy: Vec<(f64, CargaLocal)> = cargas[k].iter().map(|(f, c)| (*f, c.xy)).collect();
            let xz: Vec<(f64, CargaLocal)> = cargas[k].iter().map(|(f, c)| (*f, c.xz)).collect();
            let (p0, _) = modelo.extremos(b);

            let (pi, pj) = (modelo.nudos[b.nudo_i], modelo.nudos[b.nudo_j]);
            let dz = pj[2] - pi[2];
            let horizontal = (pj[0] - pi[0]).hypot(pj[1] - pi[1]);
            let deriva = if dz.abs() > horizontal {
                let (ui, uj) = (desplazamientos[b.nudo_i], desplazamientos[b.nudo_j]);
                (uj[0] - ui[0]).hypot(uj[1] - ui[1]) / dz.abs()
            } else {
                f64::NAN
            };

            let r = &ba.ejes;
            // Locales a globales: g = Rᵀ l (las filas de R son los ejes locales).
            let global = |l: [f64; 3]| -> [f64; 3] {
                std::array::from_fn(|j| (0..3).map(|i| r[i][j] * l[i]).sum())
            };
            let puntos = (0..=n_tramos)
                .map(|s| {
                    let x = ba.l * s as f64 / tramos_f;
                    let (u, v, rz) = elastica_plana(ba.l, ba.ea, ba.eiz, &plano_xy(&ul), &xy, x);
                    // En el plano x–z la barra plana equivalente tiene giro -θy.
                    let (_, w, giro_xz) =
                        elastica_plana(ba.l, ba.ea, ba.eiy, &plano_xz(&ul), &xz, x);
                    let xi = x / ba.l;
                    let dg = global([u, v, w]);
                    let rg = global([(1.0 - xi) * ul[3] + xi * ul[9], -giro_xz, rz]);
                    let modulo = (dg[0] * dg[0] + dg[1] * dg[1] + dg[2] * dg[2]).sqrt();
                    Punto {
                        x,
                        posicion: std::array::from_fn(|d| p0[d] + x * r[0][d]),
                        desplazamiento: dg,
                        giro: rg,
                        valores: [modulo, dg[0], dg[1], dg[2], rg[2], deriva],
                    }
                })
                .collect();
            (deriva, puntos)
        })
        .collect();

    let n_puntos = n_barras * (n_tramos + 1);
    let mut out = Deformada3d {
        n_tramos,
        barra: Vec::with_capacity(n_puntos),
        x: Vec::with_capacity(n_puntos),
        posicion: Vec::with_capacity(n_puntos),
        desplazamiento: Vec::with_capacity(n_puntos),
        giro: Vec::with_capacity(n_puntos),
        valores: Vec::with_capacity(n_puntos),
        deriva: Vec::with_capacity(n_barras),
        extremos: [None; 6],
    };
    for (k, (deriva, puntos)) in por_barra.into_iter().enumerate() {
        out.deriva.push(deriva);
        for p in puntos {
            out.barra.push(k);
            out.x.push(p.x);
            out.posicion.push(p.posicion);
            out.desplazamiento.push(p.desplazamiento);
            out.giro.push(p.giro);
            out.valores.push(p.valores);
        }
    }

    for (var, extremo) in out.extremos.iter_mut().enumerate() {
        let mut mejor: Option<(usize, f64)> = None;
        for (p, v) in out.valores.iter().enumerate() {
            let v = v[var];
            if v.is_nan() {
                continue;
            }
            if mejor.map_or(true, |(_, m)| v.abs() > m.abs()) {
                mejor = Some((p, v));
            }
        }
        *extremo = mejor;
    }
    Ok(out)
}
