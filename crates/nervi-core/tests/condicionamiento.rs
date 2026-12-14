// SPDX-License-Identifier: GPL-3.0-or-later
// En las pruebas, un unwrap/expect/panic que falla es la prueba que falla
// (CONTRIBUTING.md §Rust y Python seguros).
#![allow(clippy::unwrap_used, clippy::expect_used, clippy::panic)]
//! Condicionamiento del sistema de ecuaciones (`nervi_core::solucion`): el
//! resultado no depende de las unidades, el refinamiento iterativo recupera la
//! exactitud con rigideces muy distintas y una matriz mal condicionada se
//! informa aparte de un mecanismo.
//!
//! Fuentes: voladizo de dos tramos con distinta rigidez por trabajos virtuales
//! (Timoshenko y Gere, *Mechanics of Materials*, deflexiones por integración del
//! momento); McGuire, Gallagher y Ziemian, *Matrix Structural Analysis*, 2.ª ed.,
//! ejemplo 5.4 (cercha espacial), en kN y mm como en el libro.

use nervi_core::espacial::{analizar_3d, Barra3d, CasoCarga3d, Modelo3d};
use nervi_core::{analizar, Barra, CasoCarga, ErrorNervi, Modelo};

/// Voladizo de largo `2a` empotrado en el nudo 0: el tramo junto al
/// empotramiento tiene rigidez `EI` y el del extremo `k·EI`; carga `P` en la
/// punta. Por trabajos virtuales, con `b = a` el largo del tramo rígido:
///   δ = P [(L³ - b³) / EI + b³ / (k EI)] / 3,
///   θ = P [(L² - b²) / EI + b² / (k EI)] / 2.
fn voladizo_dos_tramos(k: f64) -> (Modelo, f64, f64) {
    let (e, i, a, p) = (2.0e8, 4.0e-4, 2.0, 10.0);
    let mut m = Modelo::new();
    let n0 = m.agregar_nudo(0.0, 0.0);
    let n1 = m.agregar_nudo(a, 0.0);
    let n2 = m.agregar_nudo(2.0 * a, 0.0);
    m.agregar_barra(Barra::new(n0, n1, e, 0.02, i));
    m.agregar_barra(Barra::new(n1, n2, e * k, 0.02, i));
    m.apoyar(n0, true, true, true);
    let mut c = CasoCarga::new("P");
    c.nodales.push((n2, [0.0, -p, 0.0]));
    m.agregar_caso(c);
    let (l, b, ei) = (2.0 * a, a, e * i);
    let flecha = -p * ((l.powi(3) - b.powi(3)) / ei + b.powi(3) / (k * ei)) / 3.0;
    let giro = -p * ((l * l - b * b) / ei + b * b / (k * ei)) / 2.0;
    (m, flecha, giro)
}

#[test]
fn rigideces_muy_distintas_dan_la_solucion_exacta() {
    for k in [1.0, 1e4, 1e8, 1e9] {
        let (m, flecha, giro) = voladizo_dos_tramos(k);
        let r = analizar(&m).unwrap();
        let d = r.casos[0].desplazamientos[2];
        let (ef, eg) = (
            ((d[1] - flecha) / flecha).abs(),
            ((d[2] - giro) / giro).abs(),
        );
        eprintln!(
            "k = {k:e}: error flecha {ef:e}, giro {eg:e}, condición {:e}",
            r.condicion
        );
        assert!(ef < 1e-14 && eg < 1e-14, "k = {k:e}: {ef:e} {eg:e}");
    }
}

/// Pórtico espacial de `n × n` vanos y `pisos` pisos; `esc` es la unidad de
/// largo (1 = m, 1000 = mm) y `k` multiplica la rigidez de las vigas.
fn edificio(n: usize, pisos: usize, esc: f64, k: f64) -> (Modelo3d, usize) {
    let (e, g) = (2.5e7 / (esc * esc), 1.0e7 / (esc * esc));
    let (s2, s4) = (esc * esc, esc.powi(4));
    let mut m = Modelo3d::new();
    let id = |p: usize, i: usize, j: usize| p * (n + 1) * (n + 1) + i * (n + 1) + j;
    for p in 0..=pisos {
        for i in 0..=n {
            for j in 0..=n {
                m.agregar_nudo(
                    i as f64 * 5.0 * esc,
                    j as f64 * 5.0 * esc,
                    p as f64 * 3.0 * esc,
                );
            }
        }
    }
    let columna = |a, b| {
        Barra3d::new(
            a,
            b,
            e,
            g,
            0.16 * s2,
            2.13e-3 * s4,
            2.13e-3 * s4,
            3.6e-3 * s4,
        )
    };
    let viga = |a, b| {
        Barra3d::new(
            a,
            b,
            e * k,
            g * k,
            0.12 * s2,
            1.6e-3 * s4,
            9e-4 * s4,
            1.2e-3 * s4,
        )
    };
    for p in 0..pisos {
        for i in 0..=n {
            for j in 0..=n {
                m.agregar_barra(columna(id(p, i, j), id(p + 1, i, j)));
            }
        }
    }
    for p in 1..=pisos {
        for i in 0..=n {
            for j in 0..=n {
                if i < n {
                    m.agregar_barra(viga(id(p, i, j), id(p, i + 1, j)));
                }
                if j < n {
                    m.agregar_barra(viga(id(p, i, j), id(p, i, j + 1)));
                }
            }
        }
    }
    for i in 0..=n {
        for j in 0..=n {
            m.empotrar(id(0, i, j));
        }
    }
    let tope = id(pisos, 0, 0);
    let mut c = CasoCarga3d::new("H");
    c.nodales.push((tope, [10.0, 5.0, -20.0, 0.0, 0.0, 0.0]));
    m.agregar_caso(c);
    (m, tope)
}

