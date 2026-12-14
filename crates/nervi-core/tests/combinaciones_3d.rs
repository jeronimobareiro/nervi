// SPDX-License-Identifier: GPL-3.0-or-later
// En las pruebas, un unwrap/expect/panic que falla es la prueba que falla
// (CONTRIBUTING.md §Rust y Python seguros).
#![allow(clippy::unwrap_used, clippy::expect_used, clippy::panic)]
//! Combinaciones de casos del pórtico espacial resueltas en Rust (C4, #21 en 3D).
//!
//! Fuente: superposición de un análisis lineal elástico y la estática de una
//! viga simplemente apoyada (Hibbeler, *Structural Analysis*, cap. 4): con una
//! carga uniforme `w` y una puntual `P` a la distancia `a` del apoyo izquierdo,
//! `R_A = wL/2 + P(L - a)/L`, el cortante se anula en `x₀ = R_A / w` (si
//! `x₀ < a`) y ahí el momento es máximo, `M_max = R_A² / (2w)`.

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

#[test]
fn diagrama_combinado_es_exacto_en_el_maximo_de_la_combinacion() {
    let res = analizar_3d(&viga()).unwrap();
    let f = [1.2, 1.6];
    let (w, p, a) = (1.2 * 10.0, 1.6 * 5.0, 5.0);
    let ra = w * L / 2.0 + p * (L - a) / L;
    let x0 = ra / w;
    let m_max = ra * ra / (2.0 * w);
    let d = res.diagrama_combinado(&f, 0, 11);
    // La estación de cortante nulo de la combinación (x₀ = 3,111…) no está en
    // ninguno de los casos sueltos (D la tiene en 3; L no tiene).
    let s = d
        .iter()
        .find(|s| (s.x - x0).abs() < 1e-9)
        .expect("falta la estación de cortante nulo de la combinación");
    assert!(
        (s.mz.abs() - m_max).abs() <= 1e-9 * m_max,
        "{} vs {m_max}",
        s.mz
    );
    let pico = d.iter().map(|s| s.mz.abs()).fold(0.0, f64::max);
    assert!((pico - m_max).abs() <= 1e-9 * m_max);
    for caso in 0..2 {
        assert!(res
            .diagrama(caso, 0, 11)
            .iter()
            .all(|s| (s.x - x0).abs() > 1e-6));
    }
    // A los dos lados de la puntual hay una estación (salto de cortante).
    assert_eq!(d.iter().filter(|s| s.x == a).count(), 2);
}

#[test]
fn un_caso_con_factor_uno_da_el_mismo_diagrama() {
    let res = analizar_3d(&viga()).unwrap();
    for caso in 0..2 {
        let mut f = [0.0; 2];
        f[caso] = 1.0;
        assert_eq!(res.diagrama_combinado(&f, 0, 11), res.diagrama(caso, 0, 11));
        assert_eq!(
            res.diagramas_combinados(&f, 11)[0],
            res.diagrama(caso, 0, 11)
        );
        assert_eq!(res.diagramas_caso(caso, 11)[0], res.diagrama(caso, 0, 11));
    }
}

#[test]
fn extremos_combinados_por_superposicion() {
    let res = analizar_3d(&viga()).unwrap();
    let f = [1.2, 1.6];
    let c = res.combinar_extremos(&f);
    for n in 0..2 {
        for k in 0..6 {
            let esperado =
                1.2 * res.casos[0].reacciones[n][k] + 1.6 * res.casos[1].reacciones[n][k];
            assert_eq!(c.reacciones[n][k], esperado);
            let esperado =
                1.2 * res.casos[0].desplazamientos[n][k] + 1.6 * res.casos[1].desplazamientos[n][k];
            assert_eq!(c.desplazamientos[n][k], esperado);
        }
    }
    for k in 0..12 {
        let e = 1.2 * res.casos[0].fuerzas_extremo[0][k] + 1.6 * res.casos[1].fuerzas_extremo[0][k];
        assert_eq!(c.fuerzas_extremo[0][k], e);
    }
    // Equilibrio vertical: 1.2·10·6 + 1.6·5 = 80 kN.
    let rz: f64 = c.reacciones.iter().map(|r| r[2]).sum();
    assert!((rz - 80.0).abs() < 1e-9);
}
