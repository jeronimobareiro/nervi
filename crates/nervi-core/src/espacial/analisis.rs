// SPDX-License-Identifier: GPL-3.0-or-later
//! Análisis lineal elástico de pórticos espaciales.
//!
//! El procedimiento es el mismo que el del pórtico plano ([`crate::analisis`]),
//! con 6 GDL por nudo: rigidez condensada de cada barra en globales, partición
//! en GDL libres y restringidos, una sola factorización de Cholesky dispersa para
//! todos los casos (compartida con el plano en [`crate::analisis`]), fuerzas de
//! extremo `f = k u - F_eq` y reacciones por equilibrio de nudos.

use faer::sparse::Triplet;
use faer::Mat;

use crate::analisis::{raices_cuadratica_en_intervalo, seccion_plana};
use crate::elemento::CargaLocal;
use crate::error::{ErrorNervi, Gdl, Resultado};
use crate::espacial::elemento::{
    carga_a_local_3d, cargas_equivalentes_3d, plano_xy, plano_xz, BarraAnalisis3d, CargaLocal3d,
    Vec12,
};
use crate::espacial::modelo::Modelo3d;
use crate::espacial::restricciones::Restricciones;
use crate::espacial::sismo::Sismo3d;
use crate::solucion::resolver_sistema;

/// Resultados de un caso de carga del pórtico espacial.
#[derive(Clone, Debug)]
pub struct ResultadosCaso3d {
    /// Desplazamientos de nudos `[ux, uy, uz, rx, ry, rz]` en ejes globales.
    pub desplazamientos: Vec<[f64; 6]>,
    /// Reacciones `[Rx, Ry, Rz, Mx, My, Mz]` en ejes globales (fuerza del apoyo
    /// sobre la estructura); cero en los GDL libres.
    pub reacciones: Vec<[f64; 6]>,
    /// Fuerzas de extremo de cada barra en ejes locales, actuando sobre la barra:
    /// `[Fx, Fy, Fz, Mx, My, Mz]` en `i` y luego en `j`.
    pub fuerzas_extremo: Vec<Vec12>,
    /// Desplazamientos de extremo de cada barra en ejes locales (con los propios
    /// de la barra en los GDL liberados).
    pub desplazamientos_extremo: Vec<Vec12>,
    /// Cargas en tramo de cada barra, en ejes locales.
    pub cargas_locales: Vec<Vec<CargaLocal3d>>,
    /// Axil de la matriz geométrica P-Δ de cada barra (positivo en tracción) en
    /// un análisis de segundo orden ([`crate::espacial::segundo_orden`]); vacío
    /// en el análisis lineal y en las combinaciones por superposición.
    pub axiles_geometricos: Vec<f64>,
}

/// Esfuerzos y desplazamientos en una sección de una barra espacial.
///
/// Los esfuerzos son las componentes, en ejes locales, de la acción de la parte
/// `[x, L]` sobre la parte `[0, x]` (cara positiva), salvo los cortantes, que se
/// definen como en el plano para que `Vy = dMz/dx` y `Vz = dMy/dx`.
#[derive(Clone, Copy, Debug, PartialEq)]
pub struct Seccion3d {
    /// Distancia desde el nudo `i`.
    pub x: f64,
    /// Axil, positivo en tracción.
    pub n: f64,
    /// Cortante en `y`, `Vy = dMz/dx` (igual que `V` en el pórtico plano).
    pub vy: f64,
    /// Cortante en `z`, `Vz = dMy/dx`.
    pub vz: f64,
    /// Torsor, positivo según la regla de la mano derecha alrededor de `+x`.
    pub t: f64,
    /// Momento alrededor de `y`, positivo si tracciona la fibra del lado `+z`.
    pub my: f64,
    /// Momento alrededor de `z`, positivo si tracciona la fibra del lado `-y`
    /// (igual que `M` en el pórtico plano).
    pub mz: f64,
    /// Desplazamientos en ejes locales.
    pub u: f64,
    pub v: f64,
    pub w: f64,
    /// Giro de torsión alrededor del eje de la barra.
    pub rx: f64,
}

/// Resultados de todos los casos de carga del pórtico espacial.
#[derive(Clone, Debug)]
pub struct Resultados3d {
    pub casos: Vec<ResultadosCaso3d>,
    /// GDL libres sin ninguna rigidez (por ejemplo, los giros de los nudos de una
    /// cercha espacial) fijados automáticamente porque no tenían carga.
    pub gdl_sin_rigidez: Vec<(usize, Gdl)>,
    pub barras: Vec<BarraAnalisis3d>,
    /// Número de condición estimado de la matriz de rigidez escalada por su
    /// diagonal (norma 1, ver [`crate::solucion`]). No depende de las unidades;
    /// cuenta cuántas cifras se pueden perder en los esfuerzos de las barras más
    /// rígidas (alrededor de `log10(condicion)`). Es 1 si no hay GDL libres.
    pub condicion: f64,
}

/// Analiza el pórtico espacial para todos sus casos de carga.
pub fn analizar_3d(modelo: &Modelo3d) -> Resultado<Resultados3d> {
    modelo.validar()?;
    let barras: Vec<BarraAnalisis3d> = modelo
        .barras
        .iter()
        .map(|b| BarraAnalisis3d::new(b, modelo.longitud(b), modelo.ejes_barra(b)?))
        .collect::<Resultado<_>>()?;
    analizar_con_barras(modelo, barras)
}

