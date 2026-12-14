// SPDX-License-Identifier: GPL-3.0-or-later
// En las pruebas, un unwrap/expect/panic que falla es la prueba que falla
// (CONTRIBUTING.md §Rust y Python seguros).
#![allow(clippy::unwrap_used, clippy::expect_used, clippy::panic)]
//! Pruebas de la geometría en planta de las herramientas de dibujo (`nervi_core::planta`).

use nervi_core::planta::{
    cruces, dentro, pano_en, panos, panos_libres, partir, punto_interior, vigas_entre_columnas,
};

const TOL: f64 = 1e-6;

/// Vigas del ejemplo: ejes A, B, C (x = 0, 6, 12) y 1, 2 (y = 0, 5).
fn vigas() -> Vec<[[f64; 2]; 2]> {
    let mut s = Vec::new();
    for y in [0.0, 5.0] {
        s.push([[0.0, y], [6.0, y]]);
        s.push([[6.0, y], [12.0, y]]);
    }
    for x in [0.0, 6.0, 12.0] {
        s.push([[x, 0.0], [x, 5.0]]);
    }
    s
}

fn area(p: &[[f64; 2]]) -> f64 {
    (0..p.len())
        .map(|k| {
            let (a, b) = (p[k], p[(k + 1) % p.len()]);
            a[0] * b[1] - a[1] * b[0]
        })
        .sum::<f64>()
        / 2.0
}

fn mismo_poligono(p: &[[f64; 2]], esperado: &[[f64; 2]]) {
    assert_eq!(p.len(), esperado.len(), "{p:?}");
    let k = p
        .iter()
        .position(|q| (q[0] - esperado[0][0]).abs() < 1e-9 && (q[1] - esperado[0][1]).abs() < 1e-9)
        .expect("falta el primer vértice");
    for (i, e) in esperado.iter().enumerate() {
        let q = p[(k + i) % p.len()];
        assert!(
            (q[0] - e[0]).abs() < 1e-9 && (q[1] - e[1]).abs() < 1e-9,
            "{p:?}"
        );
    }
}

#[test]
fn pano_rectangular() {
    let p = pano_en(&vigas(), [8.0, 2.0], TOL).unwrap();
    mismo_poligono(&p, &[[6.0, 0.0], [12.0, 0.0], [12.0, 5.0], [6.0, 5.0]]);
    assert!((area(&p) - 30.0).abs() < 1e-9);
    let p = pano_en(&vigas(), [1.0, 4.0], TOL).unwrap();
    mismo_poligono(&p, &[[0.0, 0.0], [6.0, 0.0], [6.0, 5.0], [0.0, 5.0]]);
    // Afuera no hay paño.
    assert!(pano_en(&vigas(), [13.0, 2.0], TOL).is_none());
    assert!(pano_en(&vigas(), [6.0, 7.0], TOL).is_none());
}

#[test]
fn vigas_de_punta_a_punta_y_voladizos() {
    // Las vigas largas se cruzan sin cortarse en el medio; un voladizo y una viga
    // suelta adentro no cambian el paño.
    let mut s = vec![
        [[0.0, 0.0], [12.0, 0.0]],
        [[0.0, 5.0], [12.0, 5.0]],
        [[0.0, 0.0], [0.0, 5.0]],
        [[6.0, -1.0], [6.0, 6.0]],
        [[12.0, 0.0], [12.0, 5.0]],
    ];
    s.push([[12.0, 0.0], [14.5, 0.0]]); // voladizo
    s.push([[8.0, 2.0], [9.0, 2.0]]); // isla suelta
    let p = pano_en(&s, [10.0, 1.0], TOL).unwrap();
    mismo_poligono(&p, &[[6.0, 0.0], [12.0, 0.0], [12.0, 5.0], [6.0, 5.0]]);
}

