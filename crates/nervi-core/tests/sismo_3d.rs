// SPDX-License-Identifier: GPL-3.0-or-later
// En las pruebas, un unwrap/expect/panic que falla es la prueba que falla
// (CONTRIBUTING.md §Rust y Python seguros).
#![allow(clippy::unwrap_used, clippy::expect_used, clippy::panic)]
//! Verificación del sismo normativo del pórtico espacial (C11, issue #81):
//! espectro de diseño de ASCE 7-16, coeficiente sísmico, escalado del cortante
//! basal, combinación de direcciones y el sismo en combinaciones y envolventes.
//!
//! Los valores esperados salen a mano de las ecuaciones de la norma: ASCE/SEI
//! 7-16 §11.4.6 (11.4-5 a 11.4-8), §12.8.1.1 (12.8-2 a 12.8-6), §12.9.1.2,
//! §12.9.1.4 y §12.5.3.1(a); EN 1998-1 §4.3.3.5.1 para el SRSS de direcciones.
//! Para un grado de libertad, la respuesta espectral es exacta: `V = m Sa`
//! (Chopra, *Dynamics of Structures*, 4.ª ed., §13.1).

#![allow(clippy::needless_range_loop)]

use std::f64::consts::PI;

use nervi_core::espacial::{
    analizar_3d, analizar_espectro_3d, analizar_modal_3d, coeficiente_sismico_asce7_16,
    escalado_asce7_16, Barra3d, CargaBarra3d, CasoCarga3d, CombinacionDireccional,
    CombinacionModal, ComponenteSismo, EcuacionCs, EspectroAsce7_16, EspectroDiseno, Masas3d,
    MetodoModal, Modelo3d, Sismo3d, TipoCargaBarra3d,
};
use nervi_core::Ejes;

const G: f64 = 9.80665;

fn cerca(calc: f64, esperado: f64, tol: f64, que: &str) {
    let err = (calc - esperado).abs() / esperado.abs().max(1e-300);
    assert!(
        err <= tol,
        "{que}: calculado {calc:e}, esperado {esperado:e} (error {err:e})"
    );
}

fn espectro() -> EspectroAsce7_16 {
    // SDS = 1,0 g, SD1 = 0,6 g, TL = 8 s; pórtico especial de hormigón (R = 8,
    // Cd = 5,5), Ie = 1.
    EspectroAsce7_16::new(1.0, 0.6, 8.0, 8.0, 5.5, 1.0, G).unwrap()
}

#[test]
fn espectro_asce7_16_por_tramos() {
    let e = espectro();
    cerca(e.t0(), 0.12, 1e-15, "T0 = 0,2 SD1/SDS");
    cerca(e.ts(), 0.6, 1e-15, "TS = SD1/SDS");
    // (11.4-5): 0,4 SDS en T = 0 y lineal hasta SDS en T0.
    cerca(e.sa_elastica(0.0), 0.4, 1e-15, "Sa(0)");
    cerca(e.sa_elastica(0.06), 0.7, 1e-15, "Sa(T0/2)");
    // (11.4-6): meseta.
    cerca(e.sa_elastica(0.12), 1.0, 1e-15, "Sa(T0)");
    cerca(e.sa_elastica(0.3), 1.0, 1e-15, "Sa en la meseta");
    cerca(e.sa_elastica(0.6), 1.0, 1e-15, "Sa(TS)");
    // (11.4-7): SD1/T.
    cerca(e.sa_elastica(1.2), 0.5, 1e-15, "Sa(1,2 s)");
    cerca(e.sa_elastica(8.0), 0.075, 1e-15, "Sa(TL)");
    // (11.4-8): SD1 TL/T².
    cerca(e.sa_elastica(10.0), 0.048, 1e-15, "Sa(10 s)");
    // Continuo en T0, TS y TL.
    for t in [e.t0(), e.ts(), e.tl] {
        cerca(
            e.sa_elastica(t * (1.0 + 1e-12)),
            e.sa_elastica(t),
            1e-10,
            "continuidad",
        );
        cerca(
            e.sa_elastica(t * (1.0 - 1e-12)),
            e.sa_elastica(t),
            1e-10,
            "continuidad",
        );
    }
    // §12.9.1.2: dividido por R/Ie y en las unidades del modelo.
    cerca(e.sa(1.2), 0.5 * G / 8.0, 1e-15, "Sa·g·Ie/R");
    cerca(e.factor_desplazamientos(), 5.5, 1e-15, "Cd/Ie");
    let importante = EspectroAsce7_16::new(1.0, 0.6, 8.0, 8.0, 5.5, 1.5, G).unwrap();
    cerca(importante.sa(0.3), 1.5 * G / 8.0, 1e-15, "con Ie = 1,5");
    cerca(
        importante.factor_desplazamientos(),
        5.5 / 1.5,
        1e-15,
        "Cd/Ie",
    );
}

