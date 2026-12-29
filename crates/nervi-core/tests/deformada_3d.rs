// SPDX-License-Identifier: GPL-3.0-or-later
// En las pruebas, un unwrap/expect/panic que falla es la prueba que falla
// (CONTRIBUTING.md §Rust y Python seguros).
#![allow(clippy::unwrap_used, clippy::expect_used, clippy::panic)]
//! Deformada muestreada a lo largo de las barras (Idea 13, ventana de deformada).
//!
//! Fuentes: la elástica del voladizo con carga uniforme (Timoshenko y Gere,
//! *Mechanics of Materials*, apéndice G, caso 1): `v(x) = -q x² (6L² - 4Lx + x²)
//! / (24 EI)` y `θ(x) = -q x (3L² - 3Lx + x²) / (6 EI)`; el resto se compara contra
//! las secciones exactas del análisis ([`Resultados3d::seccion`]) y contra la
//! derivada numérica de la flecha.

use nervi_core::elemento::{flecha_biempotrada, giro_biempotrada, CargaLocal};
use nervi_core::espacial::{
    analizar_3d, analizar_pdelta_3d, deformada_3d, Barra3d, CargaBarra3d, CasoCarga3d, Modelo3d,
    TipoCargaBarra3d,
};
use nervi_core::Ejes;

const E: f64 = 2.0e8;
const G: f64 = 7.7e7;

fn cerca(a: f64, b: f64, escala: f64) -> bool {
    (a - b).abs() <= 1e-11 * escala.max(f64::MIN_POSITIVE)
}

#[test]
fn voladizo_con_carga_uniforme_da_la_elastica_cerrada() {
    let (l, q, iz) = (3.0, 12.0, 1.5e-4);
    let mut m = Modelo3d::new();
    let a = m.agregar_nudo(0.0, 0.0, 0.0);
    let b = m.agregar_nudo(l, 0.0, 0.0);
    m.agregar_barra(Barra3d::new(a, b, E, G, 0.012, 4.0e-5, iz, 6.0e-6));
    m.empotrar(a);
    let mut c = CasoCarga3d::new("q");
    c.en_barras.push(CargaBarra3d {
        barra: 0,
        ejes: Ejes::Global,
        tipo: TipoCargaBarra3d::Uniforme { q: [0.0, 0.0, -q] },
    });
    m.agregar_caso(c);
    let r = analizar_3d(&m).unwrap();
    let d = deformada_3d(&m, &r.casos[0].desplazamientos, &[1.0], None, 12).unwrap();
    assert_eq!(d.barra.len(), 13);
    let ei = E * iz;
    let escala = q * l.powi(4) / ei;
    for p in 0..13 {
        let x = d.x[p];
        let v = -q * x * x * (6.0 * l * l - 4.0 * l * x + x * x) / (24.0 * ei);
        // Baja hacia -Z al avanzar en +X: giro positivo alrededor de +Y.
        let theta = q * x * (3.0 * l * l - 3.0 * l * x + x * x) / (6.0 * ei);
        assert!(cerca(d.desplazamiento[p][2], v, escala), "v en x = {x}");
        assert!(cerca(d.giro[p][1], theta, escala), "θ en x = {x}");
        assert!(cerca(d.posicion[p][0], x, l));
        assert_eq!(d.valores[p][3], d.desplazamiento[p][2]);
        assert!(d.valores[p][5].is_nan(), "una viga no tiene deriva");
    }
    let (p, v) = d.extremos[0].unwrap();
    assert_eq!(p, 12);
    assert!(cerca(v, q * l.powi(4) / (8.0 * ei), escala));
    assert!(d.extremos[5].is_none());
}

