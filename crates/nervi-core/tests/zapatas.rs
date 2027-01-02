// SPDX-License-Identifier: GPL-3.0-or-later
// En las pruebas, un unwrap/expect/panic que falla es la prueba que falla
// (CONTRIBUTING.md §Rust y Python seguros).
#![allow(clippy::unwrap_used, clippy::expect_used, clippy::panic)]
//! Zapatas aisladas con ACI 318-19 y CIRSOC 201-2005 contra ejemplos publicados.
//!
//! - CIRSOC 201-2005: ejemplo 7.I (*base centrada*) de los *Ejemplos de aplicación
//!   del Reglamento Argentino de Estructuras de Hormigón* (INTI-CIRSOC, 2005,
//!   capítulo 7). El ejemplo es de una base troncopiramidal, así que se comparan las
//!   partes que no dependen de la forma del tronco: momentos en las caras, cortes a
//!   `d` de las caras y punzonado (`Pu − qu Ao` y `φ Vc`).
//! - ACI 318: ejemplo de zapata aislada que publica el ACI (*318 Example 1*,
//!   concrete.org: zapata de 12 × 12 ft bajo una columna de 24 in). Está resuelto
//!   con ACI 318-14; con 318-19 el punzonado y el anclaje dan lo mismo
//!   cuando se desprecia el efecto de tamaño en la base (§13.2.6.2) y con barras de
//!   grado 420 (`ψg = 1`). Se pasa a unidades SI; la diferencia del orden de 0,5 %
//!   sale de los coeficientes redondeados del sistema SI (0,33 en vez de 4/12,04).
//!
//! Se citan los datos y los resultados publicados; los pasos son los artículos.

use nervi_core::diseno::fundacion::suelo::contacto;
use nervi_core::diseno::fundacion::zapata::{
    contacto_de, cortante_a_d, dimensionar_zapata, disenar_zapata, momento_caras,
    tension_punzonado, CriteriosZapata, Direccion, MaterialZapata, OpcionesDimensionado, Reaccion,
    TipoAnclaje, Zapata,
};
use nervi_core::diseno::norma::{Aci318_19, Cirsoc201_2005, NormaHormigon};
use nervi_core::diseno::viga::{armadura_simple, MaterialViga};

fn cerca(a: f64, b: f64, tol: f64) -> bool {
    (a - b).abs() <= tol * b.abs()
}

fn centrada(p: f64) -> Reaccion {
    Reaccion {
        fz: p,
        ..Reaccion::default()
    }
}

#[test]
fn inti_cirsoc_7_i_base_centrada() {
    // H-25, ADN 420, Pu = 1400 kN, columna 0,30 × 0,25 m, base 2,25 × 2,25 m.
    let z = Zapata {
        bx: 2.25,
        by: 2.25,
        h: 0.60,
        cx: 0.30,
        cy: 0.25,
        x_col: 0.0,
        y_col: 0.0,
    };
    let r = centrada(1400.0);
    let ct = contacto_de(&z, &r, 0.0).unwrap();
    // qu = 276,54 kN/m².
    assert!(cerca(ct.q_max, 276.54, 1e-4));
    // Mux = 295,75 kN·m y Muy = 311,11 kN·m.
    assert!(cerca(momento_caras(&ct, &z, Direccion::X), 295.75, 1e-4));
    assert!(cerca(momento_caras(&ct, &z, Direccion::Y), 311.11, 1e-4));
    // Cortes a d de las caras con dx = 0,525 m y dy = 0,515 m: 280 y 302 kN.
    assert!(cerca(
        cortante_a_d(&ct, &z, Direccion::X, 0.525),
        280.0,
        2e-3
    ));
    assert!(cerca(
        cortante_a_d(&ct, &z, Direccion::Y, 0.515),
        302.0,
        2e-3
    ));
    // Punzonado con d = 0,52 m: bo = 3,18 m, Pu − qu Ao = 1225 kN, φ Vc = 2067 kN
    // (β = 1,2 ≤ 2, rige √f'c bo d / 3; §11.12.2.1).
    let d = 0.52;
    let (vu, vu_max, b0, alfa_s) = tension_punzonado(&ct, &z, &r, d).unwrap();
    assert!(cerca(b0, 3.18, 1e-12));
    assert_eq!(alfa_s, 40.0);
    assert!(cerca(vu, 1225.0, 1e-3), "{vu}");
    assert!(cerca(vu_max, vu / (b0 * d), 1e-12)); // sin momento
    let n = Cirsoc201_2005;
    let vc = n.vc_punzonado(
        1.0,
        n.raiz_fc_cortante(25.0),
        1.2,
        40.0,
        b0 * 1e3,
        d * 1e3,
        false,
    );
    let phi_vc = n.phi_cortante() * vc * b0 * d * 1e3;
    assert!(cerca(phi_vc, 2067.0, 1e-3), "{phi_vc}");
}

