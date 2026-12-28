// SPDX-License-Identifier: GPL-3.0-or-later
// En las pruebas, un unwrap/expect/panic que falla es la prueba que falla
// (CONTRIBUTING.md §Rust y Python seguros).
#![allow(clippy::unwrap_used, clippy::expect_used, clippy::panic)]
//! Hormigón según CIRSOC 201-2005 en el motor (Idea 7 de la bitácora).
//!
//! Se reproducen los ejemplos resueltos de *Ejemplos de aplicación del Reglamento
//! Argentino de Estructuras de Hormigón* (INTI-CIRSOC, 2005): el 2.I.1 (flexión
//! simple de una viga rectangular) y el 3.I (cortante con estribos). Se citan los
//! datos y los resultados publicados; los pasos son los artículos del reglamento.

use nervi_core::diseno::columna::{seccion_en, MaterialColumna, SeccionColumna};
use nervi_core::diseno::cortante::{armadura_cortante, MaterialCortante};
use nervi_core::diseno::norma::{Cirsoc201_2005, NormaHormigon};
use nervi_core::diseno::viga::{armadura_simple, MaterialViga};

fn cerca(a: f64, b: f64, tol: f64) -> bool {
    (a - b).abs() <= tol * b.abs().max(1.0)
}

#[test]
fn ejemplo_2_i_1_flexion_viga_120x400() {
    // H-25, ADN 420, bw = 120 mm, d = 366 mm, Mu = 52 kN·m. Publicado: As = 415 mm².
    let (b, d, mu) = (120.0, 366.0, 52.0);
    let mat = MaterialViga {
        fc: 25.0,
        fy: 420.0,
        norma: Cirsoc201_2005,
    };
    // Sección controlada por tracción (§10.3.4): εt ≥ 0.005.
    let f = armadura_simple(mu, b, d, d, &mat, 0.005);
    let s = f.simple.unwrap();
    // Solución cerrada del bloque rectangular con φ = 0.90 (§9.3.2.1, §10.2.7).
    let fcs = 0.85 * 25.0;
    let mn = mu * 1e6 / 0.9;
    let ka = 1.0 - (1.0 - 2.0 * mn / (fcs * b * d * d)).sqrt();
    let as_cerrada = ka * fcs * b * d / 420.0;
    assert!(
        cerca(s.as_req, as_cerrada, 1e-6),
        "{} vs {}",
        s.as_req,
        as_cerrada
    );
    assert_eq!(s.as_req.round(), 415.0);
    assert_eq!(s.resistencia.phi, 0.90);
    assert!(s.resistencia.eps_t > 0.005);
    // §10.5.1: As,min = 1.4 bw d / fy = 146 mm², no manda.
    assert!(cerca(mat.armadura_minima(b, d), 1.4 * b * d / 420.0, 1e-15));
    assert_eq!(s.as_dis, s.as_req);
}

#[test]
fn ejemplo_3_i_cortante_viga_200x600() {
    // H-20, ADN 420, bw = 200 mm, d = 575 mm, Vu = 174,6 kN a una distancia d del
    // apoyo. Publicado: Vc = 85,8 kN, Av/s = 609 mm²/m, mínimo 159 mm²/m y
    // separación máxima 0,29 m.
    let m = MaterialCortante {
        fc: 20.0,
        fyt: 420.0,
        lam: 1.0,
        norma: Cirsoc201_2005,
    };
    let r = armadura_cortante(&m, 174.6, 200.0, 575.0, None).unwrap();
    assert!(r.requiere_estribos);
    assert_eq!(r.phi, 0.75);
    assert!((r.vc - 85.8).abs() < 0.1, "Vc = {}", r.vc); // §11.3.1.1
    assert_eq!((r.av_s_req * 1e3).round(), 609.0); // §11.5.7.2
    assert_eq!((r.av_s_min * 1e3).round(), 159.0); // §11.5.6.3: bw/(3 fyt)
    assert_eq!(r.s_max, 287.5); // §11.5.5.1: d/2 ≤ 400 mm
                                // §11.5.7.9: Vs ≤ (2/3) √f'c bw d = 342,9 kN.
    let tope = 2.0 / 3.0 * 20.0_f64.sqrt() * 200.0 * 575.0 / 1e3;
    assert!(cerca(r.vu_max_seccion, 0.75 * (r.vc + tope), 1e-12));
    assert!((tope - 342.9).abs() < 0.05);
}

#[test]
fn cortante_alto_reduce_la_separacion_a_200() {
    // §11.5.5.3: con Vs > (1/3) √f'c bw d, s ≤ d/4 ≤ 200 mm.
    let m = MaterialCortante {
        fc: 25.0,
        fyt: 420.0,
        lam: 1.0,
        norma: Cirsoc201_2005,
    };
    let r = armadura_cortante(&m, 600.0, 300.0, 900.0, None).unwrap();
    assert!(r.vs_req > 5.0 * 300.0 * 900.0 / 3.0 / 1e3);
    assert_eq!(r.s_max, 200.0);
}

#[test]
fn columna_zunchada_compresion_pura_usa_0_70() {
    // §9.3.2.2: φ = 0.70 con zunchos en compresión controlada (0.75 en ACI 318-19).
    let sec = SeccionColumna {
        contorno: vec![
            [-200.0, -200.0],
            [200.0, -200.0],
            [200.0, 200.0],
            [-200.0, 200.0],
        ],
        barras: vec![
            [-150.0, -150.0],
            [150.0, -150.0],
            [150.0, 150.0],
            [-150.0, 150.0],
        ],
        areas: vec![314.16; 4],
    };
    let mat = MaterialColumna {
        fc: 25.0,
        fy: 420.0,
        zunchada: true,
        norma: Cirsoc201_2005,
    };
    let r = seccion_en(&sec, &mat, 0.0, 1e6);
    assert_eq!(r.phi, 0.70);
    assert!(r.eps_t <= Cirsoc201_2005.es().recip() * 420.0);
}
