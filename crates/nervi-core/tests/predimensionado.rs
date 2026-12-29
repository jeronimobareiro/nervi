// SPDX-License-Identifier: GPL-3.0-or-later
// En las pruebas, un unwrap/expect/panic que falla es la prueba que falla
// (CONTRIBUTING.md §Rust y Python seguros).
#![allow(clippy::unwrap_used, clippy::expect_used, clippy::panic)]
//! Verificación del predimensionado (C8, #82) y de la reducción de la sobrecarga
//! (#79) contra el cálculo a mano con las fórmulas citadas en el módulo.

use nervi_core::predimensionado::*;

const TOL: f64 = 1e-12;

fn cerca(a: f64, b: f64) {
    assert!((a - b).abs() <= TOL * b.abs().max(1.0), "{a} != {b}");
}

#[test]
fn reduccion_de_sobrecarga() {
    // KLL·AT = 400 m²: 0,25 + 4,57/20 = 0,4785.
    cerca(
        factor_reduccion_sobrecarga(4.0, 100.0, 2),
        0.25 + 4.57 / 20.0,
    );
    // Un solo piso: no baja de 0,50.
    cerca(factor_reduccion_sobrecarga(4.0, 100.0, 1), 0.5);
    // Muchos pisos: no baja de 0,40.
    cerca(factor_reduccion_sobrecarga(4.0, 10_000.0, 5), 0.4);
    // Debajo de 37,16 m² no se reduce.
    cerca(factor_reduccion_sobrecarga(4.0, 9.0, 1), 1.0);
    // Justo en el límite sí se aplica la fórmula: 0,25 + 4,57/√37,16 ≈ 0,9997.
    cerca(
        factor_reduccion_sobrecarga(1.0, 37.16, 1),
        0.25 + 4.57 / 37.16_f64.sqrt(),
    );
    cerca(
        factor_reduccion_sobrecarga(2.0, 50.0, 1),
        0.25 + 4.57 / 10.0,
    );
}

#[test]
fn alturas_en_una_direccion() {
    cerca(
        altura_minima_una_direccion(Elemento::Losa, Apoyos::Simple, 4.0, 420.0),
        0.2,
    );
    cerca(
        altura_minima_una_direccion(Elemento::Losa, Apoyos::AmbosContinuos, 4.2, 420.0),
        0.15,
    );
    cerca(
        altura_minima_una_direccion(Elemento::Losa, Apoyos::Voladizo, 1.5, 420.0),
        0.15,
    );
    // fy = 280 MPa: factor 0,4 + 280/700 = 0,8.
    cerca(
        altura_minima_una_direccion(Elemento::Losa, Apoyos::UnExtremoContinuo, 4.8, 280.0),
        0.16,
    );
    cerca(
        altura_minima_una_direccion(Elemento::Viga, Apoyos::Simple, 6.4, 420.0),
        0.4,
    );
    cerca(
        altura_minima_una_direccion(Elemento::Viga, Apoyos::UnExtremoContinuo, 7.4, 420.0),
        0.4,
    );
    cerca(
        altura_minima_una_direccion(Elemento::Viga, Apoyos::AmbosContinuos, 8.4, 420.0),
        0.4,
    );
    cerca(
        altura_minima_una_direccion(Elemento::Viga, Apoyos::Voladizo, 2.0, 420.0),
        0.25,
    );
}