#[test]
fn cirsoc_cortante_en_una_direccion_sin_efecto_de_tamano() {
    // §11.3.1.1: φ Vc = 0,75 √f'c b d / 6, igual con cualquier cuantía y altura.
    let n = Cirsoc201_2005;
    let rf = n.raiz_fc_cortante(25.0);
    let (b, d) = (2250.0, 525.0);
    let vc = n.vc_fundacion(1.0, rf, 0.002, b, d, false);
    assert!(cerca(vc, 5.0 * b * d / 6.0, 1e-15));
}

/// Pasos del sistema inglés al SI.
const PIE: f64 = 0.3048;
const PULGADA: f64 = 25.4;
const KIP: f64 = 4.448_221_615_260_5;
const KSI: f64 = 6.894_757_293_168;

#[test]
fn aci_ejemplo_1_zapata_aislada_12x12_ft() {
    // f'c = 4 ksi, fy = 60 ksi; columna de 24 in; base de 12 × 12 ft, h = 30 in,
    // d = 25,5 in. 1,2 D + 1,6 L = 1,2 · 541 + 1,6 · 194 = 959,6 kip.
    let (fc, fy) = (4.0 * KSI, 60.0 * KSI);
    let b = 12.0 * PIE;
    let c = 24.0 * PULGADA / 1e3;
    let d = 25.5 * PULGADA / 1e3;
    let z = Zapata {
        bx: b,
        by: b,
        h: 30.0 * PULGADA / 1e3,
        cx: c,
        cy: c,
        x_col: 0.0,
        y_col: 0.0,
    };
    let pu = (1.2 * 541.0 + 1.6 * 194.0) * KIP;
    let r = centrada(pu);
    let ct = contacto_de(&z, &r, 0.0).unwrap();
    // Publicado con qu = 6,7 ksf (redondeado de 6,66): Vu = 231 kip a d de la cara,
    // Mu = 1005 ft·kip en la cara y Vu = 851 kip en el perímetro de punzonado.
    let qu = pu / (b * b);
    let vu1 = cortante_a_d(&ct, &z, Direccion::X, d);
    assert!(cerca(vu1, qu * b * ((b - c) / 2.0 - d), 1e-13));
    assert!(cerca(vu1 / KIP, 231.0, 1e-2), "{}", vu1 / KIP);
    let mu = momento_caras(&ct, &z, Direccion::X);
    assert!(
        cerca(mu / (KIP * PIE), 1005.0, 1e-2),
        "{}",
        mu / (KIP * PIE)
    );
    let (vu, _, b0, _) = tension_punzonado(&ct, &z, &r, d).unwrap();
    assert!(cerca(vu / KIP, 851.0, 1e-2), "{}", vu / KIP);
    // bo = 198 in; φ Vc = 958 kip con 4 λ √f'c (§22.6.5.2 a), despreciando λs
    // (§13.2.6.2).
    assert!(cerca(b0 * 1e3 / PULGADA, 198.0, 1e-12));
    let n = Aci318_19;
    let rf = n.raiz_fc_cortante(fc);
    let vc = n.vc_punzonado(1.0, rf, 1.0, 40.0, b0 * 1e3, d * 1e3, true);
    let phi_vc = n.phi_cortante() * vc * b0 * d * 1e3;
    assert!(cerca(phi_vc / KIP, 958.0, 1e-2), "{}", phi_vc / KIP);
    // Con λs (d = 648 mm) la resistencia baja: √(2/(1 + 0,004 d)) = 0,746.
    let con_ls = n.vc_punzonado(1.0, rf, 1.0, 40.0, b0 * 1e3, d * 1e3, false);
    assert!(cerca(
        con_ls / vc,
        (2.0 / (1.0 + 0.004 * d * 1e3)).sqrt(),
        1e-14
    ));
    // As requerida con Mu = 1005 ft·kip: 8,91 in².
    let mat = MaterialViga {
        fc,
        fy,
        norma: Aci318_19,
    };
    let as_req = armadura_simple(1005.0 * KIP * PIE, b * 1e3, d * 1e3, d * 1e3, &mat, 0.004)
        .simple
        .unwrap()
        .as_req;
    assert!(
        cerca(as_req / (PULGADA * PULGADA), 8.91, 1e-2),
        "{}",
        as_req / 645.16
    );
    // ld de una barra No. 8 (db = 1 in) con (cb + Ktr)/db = 2,5: 28,5 in.
    let ld = n.largo_anclaje_recto(fy, fc, 1.0, PULGADA, 3.0 * PULGADA);
    assert!(cerca(ld / PULGADA, 28.5, 1e-2), "{}", ld / PULGADA);
}

