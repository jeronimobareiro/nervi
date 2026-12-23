// SPDX-License-Identifier: GPL-3.0-or-later
//! Verificación del análisis de segundo orden (C6, issue #19) contra soluciones
//! cerradas de estabilidad elástica:
//!
//! - carga de Euler `π² EI / (k L)²` con distintas condiciones de borde;
//! - columna en voladizo con carga axil y lateral en la punta: solución exacta
//!   de la viga-columna, `Δ = H/(P k)·(tan kL - kL)` y `M = H tan(kL)/k` con
//!   `k = √(P/EI)` (S. P. Timoshenko y J. M. Gere, *Theory of Elastic
//!   Stability*, 2.ª ed., McGraw-Hill 1961, cap. 1);
//! - carga crítica de torsión `GJ A / Ip` (McGuire, Gallagher y Ziemian, op.
//!   cit., ej. 9.9).

use nervi_core::espacial::{
    analizar_3d, analizar_pandeo_3d, analizar_pdelta_3d, estabilidad_pisos, fuerza_corte_piso,
    Barra3d, CargaBarra3d, CasoCarga3d, MatrizGeometrica, Modelo3d, Piso, TipoCargaBarra3d,
};
use nervi_core::{Ejes, ErrorNervi};
use std::f64::consts::PI;

const E: f64 = 2.5e7;
const G: f64 = 1.0e7;
const A: f64 = 0.16;
const IY: f64 = 1.2e-3;
const IZ: f64 = 2.1e-3;
const J: f64 = 3.0e-3;
const L: f64 = 4.0;

/// Columna vertical de `n` tramos con la base en el origen.
fn columna(n: usize) -> (Modelo3d, Vec<usize>) {
    let mut m = Modelo3d::new();
    let nudos: Vec<usize> = (0..=n)
        .map(|k| m.agregar_nudo(0.0, 0.0, L * k as f64 / n as f64))
        .collect();
    for w in nudos.windows(2) {
        m.agregar_barra(Barra3d::new(w[0], w[1], E, G, A, IY, IZ, J));
    }
    (m, nudos)
}

fn caso(cargas: &[(usize, [f64; 6])]) -> CasoCarga3d {
    let mut c = CasoCarga3d::new("P");
    c.nodales.extend_from_slice(cargas);
    c
}

fn relativo(a: f64, b: f64) -> f64 {
    ((a - b) / b).abs()
}

#[test]
fn carga_de_euler_con_cuatro_condiciones_de_borde() {
    let imin = IY.min(IZ);
    // (base empotrada, punta: [ux, uy, uz, rx, ry, rz], k teórico)
    let libre = [false; 6];
    let articulada = [true, true, false, false, false, true];
    let guiada = [false, false, false, true, true, true];
    let empotrada = [true, true, false, true, true, true];
    for (base_fija, punta, k) in [
        (true, libre, 2.0),
        (false, articulada, 1.0),
        (true, empotrada, 0.5),
        (true, guiada, 1.0),
    ] {
        let (mut m, n) = columna(16);
        m.apoyar(
            n[0],
            if base_fija {
                [true; 6]
            } else {
                [true, true, true, false, false, true]
            },
        );
        m.apoyar(n[16], punta);
        m.agregar_caso(caso(&[(n[16], [0.0, 0.0, -1.0, 0.0, 0.0, 0.0])]));
        let r = analizar_pandeo_3d(&m, &[1.0], 1, MatrizGeometrica::Consistente).unwrap();
        let euler = PI * PI * E * imin / (k * L).powi(2);
        assert!(
            relativo(r.factores[0], euler) < 5e-5,
            "k = {k}: {} contra {euler}",
            r.factores[0]
        );
    }
}

#[test]
fn las_dos_matrices_convergen_a_euler_con_su_orden() {
    let euler = PI * PI * E * IY.min(IZ) / (2.0 * L).powi(2);
    let error = |n: usize, matriz| {
        let (mut m, nudos) = columna(n);
        m.empotrar(nudos[0]);
        m.agregar_caso(caso(&[(nudos[n], [0.0, 0.0, -1.0, 0.0, 0.0, 0.0])]));
        let r = analizar_pandeo_3d(&m, &[1.0], 1, matriz).unwrap();
        relativo(r.factores[0], euler)
    };
    // Al duplicar los tramos, el error baja 16 veces (consistente) y 4 (P-Δ).
    let c = error(1, MatrizGeometrica::Consistente) / error(2, MatrizGeometrica::Consistente);
    let p = error(4, MatrizGeometrica::PDelta) / error(8, MatrizGeometrica::PDelta);
    assert!((14.0..18.0).contains(&c), "{c}");
    assert!((3.7..4.3).contains(&p), "{p}");
}