#[test]
fn dos_direcciones_rigida_media_y_sin_vigas() {
    // Muros en los bordes (αfm = ∞): ℓn (0,8 + 420/1400)/(36 + 9β), β = 1.
    let r = altura_minima_dos_direcciones(
        &PanoDosDirecciones {
            luz_libre: 6.0,
            beta: 1.0,
            c: f64::INFINITY,
            borde_debil: false,
        },
        420.0,
    )
    .unwrap();
    cerca(r.h, 6.0 * 1.1 / 45.0);
    // Paño chico: manda el mínimo absoluto de 90 mm.
    let r = altura_minima_dos_direcciones(
        &PanoDosDirecciones {
            luz_libre: 3.0,
            beta: 1.0,
            c: f64::INFINITY,
            borde_debil: false,
        },
        420.0,
    )
    .unwrap();
    cerca(r.h, 0.090);
    // Vigas rígidas: αfm = c/h³ > 2 con la altura del tramo rígido.
    let r = altura_minima_dos_direcciones(
        &PanoDosDirecciones {
            luz_libre: 6.0,
            beta: 1.2,
            c: 0.05,
            borde_debil: false,
        },
        420.0,
    )
    .unwrap();
    cerca(r.h, 6.0 * 1.1 / (36.0 + 9.0 * 1.2));
    assert!(r.alfa_fm > 2.0);
    // Vigas flexibles: la altura cumple con igualdad la ecuación del tramo medio
    // con su propio αfm (y vale al menos 125 mm).
    let p = PanoDosDirecciones {
        luz_libre: 7.0,
        beta: 1.0,
        c: 0.003,
        borde_debil: false,
    };
    let r = altura_minima_dos_direcciones(&p, 420.0).unwrap();
    assert!(r.alfa_fm > 0.2 && r.alfa_fm <= 2.0, "αfm = {}", r.alfa_fm);
    let pedida = 7.0 * 1.1 / (36.0 + 5.0 * (r.alfa_fm - 0.2));
    assert!(r.h >= 0.125);
    assert!(
        (r.h - pedida.max(0.125)).abs() <= 1e-12,
        "{} {}",
        r.h,
        pedida
    );
    // Un poco menos ya no cumple.
    let h = r.h * (1.0 - 1e-9);
    assert!(h < 7.0 * 1.1 / (36.0 + 5.0 * (p.c / h.powi(3) - 0.2)));
    // Borde discontinuo débil: 10 % más (§8.3.1.2.1).
    let r2 = altura_minima_dos_direcciones(
        &PanoDosDirecciones {
            luz_libre: 6.0,
            beta: 1.0,
            c: f64::INFINITY,
            borde_debil: true,
        },
        420.0,
    )
    .unwrap();
    cerca(r2.h, 1.1 * 6.0 * 1.1 / 45.0);
    // Vigas casi sin rigidez: losa sin vigas, fuera del alcance.
    assert!(altura_minima_dos_direcciones(
        &PanoDosDirecciones {
            luz_libre: 6.0,
            beta: 1.0,
            c: 1e-6,
            borde_debil: false
        },
        420.0,
    )
    .is_none());
}

fn viga(p1: [f64; 2], p2: [f64; 2]) -> VigaPredim {
    VigaPredim {
        grupo: 0,
        p1,
        p2,
        b: 0.2,
        h: 0.5,
        e: 25_000.0,
    }
}

fn rect(x0: f64, y0: f64, x1: f64, y1: f64) -> Vec<[f64; 2]> {
    vec![[x0, y0], [x1, y0], [x1, y1], [x0, y1]]
}