#[test]
fn espectro_asce7_16_rechaza_datos_invalidos() {
    for p in [
        [0.0, 0.6, 8.0, 8.0, 5.5, 1.0, G],
        [1.0, -0.6, 8.0, 8.0, 5.5, 1.0, G],
        [1.0, 0.6, f64::NAN, 8.0, 5.5, 1.0, G],
        [1.0, 0.6, 8.0, 0.0, 5.5, 1.0, G],
        [1.0, 0.6, 8.0, 8.0, 0.0, 1.0, G],
        [1.0, 0.6, 8.0, 8.0, 5.5, 0.0, G],
        [1.0, 0.6, 8.0, 8.0, 5.5, 1.0, f64::INFINITY],
    ] {
        assert!(EspectroAsce7_16::new(p[0], p[1], p[2], p[3], p[4], p[5], p[6]).is_err());
    }
}

#[test]
fn coeficiente_sismico_asce7_16_en_cada_ecuacion() {
    let e = espectro();
    // (12.8-2): SDS/(R/Ie) = 0,125 manda sobre SD1/(T R/Ie) = 0,15.
    let c = coeficiente_sismico_asce7_16(&e, 0.5, 0.5).unwrap();
    cerca(c.cs, 0.125, 1e-15, "Cs (12.8-2)");
    assert_eq!(c.ecuacion, EcuacionCs::Meseta);
    assert_eq!(c.ecuacion.cita(), "12.8-2");
    assert_eq!(c.cs_campo_cercano, 0.0);
    // (12.8-3): 0,6/(1,2·8) = 0,0625.
    let c = coeficiente_sismico_asce7_16(&e, 1.2, 0.5).unwrap();
    cerca(c.cs, 0.0625, 1e-15, "Cs (12.8-3)");
    assert_eq!(c.ecuacion, EcuacionCs::TopeVelocidad);
    // T > TL, (12.8-4) da 0,006 y manda el mínimo (12.8-5): 0,044 SDS Ie.
    let c = coeficiente_sismico_asce7_16(&e, 10.0, 0.5).unwrap();
    cerca(c.cs, 0.044, 1e-15, "Cs (12.8-5)");
    assert_eq!(c.ecuacion, EcuacionCs::Minimo);
    // (12.8-4) cuando el mínimo no manda (SDS chico no cambia SD1·TL).
    let e2 = EspectroAsce7_16::new(0.2, 1.2, 4.0, 2.0, 2.0, 1.0, G).unwrap();
    let c = coeficiente_sismico_asce7_16(&e2, 5.0, 0.5).unwrap();
    cerca(c.cs, 1.2 * 4.0 / (25.0 * 2.0), 1e-15, "Cs (12.8-4)");
    assert_eq!(c.ecuacion, EcuacionCs::TopeDesplazamiento);
    // El mínimo absoluto 0,01.
    let e3 = EspectroAsce7_16::new(0.1, 0.05, 4.0, 8.0, 5.5, 1.0, G).unwrap();
    let c = coeficiente_sismico_asce7_16(&e3, 3.0, 0.02).unwrap();
    cerca(c.cs, 0.01, 1e-15, "Cs ≥ 0,01");
    // Con S1 ≥ 0,6 g, (12.8-6): 0,5·0,75/8 = 0,046875.
    let c = coeficiente_sismico_asce7_16(&e, 1.2, 0.75).unwrap();
    cerca(c.cs, 0.0625, 1e-15, "el tope sigue mandando");
    cerca(c.cs_campo_cercano, 0.046875, 1e-15, "Cs de (12.8-6)");
    let c = coeficiente_sismico_asce7_16(&e, 3.0, 0.75).unwrap();
    cerca(c.cs, 0.046875, 1e-15, "Cs (12.8-6)");
    assert_eq!(c.ecuacion, EcuacionCs::MinimoCampoCercano);
    assert!(coeficiente_sismico_asce7_16(&e, 0.0, 0.5).is_err());
    assert!(coeficiente_sismico_asce7_16(&e, 1.0, -0.1).is_err());
}