#[test]
fn pano_en_l_y_triangulo() {
    let s = vec![
        [[0.0, 0.0], [10.0, 0.0]],
        [[10.0, 0.0], [10.0, 4.0]],
        [[10.0, 4.0], [4.0, 4.0]],
        [[4.0, 4.0], [4.0, 8.0]],
        [[4.0, 8.0], [0.0, 8.0]],
        [[0.0, 8.0], [0.0, 0.0]],
        [[0.0, 0.0], [4.0, 4.0]], // diagonal: deja un triángulo abajo a la izquierda
    ];
    let p = pano_en(&s, [3.0, 1.0], TOL).unwrap();
    mismo_poligono(&p, &[[0.0, 0.0], [10.0, 0.0], [10.0, 4.0], [4.0, 4.0]]);
    let p = pano_en(&s, [1.0, 5.0], TOL).unwrap();
    mismo_poligono(&p, &[[0.0, 0.0], [4.0, 4.0], [4.0, 8.0], [0.0, 8.0]]);
}

#[test]
fn abierto_no_es_pano() {
    let s = vec![
        [[0.0, 0.0], [6.0, 0.0]],
        [[6.0, 0.0], [6.0, 5.0]],
        [[6.0, 5.0], [0.0, 5.0]],
    ];
    assert!(pano_en(&s, [3.0, 2.0], TOL).is_none());
    assert!(pano_en(&[], [0.0, 0.0], TOL).is_none());
}

#[test]
fn cruces_de_ejes() {
    let ejes = vec![
        [[0.0, -1.0], [0.0, 6.0]],
        [[6.0, -1.0], [6.0, 6.0]],
        [[-1.0, 0.0], [13.0, 0.0]],
        [[-1.0, 5.0], [13.0, 5.0]],
    ];
    let mut c = cruces(&ejes, TOL);
    c.sort_by(|a, b| a[0].total_cmp(&b[0]).then(a[1].total_cmp(&b[1])));
    assert_eq!(c, vec![[0.0, 0.0], [0.0, 5.0], [6.0, 0.0], [6.0, 5.0]]);
}

#[test]
fn partir_en_columnas() {
    let cols = [
        [0.0, 0.0],
        [6.0, 0.0],
        [12.0, 0.0],
        [6.0, 5.0],
        [9.0, 0.0000001],
    ];
    let t = partir([[0.0, 0.0], [12.0, 0.0]], &cols, 1e-6);
    assert_eq!(t.len(), 2);
    assert!((t[0] - 0.5).abs() < 1e-12 && (t[1] - 0.75).abs() < 1e-12);
    assert!(partir([[0.0, 0.0], [12.0, 0.0]], &cols, 1e-9).len() == 1);
}

#[test]
fn todos_los_panos() {
    // Dos paños de 6 × 5 y un voladizo que no cierra nada.
    let mut s = vigas();
    s.push([[12.0, 5.0], [14.0, 7.0]]);
    let p = panos(&s, TOL);
    assert_eq!(p.len(), 2);
    mismo_poligono(&p[0], &[[0.0, 0.0], [6.0, 0.0], [6.0, 5.0], [0.0, 5.0]]);
    mismo_poligono(&p[1], &[[6.0, 0.0], [12.0, 0.0], [12.0, 5.0], [6.0, 5.0]]);
    // Cada paño es el mismo que da pano_en con un punto de adentro.
    for q in &p {
        let c = punto_interior(q).unwrap();
        assert_eq!(pano_en(&s, c, TOL).as_deref(), Some(q.as_slice()));
        assert!(area(q) > 0.0);
    }
}

#[test]
fn panos_en_l_triangulo_y_sin_cerrar() {
    // L de 4 × 4 con un hueco de 2 × 2, y un triángulo aparte.
    let l = [
        [0.0, 0.0],
        [4.0, 0.0],
        [4.0, 2.0],
        [2.0, 2.0],
        [2.0, 4.0],
        [0.0, 4.0],
    ];
    let t = [[10.0, 0.0], [13.0, 0.0], [10.0, 3.0]];
    let mut s: Vec<[[f64; 2]; 2]> = Vec::new();
    for pol in [&l[..], &t[..]] {
        for k in 0..pol.len() {
            s.push([pol[k], pol[(k + 1) % pol.len()]]);
        }
    }
    s.push([[20.0, 0.0], [24.0, 0.0]]);
    s.push([[24.0, 0.0], [24.0, 3.0]]);
    let p = panos(&s, TOL);
    assert_eq!(p.len(), 2);
    assert!((area(&p[0]) - 12.0).abs() < 1e-12);
    assert!((area(&p[1]) - 4.5).abs() < 1e-12);
    assert!(panos(&[], TOL).is_empty());
}

