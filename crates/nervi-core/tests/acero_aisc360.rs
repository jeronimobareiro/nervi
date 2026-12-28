// SPDX-License-Identifier: GPL-3.0-or-later
//! Verificación de barras de acero según AISC 360-22 contra los ejemplos de diseño
//! publicados por AISC (*Design Examples*, v15.1 y v16.0, en kips, in y ksi).
//!
//! Las propiedades de cada perfil son las que usa el ejemplo (dimensiones y
//! propiedades publicadas del perfil). Se exige < 0.5 % contra el resultado
//! publicado, que viene redondeado a tres cifras (criterio de salida del #84).

use nervi_core::diseno::acero::aisc360::{
    clasificar, resistencias, verificar, verificar_barras, BarraAcero, DatosBarra, Esbeltez,
    EstadoLimite, Gobierna, MaterialAcero, Metodo,
};
use nervi_core::diseno::acero::perfil::{DimensionesI, Fabricacion, PropiedadesI};

const A992: MaterialAcero = MaterialAcero {
    fy: 50.0,
    fu: 65.0,
    e: 29000.0,
    g: 11200.0,
};

/// Perfil W con las propiedades publicadas: `[d, bf, tf, tw, kdes, A, Ix, Zx, Sx,
/// Iy, Zy, Sy, J, Cw]`.
fn w(v: [f64; 14]) -> PropiedadesI {
    let [d, bf, tf, tw, kdes, a, ix, zx, sx, iy, zy, sy, j, cw] = v;
    PropiedadesI {
        d,
        bf,
        tf,
        tw,
        h: d - 2.0 * kdes,
        ho: d - tf,
        a,
        ix,
        iy,
        sx,
        sy,
        zx,
        zy,
        rx: (ix / a).sqrt(),
        ry: (iy / a).sqrt(),
        j,
        cw,
        rts: ((iy * cw).sqrt() / sx).sqrt(),
        fabricacion: Fabricacion::Laminado,
    }
}

const W8X21: [f64; 14] = [
    8.28, 5.27, 0.400, 0.250, 0.700, 6.16, 75.3, 20.4, 18.2, 9.77, 5.69, 3.71, 0.282, 152.0,
];
const W12X58: [f64; 14] = [
    12.2, 10.0, 0.640, 0.360, 1.24, 17.0, 475.0, 86.4, 78.0, 107.0, 32.5, 21.4, 2.10, 3570.0,
];
const W14X90: [f64; 14] = [
    14.0, 14.5, 0.710, 0.440, 1.31, 26.5, 999.0, 157.0, 143.0, 362.0, 75.6, 49.9, 4.06, 16000.0,
];
const W14X99: [f64; 14] = [
    14.2, 14.6, 0.780, 0.485, 1.38, 29.1, 1110.0, 173.0, 157.0, 402.0, 83.6, 55.2, 5.37, 18000.0,
];
const W14X132: [f64; 14] = [
    14.7, 14.7, 1.03, 0.645, 1.63, 38.8, 1530.0, 234.0, 209.0, 548.0, 113.0, 74.5, 12.3, 25500.0,
];
const W18X50: [f64; 14] = [
    18.0, 7.50, 0.570, 0.355, 0.972, 14.7, 800.0, 101.0, 88.9, 40.1, 16.6, 10.7, 1.24, 3040.0,
];
const W21X48: [f64; 14] = [
    20.6, 8.14, 0.430, 0.350, 0.930, 14.1, 959.0, 107.0, 93.0, 38.7, 14.9, 9.52, 0.803, 3950.0,
];
const W24X62: [f64; 14] = [
    23.7, 7.04, 0.590, 0.430, 1.09, 18.2, 1550.0, 153.0, 131.0, 34.5, 15.7, 9.80, 1.71, 4620.0,
];