/// Análisis de todos los casos con las barras ya preparadas (con la matriz
/// geométrica, en el análisis de segundo orden). El modelo ya está validado.
pub(crate) fn analizar_con_barras(
    modelo: &Modelo3d,
    barras: Vec<BarraAnalisis3d>,
) -> Resultado<Resultados3d> {
    let n_gdl = modelo.n_gdl();
    let n_casos = modelo.casos.len();
    let gdl_barra = |k: usize| gdl_barra(modelo, k);

    let mut cargas_locales = vec![vec![Vec::new(); barras.len()]; n_casos];
    let mut feq = vec![vec![[0.0; 12]; barras.len()]; n_casos];
    for (c, caso) in modelo.casos.iter().enumerate() {
        for cb in &caso.en_barras {
            let ba = &barras[cb.barra];
            let cl = carga_a_local_3d(&ba.ejes, cb);
            let f = cargas_equivalentes_3d(ba.l, ba.ea, ba.eiy, ba.eiz, &cl);
            for d in 0..12 {
                feq[c][cb.barra][d] += f[d];
            }
            cargas_locales[c][cb.barra].push(cl);
        }
    }

    let rest = Restricciones::new(modelo);
    // Cargas en los nudos (ejes globales) y llevadas a los GDL independientes.
    let mut f_glob = vec![vec![0.0; n_gdl]; n_casos];
    for (c, caso) in modelo.casos.iter().enumerate() {
        for (nudo, f) in &caso.nodales {
            for d in 0..6 {
                f_glob[c][6 * nudo + d] += f[d];
            }
        }
        for (k, ba) in barras.iter().enumerate() {
            let g = ba.local_a_nudos(&ba.condensar_cargas(&feq[c][k]));
            for (d, &gd) in gdl_barra(k).iter().enumerate() {
                f_glob[c][gd] += g[d];
            }
        }
    }
    let f_red: Vec<Vec<f64>> = f_glob.iter().map(|f| rest.reducir(f)).collect();

    let rigidez = rigidez_reducida(modelo, &barras, &rest);
    let mut diag = vec![0.0; n_gdl];
    for &(a, b, v) in &rigidez {
        if a == b {
            diag[a] += v;
        }
    }
    let diag_max = diag.iter().fold(0.0_f64, |m, v| m.max(v.abs()));

    let mut restringido = vec![false; n_gdl];
    let mut gdl_sin_rigidez = Vec::new();
    let escala_f = f_red
        .iter()
        .flat_map(|f| f.iter())
        .fold(0.0_f64, |m, v| m.max(v.abs()));
    for g in 0..n_gdl {
        let (nudo, d) = (g / 6, g % 6);
        if rest.dependiente[g] || modelo.restringido(nudo, d) {
            restringido[g] = true;
        } else if diag[g] <= 1e-14 * diag_max {
            if f_red
                .iter()
                .any(|f| f[g].abs() > 1e-14 * escala_f.max(f64::MIN_POSITIVE))
            {
                return Err(ErrorNervi::CargaSinRigidez {
                    nudo,
                    gdl: Gdl::desde_indice_3d(d),
                });
            }
            restringido[g] = true;
            gdl_sin_rigidez.push((nudo, Gdl::desde_indice_3d(d)));
        }
    }
    let mut libre_idx = vec![usize::MAX; n_gdl];
    let mut n_libres = 0;
    for g in 0..n_gdl {
        if !restringido[g] {
            libre_idx[g] = n_libres;
            n_libres += 1;
        }
    }

    let mut u_imp = vec![vec![0.0; n_gdl]; n_casos];
    for (c, caso) in modelo.casos.iter().enumerate() {
        for (nudo, d) in &caso.desplazamientos_impuestos {
            for k in 0..6 {
                if modelo.restringido(*nudo, k) {
                    u_imp[c][6 * nudo + k] = d[k];
                }
            }
        }
    }

    let mut tripletas = Vec::with_capacity(rigidez.len() / 2 + n_libres);
    let mut rhs = Mat::<f64>::zeros(n_libres, n_casos);
    for (c, f) in f_red.iter().enumerate() {
        for g in 0..n_gdl {
            if libre_idx[g] != usize::MAX {
                rhs[(libre_idx[g], c)] = f[g];
            }
        }
    }
    for &(a, b, v) in &rigidez {
        let la = libre_idx[a];
        if la == usize::MAX {
            continue;
        }
        let lb = libre_idx[b];
        if lb == usize::MAX {
            for c in 0..n_casos {
                rhs[(la, c)] -= v * u_imp[c][b];
            }
        } else if lb <= la {
            tripletas.push(Triplet::new(la, lb, v));
        }
    }

    let gdl_global: Vec<usize> = (0..n_gdl).filter(|&g| libre_idx[g] != usize::MAX).collect();
    let solucion = resolver_sistema(&tripletas, rhs, &gdl_global, 6)?;
    let u_libres = solucion.u;

    let mut casos = Vec::with_capacity(n_casos);
    for c in 0..n_casos {
        let mut u = u_imp[c].clone();
        for g in 0..n_gdl {
            if libre_idx[g] != usize::MAX {
                u[g] = u_libres[(libre_idx[g], c)];
            }
        }
        rest.expandir(&mut u);
        let mut f_nodal = vec![0.0; n_gdl];
        for (nudo, f) in &modelo.casos[c].nodales {
            for d in 0..6 {
                f_nodal[6 * nudo + d] += f[d];
            }
        }
        casos.push(recuperar_caso(
            modelo,
            &barras,
            &rest,
            &u,
            &feq[c],
            &f_nodal,
            std::mem::take(&mut cargas_locales[c]),
        ));
    }

    Ok(Resultados3d {
        casos,
        gdl_sin_rigidez,
        barras,
        condicion: solucion.condicion,
    })
}

/// Índices globales de los 12 GDL de extremo de la barra `k`.
pub(crate) fn gdl_barra(modelo: &Modelo3d, k: usize) -> [usize; 12] {
    let (i, j) = (modelo.barras[k].nudo_i, modelo.barras[k].nudo_j);
    std::array::from_fn(|d| if d < 6 { 6 * i + d } else { 6 * j + d - 6 })
}