#[test]
fn losas_en_una_y_dos_direcciones() {
    // Dos paños de 5 × 5 m y uno de 2 × 5 m, todo sobre vigas de 20 × 50.
    let losas = vec![
        LosaPredim {
            grupo: 0,
            contorno: rect(0.0, 0.0, 5.0, 5.0),
            e: 25_000.0,
        },
        // Con un vértice alineado de más, que se quita.
        LosaPredim {
            grupo: 0,
            contorno: vec![[5.0, 0.0], [10.0, 0.0], [10.0, 5.0], [7.5, 5.0], [5.0, 5.0]],
            e: 25_000.0,
        },
        LosaPredim {
            grupo: 0,
            contorno: rect(10.0, 0.0, 12.0, 5.0),
            e: 25_000.0,
        },
        // Voladizo de 1,5 m que solo apoya en la viga de y = 0.
        LosaPredim {
            grupo: 0,
            contorno: rect(0.0, -1.5, 5.0, 0.0),
            e: 25_000.0,
        },
        // Forma en L: no se predimensiona.
        LosaPredim {
            grupo: 0,
            contorno: vec![
                [20.0, 0.0],
                [24.0, 0.0],
                [24.0, 2.0],
                [22.0, 2.0],
                [22.0, 4.0],
                [20.0, 4.0],
            ],
            e: 25_000.0,
        },
    ];
    let mut vigas = Vec::new();
    for x in [0.0, 5.0, 10.0, 12.0] {
        vigas.push(viga([x, 0.0], [x, 5.0]));
    }
    for y in [0.0, 5.0] {
        vigas.push(viga([0.0, y], [5.0, y]));
        vigas.push(viga([5.0, y], [10.0, y]));
        vigas.push(viga([10.0, y], [12.0, y]));
    }
    let r = predimensionar_losas(&losas, &vigas, &[], 420.0, 1e-6);
    // Paño 2 × 5: β > 2, una dirección de 2 m, continuo de un lado (x = 10).
    assert_eq!(
        r[2],
        ResultadoLosa::Hecho {
            tipo: TipoLosa::UnaDireccion(Apoyos::UnExtremoContinuo),
            luz: 2.0,
            h: 2.0 / 24.0,
        }
    );
    // Voladizo: 1,5 / 10.
    assert_eq!(
        r[3],
        ResultadoLosa::Hecho {
            tipo: TipoLosa::Voladizo,
            luz: 1.5,
            h: 0.15
        }
    );
    assert_eq!(r[4], ResultadoLosa::NoHecho(MotivoLosa::NoRectangular));
    // Paño del medio 5 × 5: a mano. Ib = 0,2·0,5³/12; αf·h³ = 12 Ib/ℓ2.
    let ib = 0.2 * 0.5_f64.powi(3) / 12.0;
    // Bordes: y = 0 (ℓ2 = 5/2 + 1,5/2 por el voladizo... no: el voladizo está debajo
    // del primer paño, no de este) → 2,5; x = 10 (vecino de 2 m) → 2,5 + 1;
    // y = 5 → 2,5; x = 5 (vecino de 5 m) → 5.
    let c = (12.0 * ib / 2.5 + 12.0 * ib / 3.5 + 12.0 * ib / 2.5 + 12.0 * ib / 5.0) / 4.0;
    let ln = 5.0 - 0.2;
    let esperado = altura_minima_dos_direcciones(
        &PanoDosDirecciones {
            luz_libre: ln,
            beta: 1.0,
            c,
            borde_debil: false,
        },
        420.0,
    )
    .unwrap();
    // Los bordes y = 0 e y = 5 son discontinuos: si αf < 0,8 suben 10 %.
    let debil = 12.0 * ib / 2.5 / esperado.h.powi(3) < 0.8;
    let esperado = if debil {
        altura_minima_dos_direcciones(
            &PanoDosDirecciones {
                luz_libre: ln,
                beta: 1.0,
                c,
                borde_debil: true,
            },
            420.0,
        )
        .unwrap()
    } else {
        esperado
    };
    match r[1] {
        ResultadoLosa::Hecho {
            tipo: TipoLosa::DosDirecciones { beta, alfa_fm },
            luz,
            h,
        } => {
            cerca(beta, 1.0);
            cerca(luz, ln);
            cerca(h, esperado.h);
            cerca(alfa_fm, esperado.alfa_fm);
        }
        otro => panic!("{otro:?}"),
    }
}

