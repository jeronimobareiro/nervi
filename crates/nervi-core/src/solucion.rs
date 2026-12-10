// SPDX-License-Identifier: GPL-3.0-or-later
//! Solución del sistema `K_ff U = F` con control del condicionamiento.
//!
//! Lo comparten el pórtico plano y el espacial. Pasos:
//!
//! 1. **Cholesky disperso** de `K_ff` (`faer`), una sola factorización para
//!    todos los casos. Si falla, la matriz no es definida positiva: mecanismo.
//! 2. **Número de condición** de la matriz escalada por su diagonal
//!    (`Â = S K S`, `S = diag(K)^-1/2`, el mismo escalado de Jacobi que usa el
//!    diagnóstico de mecanismos). Con el escalado, traslaciones y giros son
//!    comparables y el número no depende de las unidades. `‖Â⁻¹‖₁` se estima
//!    con el método de Hager y Higham, que solo usa la factorización ya hecha
//!    (N. J. Higham, *Accuracy and Stability of Numerical Algorithms*, 2.ª ed.,
//!    SIAM 2002, §15.3, algoritmo 15.4; W. W. Hager, "Condition estimates",
//!    SIAM J. Sci. Stat. Comput. 5, 1984).
//!    - `κ ≥` [`LIMITE_SINGULAR`]: la matriz es singular al redondeo (mecanismo).
//!    - [`LIMITE_CONDICION`] `≤ κ <` [`LIMITE_SINGULAR`]: no es un mecanismo
//!      pero el sistema pierde casi todas las cifras (rigideces muy distintas):
//!      error propio, [`ErrorNervi::MalCondicionada`].
//! 3. **Refinamiento iterativo** con el residuo `r = F - K U` calculado con el
//!    doble de precisión (productos y sumas compensados, algoritmo `Dot2` de
//!    T. Ogita, S. M. Rump y S. Oishi, "Accurate sum and dot product", SIAM J.
//!    Sci. Comput. 26, 2005): `U ← U + K⁻¹ r` hasta que la corrección no cambie
//!    `U` en doble precisión. Con `κ·ε < 1` el error de `U` queda en el orden del
//!    redondeo de doble precisión, sin importar el contraste de rigideces
//!    (Higham, op. cit., §12.1, teorema 12.1). En un modelo bien condicionado
//!    cambia solo las últimas cifras.

use faer::linalg::solvers::Solve;
use faer::sparse::linalg::solvers::Llt;
use faer::sparse::{SparseColMat, Triplet};
use faer::{Mat, Side};

use crate::error::{DiagnosticoMecanismo, ErrorNervi, Resultado};
use crate::mecanismo;

/// Número de condición (de la matriz escalada) a partir del cual la matriz se
/// considera singular al redondeo: un mecanismo que la factorización no llegó a
/// detectar. Del orden de `1/(10 ε)`.
pub const LIMITE_SINGULAR: f64 = 1e15;
/// Número de condición (de la matriz escalada) a partir del cual el análisis no
/// devuelve resultados: los esfuerzos de las barras más rígidas, que salen de
/// diferencias de desplazamientos, perderían más de 12 de las 16 cifras.
/// Coherente con el límite de flexibilidad `1e12` que se usaba antes.
pub const LIMITE_CONDICION: f64 = 1e12;
/// Pasadas máximas del refinamiento iterativo. Con `κ < 1e12` alcanzan dos o
/// tres; el máximo solo corta un ciclo que no converge.
const MAX_REFINAMIENTO: usize = 10;
/// Iteraciones máximas del estimador de Hager (Higham, op. cit., alg. 15.4).
const MAX_HAGER: usize = 5;

/// Solución de `K_ff U = F` para todos los casos.
pub(crate) struct Solucion {
    /// Desplazamientos de los GDL libres, una columna por caso.
    pub u: Mat<f64>,
    /// Número de condición estimado de la matriz escalada, en norma 1. Es 1
    /// si no hay GDL libres.
    pub condicion: f64,
}