fn criterios(diametros: &[f64]) -> CriteriosZapata<'_> {
    CriteriosZapata {
        q_adm: 200.0,
        gamma_hormigon: 24.0,
        q_sobre: 18.0,
        recubrimiento: 50.0,
        diametros,
        d_agregado: 19.0,
        separacion_practica: 100.0,
        sin_tamano: false,
    }
}

#[test]
fn diseno_completo_con_momentos_en_las_dos_direcciones() {
    let diametros = [12.0, 16.0, 20.0];
    let c = criterios(&diametros);
    let z = Zapata {
        bx: 2.8,
        by: 2.4,
        h: 0.65,
        cx: 0.45,
        cy: 0.35,
        x_col: 0.0,
        y_col: 0.0,
    };
    let servicio = [
        Reaccion {
            fx: 12.0,
            fy: -8.0,
            fz: 850.0,
            mx: 35.0,
            my: -60.0,
        },
        Reaccion {
            fx: 40.0,
            fy: 0.0,
            fz: 600.0,
            mx: 0.0,
            my: -180.0,
        },
    ];
    let mayoradas = [Reaccion {
        fx: 18.0,
        fy: -12.0,
        fz: 1180.0,
        mx: 50.0,
        my: -85.0,
    }];
    let aci = MaterialZapata {
        fc: 25.0,
        fy: 420.0,
        lam: 1.0,
        norma: Aci318_19,
    };
    let r = disenar_zapata(&z, &aci, &c, &servicio, &mayoradas).unwrap();
    // Suelo: una verificación por combinación de servicio; manda la mayor razón.
    assert_eq!(r.suelo.len(), 2);
    for s in &r.suelo {
        assert!(s.q_max >= s.q_min);
        assert!(s.q_max / c.q_adm <= r.razon_suelo + 1e-15);
    }
    let ax = r.armadura_x.unwrap();
    let ay = r.armadura_y.unwrap();
    // bx > by: las barras paralelas a X van abajo y las de Y tienen banda central.
    assert!(ax.inferior && !ay.inferior);
    assert!(ay.banda.is_some() && ax.banda.is_none());
    let banda = ay.banda.unwrap();
    assert!(cerca(banda.gamma_s, 2.0 / (2.8 / 2.4 + 1.0), 1e-15));
    assert!(ay.d < ax.d);
    for a in [ax, ay] {
        assert!(a.phi_mn >= a.mu);
        assert!(a.area >= a.as_min && a.area >= a.as_req);
        assert!(a.separacion <= Aci318_19.separacion_maxima_fundacion(650.0, a.diametro) + 1e-9);
        assert_ne!(a.anclaje.tipo, TipoAnclaje::Insuficiente);
    }
    let p = r.punzonado.unwrap();
    assert!(p.vu_max > p.vu / (p.b0 * p.d) * 1e3); // el momento suma tensión
                                                   // CIRSOC con los mismos datos: mismo método, otros coeficientes.
    let cir = MaterialZapata {
        norma: Cirsoc201_2005,
        fc: 25.0,
        fy: 420.0,
        lam: 1.0,
    };
    let rc = disenar_zapata(&z, &cir, &c, &servicio, &mayoradas).unwrap();
    assert_eq!(rc.suelo, r.suelo); // el suelo no depende de la norma de hormigón
    assert_eq!(rc.punzonado.unwrap().vu, p.vu);
}

