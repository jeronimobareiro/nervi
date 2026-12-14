// SPDX-License-Identifier: GPL-3.0-or-later
// En las pruebas, un unwrap/expect/panic que falla es la prueba que falla
// (CONTRIBUTING.md §Rust y Python seguros).
#![allow(clippy::unwrap_used, clippy::expect_used, clippy::panic)]
//! Cortante en vigas según ACI 318-19 en el motor (C5, tanda 2a; issue #23).
//!
//! Valores calculados a mano con las expresiones de ACI 318-19: `Vc` de
//! §22.5.5.1 (a), tope de §22.5.1.2, `Vs = Av fyt d / s` de §22.5.8.5.3, mínimo de
//! §9.6.3.4 y separación máxima de §9.7.6.2.2.

use nervi_core::diseno::cortante::{
    armadura_cortante, elegir_estribos, ErrorCortante, MaterialCortante,
};
use nervi_core::diseno::norma::Aci318_19;

fn mat(fc: f64) -> MaterialCortante<Aci318_19> {
    MaterialCortante {
        fc,
        fyt: 420.0,
        lam: 1.0,
        norma: Aci318_19,
    }
}

fn cerca(a: f64, b: f64) -> bool {
    (a - b).abs() <= 1e-12 * b.abs().max(1.0)
}

#[test]
fn estribos_por_resistencia_viga_300x500() {
    // b = 300 mm, d = 500 mm, f'c = 28 MPa, fyt = 420 MPa, Vu = 250 kN.
    let (b, d, vu) = (300.0, 500.0, 250.0);
    let rf = 28.0_f64.sqrt();
    let vc = 0.17 * rf * b * d; // N
    let vs = vu * 1e3 / 0.75 - vc;
    let r = armadura_cortante(&mat(28.0), vu, b, d, None).unwrap();
    assert!(r.requiere_estribos);
    assert!(cerca(r.vc, vc / 1e3));
    assert!(cerca(r.vs_req, vs / 1e3));
    assert!(cerca(r.av_s_req, vs / (420.0 * d)));
    assert!(cerca(r.av_s_min, 0.35 * b / 420.0)); // 0.062√28 = 0.328 < 0.35
    assert_eq!(r.s_max, 250.0); // Vs ≤ 0.33 √f'c b d: min(d/2, 600)
    assert!(cerca(
        r.vu_max_seccion,
        0.75 * (vc + 0.66 * rf * b * d) / 1e3
    ));
    // Ø10 de 2 ramas: Av = 157,08 mm², s ≤ Av/(Av/s) = 166 mm → 150 mm.
    let e = elegir_estribos(&mat(28.0), vu, b, d, None, &[10], &[2], 75.0, 25.0)
        .unwrap()
        .unwrap();
    assert_eq!((e.diametro, e.ramas, e.s), (10, 2, 150.0));
    let av = std::f64::consts::PI * 100.0 / 4.0 * 2.0;
    assert!(cerca(
        e.phi_vn,
        0.75 * (vc / 1e3 + av * 420.0 * d / 150.0 / 1e3)
    ));
    assert!(e.phi_vn >= vu);
}

#[test]
fn sin_estribos_con_poca_cortante_y_cuantia() {
    // Vu por debajo de φ 0.083 √f'c b d y de φ Vc de §22.5.5.1 (c).
    let r = armadura_cortante(&mat(28.0), 20.0, 300.0, 500.0, Some(0.01)).unwrap();
    assert!(!r.requiere_estribos);
    assert_eq!(r.av_s, 0.0);
    let e = elegir_estribos(
        &mat(28.0),
        20.0,
        300.0,
        500.0,
        Some(0.01),
        &[10],
        &[2],
        75.0,
        25.0,
    );
    assert_eq!(e, Ok(None));
    // Sin la cuantía se piden al menos los mínimos.
    assert!(
        armadura_cortante(&mat(28.0), 20.0, 300.0, 500.0, None)
            .unwrap()
            .requiere_estribos
    );
}

#[test]
fn separacion_maxima_baja_con_vs_grande_y_errores() {
    // Vs > 0.33 √f'c b d: min(d/4, 300).
    let r = armadura_cortante(&mat(28.0), 480.0, 300.0, 500.0, None).unwrap();
    assert!(r.vs_req * 1e3 > 0.33 * 28.0_f64.sqrt() * 300.0 * 500.0);
    assert_eq!(r.s_max, 125.0);
    // Por encima del tope de la sección.
    assert!(matches!(
        armadura_cortante(&mat(28.0), 900.0, 300.0, 500.0, None),
        Err(ErrorCortante::Seccion { .. })
    ));
    let mut m = mat(28.0);
    m.fyt = 500.0;
    assert!(matches!(
        armadura_cortante(&m, 100.0, 300.0, 500.0, None),
        Err(ErrorCortante::Fyt { .. })
    ));
    // Ø6 no alcanza con s ≥ 75 mm.
    assert_eq!(
        elegir_estribos(
            &mat(28.0),
            480.0,
            300.0,
            500.0,
            None,
            &[6],
            &[2],
            75.0,
            25.0
        ),
        Err(ErrorCortante::SinEstribo)
    );
}