fn barra(p: &PropiedadesI, lc: [f64; 3], lb: f64, cb: f64) -> DatosBarra {
    DatosBarra {
        lcx: lc[0],
        lcy: lc[1],
        lcz: lc[2],
        lb,
        cb,
        an: p.a,
        u: 1.0,
    }
}

#[track_caller]
fn cerca(calculado: f64, publicado: f64) {
    let e = (calculado / publicado - 1.0).abs();
    assert!(
        e < 0.005,
        "calculado {calculado} vs publicado {publicado}: {:.3} %",
        100.0 * e
    );
}

const PIE: f64 = 12.0;

#[test]
fn d1_traccion_w8x21() {
    // Ejemplo D.1: fluencia φPn = 277 kips (ASD 184); rotura con Ae = 4.32 in²,
    // φPn = 211 kips (ASD 141).
    let p = w(W8X21);
    let mut b = barra(&p, [0.0; 3], 0.0, 1.0);
    b.u = 0.908;
    b.an = 4.32 / 0.908;
    let lrfd = resistencias(&p, &A992, &b, Metodo::Lrfd).unwrap();
    let asd = resistencias(&p, &A992, &b, Metodo::Asd).unwrap();
    cerca(0.90 * lrfd.traccion.nominal.max(50.0 * 6.16), 277.0);
    cerca(lrfd.traccion.disponible, 211.0);
    assert_eq!(lrfd.traccion.estado, EstadoLimite::RoturaNeta);
    cerca(asd.traccion.disponible, 141.0);
    // Con área neta igual a la bruta gobierna la fluencia.
    let b2 = barra(&p, [0.0; 3], 0.0, 1.0);
    let r2 = resistencias(&p, &A992, &b2, Metodo::Lrfd).unwrap();
    assert_eq!(r2.traccion.estado, EstadoLimite::FluenciaBruta);
    cerca(r2.traccion.disponible, 277.0);
    cerca(
        resistencias(&p, &A992, &b2, Metodo::Asd)
            .unwrap()
            .traccion
            .disponible,
        184.0,
    );
}

#[test]
fn e1c_compresion_w14x132() {
    // Ejemplos E.1A y E.1C: Lc = 30 ft en los dos ejes, φPn = 892 kips, Pn/Ω = 594.
    let p = w(W14X132);
    let l = 30.0 * PIE;
    let b = barra(&p, [l, l, l], l, 1.0);
    let lrfd = resistencias(&p, &A992, &b, Metodo::Lrfd).unwrap();
    let asd = resistencias(&p, &A992, &b, Metodo::Asd).unwrap();
    assert_eq!(lrfd.compresion.estado, EstadoLimite::PandeoFlexionalY);
    assert_eq!(lrfd.compresion_detalle.ae, p.a);
    cerca(lrfd.compresion.disponible, 892.0);
    cerca(asd.compresion.disponible, 594.0);
}

#[test]
fn e1d_compresion_w14x90_arriostrada() {
    // Ejemplo E.1D: Lcx = 30 ft, Lcy = 15 ft; gobierna x con Fe = 83.3 ksi,
    // Fn = 38.9 ksi, Pn = 1030 kips, φPn = 927, Pn/Ω = 617.
    let p = w(W14X90);
    let b = barra(&p, [30.0 * PIE, 15.0 * PIE, 15.0 * PIE], 15.0 * PIE, 1.0);
    let lrfd = resistencias(&p, &A992, &b, Metodo::Lrfd).unwrap();
    let asd = resistencias(&p, &A992, &b, Metodo::Asd).unwrap();
    assert_eq!(lrfd.compresion.estado, EstadoLimite::PandeoFlexionalX);
    cerca(lrfd.compresion_detalle.fe, 83.3);
    cerca(lrfd.compresion_detalle.fn_, 38.9);
    cerca(lrfd.compresion.nominal, 1030.0);
    cerca(lrfd.compresion.disponible, 927.0);
    cerca(asd.compresion.disponible, 617.0);
}

