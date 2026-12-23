// SPDX-License-Identifier: GPL-3.0-or-later
// En las pruebas, un unwrap/expect/panic que falla es la prueba que falla
// (CONTRIBUTING.md §Rust y Python seguros).
#![allow(clippy::unwrap_used, clippy::expect_used, clippy::panic)]
//! Verificación de la generación del modelo de cálculo desde el modelo físico
//! (issue #74): partición de barras, brazos rígidos, apoyos, diafragmas y paso de
//! las cargas por estática exacta. El criterio de salida (mismo resultado que el
//! modelo armado a mano) está en `tests/test_idealizacion.py`.

use nervi_core::idealizacion::{
    idealizar, Cargado, ColumnaIdeal, Entrada, ModeloIdeal, MotivoIdeal, MuroIdeal, PuntualIdeal,
    TipoBarra, TramoIdeal, VigaIdeal,
};

const TOL: f64 = 1e-6;

fn columna(x: f64, y: f64, z1: f64, z2: f64, b: f64, h: f64, angulo: f64) -> ColumnaIdeal {
    ColumnaIdeal {
        punto: [x, y],
        z1,
        z2,
        b,
        h,
        angulo,
        circular: false,
        excentricidad: [0.0, 0.0],
    }
}

fn viga(p1: [f64; 2], p2: [f64; 2], z: f64) -> VigaIdeal {
    VigaIdeal { p1, p2, z }
}

fn base() -> Entrada {
    Entrada {
        niveles: vec![0.0, 3.0, 6.0],
        base: 0.0,
        n_casos: 1,
        tol: TOL,
        ..Default::default()
    }
}

fn de(m: &ModeloIdeal, tipo: TipoBarra, origen: usize) -> Vec<usize> {
    (0..m.barras.len())
        .filter(|&k| m.barras[k].tipo == tipo && m.barras[k].origen == origen)
        .collect()
}

/// Fuerza vertical total y momentos alrededor del origen de todas las cargas del
/// modelo generado (las de barra, con su posición real sobre la barra).
fn resultantes(m: &ModeloIdeal) -> [f64; 3] {
    let mut r = [0.0; 3];
    for c in &m.cargas_nudo {
        let p = m.nudos[c.nudo];
        r[0] += c.fz;
        r[1] += c.mx + p[1] * c.fz;
        r[2] += c.my - p[0] * c.fz;
    }
    for c in &m.cargas_barra {
        let b = &m.barras[c.barra];
        let (pi, pj) = (m.nudos[b.i], m.nudos[b.j]);
        let l = ((pj[0] - pi[0]).powi(2) + (pj[1] - pi[1]).powi(2)).sqrt();
        let d = [(pj[0] - pi[0]) / l, (pj[1] - pi[1]) / l];
        let f = 0.5 * (c.q_a + c.q_b) * (c.b - c.a);
        let centro = if f != 0.0 {
            c.a + (c.b - c.a) * (c.q_a + 2.0 * c.q_b) / (3.0 * (c.q_a + c.q_b))
        } else {
            c.a
        };
        let s = b.brazo_i + centro;
        let (x, y) = (pi[0] + d[0] * s, pi[1] + d[1] * s);
        r[0] -= f;
        r[1] -= y * f;
        r[2] += x * f;
    }
    for c in &m.cargas_puntuales {
        let b = &m.barras[c.barra];
        let (pi, pj) = (m.nudos[b.i], m.nudos[b.j]);
        let l = ((pj[0] - pi[0]).powi(2) + (pj[1] - pi[1]).powi(2)).sqrt();
        let d = [(pj[0] - pi[0]) / l, (pj[1] - pi[1]) / l];
        let s = b.brazo_i + c.a;
        let (x, y) = (pi[0] + d[0] * s, pi[1] + d[1] * s);
        r[0] -= c.p;
        r[1] -= y * c.p;
        r[2] += x * c.p;
    }
    r
}

fn cerca(a: f64, b: f64) -> bool {
    (a - b).abs() <= 1e-12 * a.abs().max(b.abs()).max(1.0)
}