/// Columna en voladizo de 3 m con la masa `mm` en la punta en X e Y (sección
/// simétrica): un grado de libertad por dirección.
fn columna(mm: f64) -> (Modelo3d, Masas3d, f64) {
    let (h, e, i) = (3.0, 2.5e7, 2.0e-3);
    let mut md = Modelo3d::new();
    let base = md.agregar_nudo(0.0, 0.0, 0.0);
    let punta = md.agregar_nudo(0.0, 0.0, h);
    md.agregar_barra(Barra3d::new(base, punta, e, 1.0e7, 0.16, i, i, 3.0e-3));
    md.empotrar(base);
    let mut caso = CasoCarga3d::new("D");
    caso.nodales
        .push((punta, [0.0, 0.0, -100.0, 0.0, 0.0, 0.0]));
    md.agregar_caso(caso);
    let mut masas = Masas3d::new();
    masas.nodales.push((punta, [mm, mm, 0.0, 0.0, 0.0, 0.0]));
    let w = (3.0 * e * i / (h.powi(3) * mm)).sqrt();
    (md, masas, w)
}

#[test]
fn un_grado_de_libertad_con_el_espectro_de_la_norma() {
    // T ≈ 1,19 s, en la rama SD1/T del espectro.
    let mm = 200.0;
    let (md, masas, w) = columna(mm);
    let modal = analizar_modal_3d(&md, &masas, 4, MetodoModal::Automatico).unwrap();
    assert_eq!(modal.omegas.len(), 2);
    let t = 2.0 * PI / w;
    let e = espectro();
    let r = analizar_espectro_3d(
        &md,
        &modal,
        &e,
        [1.0, 0.0, 0.0],
        0.05,
        CombinacionModal::Cqc,
    )
    .unwrap();
    // Chopra §13.1: V = m Sa(T), con Sa = Sa(T)·g·Ie/R.
    let sa = e.sa_elastica(t) * G / 8.0;
    cerca(r.cortante_basal[0], mm * sa, 1e-10, "Vt");
    cerca(r.desplazamientos[1][0], sa / (w * w), 1e-10, "u");

    // Escalado (§12.9.1.4.1): con el periodo de la norma más corto, Cs es mayor
    // que el del modal y las fuerzas suben hasta V = Cs W.
    let peso = mm * G;
    let t_norma = 0.5 * t;
    let cs = coeficiente_sismico_asce7_16(&e, t_norma, 0.5).unwrap();
    let esc = escalado_asce7_16(&e, &cs, peso, r.cortante_basal[0]).unwrap();
    let v = cs.cs * peso;
    cerca(esc.v_estatico, v, 1e-15, "V = Cs W");
    assert!(esc.v_modal < v);
    cerca(esc.factor_fuerzas, v / r.cortante_basal[0], 1e-15, "V/Vt");
    assert_eq!(esc.factor_derivas, 1.0);
    cerca(esc.factor_desplazamientos, 5.5, 1e-15, "Cd/Ie");
    // Si el modal ya supera a V, no se escala.
    let cs_chico = coeficiente_sismico_asce7_16(&e, 3.0 * t, 0.5).unwrap();
    let esc2 = escalado_asce7_16(&e, &cs_chico, peso, r.cortante_basal[0]).unwrap();
    assert!(cs_chico.cs * peso < r.cortante_basal[0]);
    assert_eq!(esc2.factor_fuerzas, 1.0);
    // §12.9.1.4.2: con S1 ≥ 0,6 g y Vt < Cs W de (12.8-6), las derivas se escalan.
    let cs_cc = coeficiente_sismico_asce7_16(&e, t, 2.0).unwrap();
    let esc3 = escalado_asce7_16(&e, &cs_cc, peso, r.cortante_basal[0]).unwrap();
    let vd = 0.5 * 2.0 / 8.0 * peso;
    assert!(r.cortante_basal[0] < vd);
    cerca(
        esc3.factor_derivas,
        vd / r.cortante_basal[0],
        1e-15,
        "Cs W/Vt",
    );
    cerca(
        esc3.factor_desplazamientos,
        5.5 * vd / r.cortante_basal[0],
        1e-15,
        "Cd/Ie · Cs W/Vt",
    );
    assert!(escalado_asce7_16(&e, &cs, 0.0, 1.0).is_err());
    assert!(escalado_asce7_16(&e, &cs, peso, 0.0).is_err());

    // El sismo escalado de una dirección: fuerzas por V/Vt, desplazamientos por
    // Cd/Ie.
    let s = Sismo3d::new(
        vec![ComponenteSismo {
            respuesta: r.clone(),
            factor_fuerzas: esc.factor_fuerzas,
            factor_desplazamientos: esc.factor_desplazamientos,
        }],
        CombinacionDireccional::Porcentaje(0.3),
    )
    .unwrap();
    cerca(s.cortante_basal[0][0], v, 1e-12, "cortante escalado = V");
    cerca(s.reacciones[0][0], v, 1e-12, "reacción escalada");
    cerca(
        s.desplazamientos[1][0],
        5.5 * sa / (w * w),
        1e-10,
        "Cd/Ie · u",
    );
    let sec = s.seccion(0, 0.0);
    cerca(sec.mz.max(sec.my), v * 3.0, 1e-10, "momento en la base");
}