#[test]
fn pandeo_por_torsion() {
    // Sección con torsión muy blanda: manda Pcr = G J A / Ip.
    let j = 1.0e-6;
    let mut m = Modelo3d::new();
    let a = m.agregar_nudo(0.0, 0.0, 0.0);
    let b = m.agregar_nudo(0.0, 0.0, L / 2.0);
    let c = m.agregar_nudo(0.0, 0.0, L);
    m.agregar_barra(Barra3d::new(a, b, E, G, A, IY, IZ, j));
    m.agregar_barra(Barra3d::new(b, c, E, G, A, IY, IZ, j));
    m.empotrar(a);
    m.apoyar(c, [true, true, false, true, true, true]);
    m.agregar_caso(caso(&[(c, [0.0, 0.0, -1.0, 0.0, 0.0, 0.0])]));
    let r = analizar_pandeo_3d(&m, &[1.0], 1, MatrizGeometrica::Consistente).unwrap();
    assert!(relativo(r.factores[0], G * j * A / (IY + IZ)) < 1e-9);
}

#[test]
fn en_traccion_no_hay_carga_critica() {
    let (mut m, n) = columna(3);
    m.empotrar(n[0]);
    m.agregar_caso(caso(&[(n[3], [0.0, 0.0, 10.0, 0.0, 0.0, 0.0])]));
    let r = analizar_pandeo_3d(&m, &[1.0], 2, MatrizGeometrica::Consistente).unwrap();
    assert!(r.factores.is_empty());
}

#[test]
fn voladizo_con_axil_y_carga_lateral_contra_la_solucion_exacta() {
    let n = 32;
    let (mut m, nudos) = columna(n);
    m.empotrar(nudos[0]);
    let h = 10.0;
    // Ejes por defecto de la columna: la flexión por una carga en X usa una de
    // las dos inercias; se deduce del análisis lineal.
    m.agregar_caso(caso(&[(nudos[n], [h, 0.0, 0.0, 0.0, 0.0, 0.0])]));
    let d1 = analizar_3d(&m).unwrap().casos[0].desplazamientos[nudos[n]][0];
    let ei = h * L.powi(3) / (3.0 * d1);
    let p = 0.4 * PI * PI * ei / (2.0 * L).powi(2);
    m.agregar_caso(caso(&[(nudos[n], [0.0, 0.0, -p, 0.0, 0.0, 0.0])]));

    let r = analizar_pdelta_3d(&m, &[vec![1.0, 1.0]]).unwrap();
    let k = (p / ei).sqrt();
    let flecha = h / (p * k) * ((k * L).tan() - k * L);
    let momento = h * (k * L).tan() / k;
    let c = &r.resultados.casos[0];
    assert!(relativo(c.desplazamientos[nudos[n]][0], flecha) < 1e-3);
    assert!(relativo(c.reacciones[nudos[0]][4].abs(), momento) < 1e-3);
    // Equilibrio exacto en la geometría deformada: M = H L + P Δ.
    let global = h * L + p * c.desplazamientos[nudos[n]][0];
    assert!(relativo(c.reacciones[nudos[0]][4].abs(), global) < 1e-10);
    assert!((c.reacciones[nudos[0]][0] + h).abs() < 1e-9 * h);
    assert!((c.reacciones[nudos[0]][2] - p).abs() < 1e-9 * p);
}

#[test]
fn los_diagramas_cierran_con_las_fuerzas_de_extremo() {
    let (mut m, n) = columna(2);
    m.empotrar(n[0]);
    let mut c = caso(&[(n[2], [12.0, -7.0, -2500.0, 0.0, 0.0, 3.0])]);
    c.en_barras.push(CargaBarra3d {
        barra: 0,
        ejes: Ejes::Global,
        tipo: TipoCargaBarra3d::Uniforme { q: [5.0, 3.0, 0.0] },
    });
    m.agregar_caso(c);
    let r = analizar_pdelta_3d(&m, &[vec![1.0]]).unwrap();
    for b in 0..2 {
        let f = r.resultados.casos[0].fuerzas_extremo[b];
        let l = r.resultados.barras[b].l;
        let (s0, s1) = (
            r.resultados.seccion(0, b, 0.0, false),
            r.resultados.seccion(0, b, l, false),
        );
        for (dentro, extremo) in [(s0.mz, -f[5]), (s1.mz, f[11]), (s0.n, -f[0]), (s1.n, f[6])] {
            assert!((dentro - extremo).abs() < 1e-8, "{dentro} contra {extremo}");
        }
        assert!((s0.my.abs() - f[4].abs()).abs() < 1e-8);
        assert!((s1.my.abs() - f[10].abs()).abs() < 1e-8);
        // V = dM/dx, por diferencias centradas (exactas en una parábola).
        let (d, x) = (0.25 * l, 0.5 * l);
        let (a, z) = (
            r.resultados.seccion(0, b, x - d, false),
            r.resultados.seccion(0, b, x + d, false),
        );
        let s = r.resultados.seccion(0, b, x, false);
        assert!((s.vy - (z.mz - a.mz) / (2.0 * d)).abs() < 1e-8);
        assert!((s.vz - (z.my - a.my) / (2.0 * d)).abs() < 1e-8);
    }
}