#[test]
fn portico_de_un_vano_con_brazos() {
    let mut e = base();
    e.columnas = vec![
        columna(0.0, 0.0, 0.0, 3.0, 0.4, 0.4, 0.0),
        columna(6.0, 0.0, 0.0, 3.0, 0.4, 0.4, 0.0),
    ];
    e.vigas = vec![viga([0.0, 0.0], [6.0, 0.0], 3.0)];
    e.diafragmas = vec![1];
    let m = idealizar(&e).unwrap();
    assert_eq!(m.nudos.len(), 4);
    assert_eq!(m.barras.len(), 3);
    assert_eq!(m.apoyos.len(), 2);
    let v = m.barras[de(&m, TipoBarra::Viga, 0)[0]];
    assert!(cerca(v.brazo_i, 0.2) && cerca(v.brazo_j, 0.2));
    assert_eq!(m.diafragmas.len(), 1);
    assert_eq!(m.diafragmas[0].1.len(), 2);
}

#[test]
fn brazo_de_columna_girada_y_circular() {
    // Columna de 0.6 x 0.2 girada 30°: semiancho sobre X = 0.3·cos30 + 0.1·sin30.
    let mut e = base();
    let a = 30f64.to_radians();
    e.columnas = vec![columna(0.0, 0.0, 0.0, 3.0, 0.6, 0.2, a)];
    e.columnas.push(ColumnaIdeal {
        circular: true,
        ..columna(5.0, 0.0, 0.0, 3.0, 0.5, 0.5, 0.0)
    });
    e.vigas = vec![viga([0.0, 0.0], [5.0, 0.0], 3.0)];
    let m = idealizar(&e).unwrap();
    let v = m.barras[de(&m, TipoBarra::Viga, 0)[0]];
    assert!(cerca(v.brazo_i, 0.3 * a.cos() + 0.1 * a.sin()));
    assert!(cerca(v.brazo_j, 0.25));
}

#[test]
fn particion_en_cruces_apoyos_y_pisos() {
    let mut e = base();
    // Columna de dos pisos: se parte donde llega la viga en el nivel 3.
    e.columnas = vec![
        columna(0.0, 0.0, 0.0, 6.0, 0.3, 0.3, 0.0),
        columna(8.0, 0.0, 0.0, 3.0, 0.3, 0.3, 0.0),
        columna(0.0, 8.0, 0.0, 3.0, 0.3, 0.3, 0.0),
        columna(8.0, 8.0, 0.0, 3.0, 0.3, 0.3, 0.0),
    ];
    e.vigas = vec![
        viga([0.0, 0.0], [8.0, 0.0], 3.0),
        viga([0.0, 0.0], [8.0, 8.0], 3.0), // diagonal
        viga([0.0, 8.0], [8.0, 0.0], 3.0), // diagonal: se cruzan en (4, 4)
        viga([4.0, 0.0], [4.0, 4.0], 3.0), // apoya en el medio de la 0 y en el cruce
    ];
    let m = idealizar(&e).unwrap();
    assert_eq!(de(&m, TipoBarra::Columna, 0).len(), 2);
    assert_eq!(de(&m, TipoBarra::Viga, 0).len(), 2);
    assert_eq!(de(&m, TipoBarra::Viga, 1).len(), 2);
    assert_eq!(de(&m, TipoBarra::Viga, 2).len(), 2);
    assert_eq!(de(&m, TipoBarra::Viga, 3).len(), 1);
    // Solo las bases van empotradas.
    assert_eq!(m.apoyos.len(), 4);
    assert!(m.apoyos.iter().all(|&n| m.nudos[n][2] == 0.0));
    // Sin columnas en el cruce ni en el apoyo de la viga sobre viga: sin brazos ahí.
    for k in de(&m, TipoBarra::Viga, 3) {
        assert_eq!((m.barras[k].brazo_i, m.barras[k].brazo_j), (0.0, 0.0));
    }
}

#[test]
fn nudos_a_menos_de_la_tolerancia_se_unen() {
    let mut e = base();
    e.columnas = vec![columna(0.0, 0.0, 0.0, 3.0, 0.3, 0.3, 0.0)];
    e.vigas = vec![viga([0.3e-6, -0.2e-6], [4.0, 0.0], 3.0)];
    let m = idealizar(&e).unwrap();
    assert_eq!(m.nudos.len(), 3);
}