/// Resuelve `K_ff U = rhs` (una columna por caso).
///
/// `tripletas` es el triángulo inferior de `K_ff` (los repetidos se suman);
/// `gdl_global[i]` es el GDL global del GDL libre `i` (`gdl_por_nudo · nudo + d`),
/// que se usa para localizar el mecanismo si la matriz es singular.
pub(crate) fn resolver_sistema(
    tripletas: &[Triplet<usize, usize, f64>],
    rhs: Mat<f64>,
    gdl_global: &[usize],
    gdl_por_nudo: usize,
) -> Resultado<Solucion> {
    let n = gdl_global.len();
    let n_casos = rhs.ncols();
    if n == 0 {
        return Ok(Solucion {
            u: rhs,
            condicion: 1.0,
        });
    }
    let k_ff = SparseColMat::<usize, f64>::try_new_from_triplets(n, n, tripletas)
        .map_err(|e| ErrorNervi::Numerico(format!("no se pudo armar la matriz: {e:?}")))?;
    let mecanismo = |detalle: String| {
        let d = mecanismo::diagnosticar(n, tripletas, gdl_global, gdl_por_nudo)
            .map(|mut d| {
                d.detalle = format!("{detalle}; {}", d.detalle);
                d
            })
            .unwrap_or(DiagnosticoMecanismo {
                detalle,
                ubicacion: None,
                modos: Vec::new(),
            });
        ErrorNervi::Mecanismo(d)
    };
    let llt = k_ff
        .sp_cholesky(Side::Lower)
        .map_err(|_| mecanismo("la matriz de rigidez no es definida positiva".to_string()))?;

    // Escalado de Jacobi: raiz[i] = √K_ii (S = diag(1/raiz)).
    // Triángulo inferior compacto (columna a columna, repetidos ya sumados).
    let (mut col_ptr, mut filas, mut val) = (vec![0], Vec::new(), Vec::new());
    {
        let sim = k_ff.symbolic();
        for j in 0..n {
            for p in sim.col_range(j) {
                filas.push(sim.row_idx()[p]);
                val.push(k_ff.val()[p]);
            }
            col_ptr.push(filas.len());
        }
    }
    let (col_ptr, filas, val) = (&col_ptr[..], &filas[..], &val[..]);
    let mut raiz = vec![0.0; n];
    for j in 0..n {
        for p in col_ptr[j]..col_ptr[j + 1] {
            if filas[p] == j {
                raiz[j] += val[p];
            }
        }
    }
    if raiz.iter().any(|d| !(*d > 0.0 && d.is_finite())) {
        return Err(mecanismo(
            "la matriz de rigidez no es definida positiva".to_string(),
        ));
    }
    for r in &mut raiz {
        *r = r.sqrt();
    }

    let mut u = rhs.clone();
    llt.solve_in_place(u.as_mut());
    if (0..n_casos).any(|c| (0..n).any(|i| !u[(i, c)].is_finite())) {
        return Err(mecanismo(
            "la matriz de rigidez es numéricamente singular".to_string(),
        ));
    }

    // El estimador y la primera pasada del refinamiento son independientes: van
    // en paralelo. Cada uno es determinista, así que el resultado no depende de
    // los hilos.
    let mut refinamiento = Refinamiento::new(n_casos);
    let (norma_inversa, ()) = rayon::join(
        || estimar_norma_inversa(&llt, &raiz),
        || refinamiento.pasada(&llt, col_ptr, filas, val, &raiz, &rhs, &mut u),
    );
    let condicion = norma_1_escalada(n, col_ptr, filas, val, &raiz) * norma_inversa;
    if !condicion.is_finite() || condicion >= LIMITE_SINGULAR {
        return Err(mecanismo(format!(
            "la matriz de rigidez es numéricamente singular (número de condición ≈ {condicion:.1e})"
        )));
    }
    if condicion >= LIMITE_CONDICION {
        return Err(ErrorNervi::MalCondicionada { condicion });
    }
    for _ in 1..MAX_REFINAMIENTO {
        if !refinamiento.seguir(condicion) {
            break;
        }
        refinamiento.pasada(&llt, col_ptr, filas, val, &raiz, &rhs, &mut u);
    }
    Ok(Solucion { u, condicion })
}

/// `‖Â‖₁` de la matriz escalada, con `K` simétrica dada por su triángulo inferior.
fn norma_1_escalada(
    n: usize,
    col_ptr: &[usize],
    filas: &[usize],
    val: &[f64],
    raiz: &[f64],
) -> f64 {
    let mut suma = vec![0.0; n];
    for j in 0..n {
        for p in col_ptr[j]..col_ptr[j + 1] {
            let i = filas[p];
            let a = (val[p] / (raiz[i] * raiz[j])).abs();
            suma[j] += a;
            if i != j {
                suma[i] += a;
            }
        }
    }
    suma.into_iter().fold(0.0, f64::max)
}