#[test]
fn vigas_continuas_y_voladizo() {
    // Columnas en x = 0, 6, 12, 18 (y = 0) y una viga en voladizo de 2 m.
    let columnas: Vec<ColumnaPredim> = [0.0, 6.0, 12.0, 18.0]
        .iter()
        .map(|&x| ColumnaPredim {
            punto: [x, 0.0],
            desde: 0,
            hasta: 1,
            fc: 25.0,
            peso: 0.0,
        })
        .collect();
    let vigas = vec![
        VigaPredim {
            grupo: 1,
            ..viga([0.0, 0.0], [6.0, 0.0])
        },
        VigaPredim {
            grupo: 1,
            ..viga([6.0, 0.0], [12.0, 0.0])
        },
        VigaPredim {
            grupo: 1,
            ..viga([12.0, 0.0], [18.0, 0.0])
        },
        VigaPredim {
            grupo: 1,
            ..viga([18.0, 0.0], [18.0, 2.0])
        },
        // Sin apoyos.
        VigaPredim {
            grupo: 1,
            ..viga([30.0, 0.0], [34.0, 0.0])
        },
    ];
    let r = predimensionar_vigas(&vigas, &columnas, &[], 420.0, 1e-6);
    assert_eq!(
        r[0],
        ResultadoViga::Hecho {
            apoyos: Apoyos::UnExtremoContinuo,
            luz: 6.0,
            h: 6.0 / 18.5
        }
    );
    assert_eq!(
        r[1],
        ResultadoViga::Hecho {
            apoyos: Apoyos::AmbosContinuos,
            luz: 6.0,
            h: 6.0 / 21.0
        }
    );
    assert_eq!(
        r[2],
        ResultadoViga::Hecho {
            apoyos: Apoyos::UnExtremoContinuo,
            luz: 6.0,
            h: 6.0 / 18.5
        }
    );
    assert_eq!(
        r[3],
        ResultadoViga::Hecho {
            apoyos: Apoyos::Voladizo,
            luz: 2.0,
            h: 0.25
        }
    );
    assert_eq!(r[4], ResultadoViga::SinApoyos);
}

/// Carga distribuida uniforme `q` (por metro) de `a` a `b`.
fn uniforme(a: f64, b: f64, q: Carga) -> DistribuidaViga {
    DistribuidaViga { a, b, q1: q, q2: q }
}

/// Lo que una losa cuadrada de lado 4 m que trabaja en dos direcciones deja sobre
/// uno de sus bordes: un triángulo de 2 m de alto (4 m² de zona tributaria), con
/// `D` y `L` (reducible) por m².
fn triangulo(d: f64, l: f64) -> [DistribuidaViga; 2] {
    let q = |w: f64| [w, w, d * w, l * w, 0.0, 0.0, 0.0];
    [
        DistribuidaViga {
            a: 0.0,
            b: 2.0,
            q1: q(0.0),
            q2: q(2.0),
        },
        DistribuidaViga {
            a: 2.0,
            b: 4.0,
            q1: q(2.0),
            q2: q(0.0),
        },
    ]
}

fn viga_cargada(grupo: usize, p1: [f64; 2], p2: [f64; 2], lados: usize) -> VigaCargada {
    let mut distribuidas = Vec::new();
    for _ in 0..lados {
        distribuidas.extend(triangulo(5.0, 2.0));
    }
    VigaCargada {
        grupo,
        p1,
        p2,
        distribuidas,
        puntuales: Vec::new(),
    }
}

fn opciones() -> OpcionesColumnas {
    OpcionesColumnas {
        fy: 420.0,
        cuantia: 0.01,
        phi: 0.65,
        reducir: false,
        kll: 4.0,
        tol: 1e-6,
    }
}