#[test]
fn cargas_por_estatica_exacta() {
    // Viga de 6 m entre columnas de 0.4 con un trapecio y un triángulo en dos casos:
    // la fuerza y los momentos totales no cambian al pasar a barras y nudos.
    let mut e = base();
    e.n_casos = 2;
    e.columnas = vec![
        columna(0.0, 0.0, 0.0, 3.0, 0.4, 0.4, 0.0),
        columna(6.0, 1.0, 0.0, 3.0, 0.4, 0.4, 0.0),
        columna(3.0, 0.5, 0.0, 3.0, 0.3, 0.3, 0.0),
    ];
    e.vigas = vec![viga([0.0, 0.0], [6.0, 1.0], 3.0)];
    let l = 37f64.sqrt();
    e.tramos = vec![
        TramoIdeal {
            elemento: Cargado::Viga(0),
            a: 0.0,
            b: 2.5,
            q: vec![[0.0, 10.0], [0.0, 4.0]],
        },
        TramoIdeal {
            elemento: Cargado::Viga(0),
            a: 2.5,
            b: l,
            q: vec![[10.0, 1.0], [4.0, 0.0]],
        },
    ];
    let m = idealizar(&e).unwrap();
    assert_eq!(de(&m, TipoBarra::Viga, 0).len(), 2);
    // Resultantes esperadas, integradas a mano sobre el eje de la viga.
    let d = [6.0 / l, 1.0 / l];
    let mut esperado = [0.0; 3];
    for t in &e.tramos {
        for q in &t.q {
            let f = 0.5 * (q[0] + q[1]) * (t.b - t.a);
            let s = t.a + (t.b - t.a) * (q[0] + 2.0 * q[1]) / (3.0 * (q[0] + q[1]));
            esperado[0] -= f;
            esperado[1] -= d[1] * s * f;
            esperado[2] += d[0] * s * f;
        }
    }
    let r = resultantes(&m);
    for k in 0..3 {
        assert!(cerca(r[k], esperado[k]), "{k}: {} != {}", r[k], esperado[k]);
    }
    assert!(
        !m.cargas_nudo.is_empty(),
        "lo de los brazos pasa a los nudos"
    );
}

#[test]
fn viga_sobre_muro_y_carga_del_muro() {
    let mut e = base();
    e.muros = vec![MuroIdeal {
        p1: [0.0, 0.0],
        p2: [0.0, 5.0],
        z1: 0.0,
        z2: 6.0,
        espesor: 0.2,
    }];
    e.columnas = vec![columna(6.0, 2.5, 0.0, 3.0, 0.4, 0.4, 0.0)];
    e.vigas = vec![
        viga([0.0, 0.0], [0.0, 5.0], 3.0), // sobre el muro
        viga([0.0, 2.5], [6.0, 2.5], 3.0), // llega al centro del muro
    ];
    e.diafragmas = vec![1, 2];
    e.tramos = vec![
        TramoIdeal {
            elemento: Cargado::Viga(0),
            a: 0.0,
            b: 5.0,
            q: vec![[2.0, 8.0]],
        },
        TramoIdeal {
            elemento: Cargado::Muro(0, 2),
            a: 1.0,
            b: 4.0,
            q: vec![[3.0, 3.0]],
        },
    ];
    let m = idealizar(&e).unwrap();
    assert!(m
        .avisos
        .iter()
        .any(|a| a.viga == 0 && a.otro == Some(0) && a.motivo == MotivoIdeal::VigaSobreMuro));
    assert!(de(&m, TipoBarra::Viga, 0).is_empty());
    // El muro: una barra por piso en su centro.
    assert_eq!(de(&m, TipoBarra::Muro, 0).len(), 2);
    // La viga que llega al muro tiene el brazo del semiespesor (0.1) en ese extremo.
    let v = m.barras[de(&m, TipoBarra::Viga, 1)[0]];
    assert!(cerca(v.brazo_i, 0.1) && cerca(v.brazo_j, 0.2));
    // La carga de la viga sobre el muro: 25 kN con el centroide en y = 3 m, al
    // nudo del centro (y = 2.5) con el momento de su excentricidad.
    let r = resultantes(&m);
    let esperado_f = -(25.0 + 9.0);
    let esperado_mx = -(25.0 * 3.0 + 9.0 * 2.5);
    assert!(cerca(r[0], esperado_f) && cerca(r[1], esperado_mx) && cerca(r[2], 0.0));
    // Muro y columna arrancan en la base: dos apoyos.
    assert_eq!(m.apoyos.len(), 2);
}