#[test]
fn reglas_de_combinacion_de_direcciones() {
    let r = [3.0, 4.0];
    cerca(
        CombinacionDireccional::Srss.combinar(&r),
        5.0,
        1e-15,
        "SRSS",
    );
    // 100 % + 30 %: máx(3 + 0,3·4, 4 + 0,3·3) = 4,9.
    cerca(
        CombinacionDireccional::Porcentaje(0.3).combinar(&r),
        4.9,
        1e-15,
        "100 % + 30 %",
    );
    cerca(
        CombinacionDireccional::Porcentaje(0.3).combinar(&[2.0, 1.0, 1.0]),
        2.6,
        1e-15,
        "tres direcciones",
    );
    assert_eq!(
        CombinacionDireccional::Porcentaje(0.3).combinar(&[7.0]),
        7.0
    );
}

#[test]
fn sismo_en_dos_direcciones() {
    let (md, masas, _) = columna(12.0);
    let modal = analizar_modal_3d(&md, &masas, 4, MetodoModal::Automatico).unwrap();
    let e = espectro();
    let rx = analizar_espectro_3d(
        &md,
        &modal,
        &e,
        [1.0, 0.0, 0.0],
        0.05,
        CombinacionModal::Cqc,
    )
    .unwrap();
    let ry = analizar_espectro_3d(
        &md,
        &modal,
        &e,
        [0.0, 1.0, 0.0],
        0.05,
        CombinacionModal::Cqc,
    )
    .unwrap();
    let comp = |r: &nervi_core::espacial::ResultadosEspectro3d, ff: f64| ComponenteSismo {
        respuesta: r.clone(),
        factor_fuerzas: ff,
        factor_desplazamientos: 1.0,
    };
    let s = Sismo3d::new(
        vec![comp(&rx, 1.0), comp(&ry, 2.0)],
        CombinacionDireccional::Porcentaje(0.3),
    )
    .unwrap();
    // Reacción en X: |RX| de la dirección X y cero de la Y: máx(Rx, 0,3 Rx).
    cerca(s.reacciones[0][0], rx.reacciones[0][0], 1e-15, "Rx");
    // Reacción en Y: solo la dirección Y, escalada por 2.
    cerca(s.reacciones[0][1], 2.0 * ry.reacciones[0][1], 1e-15, "Ry");
    // Momentos en la base, por sección: cada uno sale de una dirección.
    let sec = s.seccion(0, 0.0);
    let (sx, sy) = (rx.seccion(0, 0.0), ry.seccion(0, 0.0));
    let esperado = |a: f64, b: f64| (a + 0.3 * b).max(b + 0.3 * a);
    cerca(sec.my, esperado(sx.my, 2.0 * sy.my), 1e-15, "My");
    cerca(sec.mz, esperado(sx.mz, 2.0 * sy.mz), 1e-15, "Mz");
    let srss = Sismo3d::new(
        vec![comp(&rx, 1.0), comp(&ry, 2.0)],
        CombinacionDireccional::Srss,
    )
    .unwrap();
    cerca(
        srss.seccion(0, 0.0).my,
        (sx.my.powi(2) + (2.0 * sy.my).powi(2)).sqrt(),
        1e-15,
        "My SRSS",
    );
    assert_eq!(s.diagrama(0, 4).len(), 4);
    // Errores.
    assert!(Sismo3d::new(Vec::new(), CombinacionDireccional::Srss).is_err());
    assert!(Sismo3d::new(vec![comp(&rx, 0.0)], CombinacionDireccional::Srss).is_err());
    assert!(Sismo3d::new(
        vec![comp(&rx, 1.0)],
        CombinacionDireccional::Porcentaje(1.5)
    )
    .is_err());
}