#[test]
fn columnas_por_las_vigas() {
    // Planta de 8 × 8 m con cuatro losas de 4 × 4, vigas en la grilla de 4 m (una por
    // vano) y columnas en los cruces; dos pisos iguales (índices 1 y 2) sobre la
    // base (0). Cada losa deja un triángulo de 4 m² en cada borde.
    let mut columnas = Vec::new();
    for y in [0.0, 4.0, 8.0] {
        for x in [0.0, 4.0, 8.0] {
            columnas.push(ColumnaPredim {
                punto: [x, y],
                desde: 0,
                hasta: 2,
                fc: 25.0,
                peso: 0.0,
            });
        }
    }
    let mut vigas = Vec::new();
    for piso in [1, 2] {
        for c in [0.0, 4.0, 8.0] {
            let lados = if c == 4.0 { 2 } else { 1 };
            for t in [0.0, 4.0] {
                vigas.push(viga_cargada(piso, [t, c], [t + 4.0, c], lados));
                vigas.push(viga_cargada(piso, [c, t], [c, t + 4.0], lados));
            }
        }
    }
    let niveles = [0.0, 3.0, 6.0];
    let op = opciones();
    let r = predimensionar_columnas(&columnas, &vigas, &[], &niveles, &op).unwrap();
    assert!(r.vigas_sin_apoyo.is_empty());
    let centro = &r.tramos[4];
    assert_eq!(centro.len(), 2);
    // Columna central: 4 vigas interiores le dan la mitad de 8 m² cada una.
    cerca(centro[1].area_piso, 16.0);
    cerca(centro[0].area, 32.0);
    cerca(centro[0].cargas[0], 32.0 * 5.0);
    cerca(centro[0].pu, 32.0 * (1.2 * 5.0 + 1.6 * 2.0));
    let ag = 32.0 * 9.2 / (0.65 * 0.8 * (0.85 * 25.0 * 0.99 + 420.0 * 0.01) * 1000.0);
    cerca(centro[0].ag, ag);
    // Borde 8 m² y esquina 4 m², como el área de influencia de la grilla.
    cerca(r.tramos[1][1].area_piso, 8.0);
    cerca(r.tramos[0][1].area_piso, 4.0);
    // Todo llega a las columnas.
    let total: f64 = r.tramos.iter().map(|t| t[1].area_piso).sum();
    cerca(total, 64.0);
    // Con reducción: tramo de abajo de la central, KLL·AT = 128 m², dos pisos.
    let op = OpcionesColumnas {
        reducir: true,
        ..op
    };
    let r = predimensionar_columnas(&columnas, &vigas, &[], &niveles, &op).unwrap();
    let f = 0.25 + 4.57 / 128.0_f64.sqrt();
    cerca(r.tramos[4][0].factor, f);
    cerca(r.tramos[4][0].l_reducida, f * 64.0);
    cerca(r.tramos[4][0].pu, 1.2 * 160.0 + 1.6 * f * 64.0);
    // Tramo de arriba: 64 m², un piso → no baja de 0,5.
    cerca(r.tramos[4][1].factor, (0.25 + 4.57 / 8.0_f64).max(0.5));
    // Esquina de arriba: 16 m² < 37,16 → sin reducción.
    cerca(r.tramos[0][1].factor, 1.0);
    // Las mismas columnas modeladas piso por piso dan lo mismo en el tramo de abajo.
    let mut apiladas = Vec::new();
    for c in &columnas {
        apiladas.push(ColumnaPredim { hasta: 1, ..*c });
        apiladas.push(ColumnaPredim { desde: 1, ..*c });
    }
    let r2 = predimensionar_columnas(&apiladas, &vigas, &[], &niveles, &op).unwrap();
    assert_eq!(r2.tramos[8], vec![r.tramos[4][0]]);
    assert_eq!(r2.tramos[9], vec![r.tramos[4][1]]);
    // El peso propio de la columna suma su altura en cada tramo.
    let pesadas: Vec<ColumnaPredim> = columnas
        .iter()
        .map(|c| ColumnaPredim { peso: 2.5, ..*c })
        .collect();
    let r3 = predimensionar_columnas(&pesadas, &vigas, &[], &niveles, &op).unwrap();
    cerca(r3.tramos[4][1].cargas[0], 16.0 * 5.0 + 2.5 * 3.0);
    cerca(r3.tramos[4][0].cargas[0], 32.0 * 5.0 + 2.5 * 6.0);
}