#[test]
fn brazos_que_ocupan_toda_la_luz() {
    let mut e = base();
    e.columnas = vec![
        columna(0.0, 0.0, 0.0, 3.0, 0.6, 0.6, 0.0),
        columna(0.5, 0.0, 0.0, 3.0, 0.6, 0.6, 0.0),
    ];
    e.vigas = vec![viga([0.0, 0.0], [0.5, 0.0], 3.0)];
    let m = idealizar(&e).unwrap();
    let v = m.barras[de(&m, TipoBarra::Viga, 0)[0]];
    assert_eq!((v.brazo_i, v.brazo_j), (0.0, 0.0));
    assert_eq!(m.avisos[0].motivo, MotivoIdeal::BrazosSinLuz);
}

#[test]
fn datos_invalidos() {
    let mut e = base();
    e.vigas = vec![viga([1.0, 1.0], [1.0, 1.0], 3.0)];
    assert!(idealizar(&e).is_err());
    let mut e = base();
    e.tol = 0.0;
    assert!(idealizar(&e).is_err());
}

#[test]
fn columna_por_la_cara_y_la_esquina() {
    // Issue #144. Columna de 0.4 x 0.3 con la esquina −x −y en (0, 0) (eje en
    // (0.2, 0.15)) y viga de (0, 0) a (5, 0) sobre la cara −y: el nudo está en el
    // punto fijo, la columna lleva un brazo horizontal hasta su eje y la viga uno
    // de 0.4 (toda la sección sobre +x).
    let mut e = base();
    e.columnas = vec![ColumnaIdeal {
        excentricidad: [0.2, 0.15],
        ..columna(0.0, 0.0, 0.0, 3.0, 0.4, 0.3, 0.0)
    }];
    // En (5, 0), por el centro de la cara +x: eje en (4.8, 0) y la viga llega a
    // la cara −x, a 0.4 del nudo.
    e.columnas.push(ColumnaIdeal {
        excentricidad: [-0.2, 0.0],
        ..columna(5.0, 0.0, 0.0, 3.0, 0.4, 0.3, 0.0)
    });
    e.vigas = vec![viga([0.0, 0.0], [5.0, 0.0], 3.0)];
    let m = idealizar(&e).unwrap();
    let c0 = m.barras[de(&m, TipoBarra::Columna, 0)[0]];
    let c1 = m.barras[de(&m, TipoBarra::Columna, 1)[0]];
    assert_eq!(c0.excentricidad, [0.2, 0.15]);
    assert_eq!(c1.excentricidad, [-0.2, 0.0]);
    assert_eq!(m.nudos[c0.i], [0.0, 0.0, 0.0]);
    assert_eq!(m.nudos[c1.j], [5.0, 0.0, 3.0]);
    let v = m.barras[de(&m, TipoBarra::Viga, 0)[0]];
    assert!(cerca(v.brazo_i, 0.4));
    assert!(cerca(v.brazo_j, 0.4));
    // Una viga que sale hacia afuera de la cara fija no tiene brazo.
    e.vigas = vec![viga([0.0, 0.0], [0.0, -4.0], 3.0)];
    let m = idealizar(&e).unwrap();
    assert_eq!(m.barras[de(&m, TipoBarra::Viga, 0)[0]].brazo_i, 0.0);
}

#[test]
fn brazo_de_viga_con_columna_excentrica_girada() {
    // 0.6 x 0.2 girada 90° (el ancho sobre Y) con la cara +x local fija en (0, 0):
    // eje en (0, −0.3). Una viga hacia +X llega a la cara a 0.1 (el semiancho del
    // alto); una hacia −Y, a 0.6.
    let mut e = base();
    e.columnas = vec![ColumnaIdeal {
        excentricidad: [0.0, -0.3],
        ..columna(0.0, 0.0, 0.0, 3.0, 0.6, 0.2, 90f64.to_radians())
    }];
    e.vigas = vec![
        viga([0.0, 0.0], [5.0, 0.0], 3.0),
        viga([0.0, 0.0], [0.0, -5.0], 3.0),
    ];
    let m = idealizar(&e).unwrap();
    assert!(cerca(m.barras[de(&m, TipoBarra::Viga, 0)[0]].brazo_i, 0.1));
    assert!(cerca(m.barras[de(&m, TipoBarra::Viga, 1)[0]].brazo_i, 0.6));
}