/// Pórtico en L con carga gravitatoria en la viga y masas en X e Y.
fn portico() -> (Modelo3d, Masas3d) {
    let mut md = Modelo3d::new();
    let a = md.agregar_nudo(0.0, 0.0, 0.0);
    let b = md.agregar_nudo(0.0, 0.0, 3.0);
    let c = md.agregar_nudo(5.0, 0.0, 3.0);
    let d = md.agregar_nudo(5.0, 0.0, 0.0);
    let (e, g) = (2.5e7, 1.0e7);
    md.agregar_barra(Barra3d::new(a, b, e, g, 0.16, 2.1e-3, 2.1e-3, 3.0e-3));
    md.agregar_barra(Barra3d::new(b, c, e, g, 0.125, 2.6e-3, 6.5e-4, 1.5e-3));
    md.agregar_barra(Barra3d::new(c, d, e, g, 0.16, 2.1e-3, 2.1e-3, 3.0e-3));
    md.empotrar(a);
    md.empotrar(d);
    let mut dcaso = CasoCarga3d::new("D");
    dcaso.en_barras.push(CargaBarra3d {
        barra: 1,
        ejes: Ejes::Global,
        tipo: TipoCargaBarra3d::Uniforme {
            q: [0.0, 0.0, -20.0],
        },
    });
    md.agregar_caso(dcaso);
    let mut lcaso = CasoCarga3d::new("L");
    lcaso.en_barras.push(CargaBarra3d {
        barra: 1,
        ejes: Ejes::Global,
        tipo: TipoCargaBarra3d::Puntual {
            a: 2.0,
            p: [0.0, 0.0, -15.0],
        },
    });
    md.agregar_caso(lcaso);
    let mut masas = Masas3d::new();
    masas.nodales.push((b, [6.0, 6.0, 0.0, 0.0, 0.0, 0.0]));
    masas.nodales.push((c, [6.0, 6.0, 0.0, 0.0, 0.0, 0.0]));
    (md, masas)
}

fn sismo_del_portico(md: &Modelo3d, masas: &Masas3d) -> Sismo3d {
    let modal = analizar_modal_3d(md, masas, 6, MetodoModal::Automatico).unwrap();
    let e = espectro();
    let comps = [[1.0, 0.0, 0.0], [0.0, 1.0, 0.0]]
        .into_iter()
        .map(|d| ComponenteSismo {
            respuesta: analizar_espectro_3d(md, &modal, &e, d, 0.05, CombinacionModal::Cqc)
                .unwrap(),
            factor_fuerzas: 1.0,
            factor_desplazamientos: e.factor_desplazamientos(),
        })
        .collect();
    Sismo3d::new(comps, CombinacionDireccional::Porcentaje(0.3)).unwrap()
}

