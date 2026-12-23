// SPDX-License-Identifier: GPL-3.0-or-later
// En las pruebas, un unwrap/expect/panic que falla es la prueba que falla
// (CONTRIBUTING.md §Rust y Python seguros).
#![allow(clippy::unwrap_used, clippy::expect_used, clippy::panic)]
//! Verificación del reparto de las cargas dibujadas en la planta (U19, issue #78):
//! puntuales, lineales y en zonas, contra el cálculo a mano de las zonas
//! tributarias a 45° y contra el equilibrio (lo que reciben los apoyos más lo que no
//! se reparte es la resultante de cada carga).

use nervi_core::losas::cargas::{
    repartir_cargas, CargaPlanta, FormaCarga, MotivoCarga, RepartoCargas,
};
use nervi_core::losas::{repartir, ApoyoReparto, HuecoReparto, LosaReparto};

const TOL: f64 = 1e-9;

fn cerca(a: f64, b: f64) {
    assert!(
        (a - b).abs() <= 1e-12 * b.abs().max(1.0),
        "{a} no es {b} (diferencia {})",
        a - b
    );
}

fn apoyo(p1: [f64; 2], p2: [f64; 2]) -> ApoyoReparto {
    ApoyoReparto { grupo: 0, p1, p2 }
}

fn rect(x0: f64, x1: f64, y0: f64, y1: f64) -> LosaReparto {
    LosaReparto {
        grupo: 0,
        contorno: vec![[x0, y0], [x1, y0], [x1, y1], [x0, y1]],
    }
}

/// Dos losas de 6 × 5 m lado a lado, como el ejemplo `edificio_fisico.py`, con vigas
/// en todos los bordes: 0 abajo izq., 1 abajo der., 2 arriba izq., 3 arriba der.,
/// 4 izquierda, 5 medio, 6 derecha.
fn dos_losas() -> (Vec<LosaReparto>, Vec<ApoyoReparto>) {
    (
        vec![rect(0.0, 6.0, 0.0, 5.0), rect(6.0, 12.0, 0.0, 5.0)],
        vec![
            apoyo([0.0, 0.0], [6.0, 0.0]),
            apoyo([6.0, 0.0], [12.0, 0.0]),
            apoyo([0.0, 5.0], [6.0, 5.0]),
            apoyo([6.0, 5.0], [12.0, 5.0]),
            apoyo([0.0, 0.0], [0.0, 5.0]),
            apoyo([6.0, 0.0], [6.0, 5.0]),
            apoyo([12.0, 0.0], [12.0, 5.0]),
        ],
    )
}

fn carga(forma: FormaCarga, valor: [f64; 2]) -> CargaPlanta {
    CargaPlanta {
        grupo: 0,
        forma,
        valor,
    }
}

/// Fuerza total que recibe el apoyo `k` (tramos y fuerzas concentradas).
fn recibe(r: &RepartoCargas, k: usize) -> f64 {
    recibe_en(r, k, 1.0)
}

/// Lo mismo con las abscisas en una unidad de `metros` metros.
fn recibe_en(r: &RepartoCargas, k: usize, metros: f64) -> f64 {
    r.piezas
        .iter()
        .filter(|p| p.apoyo == k)
        .map(|p| 0.5 * (p.q_a + p.q_b) * (p.b - p.a) * metros)
        .sum::<f64>()
        + r.puntuales
            .iter()
            .filter(|p| p.apoyo == k)
            .map(|p| p.p)
            .sum::<f64>()
}

fn total(r: &RepartoCargas) -> f64 {
    (0..7).map(|k| recibe(r, k)).sum()
}

fn uno(c: CargaPlanta) -> RepartoCargas {
    let (losas, apoyos) = dos_losas();
    repartir_cargas(&losas, &apoyos, &[], &[c], 1.0, TOL).unwrap()
}

/// Zona de 3 × 1,8 m (de x = 8,5 a 11,5 y de y = 2,8 a 4,6) con 3 kN/m² en la losa
/// derecha. Los puntos más cerca del borde derecho (x = 12) que del de arriba
/// (y = 5) cumplen x > 7 + y: es el triángulo de catetos 1,7, de área 1,445 m². A
/// mano: viga derecha 3 · 1,445 = 4,335 kN; viga de arriba 3 · (5,4 − 1,445) =
/// 11,865 kN. Nada va a las otras.
#[test]
fn zona_como_en_la_muestra() {
    let r = uno(carga(
        FormaCarga::Zona(vec![[8.5, 2.8], [11.5, 2.8], [11.5, 4.6], [8.5, 4.6]]),
        [3.0, 3.0],
    ));
    cerca(recibe(&r, 6), 4.335);
    cerca(recibe(&r, 3), 11.865);
    for k in [0, 1, 2, 4, 5] {
        assert_eq!(recibe(&r, k), 0.0);
    }
    assert!(r.puntuales.is_empty() && r.avisos.is_empty());
    cerca(r.sin_repartir[0], 0.0);
}

