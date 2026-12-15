// SPDX-License-Identifier: GPL-3.0-or-later
// En las pruebas, un unwrap/expect/panic que falla es la prueba que falla
// (CONTRIBUTING.md §Rust y Python seguros).
#![allow(clippy::unwrap_used, clippy::expect_used, clippy::panic)]
//! Verificación de los huecos en las losas (issue #148): el reparto por áreas
//! tributarias descuenta lo que cae dentro de los huecos. Cada caso se compara con
//! el cálculo a mano de las zonas a 45° menos la parte del hueco, y con el
//! equilibrio: la suma de las áreas tributarias es el área neta de la losa.

use nervi_core::huecos::{area_con_signo, area_quitada, triangular, HuecoTriangulado};
use nervi_core::losas::{
    repartir, repartir_con_huecos, ApoyoReparto, HuecoReparto, LosaReparto, Pieza, Reparto,
};
use nervi_core::planta::{panos_libres, panos_libres_con_huecos};

const TOL: f64 = 1e-9;

fn apoyo(p1: [f64; 2], p2: [f64; 2]) -> ApoyoReparto {
    ApoyoReparto { grupo: 0, p1, p2 }
}

fn cuatro_vigas(lx: f64, ly: f64) -> Vec<ApoyoReparto> {
    vec![
        apoyo([0.0, 0.0], [lx, 0.0]),
        apoyo([lx, 0.0], [lx, ly]),
        apoyo([lx, ly], [0.0, ly]),
        apoyo([0.0, ly], [0.0, 0.0]),
    ]
}

fn rect(x0: f64, y0: f64, x1: f64, y1: f64) -> Vec<[f64; 2]> {
    vec![[x0, y0], [x1, y0], [x1, y1], [x0, y1]]
}

fn losa(contorno: Vec<[f64; 2]>) -> LosaReparto {
    LosaReparto { grupo: 0, contorno }
}

fn hueco(contorno: Vec<[f64; 2]>) -> HuecoReparto {
    HuecoReparto { grupo: 0, contorno }
}

fn area_apoyo(r: &Reparto, k: usize) -> f64 {
    r.piezas
        .iter()
        .filter(|p| p.apoyo == k)
        .map(Pieza::area)
        .sum()
}

fn area_total(r: &Reparto) -> f64 {
    r.piezas.iter().map(Pieza::area).sum()
}

fn cerca(a: f64, b: f64) {
    assert!(
        (a - b).abs() <= 1e-12 * b.abs().max(1.0),
        "{a} no es {b} (diferencia {})",
        a - b
    );
}

#[test]
fn hueco_centrado_en_losa_cuadrada() {
    // Losa de 4 × 4 con un hueco de 2 × 2 en el centro. Cada triángulo a 45° tiene
    // 4 m² y el hueco le quita a cada uno un cuarto de su área (1 m²): 3 m² por viga.
    let r = repartir_con_huecos(
        &[losa(rect(0.0, 0.0, 4.0, 4.0))],
        &cuatro_vigas(4.0, 4.0),
        &[hueco(rect(1.0, 1.0, 3.0, 3.0))],
        TOL,
    )
    .unwrap();
    for k in 0..4 {
        cerca(area_apoyo(&r, k), 3.0);
    }
    cerca(area_total(&r), 12.0);
    cerca(r.area_huecos[0], 4.0);
    // En la viga de abajo el ancho sube de 0 a 1 m hasta x = 1, queda en 1 m hasta
    // x = 3 (el triángulo crece lo mismo que el hueco) y baja a 0 en x = 4.
    for p in r.piezas.iter().filter(|p| p.apoyo == 0) {
        let w = |x: f64| p.ancho_a + (p.ancho_b - p.ancho_a) * (x - p.a) / (p.b - p.a);
        for x in [p.a, 0.5 * (p.a + p.b), p.b] {
            let esperado = x.min(4.0 - x).min(1.0);
            cerca(w(x), esperado);
        }
    }
}

#[test]
fn hueco_en_la_esquina_no_convexo() {
    // Losa de 6 × 4 con un hueco en L en la esquina (0, 0): 3 m².
    let l = vec![
        [0.0, 0.0],
        [2.0, 0.0],
        [2.0, 1.0],
        [1.0, 1.0],
        [1.0, 2.0],
        [0.0, 2.0],
    ];
    let r = repartir_con_huecos(
        &[losa(rect(0.0, 0.0, 6.0, 4.0))],
        &cuatro_vigas(6.0, 4.0),
        &[hueco(l)],
        TOL,
    )
    .unwrap();
    cerca(area_total(&r), 21.0);
    cerca(r.area_huecos[0], 3.0);
    // Las vigas de la derecha y de arriba no ven el hueco: su trapecio y su triángulo
    // son los de la losa llena (Nilson et al., 14.ª ed., §12.3).
    cerca(area_apoyo(&r, 1), 4.0);
    cerca(area_apoyo(&r, 2), 8.0);
    // La viga de abajo pierde la parte del hueco bajo las bisectrices: el cuadrado
    // [0,2]×[0,1] menos la parte sobre y = x (0,5 m²) → 1,5 m²; la de la izquierda,
    // por simetría respecto de y = x, también 1,5 m².
    cerca(area_apoyo(&r, 0), 8.0 - 1.5);
    cerca(area_apoyo(&r, 3), 4.0 - 1.5);
}