#[test]
fn panos_libres_saltan_las_losas_que_hay() {
    let s = vigas();
    let losa = vec![[0.0, 0.0], [6.0, 0.0], [6.0, 5.0], [0.0, 5.0]];
    let libres = panos_libres(&s, &[losa], TOL);
    assert_eq!(libres.len(), 1);
    mismo_poligono(
        &libres[0],
        &[[6.0, 0.0], [12.0, 0.0], [12.0, 5.0], [6.0, 5.0]],
    );
    // Una losa que cubre todo deja sin paños libres.
    let todo = vec![[0.0, 0.0], [12.0, 0.0], [12.0, 5.0], [0.0, 5.0]];
    assert!(panos_libres(&s, &[todo], TOL).is_empty());
}

#[test]
fn punto_interior_y_dentro() {
    let l = [
        [0.0, 0.0],
        [4.0, 0.0],
        [4.0, 2.0],
        [2.0, 2.0],
        [2.0, 4.0],
        [0.0, 4.0],
    ];
    let c = punto_interior(&l).unwrap();
    assert!(dentro(c, &l));
    assert_eq!(c, [2.0, 1.0]);
    assert!(!dentro([3.0, 3.0], &l));
    assert!(dentro([1.0, 3.0], &l));
    assert!(punto_interior(&[[0.0, 0.0], [1.0, 0.0], [2.0, 0.0]]).is_none());
}

#[test]
fn vigas_automaticas_entre_columnas() {
    // Ejes A, B, C (x = 0, 6, 12) verticales y 1, 2 (y = 0, 5) horizontales, con un
    // poco de vuelo; columnas en los seis cruces menos (12, 5).
    let ejes = [
        [[0.0, -1.0], [0.0, 6.0]],
        [[6.0, -1.0], [6.0, 6.0]],
        [[12.0, -1.0], [12.0, 6.0]],
        [[-1.0, 0.0], [13.0, 0.0]],
        [[-1.0, 5.0], [13.0, 5.0]],
    ];
    let columnas = [
        [0.0, 0.0],
        [6.0, 0.0],
        [12.0, 0.0],
        [0.0, 5.0],
        [6.0, 5.0],
        [7.0, 2.0],
    ];
    let v = vigas_entre_columnas(&ejes, &columnas, &[], TOL);
    assert_eq!(
        v,
        vec![
            [[0.0, 0.0], [0.0, 5.0]],
            [[6.0, 0.0], [6.0, 5.0]],
            [[0.0, 0.0], [6.0, 0.0]],
            [[6.0, 0.0], [12.0, 0.0]],
            [[0.0, 5.0], [6.0, 5.0]],
        ]
    );
    // Con una viga de punta a punta en el eje 1, ese eje no suma nada.
    let hay = [[[0.0, 0.0], [12.0, 0.0]]];
    let v = vigas_entre_columnas(&ejes, &columnas, &hay, TOL);
    assert_eq!(v.len(), 3);
    assert!(v.iter().all(|t| t[0][1] != 0.0 || t[1][1] != 0.0));
    // Un eje repetido no duplica vigas.
    let dos = [ejes[3], ejes[3]];
    assert_eq!(vigas_entre_columnas(&dos, &columnas, &[], TOL).len(), 2);
}

#[test]
fn nudos_cercanos_y_agrupar() {
    use nervi_core::planta::{agrupar, nudos_cercanos};
    let p = [
        [0.0, 0.0],
        [0.004, 0.0],
        [5.0, 5.0],
        [5.0, 5.0],
        [0.008, 0.003],
        [9.0, 0.0],
    ];
    assert_eq!(nudos_cercanos(&p, 0.01), vec![(0, 1), (0, 4), (1, 4)]);
    assert_eq!(nudos_cercanos(&p, 0.001), vec![]);
    assert_eq!(agrupar(&p, 0.01), vec![0, 0, 2, 2, 0, 5]);
    // En cadena: 0–1 y 1–2 a menos de tol aunque 0–2 esté más lejos.
    let q = [[0.0, 0.0], [0.009, 0.0], [0.018, 0.0]];
    assert_eq!(agrupar(&q, 0.01), vec![0, 0, 0]);
}