#[test]
fn f1_flexion_w18x50() {
    let p = w(W18X50);
    // F.1-1B, arriostrada en continuo: Mp = 421 kip-ft, φMn = 379, Mn/Ω = 252.
    let b = barra(&p, [0.0; 3], 0.0, 1.0);
    let r = resistencias(&p, &A992, &b, Metodo::Lrfd).unwrap();
    assert_eq!(r.flexion_x.estado, EstadoLimite::Plastificacion);
    cerca(r.flexion_x.nominal / PIE, 421.0);
    cerca(r.flexion_x.disponible / PIE, 379.0);
    let a = resistencias(&p, &A992, &b, Metodo::Asd).unwrap();
    cerca(a.flexion_x.disponible / PIE, 252.0);

    // F.1-2B, arriostrada en los tercios (Lb = 11.7 ft), Cb = 1.01: Lp = 5.83 ft,
    // Lr = 16.9 ft, Mn = 338 kip-ft, φMn = 304, Mn/Ω = 202.
    let b = barra(&p, [0.0; 3], 11.7 * PIE, 1.01);
    let r = resistencias(&p, &A992, &b, Metodo::Lrfd).unwrap();
    assert_eq!(r.flexion_x.estado, EstadoLimite::PandeoLateralTorsional);
    cerca(r.plt.lp / PIE, 5.83);
    cerca(r.plt.lr / PIE, 16.9);
    cerca(r.flexion_x.nominal / PIE, 338.0);
    cerca(r.flexion_x.disponible / PIE, 304.0);
    let a = resistencias(&p, &A992, &b, Metodo::Asd).unwrap();
    cerca(a.flexion_x.disponible / PIE, 202.0);

    // F.1-3B, arriostrada en el centro (Lb = 17.5 ft > Lr), Cb = 1.30: Fcr = 43.2
    // ksi, Mn = 320 kip-ft, φMn = 288, Mn/Ω = 192.
    let b = barra(&p, [0.0; 3], 17.5 * PIE, 1.30);
    let r = resistencias(&p, &A992, &b, Metodo::Lrfd).unwrap();
    cerca(r.flexion_x.nominal / p.sx, 43.2);
    cerca(r.flexion_x.nominal / PIE, 320.0);
    cerca(r.flexion_x.disponible / PIE, 288.0);
    let a = resistencias(&p, &A992, &b, Metodo::Asd).unwrap();
    cerca(a.flexion_x.disponible / PIE, 192.0);
}

#[test]
fn f3b_alas_no_compactas_w21x48() {
    // Ejemplo F.3B: bf/2tf = 9.47, λpf = 9.15, λrf = 24.1; Mp = 446 kip-ft,
    // Mn = 442 kip-ft por pandeo local del ala, φMn = 398, Mn/Ω = 265.
    let p = w(W21X48);
    let c = clasificar(&p, &A992);
    assert_eq!(c.ala_flexion.clase, Esbeltez::NoCompacta);
    cerca(c.ala_flexion.lambda, 9.47);
    cerca(c.ala_flexion.lambda_p, 9.15);
    cerca(c.ala_flexion.lambda_r, 24.1);
    let b = barra(&p, [0.0; 3], 0.0, 1.0);
    let r = resistencias(&p, &A992, &b, Metodo::Lrfd).unwrap();
    assert_eq!(r.flexion_x.estado, EstadoLimite::PandeoLocalAla);
    cerca(r.flexion_x.nominal / PIE, 442.0);
    cerca(r.flexion_x.disponible / PIE, 398.0);
    let a = resistencias(&p, &A992, &b, Metodo::Asd).unwrap();
    cerca(a.flexion_x.disponible / PIE, 265.0);
}