#[test]
fn dimensionado_minimo_en_las_dos_normas() {
    let diametros = [10.0, 12.0, 16.0, 20.0, 25.0];
    let c = criterios(&diametros);
    let o = OpcionesDimensionado {
        relacion: 1.0,
        paso: 0.05,
        h_min: 0.30,
    };
    let servicio = [centrada(1000.0)];
    let mayoradas = [centrada(1400.0)];
    let aci = MaterialZapata {
        fc: 25.0,
        fy: 420.0,
        lam: 1.0,
        norma: Aci318_19,
    };
    let cir = MaterialZapata {
        fc: 25.0,
        fy: 420.0,
        lam: 1.0,
        norma: Cirsoc201_2005,
    };
    let ra = dimensionar_zapata(0.4, 0.4, &aci, &c, &o, &servicio, &mayoradas).unwrap();
    let rc = dimensionar_zapata(0.4, 0.4, &cir, &c, &o, &servicio, &mayoradas).unwrap();
    for r in [&ra, &rc] {
        assert!(r.cumple(), "{:?}", r.fallas);
        // La base es la menor que verifica el suelo: 5 cm menos de lado ya no.
        let z = r.zapata;
        let b = z.bx - 0.05;
        let q = (1000.0 + (24.0 * z.h + 18.0) * b * b) / (b * b);
        assert!(q > 200.0, "{q}");
    }
    // Y la altura es la menor que cumple: 5 cm menos ya no.
    let menos = |z: Zapata| Zapata { h: z.h - 0.05, ..z };
    if ra.zapata.h > 0.30 {
        let r = disenar_zapata(&menos(ra.zapata), &aci, &c, &servicio, &mayoradas).unwrap();
        assert!(!r.cumple());
    }
    if rc.zapata.h > 0.30 {
        let r = disenar_zapata(&menos(rc.zapata), &cir, &c, &servicio, &mayoradas).unwrap();
        assert!(!r.cumple());
    }
    // Contacto centrado: el suelo usa todo.
    assert!(contacto(2.0, 2.0, 100.0, 0.0, 0.0).unwrap().fraccion == 1.0);
}

#[test]
fn cirsoc_anclaje_coincide_con_las_expresiones_simplificadas() {
    // Ejemplos INTI-CIRSOC, capítulo 9 (§12.2.2): con (cb + Ktr)/db = 1,5 la
    // expresión general da ld/db = (12/25) fy/√f'c hasta 16 mm y (3/5) fy/√f'c
    // por encima (ψt = ψe = λ = 1).
    let n = Cirsoc201_2005;
    let (fy, fc) = (420.0, 25.0);
    for (db, k) in [(12.0, 12.0 / 25.0), (16.0, 12.0 / 25.0), (20.0, 3.0 / 5.0)] {
        let ld = n.largo_anclaje_recto(fy, fc, 1.0, db, 1.5 * db);
        assert!(
            cerca(ld, (k * fy / 5.0 * db).max(300.0), 1e-14),
            "{db}: {ld}"
        );
    }
    // Ganchos (§12.5.2): ldh = 0,24 fy/√f'c db; la tabla del capítulo 9 da
    // ldh/db = 20 con H-25.
    let ldh = n.largo_anclaje_gancho(fy, fc, 1.0, 20.0, 40.0);
    assert!(cerca(ldh / 20.0, 20.16, 1e-12));
    // Con recubrimiento lateral de 60 mm o más, por 0,7 (§12.5.3.1).
    let ldh_07 = n.largo_anclaje_gancho(fy, fc, 1.0, 20.0, 60.0);
    assert!(cerca(ldh_07, 0.7 * ldh, 1e-14));
}
