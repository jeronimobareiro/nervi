// SPDX-License-Identifier: GPL-3.0-or-later
// En las pruebas, un unwrap/expect/panic que falla es la prueba que falla
// (CONTRIBUTING.md §Rust y Python seguros).
#![allow(clippy::unwrap_used, clippy::expect_used, clippy::panic)]
//! Envolventes de esfuerzos del pórtico espacial sobre varias combinaciones
//! (C5, tanda 1).
//!
//! Fuente: superposición de un análisis lineal elástico y la estática de una
//! viga simplemente apoyada (Hibbeler, *Structural Analysis*, cap. 4). Con una
//! carga uniforme `w` y una puntual `P` en `a`, `R_A = wL/2 + P(L - a)/L` y el
//! momento máximo `R_A² / (2w)` está donde se anula el cortante, `x₀ = R_A / w`.

use nervi_core::espacial::{
    analizar_3d, Barra3d, CargaBarra3d, CasoCarga3d, Modelo3d, TipoCargaBarra3d,
};
use nervi_core::Ejes;

const L: f64 = 6.0;

fn viga() -> Modelo3d {
    let mut m = Modelo3d::new();
    let a = m.agregar_nudo(0.0, 0.0, 0.0);
    let b = m.agregar_nudo(L, 0.0, 0.0);
    m.agregar_barra(Barra3d::new(
        a, b, 2.0e8, 7.7e7, 0.012, 4.0e-5, 1.5e-4, 6.0e-6,
    ));
    m.apoyar(a, [true, true, true, true, false, false]);
    m.apoyar(b, [false, true, true, false, false, false]);
    let mut d = CasoCarga3d::new("D");
    d.en_barras.push(CargaBarra3d {
        barra: 0,
        ejes: Ejes::Global,
        tipo: TipoCargaBarra3d::Uniforme {
            q: [0.0, 0.0, -10.0],
        },
    });
    m.agregar_caso(d);
    let mut l = CasoCarga3d::new("L");
    l.en_barras.push(CargaBarra3d {
        barra: 0,
        ejes: Ejes::Global,
        tipo: TipoCargaBarra3d::Puntual {
            a: 5.0,
            p: [0.0, 0.0, -5.0],
        },
    });
    m.agregar_caso(l);
    m
}

const COMBS: [[f64; 2]; 3] = [[1.4, 0.0], [1.2, 1.6], [0.9, 0.0]];

fn combinaciones() -> Vec<Vec<f64>> {
    COMBS.iter().map(|c| c.to_vec()).collect()
}

#[test]
fn una_sola_combinacion_da_su_mismo_diagrama() {
    let res = analizar_3d(&viga()).unwrap();
    for f in COMBS {
        let env = res.envolvente_barra(&[f.to_vec()], 0, 11);
        let d = res.diagrama_combinado(&f, 0, 11);
        assert_eq!(env.len(), d.len());
        for (p, s) in env.iter().zip(&d) {
            assert_eq!(p.x, s.x);
            let v = [s.n, s.vy, s.vz, s.t, s.my, s.mz];
            assert_eq!(p.max, v);
            assert_eq!(p.min, v);
            assert_eq!(p.comb_max, [0; 6]);
        }
    }
}

#[test]
fn contiene_las_estaciones_de_cada_combinacion_y_sus_extremos() {
    let res = analizar_3d(&viga()).unwrap();
    let combs = combinaciones();
    let env = res.envolvente_barra(&combs, 0, 11);
    for f in &combs {
        let est = res.estaciones_combinadas(f, 0, 11);
        for (x, der) in est {
            let p = env
                .iter()
                .find(|p| p.x == x && p.lado_derecho == der)
                .expect("falta una estación de una combinación");
            let s = res.seccion_combinada(f, 0, x, der);
            for (e, v) in [s.n, s.vy, s.vz, s.t, s.my, s.mz].into_iter().enumerate() {
                assert!(p.max[e] >= v && p.min[e] <= v);
                // El extremo coincide bit a bit con el de la combinación que manda.
                let sm = res.seccion_combinada(&combs[p.comb_max[e]], 0, x, der);
                assert_eq!(p.max[e], [sm.n, sm.vy, sm.vz, sm.t, sm.my, sm.mz][e]);
            }
        }
    }
}

#[test]
fn el_maximo_de_la_envolvente_es_el_de_la_viga_apoyada() {
    let res = analizar_3d(&viga()).unwrap();
    let env = res.envolvente_barra(&combinaciones(), 0, 11);
    // 1.4D: wL²/8 con w = 14, en el centro. 1.2D + 1.6L: w = 12 y P = 8 en
    // a = 5, máximo R_A²/(2w) en x₀ = R_A/w, menor que el de 1.4D.
    let m_14d = 14.0 * L * L / 8.0;
    let (w, p, a) = (12.0, 8.0, 5.0);
    let ra = w * L / 2.0 + p * (L - a) / L;
    let m_comb = ra * ra / (2.0 * w);
    assert!(m_comb < m_14d);
    // Con la regla de ejes por defecto la `y` local de una viga horizontal es la
    // vertical, así que la flexión es `Mz`; se compara en valor absoluto.
    let extremo = |q: &nervi_core::espacial::PuntoEnvolvente3d| {
        if q.max[5].abs() > q.min[5].abs() {
            (q.max[5].abs(), q.comb_max[5])
        } else {
            (q.min[5].abs(), q.comb_min[5])
        }
    };
    let (pico, comb) = env
        .iter()
        .map(extremo)
        .fold((0.0, 0), |a, b| if b.0 > a.0 { b } else { a });
    assert!((pico - m_14d).abs() <= 1e-9 * m_14d, "{pico} vs {m_14d}");
    assert_eq!(comb, 0);
    // La estación de cortante nulo de 1.2D + 1.6L está en la envolvente y ahí
    // esa combinación vale su máximo exacto.
    let q = env
        .iter()
        .find(|q| (q.x - ra / w).abs() < 1e-9)
        .expect("falta el cortante nulo de 1.2D+1.6L");
    let s = res.seccion_combinada(&COMBS[1], 0, q.x, q.lado_derecho);
    assert!((s.mz.abs() - m_comb).abs() <= 1e-9 * m_comb);
    assert!(extremo(q).0 >= m_comb);
}

#[test]
fn todas_las_barras_en_paralelo_dan_lo_mismo_que_una_por_una() {
    let res = analizar_3d(&viga()).unwrap();
    let combs = combinaciones();
    let todas = res.envolventes(&combs, 11);
    assert_eq!(todas.len(), 1);
    assert_eq!(todas[0], res.envolvente_barra(&combs, 0, 11));
    assert!(res.envolvente_barra(&[], 0, 11).is_empty());
}

#[test]
fn la_envolvente_de_un_grupo_es_la_de_sus_combinaciones_con_su_indice_global() {
    let res = analizar_3d(&viga()).unwrap();
    let combs = combinaciones();
    let grupo = res.envolventes_de(&combs, &[2, 1], 11).unwrap();
    let sola = res.envolventes(&[combs[2].clone(), combs[1].clone()], 11);
    assert_eq!(grupo[0].len(), sola[0].len());
    for (g, s) in grupo[0].iter().zip(&sola[0]) {
        assert_eq!((g.x, g.max, g.min), (s.x, s.max, s.min));
        assert_eq!(g.comb_max, s.comb_max.map(|k| [2, 1][k]));
    }
    assert!(res.envolventes_de(&combs, &[3], 11).is_none());
}