#[test]
fn tramos_con_la_cara_a_plomo_o_al_eje() {
    // Dos tramos con la cara −y fija en y = 0: 0.4 x 0.4 abajo y 0.3 x 0.3
    // arriba. Comparten el nudo del cambio, en el punto fijo, y cada uno tiene su
    // brazo hasta su eje: 0.2 y 0.15 a plomo, 0.2 los dos alineados al eje.
    for arriba in [0.15, 0.2] {
        let mut e = base();
        e.niveles = vec![0.0, 3.0, 6.0];
        e.columnas = vec![
            ColumnaIdeal {
                excentricidad: [0.0, 0.2],
                ..columna(0.0, 0.0, 0.0, 3.0, 0.4, 0.4, 0.0)
            },
            ColumnaIdeal {
                excentricidad: [0.0, arriba],
                ..columna(0.0, 0.0, 3.0, 6.0, 0.3, 0.3, 0.0)
            },
        ];
        let m = idealizar(&e).unwrap();
        let a = m.barras[de(&m, TipoBarra::Columna, 0)[0]];
        let b = m.barras[de(&m, TipoBarra::Columna, 1)[0]];
        assert_eq!(a.j, b.i);
        assert_eq!(a.excentricidad[1], 0.2);
        assert_eq!(b.excentricidad[1], arriba);
    }
}

#[test]
fn excentricidad_no_finita() {
    let mut e = base();
    e.columnas = vec![ColumnaIdeal {
        excentricidad: [f64::NAN, 0.0],
        ..columna(0.0, 0.0, 0.0, 3.0, 0.4, 0.4, 0.0)
    }];
    assert!(idealizar(&e).is_err());
}

#[test]
fn cargas_puntuales_por_estatica_exacta() {
    // U19. Viga de 6 m entre columnas de 0.4 (brazos de 0.2), partida por una
    // columna en x = 3: una fuerza en la parte flexible (x = 1.5), una en el brazo
    // del extremo (x = 0.1, al nudo con su momento) y una en el nudo del medio
    // (x = 3, a la primera barra). La fuerza y los momentos totales no cambian.
    let mut e = base();
    e.n_casos = 2;
    e.columnas = vec![
        columna(0.0, 0.0, 0.0, 3.0, 0.4, 0.4, 0.0),
        columna(3.0, 0.0, 0.0, 3.0, 0.4, 0.4, 0.0),
        columna(6.0, 0.0, 0.0, 3.0, 0.4, 0.4, 0.0),
    ];
    e.vigas = vec![viga([0.0, 0.0], [6.0, 0.0], 3.0)];
    let fuerzas = [(1.5, [10.0, 4.0]), (0.1, [7.0, 0.0]), (3.0, [5.0, 2.0])];
    e.puntuales = fuerzas
        .iter()
        .map(|&(s, p)| PuntualIdeal {
            elemento: Cargado::Viga(0),
            s,
            p: p.to_vec(),
        })
        .collect();
    let m = idealizar(&e).unwrap();
    let r = resultantes(&m);
    let (mut f, mut my) = (0.0, 0.0);
    for (s, p) in fuerzas {
        for q in p {
            f -= q;
            my += s * q;
        }
    }
    assert!(
        cerca(r[0], f) && cerca(r[1], 0.0) && cerca(r[2], my),
        "{r:?}"
    );
    // La de x = 1.5 queda en la barra, a 1.3 del fin del brazo.
    let b = de(&m, TipoBarra::Viga, 0)[0];
    assert!(m
        .cargas_puntuales
        .iter()
        .any(|c| c.barra == b && c.caso == 0 && cerca(c.a, 1.3) && cerca(c.p, 10.0)));
    // La de x = 0.1 cae en el brazo: al nudo.
    assert!(m.cargas_nudo.iter().any(|c| cerca(c.fz, -7.0)));
}

#[test]
fn carga_puntual_en_muro() {
    let mut e = base();
    e.muros = vec![MuroIdeal {
        p1: [0.0, 0.0],
        p2: [0.0, 5.0],
        z1: 0.0,
        z2: 6.0,
        espesor: 0.2,
    }];
    e.puntuales = vec![PuntualIdeal {
        elemento: Cargado::Muro(0, 2),
        s: 4.0,
        p: vec![6.0],
    }];
    let m = idealizar(&e).unwrap();
    let r = resultantes(&m);
    assert!(
        cerca(r[0], -6.0) && cerca(r[1], -24.0) && cerca(r[2], 0.0),
        "{r:?}"
    );
}