/// Estimación de `‖Â⁻¹‖₁` (Hager y Higham, op. cit., alg. 15.4, con el vector
/// de prueba extra de §15.3), donde `Â⁻¹ z = raiz ⊙ K⁻¹ (raiz ⊙ z)`. `Â⁻¹` es
/// simétrica, así que su traspuesta es ella misma. Determinista.
fn estimar_norma_inversa(llt: &Llt<usize, f64>, raiz: &[f64]) -> f64 {
    let n = raiz.len();
    let aplicar = |xs: &[&[f64]]| -> Vec<Vec<f64>> {
        let mut m = Mat::<f64>::from_fn(n, xs.len(), |i, c| raiz[i] * xs[c][i]);
        llt.solve_in_place(m.as_mut());
        (0..xs.len())
            .map(|c| (0..n).map(|i| raiz[i] * m[(i, c)]).collect())
            .collect()
    };
    let norma1 = |y: &[f64]| y.iter().map(|v| v.abs()).sum::<f64>();

    // Arranque x = (1/n, …, 1/n) y vector de prueba con signos alternados,
    // x_i = (-1)^i (1 + i/(n-1)), en una sola sustitución.
    let mut x = vec![1.0 / n as f64; n];
    let alternado: Vec<f64> = (0..n)
        .map(|i| {
            let s = if i % 2 == 0 { 1.0 } else { -1.0 };
            let t = if n > 1 {
                i as f64 / (n - 1) as f64
            } else {
                0.0
            };
            s * (1.0 + t)
        })
        .collect();
    let mut ys = aplicar(&[&x, &alternado]);
    let y_alt = ys.pop().unwrap_or_default();
    let mut y = ys.pop().unwrap_or_default();
    let mut est = norma1(&y);
    for k in 0..MAX_HAGER {
        let signo: Vec<f64> = y
            .iter()
            .map(|v| if *v >= 0.0 { 1.0 } else { -1.0 })
            .collect();
        let z = aplicar(&[&signo]).pop().unwrap_or_default();
        let (j, zj) = z
            .iter()
            .enumerate()
            .fold((0, f64::NEG_INFINITY), |(jm, m), (i, v)| {
                if v.abs() > m {
                    (i, v.abs())
                } else {
                    (jm, m)
                }
            });
        let ztx: f64 = z.iter().zip(&x).map(|(a, b)| a * b).sum();
        if k > 0 && zj <= ztx {
            break;
        }
        x = vec![0.0; n];
        x[j] = 1.0;
        y = aplicar(&[&x]).pop().unwrap_or_default();
        let nuevo = norma1(&y);
        if nuevo <= est {
            break;
        }
        est = nuevo;
    }
    est.max(2.0 * norma1(&y_alt) / (3.0 * n as f64))
}

/// Estado del refinamiento iterativo de cada caso (Higham, op. cit., §12.1).
struct Refinamiento {
    /// Casos que siguen refinándose.
    activos: Vec<usize>,
    /// Última corrección aplicada a cada caso, en la norma escalada.
    anterior: Vec<f64>,
    /// Esa corrección relativa a la solución.
    relativa: Vec<f64>,
}

impl Refinamiento {
    fn new(n_casos: usize) -> Self {
        Refinamiento {
            activos: (0..n_casos).collect(),
            anterior: vec![f64::INFINITY; n_casos],
            relativa: vec![f64::INFINITY; n_casos],
        }
    }

    /// Si hace falta otra pasada. Cada pasada achica el error en un factor del
    /// orden de `κ ε` (Higham, op. cit., teorema 12.1): si la última corrección
    /// relativa `δ` cumple `64 κ ε δ ≤ ε`, lo que queda está por debajo del
    /// redondeo de doble precisión y otra pasada no cambiaría nada.
    fn seguir(&mut self, condicion: f64) -> bool {
        let relativa = &self.relativa;
        self.activos
            .retain(|&c| relativa[c] > f64::EPSILON && 64.0 * condicion * relativa[c] > 1.0);
        !self.activos.is_empty()
    }