/// Una zona que cubre la losa entera reparte lo mismo que la losa: mismos tramos que
/// [`repartir`] multiplicados por q.
#[test]
fn zona_igual_a_la_losa_da_el_reparto_de_la_losa() {
    let (losas, apoyos) = dos_losas();
    let q = 2.5;
    let c = carga(
        FormaCarga::Zona(vec![[0.0, 0.0], [6.0, 0.0], [6.0, 5.0], [0.0, 5.0]]),
        [q, q],
    );
    let r = repartir_cargas(&losas, &apoyos, &[], &[c], 1.0, TOL).unwrap();
    let base = repartir(&losas[..1], &apoyos, TOL).unwrap();
    for k in 0..7 {
        let losa: f64 = base
            .piezas
            .iter()
            .filter(|p| p.apoyo == k)
            .map(|p| q * p.area())
            .sum();
        cerca(recibe(&r, k), losa);
    }
    cerca(total(&r), q * 30.0);
}

/// Tabique de 6 kN/m a lo ancho de la losa izquierda, en y = 3. Hasta x = 2 el borde
/// más cercano es el izquierdo (distancia x < 2 = 5 − y), de x = 2 a 4 el de arriba
/// y desde x = 4 el del medio. A mano: la viga de arriba recibe 6 kN/m de x = 2 a
/// x = 4 (12 kN); la izquierda y la del medio, 6 · 2 = 12 kN concentrados en y = 3,
/// porque el tabique les llega en perpendicular.
#[test]
fn tabique_que_cruza_la_losa() {
    let r = uno(carga(
        FormaCarga::Lineal([0.0, 3.0], [6.0, 3.0]),
        [6.0, 6.0],
    ));
    let arriba: Vec<_> = r.piezas.iter().filter(|p| p.apoyo == 2).collect();
    assert_eq!(arriba.len(), 1);
    cerca(arriba[0].a, 2.0);
    cerca(arriba[0].b, 4.0);
    cerca(arriba[0].q_a, 6.0);
    cerca(arriba[0].q_b, 6.0);
    for k in [4, 5] {
        let p: Vec<_> = r.puntuales.iter().filter(|p| p.apoyo == k).collect();
        assert_eq!(p.len(), 1, "apoyo {k}");
        cerca(p[0].s, 3.0);
        cerca(p[0].p, 12.0);
    }
    cerca(total(&r), 36.0);
}

/// Una carga sobre el eje de una viga la recibe esa viga entera, con su variación, y
/// una que sigue sobre la viga vecina pasa a esa.
#[test]
fn lineal_sobre_vigas() {
    let r = uno(carga(
        FormaCarga::Lineal([3.0, 5.0], [9.0, 5.0]),
        [10.0, 16.0],
    ));
    assert!(r.puntuales.is_empty());
    let izq: Vec<_> = r.piezas.iter().filter(|p| p.apoyo == 2).collect();
    let der: Vec<_> = r.piezas.iter().filter(|p| p.apoyo == 3).collect();
    assert_eq!((izq.len(), der.len(), r.piezas.len()), (1, 1, 2));
    cerca(izq[0].a, 3.0);
    cerca(izq[0].b, 6.0);
    cerca(izq[0].q_a, 10.0);
    cerca(izq[0].q_b, 13.0);
    cerca(der[0].a, 0.0);
    cerca(der[0].b, 3.0);
    cerca(der[0].q_a, 13.0);
    cerca(der[0].q_b, 16.0);
    cerca(total(&r), 0.5 * (10.0 + 16.0) * 6.0);
}

/// Una carga puntual sobre una viga va a esa viga, en su abscisa. Dentro de la losa,
/// al pie de la perpendicular sobre el borde apoyado más cercano.
#[test]
fn puntuales() {
    let r = uno(carga(FormaCarga::Puntual([6.0, 2.5]), [20.0, 0.0]));
    assert_eq!(r.puntuales.len(), 1);
    assert_eq!(r.puntuales[0].apoyo, 5);
    cerca(r.puntuales[0].s, 2.5);
    cerca(r.puntuales[0].p, 20.0);
    // En (1, 2) el borde más cercano es el izquierdo (x = 0): llega en y = 2.
    let r = uno(carga(FormaCarga::Puntual([1.0, 2.0]), [7.0, 0.0]));
    assert_eq!(r.puntuales[0].apoyo, 4);
    cerca(r.puntuales[0].s, 2.0);
    cerca(r.puntuales[0].p, 7.0);
}

/// Un tramo oblicuo dentro de la zona de la viga de abajo: se proyecta de x = 1 a
/// x = 2, así que la carga por metro de viga es q · L / 1 = 2 · √1,25 y la fuerza es
/// la del tramo (2 · √1,25).
#[test]
fn lineal_oblicua() {
    let r = uno(carga(
        FormaCarga::Lineal([1.0, 1.0], [2.0, 1.5]),
        [2.0, 2.0],
    ));
    assert_eq!(r.piezas.len(), 1);
    let p = r.piezas[0];
    assert_eq!(p.apoyo, 0);
    cerca(p.a, 1.0);
    cerca(p.b, 2.0);
    cerca(p.q_a, 2.0 * 1.25_f64.sqrt());
    cerca(p.q_b, 2.0 * 1.25_f64.sqrt());
}