/// Rigidez de las barras y de los resortes llevada a los GDL independientes
/// (`Tᵀ K T`, ver [`Restricciones`]), como lista de términos `(fila, columna,
/// valor)` con índices globales y las dos mitades de la matriz. Los términos
/// repetidos se suman al armar la matriz dispersa.
pub(crate) fn rigidez_reducida(
    modelo: &Modelo3d,
    barras: &[BarraAnalisis3d],
    rest: &Restricciones,
) -> Vec<(usize, usize, f64)> {
    let mut out = Vec::with_capacity(144 * barras.len() + modelo.n_gdl());
    let mut agregar = |a: usize, b: usize, v: f64| {
        if v != 0.0 {
            out.push((a, b, v));
        }
    };
    for (k, ba) in barras.iter().enumerate() {
        let gdl = gdl_barra(modelo, k);
        for p in 0..12 {
            for q in 0..12 {
                let v = ba.k_global[p][q];
                if v != 0.0 {
                    rest.transformar(gdl[p], gdl[q], v, &mut agregar);
                }
            }
        }
    }
    for g in 0..modelo.n_gdl() {
        let ks = modelo.rigidez_resorte(g / 6, g % 6);
        if ks != 0.0 && !modelo.restringido(g / 6, g % 6) {
            rest.transformar(g, g, ks, &mut agregar);
        }
    }
    out
}

/// Fuerzas de extremo y reacciones a partir de los desplazamientos globales `u`
/// de todos los GDL: `f = k u - F_eq` en cada barra (en las caras, si tiene
/// brazos rígidos) y reacción = suma de las fuerzas de las barras menos la
/// carga nodal `f_nodal` en los GDL restringidos o con resorte. En un
/// diafragma, la reacción de un GDL restringido del maestro suma lo de todo el
/// piso (`Tᵀ`), y la de un resorte es `-k u`. Lo comparten el análisis
/// estático y la respuesta modal.
pub(crate) fn recuperar_caso(
    modelo: &Modelo3d,
    barras: &[BarraAnalisis3d],
    rest: &Restricciones,
    u: &[f64],
    feq: &[Vec12],
    f_nodal: &[f64],
    cargas_locales: Vec<Vec<CargaLocal3d>>,
) -> ResultadosCaso3d {
    let n_gdl = modelo.n_gdl();
    let mut residuo = vec![0.0; n_gdl];
    let mut fuerzas_extremo = Vec::with_capacity(barras.len());
    let mut desplazamientos_extremo = Vec::with_capacity(barras.len());
    for (k, ba) in barras.iter().enumerate() {
        let gdl = gdl_barra(modelo, k);
        let ug: Vec12 = std::array::from_fn(|d| u[gdl[d]]);
        let ul = ba.completar_desplazamientos(&ba.nudos_a_local(&ug), &feq[k]);
        let mut f: Vec12 = [0.0; 12];
        for p in 0..12 {
            f[p] = (0..12).map(|q| ba.k[p][q] * ul[q]).sum::<f64>() - feq[k][p];
        }
        for &r in &ba.liberados {
            f[r] = 0.0;
        }
        let fg = ba.equilibrio_en_nudos(&f, &ug);
        for d in 0..12 {
            residuo[gdl[d]] += fg[d];
        }
        fuerzas_extremo.push(f);
        desplazamientos_extremo.push(ul);
    }
    for g in 0..n_gdl {
        residuo[g] -= f_nodal[g];
    }
    let hay_diafragmas = !modelo.diafragmas.is_empty();
    let mut en_diafragma = vec![false; modelo.nudos.len()];
    if hay_diafragmas {
        // Los resortes de los esclavos actúan sobre el piso: su fuerza entra en
        // el equilibrio de los GDL del maestro.
        for g in 0..n_gdl {
            let ks = modelo.rigidez_resorte(g / 6, g % 6);
            if rest.dependiente[g] && ks != 0.0 {
                residuo[g] += ks * u[g];
            }
        }
        residuo = rest.reducir(&residuo);
        for d in &modelo.diafragmas {
            en_diafragma[d.maestro] = true;
            for &e in &d.esclavos {
                en_diafragma[e] = true;
            }
        }
    }
    let mut reacciones = vec![[0.0; 6]; modelo.nudos.len()];
    for g in 0..n_gdl {
        let (nudo, d) = (g / 6, g % 6);
        let ks = modelo.rigidez_resorte(nudo, d);
        if modelo.restringido(nudo, d) {
            reacciones[nudo][d] = residuo[g];
        } else if ks != 0.0 {
            reacciones[nudo][d] = if en_diafragma[nudo] {
                -ks * u[g]
            } else {
                residuo[g]
            };
        }
    }
    let desplazamientos = (0..modelo.nudos.len())
        .map(|n| std::array::from_fn(|d| u[6 * n + d]))
        .collect();
    ResultadosCaso3d {
        desplazamientos,
        reacciones,
        fuerzas_extremo,
        desplazamientos_extremo,
        cargas_locales,
        axiles_geometricos: Vec::new(),
    }
}

/// Un punto de la envolvente de una barra: abscisa local `x`, lado del salto en
/// una carga puntual y, para cada esfuerzo `[N, Vy, Vz, T, My, Mz]`, el máximo y
/// el mínimo sobre las combinaciones con el índice de la combinación que los da.
#[derive(Clone, Copy, Debug, PartialEq)]
pub struct PuntoEnvolvente3d {
    pub x: f64,
    pub lado_derecho: bool,
    pub max: [f64; 6],
    pub min: [f64; 6],
    pub comb_max: [usize; 6],
    pub comb_min: [usize; 6],
}

