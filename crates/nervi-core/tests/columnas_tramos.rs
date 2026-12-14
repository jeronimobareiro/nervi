// SPDX-License-Identifier: GPL-3.0-or-later
//! Lote de tramos de columna del edificio (C5, tanda 3):
//! `disenar_tramos` elige y verifica igual que `elegir_armadura` seguida de
//! `verificar` tramo por tramo, bit a bit, incluidas las candidatas completadas
//! con barras de área nula y los tramos sin armadura que alcance.

use nervi_core::diseno::columna::{
    disenar_tramos, elegir_armadura, elegir_armadura_en_serie, verificar, Candidata,
    FamiliaColumna, MaterialColumna, SeccionColumna, Solicitacion, TramoColumna,
};

fn rectangulo(hy: f64, hz: f64) -> Vec<[f64; 2]> {
    vec![
        [-hy / 2.0, -hz / 2.0],
        [hy / 2.0, -hz / 2.0],
        [hy / 2.0, hz / 2.0],
        [-hy / 2.0, hz / 2.0],
    ]
}

/// Barras iguales en el perímetro de un cuadrado de lado `lado` (mm) con el eje
/// de las barras a `e` del borde: `n` por cara, esquinas incluidas, completadas
/// con barras de área nula hasta `n_max`.
fn perimetro(lado: f64, e: f64, n: usize, area: f64, n_max: usize) -> SeccionColumna {
    let a = lado / 2.0 - e;
    let mut pos = Vec::new();
    for i in 0..n {
        let t = -a + 2.0 * a * i as f64 / (n - 1) as f64;
        pos.push([t, -a]);
        pos.push([t, a]);
        if i > 0 && i < n - 1 {
            pos.push([-a, t]);
            pos.push([a, t]);
        }
    }
    let mut areas = vec![area; pos.len()];
    while pos.len() < n_max {
        pos.push([0.0, 0.0]);
        areas.push(0.0);
    }
    SeccionColumna {
        contorno: rectangulo(lado, lado),
        barras: pos,
        areas,
    }
}

fn familia(lado: f64) -> FamiliaColumna {
    let mat = MaterialColumna::new(25.0, 420.0, false);
    let ag = lado * lado;
    // Candidatas por área creciente: 4, 8 y 12 barras de Ø16, Ø20 y Ø25.
    let mut cands = Vec::new();
    for (d, a) in [(16.0, 201.06), (20.0, 314.16), (25.0, 490.87)] {
        for n in [2, 3, 4] {
            let sec = perimetro(lado, 40.0 + 10.0 + d / 2.0, n, a, 12);
            let ast: f64 = sec.areas.iter().sum();
            let po = 0.85 * 25.0 * (ag - ast) + 420.0 * ast;
            cands.push(Candidata {
                seccion: sec,
                phi_pn_max: 0.65 * 0.80 * po / 1e3,
                phi_pnt: 0.9 * 420.0 * ast / 1e3,
            });
        }
    }
    cands.sort_by(|a, b| {
        let sa: f64 = a.seccion.areas.iter().sum();
        let sb: f64 = b.seccion.areas.iter().sum();
        sa.total_cmp(&sb)
    });
    FamiliaColumna {
        candidatas: cands,
        mat,
    }
}

fn sin_nulas(s: &SeccionColumna) -> SeccionColumna {
    let (barras, areas) = s
        .barras
        .iter()
        .zip(&s.areas)
        .filter(|(_, &a)| a != 0.0)
        .map(|(b, &a)| (*b, a))
        .unzip();
    SeccionColumna {
        contorno: s.contorno.clone(),
        barras,
        areas,
    }
}

#[test]
fn lote_igual_a_elegir_y_verificar_tramo_por_tramo() {
    let familias = vec![familia(400.0), familia(500.0)];
    // Tramos con compresión y flexión biaxial crecientes, el último sin solución.
    let mut sol: Vec<Solicitacion> = Vec::new();
    let mut tramos = Vec::new();
    for t in 0..12usize {
        let a = sol.len();
        let escala = 1.0 + t as f64;
        for p in 0..9 {
            let f = p as f64 / 8.0;
            sol.push([
                300.0 * escala * (0.5 + f),
                25.0 * escala * (1.0 - 2.0 * f),
                -15.0 * escala * f,
            ]);
        }
        tramos.push(TramoColumna {
            familia: t % 2,
            solicitaciones: a..sol.len(),
        });
    }
    let r = disenar_tramos(&familias, &tramos, &sol);
    let mut con = 0;
    let mut sin = 0;
    for (t, res) in tramos.iter().zip(&r) {
        let f = &familias[t.familia];
        let s = &sol[t.solicitaciones.clone()];
        let k = elegir_armadura(&f.candidatas, &f.mat, s);
        assert_eq!(res.elegida, k);
        match k {
            Some(k) => {
                con += 1;
                let c = &f.candidatas[k];
                let v = verificar(&sin_nulas(&c.seccion), &f.mat, s, c.phi_pn_max, c.phi_pnt);
                assert_eq!(res.razones.len(), v.len());
                for (a, b) in res.razones.iter().zip(&v) {
                    for (x, y) in [
                        (a.phi_mn, b.phi_mn),
                        (a.momento, b.momento),
                        (a.axial, b.axial),
                        (a.razon, b.razon),
                    ] {
                        assert_eq!(x.to_bits(), y.to_bits());
                    }
                }
                assert!(v.iter().all(|x| x.razon <= 1.0));
            }
            None => {
                sin += 1;
                assert!(res.razones.is_empty());
            }
        }
    }
    // El lote recorre los dos casos.
    assert!(con > 0 && sin > 0, "con {con}, sin {sin}");
}

#[test]
fn sin_solicitaciones_no_hay_eleccion() {
    let f = familia(400.0);
    assert!(elegir_armadura_en_serie(&f.candidatas, &f.mat, &[]).is_none());
}