#[test]
fn el_resultado_no_depende_de_las_unidades() {
    let (m, tope) = edificio(3, 5, 1.0, 1.0);
    let (mm, _) = edificio(3, 5, 1000.0, 1.0);
    let r = analizar_3d(&m).unwrap();
    let rmm = analizar_3d(&mm).unwrap();
    let u = r.casos[0].desplazamientos[tope];
    let umm = rmm.casos[0].desplazamientos[tope];
    for d in 0..3 {
        let rel = ((umm[d] / 1000.0 - u[d]) / u[d]).abs();
        assert!(rel < 1e-13, "GDL {d}: {rel:e}");
    }
    let rel_cond = ((rmm.condicion - r.condicion) / r.condicion).abs();
    assert!(
        rel_cond < 1e-6,
        "condición {:e} y {:e}",
        r.condicion,
        rmm.condicion
    );
    assert!(r.condicion > 1.0 && r.condicion < 1e6, "{:e}", r.condicion);
}

#[test]
fn mal_condicionada_no_es_un_mecanismo() {
    // Vigas 10⁸ veces más rígidas que las columnas: se resuelve (κ ≈ 4e11) y
    // la condición queda informada.
    let (m, _) = edificio(3, 5, 1.0, 1e8);
    let r = analizar_3d(&m).unwrap();
    assert!(
        r.condicion > 1e10 && r.condicion < 1e12,
        "{:e}",
        r.condicion
    );
    // 10¹⁰ veces: la estructura es estable pero perdería casi todas las cifras.
    let (m, _) = edificio(3, 5, 1.0, 1e10);
    match analizar_3d(&m) {
        Err(ErrorNervi::MalCondicionada { condicion }) => {
            assert!((1e12..1e15).contains(&condicion), "{condicion:e}")
        }
        otro => panic!("se esperaba MalCondicionada: {otro:?}"),
    }
    // Un mecanismo sigue siendo un mecanismo: columna articulada en la base,
    // con carga horizontal en la cabeza.
    let mut m = Modelo3d::new();
    let base = m.agregar_nudo(0.0, 0.0, 0.0);
    let cabeza = m.agregar_nudo(0.0, 0.0, 3.0);
    m.agregar_barra(Barra3d::new(
        base, cabeza, 2.5e7, 1.0e7, 0.16, 2e-3, 2e-3, 3e-3,
    ));
    m.apoyar(base, [true, true, true, false, false, false]);
    let mut c = CasoCarga3d::new("H");
    c.nodales.push((cabeza, [10.0, 0.0, 0.0, 0.0, 0.0, 0.0]));
    m.agregar_caso(c);
    assert!(matches!(analizar_3d(&m), Err(ErrorNervi::Mecanismo(_))));
}

/// Cercha espacial del ejemplo 5.4 de McGuire, Gallagher y Ziemian con bielas,
/// en `esc` (1 = m, 1000 = mm). Devuelve el modelo.
fn cercha_5_4(esc: f64) -> Modelo3d {
    let e = 2.0e8 / (esc * esc);
    let mut m = Modelo3d::new();
    let a = m.agregar_nudo(2.0 * esc, 4.0 * esc, 8.0 * esc);
    let apoyos = [[0.0, 0.0], [8.0, 0.0], [8.0, 6.0], [0.0, 6.0]];
    for (k, [x, y]) in apoyos.into_iter().enumerate() {
        let n = m.agregar_nudo(x * esc, y * esc, 0.0);
        m.apoyar(n, [true, true, true, false, false, false]);
        let area = [0.02, 0.03, 0.04, 0.03][k] * esc * esc;
        // Como `Modelo3D.agregar_biela`: G = E e inercias y J iguales a A², que se condensan por completo.
        let b = Barra3d::new(a, n, e, e, area, area * area, area * area, area * area).biela();
        m.agregar_barra(b);
    }
    let mut c = CasoCarga3d::new("P");
    c.nodales.push((a, [200.0, 600.0, -800.0, 0.0, 0.0, 0.0]));
    m.agregar_caso(c);
    m
}

#[test]
fn bielas_en_milimetros() {
    // Antes la condensación dejaba un resto de redondeo en el giro de torsión
    // del extremo i, que en mm parecía una rigidez y daba "mecanismo".
    let r = analizar_3d(&cercha_5_4(1.0)).unwrap();
    let rmm = analizar_3d(&cercha_5_4(1000.0)).unwrap();
    let u = r.casos[0].desplazamientos[0];
    let umm = rmm.casos[0].desplazamientos[0];
    for d in 0..3 {
        let rel = ((umm[d] / 1000.0 - u[d]) / u[d]).abs();
        assert!(rel < 1e-13, "GDL {d}: {rel:e}");
    }
    // v_a = 2.722 mm (libro, con cosenos redondeados a 4 cifras).
    assert!((umm[1] - 2.722).abs() < 2e-3 * 2.722, "{}", umm[1]);
}