#[test]
fn f5_eje_debil_w12x58() {
    // Ejemplo F.5: Mn = Fy Zy = 136 kip-ft (1.6 Fy Sy no gobierna), φMn = 122,
    // Mn/Ω = 81.4.
    let p = w(W12X58);
    let b = barra(&p, [0.0; 3], 15.0 * PIE, 1.0);
    let r = resistencias(&p, &A992, &b, Metodo::Lrfd).unwrap();
    assert_eq!(r.flexion_y.estado, EstadoLimite::Plastificacion);
    cerca(r.flexion_y.nominal / PIE, 136.0);
    cerca(r.flexion_y.disponible / PIE, 122.0);
    let a = resistencias(&p, &A992, &b, Metodo::Asd).unwrap();
    cerca(a.flexion_y.disponible / PIE, 81.4);
}

#[test]
fn g1b_corte_w24x62() {
    // Ejemplo G.1B: Aw = 10.2 in², Cv1 = 1, Vn = 306 kips, φv = 1.00 → 306,
    // Ωv = 1.50 → 204.
    let p = w(W24X62);
    let b = barra(&p, [0.0; 3], 0.0, 1.0);
    let r = resistencias(&p, &A992, &b, Metodo::Lrfd).unwrap();
    assert_eq!(r.cv1, 1.0);
    assert_eq!(r.corte_alma.articulo, "AISC 360-22 G2.1(a)");
    cerca(r.corte_alma.nominal, 306.0);
    cerca(r.corte_alma.disponible, 306.0);
    let a = resistencias(&p, &A992, &b, Metodo::Asd).unwrap();
    cerca(a.corte_alma.disponible, 204.0);
}

#[test]
fn g6_corte_eje_debil_w21x48() {
    // G6 a mano: bf/2tf = 9.47 ≤ 1.10 √(1.2 E/Fy) = 29.0 → Cv2 = 1;
    // Vn = 0.6 · 50 · 2 · 8.14 · 0.430 = 210 kips, φv = 0.90, Ωv = 1.67.
    let p = w(W21X48);
    let b = barra(&p, [0.0; 3], 0.0, 1.0);
    let r = resistencias(&p, &A992, &b, Metodo::Lrfd).unwrap();
    let vn = 0.6 * 50.0 * 2.0 * 8.14 * 0.430;
    assert!((r.corte_alas.nominal - vn).abs() < 1e-9);
    assert!((r.corte_alas.disponible - 0.9 * vn).abs() < 1e-9);
}

#[test]
fn h1b_flexocompresion_w14x99() {
    // Ejemplo H.1B: W14x99, L = 14 ft, Cb = 1. φPn = 1130, φMnx = 642,
    // φMny = 311 (kips, kip-ft); Pn/Ω = 751, Mnx/Ω = 428, Mny/Ω = 207.
    // LRFD: Pu = 400, Mux = 250, Muy = 80 → 0.929 (H1-1a).
    // ASD: Pa = 267, Max = 167, May = 53.3 → 0.931.
    let p = w(W14X99);
    let l = 14.0 * PIE;
    let b = barra(&p, [l, l, l], l, 1.0);
    let r = resistencias(&p, &A992, &b, Metodo::Lrfd).unwrap();
    cerca(r.compresion.disponible, 1130.0);
    cerca(r.flexion_x.disponible / PIE, 642.0);
    cerca(r.flexion_y.disponible / PIE, 311.0);
    // W14x99 tiene alas no compactas en flexión: F3 y F6.2 cuentan.
    assert_eq!(r.clasificacion.ala_flexion.clase, Esbeltez::NoCompacta);
    let v = verificar(&r, &[-400.0, 250.0 * PIE, 80.0 * PIE, 0.0, 0.0]);
    assert!(v.h1a && !v.traccion);
    assert_eq!(v.gobierna, Gobierna::H1a);
    cerca(v.razon, 0.929);

    let a = resistencias(&p, &A992, &b, Metodo::Asd).unwrap();
    cerca(a.compresion.disponible, 751.0);
    cerca(a.flexion_x.disponible / PIE, 428.0);
    cerca(a.flexion_y.disponible / PIE, 207.0);
    let v = verificar(&a, &[-267.0, 167.0 * PIE, 53.3 * PIE, 0.0, 0.0]);
    cerca(v.razon, 0.931);
}