#[test]
fn superpuestos_y_lados_sin_apoyo() {
    use nervi_core::planta::{lados_sin_apoyo, puntos_sin_apoyo, superpuestos};
    let s = [
        [[0.0, 0.0], [6.0, 0.0]],
        [[5.6, 0.0], [12.0, 0.0]],    // se superpone 0,4 con el primero
        [[6.0, 0.0], [12.0, 0.0]],    // toca al primero en un punto: no
        [[0.0, 0.0], [6.0, 0.0]],     // repetido, pero en otro piso
        [[0.0, 0.002], [3.0, 0.002]], // casi encima del primero
    ];
    let r = superpuestos(&s, &[1, 1, 1, 2, 1], 0.01);
    let pares: Vec<(usize, usize)> = r.iter().map(|&(i, j, _)| (i, j)).collect();
    assert_eq!(pares, vec![(0, 1), (0, 4), (1, 2)]);
    assert!((r[0].2 - 0.4).abs() < 1e-12);
    // Losa de 0..12 x 0..5 con vigas abajo (en dos tramos), a la derecha y arriba.
    let losa = [[0.0, 0.0], [12.0, 0.0], [12.0, 5.0], [0.0, 5.0]];
    let apoyos = [
        [[0.0, 0.0], [6.0, 0.0]],
        [[6.0, 0.0], [12.0, 0.0]],
        [[12.0, 0.0], [12.0, 5.0]],
        [[0.0, 5.0], [8.0, 5.0]], // falta de 8 a 12 arriba
    ];
    assert_eq!(lados_sin_apoyo(&losa, &apoyos, 1e-6), vec![2, 3]);
    let cols = [[0.0, 0.0], [3.0, 0.0], [7.0, 7.0]];
    assert_eq!(
        puntos_sin_apoyo(&cols, &[[0.0, 0.0]], &[[[2.0, 0.0], [4.0, 0.0]]], 1e-6),
        vec![2]
    );
}

#[test]
fn en_rectangulo_ventana_y_cruce() {
    use nervi_core::planta::en_rectangulo;
    let formas = vec![
        vec![[0.0, 0.0], [4.0, 0.0]], // viga sobre y = 0
        vec![[1.0, 1.0], [2.0, 1.0]], // viga corta adentro
        vec![[-1.0, -1.0], [9.0, -1.0], [9.0, 9.0], [-1.0, 9.0]], // losa que envuelve
        vec![[2.9, 2.9], [3.1, 2.9], [3.1, 3.1], [2.9, 3.1]], // columna adentro
        vec![[10.0, 0.0], [12.0, 0.0]], // lejos
    ];
    let cerradas = [false, false, true, true, false];
    let r = [0.5, 0.5, 3.5, 3.5];
    assert_eq!(en_rectangulo(&formas, &cerradas, r, false), vec![1, 3]);
    // El cruce suma la losa (el rectángulo está dentro) pero no la viga de y = 0.
    assert_eq!(en_rectangulo(&formas, &cerradas, r, true), vec![1, 2, 3]);
    // Una viga que atraviesa el rectángulo sin extremos dentro.
    let r2 = [1.0, -0.5, 2.0, 0.5];
    assert_eq!(en_rectangulo(&formas, &cerradas, r2, true), vec![0, 2]);
    assert_eq!(
        en_rectangulo(&formas, &cerradas, r2, false),
        Vec::<usize>::new()
    );
    // Las esquinas pueden venir en cualquier orden.
    assert_eq!(
        en_rectangulo(&formas, &cerradas, [3.5, 3.5, 0.5, 0.5], false),
        vec![1, 3]
    );
}