/// Lo que cae en un hueco o fuera de las losas no llega a nadie y se informa.
#[test]
fn huecos_y_fuera_de_las_losas() {
    let (losas, apoyos) = dos_losas();
    let huecos = [HuecoReparto {
        grupo: 0,
        contorno: vec![[1.0, 1.0], [3.0, 1.0], [3.0, 2.0], [1.0, 2.0]],
    }];
    let cargas = [
        // Zona de 2 × 2 m: la mitad (2 m²) cae en el hueco.
        carga(
            FormaCarga::Zona(vec![[1.0, 1.0], [3.0, 1.0], [3.0, 3.0], [1.0, 3.0]]),
            [4.0, 4.0],
        ),
        // Lineal de x = −2 a 2 en y = 1,5: 2 m fuera de las losas, 1 m en el hueco.
        carga(FormaCarga::Lineal([-2.0, 1.5], [2.0, 1.5]), [5.0, 5.0]),
        carga(FormaCarga::Puntual([20.0, 1.0]), [3.0, 0.0]),
        carga(FormaCarga::Puntual([2.0, 1.5]), [3.0, 0.0]),
    ];
    let r = repartir_cargas(&losas, &apoyos, &huecos, &cargas, 1.0, TOL).unwrap();
    cerca(r.sin_repartir[0], 8.0);
    cerca(r.sin_repartir[1], 15.0);
    cerca(r.sin_repartir[2], 3.0);
    cerca(r.sin_repartir[3], 3.0);
    let recibido = total(&r);
    cerca(recibido, (16.0 - 8.0) + (20.0 - 15.0));
    assert!(r
        .avisos
        .iter()
        .all(|a| a.motivo == MotivoCarga::FueraDeLosas));
    assert_eq!(r.avisos.len(), 4);
}

/// Unidades: con las coordenadas en cm, las cargas siguen en kN/m, kN/m² y kN.
#[test]
fn unidades_en_centimetros() {
    let (losas, apoyos) = dos_losas();
    let escala = |p: [f64; 2]| [p[0] * 100.0, p[1] * 100.0];
    let losas: Vec<LosaReparto> = losas
        .into_iter()
        .map(|l| LosaReparto {
            grupo: 0,
            contorno: l.contorno.into_iter().map(escala).collect(),
        })
        .collect();
    let apoyos: Vec<ApoyoReparto> = apoyos
        .into_iter()
        .map(|a| apoyo(escala(a.p1), escala(a.p2)))
        .collect();
    let cargas = [
        carga(
            FormaCarga::Zona(vec![
                [850.0, 280.0],
                [1150.0, 280.0],
                [1150.0, 460.0],
                [850.0, 460.0],
            ]),
            [3.0, 3.0],
        ),
        carga(FormaCarga::Lineal([0.0, 300.0], [600.0, 300.0]), [6.0, 6.0]),
    ];
    let r = repartir_cargas(&losas, &apoyos, &[], &cargas, 0.01, 1e-7).unwrap();
    cerca((0..7).map(|k| recibe_en(&r, k, 0.01)).sum(), 16.2 + 36.0);
    cerca(recibe_en(&r, 6, 0.01), 4.335);
    let arriba: Vec<_> = r.piezas.iter().filter(|p| p.apoyo == 2).collect();
    cerca(arriba[0].q_a, 6.0);
}

/// Equilibrio con cargas variadas: cada carga reparte su resultante entera.
#[test]
fn equilibrio_de_cargas_variadas() {
    let (losas, apoyos) = dos_losas();
    let cargas = [
        carga(
            FormaCarga::Zona(vec![
                [2.0, 0.5],
                [9.0, 1.0],
                [7.0, 4.5],
                [4.0, 3.0],
                [1.0, 4.0],
            ]),
            [1.7, 1.7],
        ),
        carga(FormaCarga::Lineal([0.3, 0.2], [11.1, 4.7]), [2.0, 9.0]),
        carga(FormaCarga::Lineal([7.0, 0.0], [7.0, 5.0]), [3.0, 1.0]),
        carga(FormaCarga::Puntual([10.2, 3.3]), [11.0, 0.0]),
    ];
    let area_z = {
        let z = [[2.0, 0.5], [9.0, 1.0], [7.0, 4.5], [4.0, 3.0], [1.0, 4.0]];
        let n = z.len();
        0.5 * (0..n)
            .map(|k| z[k][0] * z[(k + 1) % n][1] - z[(k + 1) % n][0] * z[k][1])
            .sum::<f64>()
    };
    let largo = (10.8_f64).hypot(4.5);
    let esperado = 1.7 * area_z + 0.5 * (2.0 + 9.0) * largo + 0.5 * (3.0 + 1.0) * 5.0 + 11.0;
    let r = repartir_cargas(&losas, &apoyos, &[], &cargas, 1.0, TOL).unwrap();
    for s in &r.sin_repartir {
        assert!(s.abs() < 1e-9, "sin repartir {s}");
    }
    cerca(total(&r), esperado);
    for p in &r.piezas {
        assert!(p.a <= p.b + 1e-12 && p.q_a >= 0.0 && p.q_b >= 0.0);
    }
}