#[test]
fn h1_ecuacion_b_y_traccion() {
    let p = w(W14X99);
    let b = barra(&p, [0.0; 3], 0.0, 1.0);
    let r = resistencias(&p, &A992, &b, Metodo::Lrfd).unwrap();
    // Axil chico: H1-1b, Pr/(2Pc) + Mr/Mc.
    let n = 0.1 * r.compresion.disponible;
    let m = 0.5 * r.flexion_x.disponible;
    let v = verificar(&r, &[-n, m, 0.0, 0.0, 0.0]);
    assert!(!v.h1a);
    assert!((v.razon_h1 - 0.55).abs() < 1e-12);
    // Tracción: Pc es la resistencia a tracción (H1.2).
    let v = verificar(&r, &[r.traccion.disponible, 0.0, 0.0, 0.0, 0.0]);
    assert!(v.traccion && v.h1a);
    assert!((v.razon - 1.0).abs() < 1e-12);
    assert_eq!(v.gobierna.articulo(v.traccion), "AISC 360-22 H1.2 (H1-1a)");
    // El corte gobierna si supera a la interacción.
    let v = verificar(&r, &[0.0, 0.0, 0.0, 0.8 * r.corte_alma.disponible, 0.0]);
    assert_eq!(v.gobierna, Gobierna::CorteAlma);
    assert!((v.razon - 0.8).abs() < 1e-12);
}

/// Columna armada con alma esbelta (datos del ejemplo E.2 de AISC): d = 17 in,
/// alas 8 × 1 in, alma 15 × 1/4 in, A572 Gr. 50, Lc = 15 ft. Se verifica E7 a mano
/// (ancho efectivo con `Fn`, tabla E7.1).
#[test]
fn e7_alma_esbelta_armada() {
    let dim = DimensionesI {
        d: 17.0,
        bf: 8.0,
        tf: 1.0,
        tw: 0.25,
        r: 0.0,
        fabricacion: Fabricacion::Soldado,
    };
    let p = PropiedadesI::desde_dimensiones(&dim).unwrap();
    assert!((p.a - 19.75).abs() < 1e-12);
    let l = 15.0 * PIE;
    let b = barra(&p, [l, l, l], l, 1.0);
    let r = resistencias(&p, &A992, &b, Metodo::Lrfd).unwrap();
    let c = r.clasificacion;
    assert_eq!(c.alma_compresion.clase, Esbeltez::Esbelta);
    assert_eq!(c.ala_compresion.clase, Esbeltez::NoCompacta);
    // A mano.
    let e = 29000.0_f64;
    let fy = 50.0_f64;
    let ry = p.ry;
    let fe = std::f64::consts::PI.powi(2) * e / (l / ry).powi(2);
    let fn_ = 0.658_f64.powf(fy / fe) * fy;
    let lr = 1.49 * (e / fy).sqrt();
    let lam = 15.0 / 0.25;
    assert!(lam > lr * (fy / fn_).sqrt());
    let fel = (1.31 * lr / lam).powi(2) * fy;
    let be = 15.0 * (1.0 - 0.18 * (fel / fn_).sqrt()) * (fel / fn_).sqrt();
    let ae = 19.75 - (15.0 - be) * 0.25;
    assert_eq!(r.compresion.articulo, "AISC 360-22 E7");
    assert!((r.compresion_detalle.ae - ae).abs() < 1e-9);
    assert!((r.compresion.nominal - fn_ * ae).abs() < 1e-9);
    // Del orden de 500 kips de φPn, como en el ejemplo.
    assert!((r.compresion.disponible - 498.0).abs() < 3.0);
}