#[test]
fn vigas_sobre_vigas_muros_y_sin_apoyo() {
    let col = |x: f64, y: f64| ColumnaPredim {
        punto: [x, y],
        desde: 0,
        hasta: 1,
        fc: 25.0,
        peso: 0.0,
    };
    let d = |q: f64| [0.0, 0.0, q, 0.0, 0.0, 0.0, 0.0];
    let cargada = |p1: [f64; 2], p2: [f64; 2], q: f64| VigaCargada {
        grupo: 1,
        p1,
        p2,
        distribuidas: vec![uniforme(0.0, largo(p1, p2), d(q))],
        puntuales: Vec::new(),
    };
    fn largo(a: [f64; 2], b: [f64; 2]) -> f64 {
        (b[0] - a[0]).hypot(b[1] - a[1])
    }
    let columnas = vec![col(0.0, 0.0), col(6.0, 0.0), col(20.0, 0.0), col(24.0, 4.0)];
    let mut principal = cargada([0.0, 0.0], [6.0, 0.0], 0.0);
    // Una carga concentrada de 12 kN a 3 m de p1 (en el medio).
    principal.puntuales.push((3.0, d(12.0)));
    let vigas = vec![
        principal,
        // Secundaria: nace en la principal (x = 2) y termina sobre un muro (y = 5).
        cargada([2.0, 0.0], [2.0, 5.0], 10.0),
        // Suelta: no toca nada.
        cargada([10.0, 0.0], [12.0, 0.0], 3.0),
        // Esquina sin columna: cada una termina en la otra (ciclo).
        cargada([20.0, 0.0], [20.0, 4.0], 2.0),
        cargada([20.0, 4.0], [24.0, 4.0], 4.0),
    ];
    let muros = vec![MuroPredim {
        grupo: 1,
        p1: [0.0, 5.0],
        p2: [6.0, 5.0],
    }];
    let r = predimensionar_columnas(&columnas, &vigas, &muros, &[0.0, 3.0], &opciones()).unwrap();
    // La secundaria da 25 kN a la principal en x = 2 y 25 al muro.
    cerca(r.a_muros[2], 25.0);
    cerca(r.tramos[0][0].cargas[0], 25.0 * 4.0 / 6.0 + 6.0);
    cerca(r.tramos[1][0].cargas[0], 25.0 * 2.0 / 6.0 + 6.0);
    // La suelta no llega a ningún apoyo.
    assert_eq!(r.vigas_sin_apoyo, vec![2]);
    cerca(r.sin_apoyo[2], 6.0);
    // Equilibrio: lo que entra es lo que llega a columnas, muros o se pierde.
    let entra = 12.0 + 50.0 + 6.0 + 8.0 + 16.0;
    let columnas_total: f64 = r.tramos.iter().map(|t| t[0].cargas[0]).sum();
    cerca(columnas_total + r.a_muros[2] + r.sin_apoyo[2], entra);
    // La esquina llega entera a sus dos columnas.
    cerca(r.tramos[2][0].cargas[0] + r.tramos[3][0].cargas[0], 24.0);
}

#[test]
fn columnas_con_datos_invalidos() {
    let c = vec![ColumnaPredim {
        punto: [0.0, 0.0],
        desde: 1,
        hasta: 1,
        fc: 25.0,
        peso: 0.0,
    }];
    let op = opciones();
    assert!(predimensionar_columnas(&c, &[], &[], &[0.0, 3.0], &op).is_err());
    let op = OpcionesColumnas { cuantia: 1.5, ..op };
    assert!(predimensionar_columnas(&[], &[], &[], &[0.0, 3.0], &op).is_err());
    let v = vec![VigaCargada {
        grupo: 5,
        p1: [0.0, 0.0],
        p2: [1.0, 0.0],
        distribuidas: Vec::new(),
        puntuales: Vec::new(),
    }];
    assert!(predimensionar_columnas(&[], &v, &[], &[0.0, 3.0], &opciones()).is_err());
}

#[test]
fn axil_y_area() {
    cerca(axil_mayorado(10.0, 0.0, 0.0, 0.0), 14.0);
    cerca(axil_mayorado(10.0, 5.0, 2.0, 0.0), 12.0 + 8.0 + 1.0);
    cerca(axil_mayorado(10.0, 1.0, 5.0, 0.0), 12.0 + 8.0 + 1.0);
    cerca(
        area_necesaria(1000.0, 30.0, 420.0, 0.0, 0.65),
        1000.0 / (0.65 * 0.8 * 25.5 * 1000.0),
    );
}