#[test]
fn envolvente_con_sismo() {
    let (md, masas) = portico();
    let res = analizar_3d(&md).unwrap();
    let sismo = sismo_del_portico(&md, &masas);
    // 1,2D + 1,6L; 1,2D + L ± E (ASCE 7-16 §2.3.6 (6), sin Ev); 0,9D ± E (7).
    let combs = vec![
        vec![1.2, 1.6],
        vec![1.2, 1.0],
        vec![1.2, 1.0],
        vec![0.9, 0.0],
        vec![0.9, 0.0],
    ];
    let fe = [0.0, 1.0, -1.0, 1.0, -1.0];
    // Sin sismo en ninguna combinación: la misma envolvente, bit a bit.
    for b in 0..3 {
        assert_eq!(
            res.envolvente_barra(&combs, b, 7),
            res.envolvente_barra_sismo(&combs, &[0.0; 5], &sismo, b, 7)
                .unwrap()
        );
    }
    for b in 0..3 {
        let env = res
            .envolvente_barra_sismo(&combs, &fe, &sismo, b, 7)
            .unwrap();
        let sin = res.envolvente_barra(&combs, b, 7);
        assert_eq!(env.len(), sin.len(), "mismas estaciones");
        for p in &env {
            let e = sismo.seccion(b, p.x);
            let de = [e.n, e.vy, e.vz, e.t, e.my, e.mz];
            for i in 0..6 {
                // El máximo y el mínimo, combinación por combinación.
                let mut max = f64::NEG_INFINITY;
                let mut min = f64::INFINITY;
                for (k, f) in combs.iter().enumerate() {
                    let s = res.seccion_combinada(f, b, p.x, p.lado_derecho);
                    let v = [s.n, s.vy, s.vz, s.t, s.my, s.mz][i];
                    let w = if fe[k] == 0.0 { v } else { v + fe[k] * de[i] };
                    max = max.max(w);
                    min = min.min(w);
                }
                assert_eq!(p.max[i], max);
                assert_eq!(p.min[i], min);
                assert!(p.max[i] >= p.min[i]);
            }
        }
    }
    // Las envolventes de todas las barras y por grupo.
    let todas = res.envolventes_sismo(&combs, &fe, &sismo, 7).unwrap();
    assert_eq!(
        todas[1],
        res.envolvente_barra_sismo(&combs, &fe, &sismo, 1, 7)
            .unwrap()
    );
    let grupo = res
        .envolventes_sismo_de(&combs, &fe, &sismo, &[1, 2], 7)
        .unwrap()
        .unwrap();
    for p in grupo.iter().flatten() {
        assert!(p
            .comb_max
            .iter()
            .chain(&p.comb_min)
            .all(|k| [1, 2].contains(k)));
        // Donde el sismo manda, el máximo es el estado +E y el mínimo el -E.
        if p.max[5] > p.min[5] {
            assert!(p.comb_max[5] == 1 || p.comb_min[5] == 2);
        }
    }
    assert!(res
        .envolventes_sismo_de(&combs, &fe, &sismo, &[5], 7)
        .unwrap()
        .is_none());
    // Errores de datos.
    assert!(res.envolventes_sismo(&combs, &[1.0], &sismo, 7).is_err());
    assert!(res
        .envolventes_sismo(&combs, &[0.0, f64::NAN, 1.0, 1.0, 1.0], &sismo, 7)
        .is_err());
}