#[test]
fn sin_axil_es_el_analisis_lineal() {
    let (mut m, n) = columna(2);
    m.empotrar(n[0]);
    m.agregar_caso(caso(&[(n[2], [12.0, 5.0, 0.0, 0.0, 0.0, 0.0])]));
    let lineal = analizar_3d(&m).unwrap();
    let r = analizar_pdelta_3d(&m, &[vec![1.0]]).unwrap();
    assert_eq!(
        r.resultados.casos[0].desplazamientos,
        lineal.casos[0].desplazamientos
    );
    assert_eq!(
        r.resultados.casos[0].fuerzas_extremo,
        lineal.casos[0].fuerzas_extremo
    );
}

#[test]
fn por_encima_de_la_critica_avisa_inestabilidad() {
    let (mut m, n) = columna(8);
    m.empotrar(n[0]);
    m.agregar_caso(caso(&[(n[8], [1.0, 0.0, -1.0, 0.0, 0.0, 0.0])]));
    let critica = analizar_pandeo_3d(&m, &[1.0], 1, MatrizGeometrica::PDelta)
        .unwrap()
        .factores[0];
    assert!(analizar_pdelta_3d(&m, &[vec![0.98 * critica]]).is_ok());
    assert!(matches!(
        analizar_pdelta_3d(&m, &[vec![1.02 * critica]]),
        Err(ErrorNervi::Inestabilidad(_))
    ));
    // Muy por encima de la crítica la rigidez con P-Δ de algún GDL cargado se anula o
    // se vuelve negativa: sigue siendo inestabilidad, no una carga sin rigidez.
    for veces in [2.0, 5.0, 20.0, 100.0] {
        let r = analizar_pdelta_3d(&m, &[vec![veces * critica]]);
        assert!(
            matches!(r, Err(ErrorNervi::Inestabilidad(_))),
            "{veces} veces la crítica: {r:?}"
        );
    }
}

#[test]
fn el_corte_de_piso_equilibra_las_cargas_de_arriba() {
    // Pórtico de dos columnas, una dibujada de arriba hacia abajo.
    let mut m = Modelo3d::new();
    let a = m.agregar_nudo(0.0, 0.0, 0.0);
    let b = m.agregar_nudo(0.0, 0.0, 3.0);
    let c = m.agregar_nudo(5.0, 1.0, 3.0);
    let d = m.agregar_nudo(5.0, 1.0, 0.0);
    for (i, j) in [(a, b), (b, c), (c, d)] {
        m.agregar_barra(Barra3d::new(i, j, E, G, A, IY, IZ, J));
    }
    m.empotrar(a);
    m.empotrar(d);
    m.agregar_caso(caso(&[
        (b, [20.0, -4.0, -300.0, 0.0, 0.0, 0.0]),
        (c, [5.0, 9.0, -150.0, 0.0, 0.0, 0.0]),
    ]));
    let r = analizar_3d(&m).unwrap();
    let f = fuerza_corte_piso(&m, &r, &[2.0], 1.5);
    for (x, y) in f.iter().zip([50.0, 10.0, -900.0]) {
        assert!((x - y).abs() < 1e-8, "{f:?}");
    }
}

#[test]
fn con_brazos_en_la_columna_el_equilibrio_deformado_es_en_toda_la_altura() {
    let mut m = Modelo3d::new();
    let a = m.agregar_nudo(0.0, 0.0, 0.0);
    let b = m.agregar_nudo(0.0, 0.0, L);
    m.agregar_barra(
        Barra3d::new(a, b, E, G, A, IY, IZ, J).con_brazos([0.0, 0.0, 0.3], [0.0, 0.0, -0.6]),
    );
    m.empotrar(a);
    let (h, v, p) = (12.0, -7.0, 2500.0);
    m.agregar_caso(caso(&[(b, [h, v, -p, 0.0, 0.0, 0.0])]));
    let r = analizar_pdelta_3d(&m, &[vec![1.0]]).unwrap();
    let c = &r.resultados.casos[0];
    let (u, base) = (c.desplazamientos[b], c.reacciones[a]);
    assert!(relativo(base[4], -(h * L + p * u[0])) < 1e-10);
    assert!(relativo(base[3], v * L + p * u[1]) < 1e-10);
}