/// Fuerzas de extremo de la barra referidas a la cuerda deformada: en el
/// análisis de segundo orden se les resta la parte P-Δ, `n/l·(v_i - v_j)` en
/// los cortantes (ver [`crate::espacial::elemento::geometrica_pdelta_local`]).
/// Así los diagramas cumplen el equilibrio de la barra con sus cargas y sus
/// momentos de extremo, y `Vy = dMz/dx`, `Vz = dMy/dx` son los cortantes
/// perpendiculares a la cuerda. En el análisis lineal son las mismas.
fn fuerzas_cuerda(rc: &ResultadosCaso3d, barra: usize, l: f64) -> Vec12 {
    let mut f = rc.fuerzas_extremo[barra];
    let n = rc.axiles_geometricos.get(barra).copied().unwrap_or(0.0);
    if n != 0.0 {
        let ue = &rc.desplazamientos_extremo[barra];
        let c = n / l;
        for d in [1, 2] {
            let t = c * (ue[d] - ue[d + 6]);
            f[d] -= t;
            f[d + 6] += t;
        }
    }
    f
}

/// Ordena las estaciones por abscisa (a igual abscisa, primero el lado
/// izquierdo) y saca las repetidas.
fn ordenar_estaciones(xs: &mut Vec<(f64, bool)>) {
    xs.sort_by(|a, b| a.0.total_cmp(&b.0).then(a.1.cmp(&b.1)));
    xs.dedup_by(|a, b| a.0 == b.0 && a.1 == b.1);
}

impl Resultados3d {
    /// Esfuerzos y desplazamientos en la sección `x` de una barra. En una carga
    /// puntual ubicada exactamente en `x`, `lado_derecho` elige el lado del salto.
    pub fn seccion(&self, caso: usize, barra: usize, x: f64, lado_derecho: bool) -> Seccion3d {
        let rc = &self.casos[caso];
        let ba = &self.barras[barra];
        let ue = &rc.desplazamientos_extremo[barra];
        let f = &fuerzas_cuerda(rc, barra, ba.l);
        let cargas = &rc.cargas_locales[barra];
        let xy: Vec<CargaLocal> = cargas.iter().map(|c| c.xy).collect();
        let xz: Vec<CargaLocal> = cargas.iter().map(|c| c.xz).collect();
        let s_xy = seccion_plana(
            ba.l,
            ba.ea,
            ba.eiz,
            &plano_xy(f),
            &plano_xy(ue),
            &xy,
            x,
            lado_derecho,
        );
        let s_xz = seccion_plana(
            ba.l,
            ba.ea,
            ba.eiy,
            &plano_xz(f),
            &plano_xz(ue),
            &xz,
            x,
            lado_derecho,
        );
        let xi = x / ba.l;
        // En el plano x–z la barra plana equivalente tiene su eje z en -y local:
        // su momento es -My y su cortante, dM/dx, es -Vz.
        Seccion3d {
            x,
            n: s_xy.n,
            vy: s_xy.v,
            vz: -s_xz.v,
            t: -f[3],
            my: -s_xz.m,
            mz: s_xy.m,
            u: s_xy.u_local,
            v: s_xy.v_local,
            w: s_xz.v_local,
            rx: (1.0 - xi) * ue[3] + xi * ue[9],
        }
    }

    /// Diagrama de esfuerzos de una barra en `n_estaciones` puntos equidistantes
    /// (mínimo 2), más los puntos de las cargas puntuales (a ambos lados), los
    /// extremos de las trapezoidales y los puntos donde `Vy` o `Vz` se anulan,
    /// donde `Mz` o `My` son extremos.
    pub fn diagrama(&self, caso: usize, barra: usize, n_estaciones: usize) -> Vec<Seccion3d> {
        let l = self.barras[barra].l;
        let n_est = n_estaciones.max(2);
        let mut xs: Vec<(f64, bool)> = (0..n_est)
            .map(|k| (l * k as f64 / (n_est - 1) as f64, false))
            .collect();
        let mut quiebres = vec![0.0, l];
        for carga in &self.casos[caso].cargas_locales[barra] {
            match carga.xy {
                CargaLocal::Puntual { a, .. } => {
                    xs.push((a, false));
                    xs.push((a, true));
                    quiebres.push(a);
                }
                CargaLocal::Trapezoidal { a, b, .. } => {
                    xs.push((a, false));
                    xs.push((b, false));
                    quiebres.push(a);
                    quiebres.push(b);
                }
                _ => {}
            }
        }
        quiebres.sort_by(f64::total_cmp);
        quiebres.dedup();
        for w in quiebres.windows(2) {
            let (x0, x1) = (w[0], w[1]);
            if x1 - x0 <= 0.0 {
                continue;
            }
            let s0 = self.seccion(caso, barra, x0, true);
            let sm = self.seccion(caso, barra, 0.5 * (x0 + x1), false);
            let s1 = self.seccion(caso, barra, x1, false);
            for t in raices_cuadratica_en_intervalo(s0.vy, sm.vy, s1.vy)
                .into_iter()
                .chain(raices_cuadratica_en_intervalo(s0.vz, sm.vz, s1.vz))
            {
                xs.push((x0 + (x1 - x0) * t, false));
            }
        }
        xs.sort_by(|a, b| a.0.total_cmp(&b.0).then(a.1.cmp(&b.1)));
        xs.dedup_by(|a, b| a.0 == b.0 && a.1 == b.1);
        xs.into_iter()
            .map(|(x, der)| self.seccion(caso, barra, x, der))
            .collect()
    }

    /// Sección de una combinación lineal de casos, `Σ factores[c] · caso c`.
    ///
    /// Exacta por superposición (análisis lineal): cada caso se evalúa en la
    /// misma sección y se suman los valores, como en el pórtico plano
    /// ([`crate::analisis::Resultados::seccion_combinada`]). `factores` tiene un
    /// valor por caso (los que faltan valen cero).
    pub fn seccion_combinada(
        &self,
        factores: &[f64],
        barra: usize,
        x: f64,
        lado_derecho: bool,
    ) -> Seccion3d {
        self.superponer(factores, x, |c| self.seccion(c, barra, x, lado_derecho))
    }