#[test]
fn estados_de_una_combinacion_con_sismo() {
    let (md, masas) = portico();
    let res = analizar_3d(&md).unwrap();
    let sismo = sismo_del_portico(&md, &masas);
    let f = [1.2, 1.0];
    for signo in [1.0, -1.0] {
        let rc = res.combinar_extremos_sismo(&f, signo, &sismo);
        let base = res.combinar_extremos(&f);
        for n in 0..4 {
            for d in 0..6 {
                assert_eq!(
                    rc.reacciones[n][d],
                    base.reacciones[n][d] + signo * sismo.reacciones[n][d]
                );
                assert_eq!(
                    rc.desplazamientos[n][d],
                    base.desplazamientos[n][d] + signo * sismo.desplazamientos[n][d]
                );
            }
        }
        for b in 0..3 {
            let dg = res.diagrama_combinado_sismo(&f, signo, &sismo, b, 9);
            let estaticas = res.estaciones_combinadas(&f, b, 9);
            assert_eq!(dg.len(), estaticas.len());
            for (s, (x, der)) in dg.iter().zip(estaticas) {
                let st = res.seccion_combinada(&f, b, x, der);
                let e = sismo.seccion(b, x);
                assert_eq!(s.mz, st.mz + signo * e.mz);
                assert_eq!(s.n, st.n + signo * e.n);
                assert_eq!(s.u, st.u + signo * e.u);
            }
        }
    }
    // Sin sismo, el diagrama es el de la combinación.
    assert_eq!(
        res.diagrama_combinado_sismo(&f, 0.0, &sismo, 1, 9),
        res.diagrama_combinado(&f, 1, 9)
    );
    let todos = res.diagramas_combinados_sismo(&f, 1.0, &sismo, 9);
    assert_eq!(
        todos[2],
        res.diagrama_combinado_sismo(&f, 1.0, &sismo, 2, 9)
    );
    // Equilibrio del estado +E en la viga: el cortante del sismo es positivo.
    let e = sismo.seccion(1, 0.0);
    assert!(e.vy >= 0.0 && e.mz >= 0.0);
}

#[test]
fn envolvente_amplificada_con_sismo() {
    let (md, masas) = portico();
    let res = analizar_3d(&md).unwrap();
    let sismo = sismo_del_portico(&md, &masas);
    let combs = vec![vec![1.2, 1.6], vec![1.2, 1.0], vec![1.2, 1.0]];
    let fe = [0.0, 1.0, -1.0];
    // El caso 1 es lateral; el sismo también.
    let laterales = [false, true];
    let barras = [0, 2];
    let unos = vec![vec![1.0; 2]; 3];
    // Con amplificación 1, la envolvente con sismo de cada barra.
    let env = res
        .envolventes_amplificadas_sismo(&combs, &laterales, (&fe, &sismo), &barras, &unos, 7)
        .unwrap();
    for (j, &b) in barras.iter().enumerate() {
        assert_eq!(
            env[j],
            res.envolvente_barra_sismo(&combs, &fe, &sismo, b, 7)
                .unwrap()
        );
    }
    // Sin sismo (factores nulos), la amplificada de antes, bit a bit.
    let amp = vec![vec![1.0, 1.0], vec![1.3, 1.1], vec![1.2, 1.4]];
    assert_eq!(
        res.envolventes_amplificadas_sismo(
            &combs,
            &laterales,
            (&[0.0; 3], &sismo),
            &barras,
            &amp,
            7
        )
        .unwrap(),
        res.envolventes_amplificadas(&combs, &laterales, &barras, &amp, 7)
    );
    // Con δs: el caso lateral y el sismo se multiplican, el resto no.
    let env = res
        .envolventes_amplificadas_sismo(&combs, &laterales, (&fe, &sismo), &barras, &amp, 7)
        .unwrap();
    for (j, &b) in barras.iter().enumerate() {
        let propias: Vec<Vec<f64>> = combs
            .iter()
            .zip(&amp)
            .map(|(f, a)| vec![f[0], f[1] * a[j]])
            .collect();
        let fs: Vec<f64> = fe.iter().zip(&amp).map(|(f, a)| f * a[j]).collect();
        assert_eq!(
            env[j],
            res.envolvente_barra_sismo(&propias, &fs, &sismo, b, 7)
                .unwrap()
        );
    }
    // Errores de datos.
    assert!(res
        .envolventes_amplificadas_sismo(&combs, &laterales, (&[1.0], &sismo), &barras, &amp, 7)
        .is_err());
    assert!(res
        .envolventes_amplificadas_sismo(&combs, &laterales, (&fe, &sismo), &barras, &amp[..2], 7)
        .is_err());
}