/// Pórtico de un piso con diafragma y columnas biempotradas (vigas infinitamente
/// rígidas): la rigidez lateral es `Σ 12EI/h³` y el P-Δ de la cuerda la baja en
/// `ΣP/h`, así que la amplificación del P-Δ es exactamente `1/(1 - Q)`.
#[test]
fn la_amplificacion_del_piso_es_uno_sobre_uno_menos_q() {
    let mut m = Modelo3d::new();
    let mut arriba = Vec::new();
    for (x, y) in [(0.0, 0.0), (6.0, 0.0), (0.0, 5.0), (6.0, 5.0)] {
        let i = m.agregar_nudo(x, y, 0.0);
        let j = m.agregar_nudo(x, y, L);
        m.agregar_barra(Barra3d::new(i, j, E, G, A, IY, IZ, J));
        m.empotrar(i);
        m.apoyar(j, [false, false, false, true, true, false]);
        arriba.push(j);
    }
    let maestro = m.agregar_diafragma(&arriba, None);
    let p = 4000.0;
    let vertical: Vec<_> = arriba
        .iter()
        .map(|&j| (j, [0.0, 0.0, -p, 0.0, 0.0, 0.0]))
        .collect();
    m.agregar_caso(caso(&vertical));
    m.agregar_caso(caso(&[(maestro, [30.0, 0.0, 0.0, 0.0, 0.0, 0.0])]));
    m.agregar_caso(caso(&[(maestro, [0.0, 30.0, 0.0, 0.0, 0.0, 0.0])]));
    let lineal = analizar_3d(&m).unwrap();
    let piso = Piso {
        maestro,
        z: L,
        altura: L,
    };
    let e = estabilidad_pisos(
        &m,
        &lineal,
        &[vec![1.0, 0.0, 0.0]],
        &[vec![0.0, 1.0, 0.0], vec![0.0, 0.0, 1.0]],
        &[piso],
    )
    .unwrap();
    assert!(relativo(e.carga_vertical[0][0], 4.0 * p) < 1e-12);
    let r = analizar_pdelta_3d(&m, &[vec![1.0, 1.0, 1.0]]).unwrap();
    for d in 0..2 {
        let q = e.indice[0][0][d];
        assert!(q > 0.1, "{q}");
        // Q a mano: ΣP h² / (4·12 EI).
        let i = [IY, IZ].map(|i| 4.0 * p * L * L / (48.0 * E * i));
        assert!(i.iter().any(|x| relativo(q, *x) < 1e-9), "{q} {i:?}");
        let amplificacion = r.resultados.casos[0].desplazamientos[maestro][d]
            / lineal.casos[1 + d].desplazamientos[maestro][d];
        assert!(relativo(amplificacion, 1.0 / (1.0 - q)) < 1e-9);
    }
}

/// Amplificar los casos laterales da la envolvente de las combinaciones con esos
/// factores ya multiplicados, barra por barra, y con 1 la de siempre.
#[test]
fn la_envolvente_amplificada_es_la_de_los_factores_multiplicados() {
    let (mut m, nudos) = columna(3);
    let b = nudos[3];
    m.empotrar(nudos[0]);
    m.agregar_caso(caso(&[(b, [0.0, 5.0, -100.0, 0.0, 0.0, 0.0])]));
    m.agregar_caso(caso(&[(b, [12.0, -7.0, 0.0, 0.0, 0.0, 0.0])]));
    let r = analizar_3d(&m).unwrap();
    let combinaciones = [vec![1.2, 1.0], vec![0.9, -1.0]];
    let laterales = [false, true];
    let barras = [2, 0];
    let amplificacion = [vec![1.25, 1.0], vec![1.5, 1.0]];
    let env = r.envolventes_amplificadas(&combinaciones, &laterales, &barras, &amplificacion, 11);
    let a_mano = r.envolvente_barra(&[vec![1.2, 1.25], vec![0.9, -1.5]], 2, 11);
    assert_eq!(env[0], a_mano);
    assert_ne!(env[0], r.envolvente_barra(&combinaciones, 2, 11));
    assert_eq!(env[1], r.envolvente_barra(&combinaciones, 0, 11));
}