    /// Suma `Σ factores[c] · seccion(c)` de los casos con factor distinto de cero, en el
    /// orden de los casos.
    fn superponer(
        &self,
        factores: &[f64],
        x: f64,
        seccion: impl Fn(usize) -> Seccion3d,
    ) -> Seccion3d {
        let mut out = Seccion3d {
            x,
            n: 0.0,
            vy: 0.0,
            vz: 0.0,
            t: 0.0,
            my: 0.0,
            mz: 0.0,
            u: 0.0,
            v: 0.0,
            w: 0.0,
            rx: 0.0,
        };
        for (c, &f) in factores.iter().enumerate().take(self.casos.len()) {
            if f == 0.0 {
                continue;
            }
            let s = seccion(c);
            out.n += f * s.n;
            out.vy += f * s.vy;
            out.vz += f * s.vz;
            out.t += f * s.t;
            out.my += f * s.my;
            out.mz += f * s.mz;
            out.u += f * s.u;
            out.v += f * s.v;
            out.w += f * s.w;
            out.rx += f * s.rx;
        }
        out
    }

    /// Diagrama de una combinación lineal de casos (ver [`Self::seccion_combinada`])
    /// con sus propias estaciones: los `n_estaciones` puntos equidistantes, los
    /// puntos de carga de todos los casos que intervienen (a ambos lados de las
    /// puntuales) y los puntos donde se anulan `Vy` o `Vz` **de la combinación**,
    /// donde `Mz` o `My` son extremos. Cada sección se evalúa exacta, sin
    /// interpolar. Con un solo caso de factor 1 da las mismas estaciones y los
    /// mismos valores que [`Self::diagrama`].
    pub fn diagrama_combinado(
        &self,
        factores: &[f64],
        barra: usize,
        n_estaciones: usize,
    ) -> Vec<Seccion3d> {
        self.estaciones_combinadas(factores, barra, n_estaciones)
            .into_iter()
            .map(|(x, der)| self.seccion_combinada(factores, barra, x, der))
            .collect()
    }

    /// Estaciones `(x, lado_derecho)` de [`Self::diagrama_combinado`], ordenadas y
    /// sin repetir.
    pub fn estaciones_combinadas(
        &self,
        factores: &[f64],
        barra: usize,
        n_estaciones: usize,
    ) -> Vec<(f64, bool)> {
        let l = self.barras[barra].l;
        let n_est = n_estaciones.max(2);
        let mut xs: Vec<(f64, bool)> = (0..n_est)
            .map(|k| (l * k as f64 / (n_est - 1) as f64, false))
            .collect();
        let mut quiebres = vec![0.0, l];
        for (c, &f) in factores.iter().enumerate().take(self.casos.len()) {
            if f == 0.0 {
                continue;
            }
            for carga in &self.casos[c].cargas_locales[barra] {
                match carga.xy {
                    CargaLocal::Puntual { a, .. } => {
                        xs.push((a, false));
                        xs.push((a, true));
                        quiebres.push(a);
                    }
                    CargaLocal::Trapezoidal { a, b, .. } => {
                        xs.push((a, false));
                        xs.push((b, false));
                        quiebres.push(a);
                        quiebres.push(b);
                    }
                    _ => {}
                }
            }
        }
        quiebres.sort_by(f64::total_cmp);
        quiebres.dedup();
        for w in quiebres.windows(2) {
            let (x0, x1) = (w[0], w[1]);
            if x1 - x0 <= 0.0 {
                continue;
            }
            let s0 = self.seccion_combinada(factores, barra, x0, true);
            let sm = self.seccion_combinada(factores, barra, 0.5 * (x0 + x1), false);
            let s1 = self.seccion_combinada(factores, barra, x1, false);
            for t in raices_cuadratica_en_intervalo(s0.vy, sm.vy, s1.vy)
                .into_iter()
                .chain(raices_cuadratica_en_intervalo(s0.vz, sm.vz, s1.vz))
            {
                xs.push((x0 + (x1 - x0) * t, false));
            }
        }
        ordenar_estaciones(&mut xs);
        xs
    }

    /// Envolvente de esfuerzos de una barra sobre varias combinaciones
    /// (`combinaciones[k]` es el vector de factores de la combinación `k`).
    ///
    /// Las estaciones son la unión de las de [`Self::diagrama_combinado`] de cada
    /// combinación (puntos equidistantes, puntos de carga a ambos lados de las
    /// puntuales y puntos de cortante nulo de cada una), así que el máximo y el
    /// mínimo de cada combinación quedan siempre entre ellas. En cada estación se
    /// evalúan todas las combinaciones exactas, por superposición
    /// ([`Self::seccion_combinada`]), sin interpolar. A igual valor, manda la
    /// primera combinación.
    pub fn envolvente_barra(
        &self,
        combinaciones: &[Vec<f64>],
        barra: usize,
        n_estaciones: usize,
    ) -> Vec<PuntoEnvolvente3d> {
        self.envolvente_barra_con(combinaciones, None, barra, n_estaciones)
    }

    /// Envolvente de una barra con combinaciones que llevan sismo: la
    /// combinación `k` es el estado `Σ combinaciones[k][c]·caso c +
    /// factores_sismo[k]·E`, con `E` la respuesta del `sismo` (valores absolutos,
    /// [`Sismo3d`]): con `fE > 0` cada magnitud suma `|E|` y con `fE < 0` lo
    /// resta. Por eso una combinación de la norma con `±E` entra como dos
    /// combinaciones, una con cada signo. Las estaciones son las de
    /// [`Self::envolvente_barra`]; la respuesta espectral no tiene cargas en el
    /// tramo. Una combinación con `fE = 0` da los mismos números que
    /// [`Self::envolvente_barra`], bit a bit.
    ///
    /// Error si `factores_sismo` no tiene un factor por combinación o si el sismo
    /// no es del mismo modelo.
    pub fn envolvente_barra_sismo(
        &self,
        combinaciones: &[Vec<f64>],
        factores_sismo: &[f64],
        sismo: &Sismo3d,
        barra: usize,
        n_estaciones: usize,
    ) -> Resultado<Vec<PuntoEnvolvente3d>> {
        self.validar_sismo(combinaciones.len(), factores_sismo, sismo)?;
        Ok(self.envolvente_barra_con(
            combinaciones,
            Some((factores_sismo, sismo)),
            barra,
            n_estaciones,
        ))
    }