#[test]
fn hueco_entre_dos_losas_y_de_otro_piso() {
    // Dos losas de 5 × 4 con una viga en el medio; el hueco de 2 × 2 cae 1 m en cada
    // una. Otro hueco igual en el piso 1 no les toca nada.
    let mut apoyos = vec![
        apoyo([0.0, 0.0], [10.0, 0.0]),
        apoyo([10.0, 0.0], [10.0, 4.0]),
        apoyo([10.0, 4.0], [0.0, 4.0]),
        apoyo([0.0, 4.0], [0.0, 0.0]),
        apoyo([5.0, 0.0], [5.0, 4.0]),
    ];
    apoyos.push(ApoyoReparto {
        grupo: 1,
        p1: [0.0, 0.0],
        p2: [1.0, 0.0],
    });
    let otro = HuecoReparto {
        grupo: 1,
        contorno: rect(0.0, 0.0, 10.0, 4.0),
    };
    let r = repartir_con_huecos(
        &[
            losa(rect(0.0, 0.0, 5.0, 4.0)),
            losa(rect(5.0, 0.0, 10.0, 4.0)),
        ],
        &apoyos,
        &[hueco(rect(4.0, 1.0, 6.0, 3.0)), otro],
        TOL,
    )
    .unwrap();
    cerca(r.area_huecos[0], 2.0);
    cerca(r.area_huecos[1], 2.0);
    cerca(area_total(&r), 40.0 - 4.0);
}

#[test]
fn sin_huecos_es_igual_que_antes() {
    // Un hueco lejos de la losa no cambia ni un bit del reparto.
    let losas = [losa(rect(0.0, 0.0, 6.0, 4.0))];
    let apoyos = cuatro_vigas(6.0, 4.0);
    let a = repartir(&losas, &apoyos, TOL).unwrap();
    let b =
        repartir_con_huecos(&losas, &apoyos, &[hueco(rect(20.0, 20.0, 21.0, 21.0))], TOL).unwrap();
    assert_eq!(a.piezas, b.piezas);
    assert_eq!(b.area_huecos, vec![0.0]);
}

#[test]
fn hueco_que_tapa_la_losa() {
    // El hueco cubre toda la losa: no queda nada que repartir.
    let r = repartir_con_huecos(
        &[losa(rect(0.0, 0.0, 4.0, 3.0))],
        &cuatro_vigas(4.0, 3.0),
        &[hueco(rect(-1.0, -1.0, 5.0, 4.0))],
        TOL,
    )
    .unwrap();
    assert!(r.piezas.is_empty());
    cerca(r.area_huecos[0], 12.0);
}

#[test]
fn triangulos_y_area_quitada() {
    // Polígono en U (no convexo): 3 × 3 menos la muesca de 1 × 2 → 7 m².
    let u = vec![
        [0.0, 0.0],
        [3.0, 0.0],
        [3.0, 3.0],
        [2.0, 3.0],
        [2.0, 1.0],
        [1.0, 1.0],
        [1.0, 3.0],
        [0.0, 3.0],
    ];
    let t = triangular(&u);
    assert_eq!(t.len(), 6);
    let suma: f64 = t.iter().map(|x| area_con_signo(x)).sum();
    cerca(suma, 7.0);
    // La parte de la U dentro del cuadrado [0,3]×[2,3] (no convexa) son las dos
    // patas: 2 m².
    let h = [HuecoTriangulado::new(&rect(0.0, 2.0, 3.0, 3.0))];
    cerca(area_quitada(&u, &h), 2.0);
}

#[test]
fn losas_automaticas_saltean_los_panos_tapados() {
    // Dos paños de 6 × 5; el hueco tapa el de la derecha entero y una parte del de
    // la izquierda.
    let s = [
        [[0.0, 0.0], [12.0, 0.0]],
        [[12.0, 0.0], [12.0, 5.0]],
        [[12.0, 5.0], [0.0, 5.0]],
        [[0.0, 5.0], [0.0, 0.0]],
        [[6.0, 0.0], [6.0, 5.0]],
    ];
    assert_eq!(panos_libres(&s, &[], TOL).len(), 2);
    let libres = panos_libres_con_huecos(&s, &[], &[rect(5.0, 0.0, 12.0, 5.0)], TOL);
    assert_eq!(libres.len(), 1);
    assert!(libres[0].iter().all(|p| p[0] <= 6.0));
    // Un hueco chico dentro del paño no lo saltea.
    let libres = panos_libres_con_huecos(&s, &[], &[rect(2.0, 2.0, 3.0, 3.0)], TOL);
    assert_eq!(libres.len(), 2);
}