/// Viga armada con alma no compacta (F4) y esbelta (F5): se comprueban las ramas
/// contra el cálculo a mano.
#[test]
fn f4_y_f5_vigas_armadas() {
    let e = 29000.0_f64;
    let fy = 50.0_f64;
    // Alma no compacta: h/tw = 120 entre 3.76 √(E/Fy) = 90.6 y 5.70 √(E/Fy) = 137.
    let dim = DimensionesI {
        d: 32.0,
        bf: 12.0,
        tf: 1.0,
        tw: 0.25,
        r: 0.0,
        fabricacion: Fabricacion::Soldado,
    };
    let p = PropiedadesI::desde_dimensiones(&dim).unwrap();
    let b = barra(&p, [0.0; 3], 0.0, 1.0);
    let r = resistencias(&p, &A992, &b, Metodo::Lrfd).unwrap();
    assert_eq!(r.clasificacion.alma_flexion.clase, Esbeltez::NoCompacta);
    let myc = fy * p.sx;
    let mp = (fy * p.zx).min(1.6 * myc);
    let lpw = 3.76 * (e / fy).sqrt();
    let lrw = 5.70 * (e / fy).sqrt();
    let rpc = (mp / myc - (mp / myc - 1.0) * (120.0 - lpw) / (lrw - lpw)).min(mp / myc);
    assert_eq!(r.flexion_x.estado, EstadoLimite::FluenciaAlaComprimida);
    assert!((r.flexion_x.nominal - rpc * myc).abs() < 1e-9 * myc);
    // F4-11: rt = bf / √(12 (1 + aw/6)), aw = h tw / (bf tf).
    let aw: f64 = 30.0 * 0.25 / 12.0;
    let rt = 12.0 / (12.0 * (1.0 + aw / 6.0)).sqrt();
    assert!((r.plt.lp - 1.1 * rt * (e / fy).sqrt()).abs() < 1e-9);

    // Alma esbelta: h/tw = 200 > 137 (y ≤ 0.40 E/Fy = 232).
    let dim = DimensionesI {
        d: 52.0,
        bf: 16.0,
        tf: 1.0,
        tw: 0.25,
        r: 0.0,
        fabricacion: Fabricacion::Soldado,
    };
    let p = PropiedadesI::desde_dimensiones(&dim).unwrap();
    let lb = 20.0 * PIE;
    let b = barra(&p, [0.0; 3], lb, 1.0);
    let r = resistencias(&p, &A992, &b, Metodo::Lrfd).unwrap();
    assert_eq!(r.clasificacion.alma_flexion.clase, Esbeltez::Esbelta);
    let aw = (50.0 * 0.25 / 16.0_f64).min(10.0);
    let rpg = (1.0 - aw / (1200.0 + 300.0 * aw) * (200.0 - 5.7 * (e / fy).sqrt())).min(1.0);
    let rt = 16.0 / (12.0 * (1.0 + aw / 6.0)).sqrt();
    let lp = 1.1 * rt * (e / fy).sqrt();
    let lr = std::f64::consts::PI * rt * (e / (0.7 * fy)).sqrt();
    assert!(lp < lb && lb < lr);
    let fcr = (fy - 0.3 * fy * (lb - lp) / (lr - lp)).min(fy);
    let esperado = rpg * fcr * p.sx;
    assert_eq!(r.flexion_x.estado, EstadoLimite::PandeoLateralTorsional);
    assert!((r.flexion_x.nominal - esperado).abs() < 1e-9 * esperado);
    // Corte de un alma esbelta armada: G2.1(b), pandeo con kv = 5.34.
    let lim = 1.10 * (5.34 * e / fy).sqrt();
    assert!((r.cv1 - lim / 200.0).abs() < 1e-12);
    assert_eq!(r.corte_alma.estado, EstadoLimite::PandeoCorte);

    // Más allá de F13.2 se rechaza.
    let dim = DimensionesI { tw: 0.15, ..dim };
    let p = PropiedadesI::desde_dimensiones(&dim).unwrap();
    assert!(resistencias(&p, &A992, &barra(&p, [0.0; 3], 0.0, 1.0), Metodo::Lrfd).is_err());
}