/// Pórtico espacial con viga articulada en un extremo, cargas uniformes,
/// puntuales y trapezoidales en dos casos.
fn portico() -> Modelo3d {
    let mut m = Modelo3d::new();
    let n0 = m.agregar_nudo(0.0, 0.0, 0.0);
    let n1 = m.agregar_nudo(0.0, 0.0, 3.0);
    let n2 = m.agregar_nudo(5.0, 1.0, 3.2);
    let n3 = m.agregar_nudo(5.0, 1.0, 0.0);
    let n4 = m.agregar_nudo(5.0, 5.0, 3.2);
    let col = |m: &mut Modelo3d, i, j| {
        m.agregar_barra(Barra3d::new(i, j, E, G, 0.09, 6.75e-4, 6.75e-4, 1.1e-3))
    };
    col(&mut m, n0, n1);
    col(&mut m, n3, n2);
    m.agregar_barra(Barra3d::new(n1, n2, E, G, 0.06, 2.0e-4, 7.2e-4, 5.0e-4));
    m.agregar_barra(
        Barra3d::new(n2, n4, E, G, 0.06, 2.0e-4, 7.2e-4, 5.0e-4)
            .articulada(false, true)
            .con_brazos([0.0, 0.15, 0.0], [0.0, 0.0, 0.0]),
    );
    m.empotrar(n0);
    m.empotrar(n3);
    m.apoyar(n4, [true, true, true, false, false, false]);
    let mut d = CasoCarga3d::new("D");
    for barra in [2, 3] {
        d.en_barras.push(CargaBarra3d {
            barra,
            ejes: Ejes::Global,
            tipo: TipoCargaBarra3d::Uniforme {
                q: [0.0, 0.0, -9.0],
            },
        });
    }
    d.en_barras.push(CargaBarra3d {
        barra: 3,
        ejes: Ejes::Local,
        tipo: TipoCargaBarra3d::Trapezoidal {
            a: 0.4,
            b: 2.9,
            q1: [1.0, 2.0, -3.0],
            q2: [0.0, -4.0, 6.0],
        },
    });
    m.agregar_caso(d);
    let mut w = CasoCarga3d::new("W");
    w.nodales.push((n1, [6.0, -2.0, 0.0, 0.0, 0.0, 1.5]));
    w.en_barras.push(CargaBarra3d {
        barra: 2,
        ejes: Ejes::Global,
        tipo: TipoCargaBarra3d::Puntual {
            a: 1.7,
            p: [0.0, 3.0, -8.0],
        },
    });
    m.agregar_caso(w);
    m
}

/// Compara la deformada con las secciones exactas del análisis, en locales.
fn comparar_con_secciones(
    m: &Modelo3d,
    d: &nervi_core::espacial::Deformada3d,
    seccion: impl Fn(usize, f64) -> nervi_core::espacial::Seccion3d,
    ejes: impl Fn(usize) -> [[f64; 3]; 3],
) {
    let escala = d
        .desplazamiento
        .iter()
        .flatten()
        .fold(0.0_f64, |a, v| a.max(v.abs()));
    assert!(escala > 0.0);
    for p in 0..d.barra.len() {
        let (k, x) = (d.barra[p], d.x[p]);
        let s = seccion(k, x);
        let r = ejes(k);
        let g = d.desplazamiento[p];
        let local: [f64; 3] = std::array::from_fn(|i| (0..3).map(|j| r[i][j] * g[j]).sum());
        assert!(cerca(local[0], s.u, escala), "u barra {k} x {x}");
        assert!(cerca(local[1], s.v, escala), "v barra {k} x {x}");
        assert!(cerca(local[2], s.w, escala), "w barra {k} x {x}");
        let rg = d.giro[p];
        let rl: [f64; 3] = std::array::from_fn(|i| (0..3).map(|j| r[i][j] * rg[j]).sum());
        assert!(cerca(rl[0], s.rx, escala), "rx barra {k} x {x}");
    }
    let _ = m;
}

#[test]
fn casos_y_combinaciones_coinciden_con_las_secciones_del_analisis() {
    let m = portico();
    let r = analizar_3d(&m).unwrap();
    let ejes = |k: usize| r.barras[k].ejes;
    for c in 0..2 {
        let mut f = vec![0.0; 2];
        f[c] = 1.0;
        let d = deformada_3d(&m, &r.casos[c].desplazamientos, &f, None, 10).unwrap();
        comparar_con_secciones(&m, &d, |k, x| r.seccion(c, k, x, false), ejes);
    }
    let f = [1.2, -0.7];
    let comb = r.combinar_extremos(&f);
    let d = deformada_3d(&m, &comb.desplazamientos, &f, None, 10).unwrap();
    comparar_con_secciones(&m, &d, |k, x| r.seccion_combinada(&f, k, x, false), ejes);
}