    /// Una pasada `U ← U + K⁻¹ (F - K U)` en los casos activos, con el residuo
    /// en precisión extendida. Una corrección que no se achica a la mitad de la
    /// anterior no se aplica y el caso deja de refinarse.
    #[allow(clippy::too_many_arguments)]
    fn pasada(
        &mut self,
        llt: &Llt<usize, f64>,
        col_ptr: &[usize],
        filas: &[usize],
        val: &[f64],
        raiz: &[f64],
        rhs: &Mat<f64>,
        u: &mut Mat<f64>,
    ) {
        let n = raiz.len();
        if self.activos.is_empty() {
            return;
        }
        let mut r = Mat::<f64>::zeros(n, self.activos.len());
        for (k, &c) in self.activos.iter().enumerate() {
            let x: Vec<f64> = (0..n).map(|i| u[(i, c)]).collect();
            let b: Vec<f64> = (0..n).map(|i| rhs[(i, c)]).collect();
            let res = residuo_compensado(n, col_ptr, filas, val, &x, &b);
            for i in 0..n {
                r[(i, k)] = res[i];
            }
        }
        llt.solve_in_place(r.as_mut());
        let mut siguen = Vec::with_capacity(self.activos.len());
        for (k, &c) in self.activos.iter().enumerate() {
            let (mut d_max, mut u_max) = (0.0_f64, 0.0_f64);
            for i in 0..n {
                d_max = d_max.max((r[(i, k)] * raiz[i]).abs());
                u_max = u_max.max((u[(i, c)] * raiz[i]).abs());
            }
            if !d_max.is_finite() || d_max > 0.5 * self.anterior[c] {
                continue;
            }
            for i in 0..n {
                u[(i, c)] += r[(i, k)];
            }
            self.anterior[c] = d_max;
            self.relativa[c] = if u_max > 0.0 { d_max / u_max } else { 0.0 };
            siguen.push(c);
        }
        self.activos = siguen;
    }
}

/// Producto sin error (`TwoProduct` de Dekker con la partición de Veltkamp):
/// `a·b = p + e` exactamente, con `p = fl(a·b)`. No usa `mul_add` para no
/// depender de que el procesador tenga FMA (sin él, `mul_add` es una rutina
/// lenta); el resultado es el mismo, porque los dos son exactos. Fuente: T. J.
/// Dekker, "A floating-point technique for extending the available precision",
/// Numer. Math. 18, 1971; Ogita, Rump y Oishi, op. cit., algoritmos 2.2 a 2.4.
#[inline]
fn producto_exacto(a: f64, b: f64) -> (f64, f64) {
    const PARTIR: f64 = 134_217_729.0; // 2^27 + 1
    let p = a * b;
    let partir = |x: f64| {
        let c = PARTIR * x;
        let alto = c - (c - x);
        (alto, x - alto)
    };
    let (a1, a2) = partir(a);
    let (b1, b2) = partir(b);
    let e = a2 * b2 - (((p - a1 * b1) - a2 * b1) - a1 * b2);
    (p, e)
}

/// `b - K x` con el doble de precisión (`Dot2` de Ogita, Rump y Oishi): cada
/// producto se separa exactamente en `p + e` y cada suma lleva su error de
/// redondeo, que se acumula aparte y se suma al final.
fn residuo_compensado(
    n: usize,
    col_ptr: &[usize],
    filas: &[usize],
    val: &[f64],
    x: &[f64],
    b: &[f64],
) -> Vec<f64> {
    let mut alto = b.to_vec();
    let mut bajo = vec![0.0; n];
    let mut restar = |fila: usize, a: f64, xv: f64| {
        let (p, e) = producto_exacto(a, xv); // a·xv = p + e exactamente
        let s = alto[fila] - p;
        // Error de la suma (TwoSum de Knuth): alto - p = s + t exactamente.
        let z = s - alto[fila];
        let t = (alto[fila] - (s - z)) + (-p - z);
        alto[fila] = s;
        bajo[fila] += t - e;
    };
    for j in 0..n {
        for p in col_ptr[j]..col_ptr[j + 1] {
            let i = filas[p];
            restar(i, val[p], x[j]);
            if i != j {
                restar(j, val[p], x[i]);
            }
        }
    }
    alto.iter().zip(&bajo).map(|(h, l)| h + l).collect()
}