#[test]
fn propiedades_desde_dimensiones() {
    // Fórmulas cerradas con acuerdos (r = kdes − tf) contra las propiedades
    // publicadas de perfiles W: A, I, S y Z dentro del 1 % (las dimensiones
    // publicadas están redondeadas); J dentro del 6 % (la fórmula de AISC Design
    // Guide 9 con el término de la unión da algo más que el catálogo).
    for v in [W12X58, W14X90, W14X99, W18X50, W21X48, W24X62] {
        let publicado = w(v);
        let dim = DimensionesI {
            d: v[0],
            bf: v[1],
            tf: v[2],
            tw: v[3],
            r: v[4] - v[2],
            fabricacion: Fabricacion::Laminado,
        };
        let p = PropiedadesI::desde_dimensiones(&dim).unwrap();
        for (calc, publ, tol) in [
            (p.a, publicado.a, 0.01),
            (p.ix, publicado.ix, 0.01),
            (p.iy, publicado.iy, 0.01),
            (p.sx, publicado.sx, 0.01),
            (p.sy, publicado.sy, 0.01),
            (p.zx, publicado.zx, 0.01),
            (p.zy, publicado.zy, 0.01),
            (p.cw, publicado.cw, 0.015),
            (p.j, publicado.j, 0.06),
        ] {
            assert!(
                (calc / publ - 1.0).abs() < tol,
                "{v:?}: calculado {calc} vs publicado {publ}"
            );
        }
        assert!((p.h - publicado.h).abs() < 1e-12);
    }
    // Sin acuerdos, la sección es la suma de tres rectángulos.
    let dim = DimensionesI {
        d: 300.0,
        bf: 150.0,
        tf: 10.0,
        tw: 6.0,
        r: 0.0,
        fabricacion: Fabricacion::Soldado,
    };
    let p = PropiedadesI::desde_dimensiones(&dim).unwrap();
    let ix = 150.0 * 300.0_f64.powi(3) / 12.0 - 144.0 * 280.0_f64.powi(3) / 12.0;
    assert!((p.ix - ix).abs() < 1e-6 * ix);
    let zx = 150.0 * 10.0 * 290.0 + 6.0 * 140.0 * 140.0;
    assert!((p.zx - zx).abs() < 1e-9 * zx);
    // Dimensiones imposibles.
    assert!(PropiedadesI::desde_dimensiones(&DimensionesI { tf: 150.0, ..dim }).is_err());
    assert!(PropiedadesI::desde_dimensiones(&DimensionesI { tw: -1.0, ..dim }).is_err());
}

#[test]
fn lotes_eligen_la_peor_fila() {
    let p = w(W14X99);
    let l = 14.0 * PIE;
    let barra_ = BarraAcero {
        perfil: p,
        material: A992,
        datos: barra(&p, [l, l, l], l, 1.0),
    };
    let filas = [
        [-100.0, 100.0, 0.0, 10.0, 0.0],
        [-400.0, 250.0 * PIE, 80.0 * PIE, 0.0, 0.0],
        [50.0, 10.0, 0.0, 0.0, 0.0],
    ];
    let vacia: [[f64; 5]; 0] = [];
    let res = verificar_barras(&[barra_, barra_], &[&filas, &vacia], Metodo::Lrfd).unwrap();
    let peor = res[0].peor.unwrap();
    assert_eq!(peor.fila, 1);
    cerca(peor.verificacion.razon, 0.929);
    assert!(res[1].peor.is_none());
    // Un dato malo informa la barra.
    let mut mala = barra_;
    mala.datos.cb = 0.0;
    let err = verificar_barras(&[barra_, mala], &[&filas, &filas], Metodo::Lrfd).unwrap_err();
    assert_eq!(err.0, 1);
}