#[test]
fn giros_en_los_extremos_son_los_de_los_nudos() {
    let m = portico();
    let r = analizar_3d(&m).unwrap();
    let u = &r.casos[0].desplazamientos;
    let d = deformada_3d(&m, u, &[1.0, 0.0], None, 6).unwrap();
    let escala = u.iter().flatten().fold(0.0_f64, |a, v| a.max(v.abs()));
    for (k, b) in m.barras.iter().enumerate() {
        let (pi, pj) = (k * 7, k * 7 + 6);
        for d_ in 0..3 {
            assert!(cerca(d.giro[pi][d_], u[b.nudo_i][3 + d_], escala));
            // La barra 3 está articulada en j: su giro ahí es el propio.
            if k != 3 {
                assert!(cerca(d.giro[pj][d_], u[b.nudo_j][3 + d_], escala));
                assert!(cerca(d.desplazamiento[pj][d_], u[b.nudo_j][d_], escala));
            }
        }
    }
}

#[test]
fn deriva_de_las_columnas() {
    let m = portico();
    let r = analizar_3d(&m).unwrap();
    let u = &r.casos[1].desplazamientos;
    let d = deformada_3d(&m, u, &[0.0, 1.0], None, 4).unwrap();
    let esperada = (u[1][0] - u[0][0]).hypot(u[1][1] - u[0][1]) / 3.0;
    assert_eq!(d.deriva[0], esperada);
    let esperada = (u[2][0] - u[3][0]).hypot(u[2][1] - u[3][1]) / 3.2;
    assert_eq!(d.deriva[1], esperada);
    assert!(d.deriva[2].is_nan() && d.deriva[3].is_nan());
    let (p, v) = d.extremos[5].unwrap();
    assert_eq!(v, d.deriva[0].max(d.deriva[1]));
    assert!(d.barra[p] < 2);
}

#[test]
fn segundo_orden_con_sus_axiles() {
    let m = portico();
    let f = vec![1.4, 1.0];
    let pd = analizar_pdelta_3d(&m, std::slice::from_ref(&f)).unwrap();
    let rc = &pd.resultados.casos[0];
    let axiles = rc.axiles_geometricos.clone();
    assert_eq!(axiles.len(), m.barras.len());
    let d = deformada_3d(&m, &rc.desplazamientos, &f, Some(&axiles), 8).unwrap();
    comparar_con_secciones(
        &m,
        &d,
        |k, x| pd.resultados.seccion(0, k, x, false),
        |k| pd.resultados.barras[k].ejes,
    );
}

#[test]
fn giro_biempotrado_es_la_derivada_de_la_flecha() {
    let (l, ea, ei) = (4.0, 2.4e6, 1.8e4);
    let cargas = [
        CargaLocal::Uniforme { qx: 1.0, qy: -7.0 },
        CargaLocal::Puntual {
            a: 1.3,
            px: 0.0,
            py: 5.0,
        },
        CargaLocal::Trapezoidal {
            a: 0.5,
            b: 3.1,
            qx1: 0.0,
            qy1: 2.0,
            qx2: 0.0,
            qy2: -6.0,
        },
        CargaLocal::Momento { a: 2.2, mz: 3.0 },
    ];
    for c in &cargas {
        for k in 1..40 {
            let x = l * f64::from(k) / 40.0;
            let h = 1e-5;
            let num = (flecha_biempotrada(l, ea, ei, c, x + h).1
                - flecha_biempotrada(l, ea, ei, c, x - h).1)
                / (2.0 * h);
            let g = giro_biempotrada(l, ea, ei, c, x);
            assert!(
                (g - num).abs() <= 1e-7 * (1.0 + g.abs()),
                "{c:?} en {x}: {g} y {num}"
            );
        }
        // Biempotrada: giro nulo en los dos extremos.
        assert!(giro_biempotrada(l, ea, ei, c, 0.0).abs() < 1e-15);
        assert!(giro_biempotrada(l, ea, ei, c, l).abs() < 1e-12);
    }
}

#[test]
fn datos_invalidos_dan_error() {
    let m = portico();
    let r = analizar_3d(&m).unwrap();
    let u = &r.casos[0].desplazamientos;
    assert!(deformada_3d(&m, &u[..2], &[1.0], None, 4).is_err());
    assert!(deformada_3d(&m, u, &[1.0, 0.0, 2.0], None, 4).is_err());
    assert!(deformada_3d(&m, u, &[1.0], None, 0).is_err());
    assert!(deformada_3d(&m, u, &[1.0], Some(&[0.0]), 4).is_err());
    let mut malo = u.clone();
    malo[1][0] = f64::NAN;
    assert!(deformada_3d(&m, &malo, &[1.0], None, 4).is_err());
}