    fn validar_sismo(
        &self,
        n_combinaciones: usize,
        factores_sismo: &[f64],
        sismo: &Sismo3d,
    ) -> Resultado<()> {
        if factores_sismo.len() != n_combinaciones {
            return Err(ErrorNervi::ModeloInvalido(format!(
                "hay {n_combinaciones} combinaciones y {} factores del sismo",
                factores_sismo.len()
            )));
        }
        if factores_sismo.iter().any(|f| !f.is_finite()) {
            return Err(ErrorNervi::ModeloInvalido(
                "los factores del sismo deben ser finitos".into(),
            ));
        }
        if sismo.n_barras() != self.barras.len() {
            return Err(ErrorNervi::ModeloInvalido(
                "el sismo no es del mismo modelo que los casos".into(),
            ));
        }
        Ok(())
    }

    fn envolvente_barra_con(
        &self,
        combinaciones: &[Vec<f64>],
        sismo: Option<(&[f64], &Sismo3d)>,
        barra: usize,
        n_estaciones: usize,
    ) -> Vec<PuntoEnvolvente3d> {
        if combinaciones.is_empty() {
            return Vec::new();
        }
        let mut xs: Vec<(f64, bool)> = combinaciones
            .iter()
            .flat_map(|f| self.estaciones_combinadas(f, barra, n_estaciones))
            .collect();
        ordenar_estaciones(&mut xs);
        // Cada caso que interviene se evalúa una sola vez por estación y se reutiliza en
        // todas las combinaciones: la suma es la de `seccion_combinada`, bit a bit.
        let intervienen: Vec<bool> = (0..self.casos.len())
            .map(|c| {
                combinaciones
                    .iter()
                    .any(|f| f.get(c).is_some_and(|&v| v != 0.0))
            })
            .collect();
        xs.into_iter()
            .map(|(x, der)| {
                let nula = self.superponer(&[], x, |c| self.seccion(c, barra, x, der));
                let por_caso: Vec<Seccion3d> = intervienen
                    .iter()
                    .enumerate()
                    .map(|(c, &si)| {
                        if si {
                            self.seccion(c, barra, x, der)
                        } else {
                            nula
                        }
                    })
                    .collect();
                // El sismo se evalúa una vez por estación, solo si alguna combinación lo usa.
                let e = sismo.and_then(|(fs, sm)| {
                    fs.iter()
                        .any(|f| *f != 0.0)
                        .then(|| (fs, sm.seccion(barra, x)))
                });
                let mut p = PuntoEnvolvente3d {
                    x,
                    lado_derecho: der,
                    max: [f64::NEG_INFINITY; 6],
                    min: [f64::INFINITY; 6],
                    comb_max: [0; 6],
                    comb_min: [0; 6],
                };
                for (k, f) in combinaciones.iter().enumerate() {
                    let s = self.superponer(f, x, |c| por_caso[c]);
                    let valores = [s.n, s.vy, s.vz, s.t, s.my, s.mz];
                    // Sin sismo en la combinación, los mismos valores (sin sumar un cero).
                    let valores: [f64; 6] = match &e {
                        Some((fs, se)) if fs[k] != 0.0 => {
                            let a = fs[k];
                            let de = [se.n, se.vy, se.vz, se.t, se.my, se.mz];
                            std::array::from_fn(|i| valores[i] + a * de[i])
                        }
                        _ => valores,
                    };
                    for (i, v) in valores.into_iter().enumerate() {
                        if v > p.max[i] {
                            p.max[i] = v;
                            p.comb_max[i] = k;
                        }
                        if v < p.min[i] {
                            p.min[i] = v;
                            p.comb_min[i] = k;
                        }
                    }
                }
                p
            })
            .collect()
    }

    /// Envolventes de todas las barras ([`Self::envolvente_barra`]), en paralelo
    /// por barra y en el orden de las barras: el resultado no depende de la
    /// cantidad de hilos.
    pub fn envolventes(
        &self,
        combinaciones: &[Vec<f64>],
        n_estaciones: usize,
    ) -> Vec<Vec<PuntoEnvolvente3d>> {
        use rayon::prelude::*;
        (0..self.barras.len())
            .into_par_iter()
            .map(|k| self.envolvente_barra(combinaciones, k, n_estaciones))
            .collect()
    }

    /// Envolventes de un `grupo` de las `combinaciones` (sus índices), por ejemplo las
    /// de servicio. Como [`Self::envolventes`], con el índice de cada extremo en
    /// `combinaciones`. `None` si el grupo nombra una combinación que no está.
    pub fn envolventes_de(
        &self,
        combinaciones: &[Vec<f64>],
        grupo: &[usize],
        n_estaciones: usize,
    ) -> Option<Vec<Vec<PuntoEnvolvente3d>>> {
        let propias: Vec<Vec<f64>> = grupo
            .iter()
            .map(|&k| combinaciones.get(k).cloned())
            .collect::<Option<_>>()?;
        let mut env = self.envolventes(&propias, n_estaciones);
        for p in env.iter_mut().flatten() {
            p.comb_max = p.comb_max.map(|k| grupo[k]);
            p.comb_min = p.comb_min.map(|k| grupo[k]);
        }
        Some(env)
    }

    /// Envolventes de todas las barras con sismo
    /// ([`Self::envolvente_barra_sismo`]), en paralelo por barra y en el orden de
    /// las barras.
    pub fn envolventes_sismo(
        &self,
        combinaciones: &[Vec<f64>],
        factores_sismo: &[f64],
        sismo: &Sismo3d,
        n_estaciones: usize,
    ) -> Resultado<Vec<Vec<PuntoEnvolvente3d>>> {
        use rayon::prelude::*;
        self.validar_sismo(combinaciones.len(), factores_sismo, sismo)?;
        Ok((0..self.barras.len())
            .into_par_iter()
            .map(|k| {
                self.envolvente_barra_con(
                    combinaciones,
                    Some((factores_sismo, sismo)),
                    k,
                    n_estaciones,
                )
            })
            .collect())
    }

    /// Envolventes con sismo de un `grupo` de las combinaciones, como
    /// [`Self::envolventes_de`]. `Ok(None)` si el grupo nombra una combinación
    /// que no está.
    pub fn envolventes_sismo_de(
        &self,
        combinaciones: &[Vec<f64>],
        factores_sismo: &[f64],
        sismo: &Sismo3d,
        grupo: &[usize],
        n_estaciones: usize,
    ) -> Resultado<Option<Vec<Vec<PuntoEnvolvente3d>>>> {
        self.validar_sismo(combinaciones.len(), factores_sismo, sismo)?;
        let Some(propias) = grupo
            .iter()
            .map(|&k| combinaciones.get(k).cloned())
            .collect::<Option<Vec<Vec<f64>>>>()
        else {
            return Ok(None);
        };
        let fs: Vec<f64> = grupo.iter().map(|&k| factores_sismo[k]).collect();
        let mut env = self.envolventes_sismo(&propias, &fs, sismo, n_estaciones)?;
        for p in env.iter_mut().flatten() {
            p.comb_max = p.comb_max.map(|k| grupo[k]);
            p.comb_min = p.comb_min.map(|k| grupo[k]);
        }
        Ok(Some(env))
    }

    /// Diagrama de la combinación `Σ factores[c]·caso c + factor_sismo·E` en las
    /// estaciones de [`Self::diagrama_combinado`]: cada magnitud, esfuerzo o
    /// desplazamiento, suma el valor absoluto del sismo por `factor_sismo` (con
    /// su signo). Con `factor_sismo = 0` es [`Self::diagrama_combinado`].
    pub fn diagrama_combinado_sismo(
        &self,
        factores: &[f64],
        factor_sismo: f64,
        sismo: &Sismo3d,
        barra: usize,
        n_estaciones: usize,
    ) -> Vec<Seccion3d> {
        let a = factor_sismo;
        self.estaciones_combinadas(factores, barra, n_estaciones)
            .into_iter()
            .map(|(x, der)| {
                let s = self.seccion_combinada(factores, barra, x, der);
                if a == 0.0 {
                    return s;
                }
                let e = sismo.seccion(barra, x);
                Seccion3d {
                    x,
                    n: s.n + a * e.n,
                    vy: s.vy + a * e.vy,
                    vz: s.vz + a * e.vz,
                    t: s.t + a * e.t,
                    my: s.my + a * e.my,
                    mz: s.mz + a * e.mz,
                    u: s.u + a * e.u,
                    v: s.v + a * e.v,
                    w: s.w + a * e.w,
                    rx: s.rx + a * e.rx,
                }
            })
            .collect()
    }

    /// Diagramas de todas las barras de [`Self::diagrama_combinado_sismo`], en
    /// paralelo por barra y en el orden de las barras.
    pub fn diagramas_combinados_sismo(
        &self,
        factores: &[f64],
        factor_sismo: f64,
        sismo: &Sismo3d,
        n_estaciones: usize,
    ) -> Vec<Vec<Seccion3d>> {
        use rayon::prelude::*;
        (0..self.barras.len())
            .into_par_iter()
            .map(|k| self.diagrama_combinado_sismo(factores, factor_sismo, sismo, k, n_estaciones))
            .collect()
    }

    /// Nudos y extremos de la combinación con sismo
    /// `Σ factores[c]·caso c + factor_sismo·E` ([`Self::combinar_extremos`]
    /// más el sismo en desplazamientos, reacciones y fuerzas de extremo). Los
    /// desplazamientos de extremo quedan los de la parte estática: el sismo no
    /// los da, y no se usan para los diagramas, que se evalúan con
    /// [`Self::diagrama_combinado_sismo`].
    pub fn combinar_extremos_sismo(
        &self,
        factores: &[f64],
        factor_sismo: f64,
        sismo: &Sismo3d,
    ) -> ResultadosCaso3d {
        let mut rc = self.combinar_extremos(factores);
        let a = factor_sismo;
        if a == 0.0 {
            return rc;
        }
        for (o, v) in rc.desplazamientos.iter_mut().zip(&sismo.desplazamientos) {
            for k in 0..6 {
                o[k] += a * v[k];
            }
        }
        for (o, v) in rc.reacciones.iter_mut().zip(&sismo.reacciones) {
            for k in 0..6 {
                o[k] += a * v[k];
            }
        }
        for (o, v) in rc.fuerzas_extremo.iter_mut().zip(&sismo.fuerzas_extremo) {
            for k in 0..12 {
                o[k] += a * v[k];
            }
        }
        rc
    }

    /// Envolventes de las `barras` con los casos `laterales` amplificados: en la
    /// barra `barras[j]`, la combinación `k` usa sus factores multiplicados por
    /// `amplificacion[k][j]` en esos casos (`Mns + δs·Ms`, con todos los esfuerzos
    /// en equilibrio). Con amplificación 1 da lo mismo que
    /// [`Self::envolvente_barra`]. En paralelo por barra y en el orden de `barras`.
    pub fn envolventes_amplificadas(
        &self,
        combinaciones: &[Vec<f64>],
        laterales: &[bool],
        barras: &[usize],
        amplificacion: &[Vec<f64>],
        n_estaciones: usize,
    ) -> Vec<Vec<PuntoEnvolvente3d>> {
        self.envolventes_amplificadas_con(
            combinaciones,
            laterales,
            None,
            barras,
            amplificacion,
            n_estaciones,
        )
    }

    /// [`Self::envolventes_amplificadas`] con el sismo de diseño en las
    /// combinaciones (`factores_sismo[k]·E`, como [`Self::envolvente_barra_sismo`]).
    /// El sismo es una carga lateral: su factor también se multiplica por
    /// `amplificacion[k][j]`. `sismo` es `(factores_sismo, sismo)`. Con factores
    /// nulos da lo mismo que
    /// [`Self::envolventes_amplificadas`], bit a bit.
    ///
    /// Error si `factores_sismo` no tiene un factor finito por combinación, si el
    /// sismo no es del mismo modelo o si `amplificacion` no tiene una fila por
    /// combinación con un valor por barra.
    pub fn envolventes_amplificadas_sismo(
        &self,
        combinaciones: &[Vec<f64>],
        laterales: &[bool],
        (factores_sismo, sismo): (&[f64], &Sismo3d),
        barras: &[usize],
        amplificacion: &[Vec<f64>],
        n_estaciones: usize,
    ) -> Resultado<Vec<Vec<PuntoEnvolvente3d>>> {
        self.validar_sismo(combinaciones.len(), factores_sismo, sismo)?;
        if amplificacion.len() != combinaciones.len()
            || amplificacion.iter().any(|f| f.len() != barras.len())
        {
            return Err(ErrorNervi::ModeloInvalido(format!(
                "la amplificación va con una fila por combinación ({}) y un valor por barra ({})",
                combinaciones.len(),
                barras.len()
            )));
        }
        Ok(self.envolventes_amplificadas_con(
            combinaciones,
            laterales,
            Some((factores_sismo, sismo)),
            barras,
            amplificacion,
            n_estaciones,
        ))
    }

    fn envolventes_amplificadas_con(
        &self,
        combinaciones: &[Vec<f64>],
        laterales: &[bool],
        sismo: Option<(&[f64], &Sismo3d)>,
        barras: &[usize],
        amplificacion: &[Vec<f64>],
        n_estaciones: usize,
    ) -> Vec<Vec<PuntoEnvolvente3d>> {
        use rayon::prelude::*;
        barras
            .par_iter()
            .enumerate()
            .map(|(j, &barra)| {
                let propias: Vec<Vec<f64>> = combinaciones
                    .iter()
                    .zip(amplificacion)
                    .map(|(factores, amp)| {
                        factores
                            .iter()
                            .zip(laterales)
                            .map(|(&f, &lateral)| if lateral { f * amp[j] } else { f })
                            .collect()
                    })
                    .collect();
                let fs: Option<Vec<f64>> = sismo.map(|(fs, _)| {
                    fs.iter()
                        .zip(amplificacion)
                        .map(|(&f, amp)| f * amp[j])
                        .collect()
                });
                let con = sismo.zip(fs.as_deref()).map(|((_, s), f)| (f, s));
                self.envolvente_barra_con(&propias, con, barra, n_estaciones)
            })
            .collect()
    }

    /// Resultados de nudos y extremos de una combinación lineal de casos:
    /// desplazamientos, reacciones y fuerzas de extremo sumadas con sus factores,
    /// en el orden de los casos (`0 + f₀·caso₀ + f₁·caso₁ + …`, el mismo orden de
    /// suma que `Resultados3D.combinar` de Python).
    pub fn combinar_extremos(&self, factores: &[f64]) -> ResultadosCaso3d {
        let base = &self.casos[0];
        let mut d = vec![[0.0; 6]; base.desplazamientos.len()];
        let mut r = vec![[0.0; 6]; base.reacciones.len()];
        let mut fe = vec![[0.0; 12]; base.fuerzas_extremo.len()];
        let mut de = vec![[0.0; 12]; base.desplazamientos_extremo.len()];
        for (c, &f) in factores.iter().enumerate().take(self.casos.len()) {
            let rc = &self.casos[c];
            for (o, v) in d.iter_mut().zip(&rc.desplazamientos) {
                for k in 0..6 {
                    o[k] += f * v[k];
                }
            }
            for (o, v) in r.iter_mut().zip(&rc.reacciones) {
                for k in 0..6 {
                    o[k] += f * v[k];
                }
            }
            for (o, v) in fe.iter_mut().zip(&rc.fuerzas_extremo) {
                for k in 0..12 {
                    o[k] += f * v[k];
                }
            }
            for (o, v) in de.iter_mut().zip(&rc.desplazamientos_extremo) {
                for k in 0..12 {
                    o[k] += f * v[k];
                }
            }
        }
        ResultadosCaso3d {
            desplazamientos: d,
            reacciones: r,
            fuerzas_extremo: fe,
            desplazamientos_extremo: de,
            cargas_locales: Vec::new(),
            axiles_geometricos: Vec::new(),
        }
    }

    /// Diagramas de todas las barras para un juego de factores (un caso es el
    /// vector unitario), en paralelo por barra y en el orden de las barras: el
    /// resultado no depende de la cantidad de hilos.
    pub fn diagramas_combinados(
        &self,
        factores: &[f64],
        n_estaciones: usize,
    ) -> Vec<Vec<Seccion3d>> {
        use rayon::prelude::*;
        (0..self.barras.len())
            .into_par_iter()
            .map(|k| self.diagrama_combinado(factores, k, n_estaciones))
            .collect()
    }

    /// Diagramas de todas las barras de un caso ([`Self::diagrama`]), en paralelo
    /// por barra y en el orden de las barras.
    pub fn diagramas_caso(&self, caso: usize, n_estaciones: usize) -> Vec<Vec<Seccion3d>> {
        use rayon::prelude::*;
        (0..self.barras.len())
            .into_par_iter()
            .map(|k| self.diagrama(caso, k, n_estaciones))
            .collect()
    }
}
