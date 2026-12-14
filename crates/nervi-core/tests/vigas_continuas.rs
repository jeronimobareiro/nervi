// SPDX-License-Identifier: GPL-3.0-or-later
//! Lote de vigas continuas (C5, tanda 2b): demandas y secciones críticas sobre
//! una envolvente armada a mano.
//!
//! Viga de dos tramos de 5 m (partes flexibles) con una envolvente de viga
//! continua bajo carga uniforme `w`: en cada tramo `M(x) = R x - w x²/2 - …`.
//! Se arma con valores cerrados para comprobar qué estación elige cada sección y
//! que el cortante se toma a `d` de las caras de columna y en el nudo cuando no
//! hay columna (ACI 318-19 §9.4.3.2).

use nervi_core::diseno::norma::Aci318_19;
use nervi_core::diseno::viga::{elegir_barras, MaterialViga, SeccionViga};
use nervi_core::diseno::viga_continua::{
    disenar_vigas, BarraViga, CriteriosVigas, EntradaVigas, EnvolventeVigas, VigaFisica,
};

const W: f64 = 30.0; // kN/m
const L: f64 = 5.0; // m

/// Viga apoyada-empotrada de luz `L`: `R = 3wL/8`, `M(x) = R x - w x²/2`,
/// `V(x) = R - w x`; el segundo tramo es su espejo.
fn estaciones() -> (Vec<f64>, Vec<f64>, Vec<f64>) {
    let r = 3.0 * W * L / 8.0;
    let xs: Vec<f64> = (0..=10).map(|k| L * k as f64 / 10.0).collect();
    let mut x = Vec::new();
    let mut m = Vec::new();
    let mut v = Vec::new();
    for &xx in &xs {
        x.push(xx);
        m.push(r * xx - W * xx * xx / 2.0);
        v.push(r - W * xx);
    }
    for &xx in &xs {
        let xe = L - xx; // espejo
        x.push(xx);
        m.push(r * xe - W * xe * xe / 2.0);
        v.push(-(r - W * xe));
    }
    (x, m, v)
}

#[test]
fn demandas_y_secciones_criticas() {
    let (x, m, v) = estaciones();
    let seccion = SeccionViga {
        b: 250.0,
        h: 500.0,
        recubrimiento: 40.0,
        d_estribo: 10.0,
        d_agregado: 19.0,
    };
    let vigas = [VigaFisica {
        seccion,
        fc: 25.0,
        barras: 0..2,
    }];
    // Columna en el centro (cara_j del primero, cara_i del segundo); los
    // extremos apoyan en otras vigas (sin brazo).
    let barras = [
        BarraViga {
            estaciones: 0..11,
            cara_i: false,
            cara_j: true,
        },
        BarraViga {
            estaciones: 11..22,
            cara_i: true,
            cara_j: false,
        },
    ];
    let entrada = EntradaVigas {
        vigas: &vigas,
        barras: &barras,
        envolvente: EnvolventeVigas {
            x: &x,
            mz_max: &m,
            mz_min: &m,
            vy_max: &v,
            vy_min: &v,
        },
    };
    let diametros = [8.0, 10.0, 12.0, 16.0, 20.0, 25.0, 32.0];
    let lim = 420.0 / 200_000.0 + 0.003;
    let c = CriteriosVigas {
        norma: Aci318_19,
        fy: 420.0,
        fyt: 420.0,
        lam: 1.0,
        eps_t_min: lim,
        diametros: &diametros,
        max_capas: 2,
        max_barras: 12,
        diametros_estribo: &[10],
        ramas: &[2],
        s_min: 75.0,
        paso: 25.0,
        seccion_critica_a_d: true,
    };
    let r = &disenar_vigas(&entrada, &c)[0];
    // Apoyo central: -wL²/8 en las dos caras; los extremos, momento nulo.
    let m_centro = -W * L * L / 8.0;
    assert!((r.apoyos[1].mu - m_centro).abs() < 1e-9);
    assert_eq!(r.apoyos[1].estacion, 10); // primero la cara izquierda
    assert!(!r.apoyos[0].requerida && !r.apoyos[2].requerida);
    // La armadura es la de elegir_barras con ese momento.
    let mat = MaterialViga::new(25.0, 420.0);
    let esperada = elegir_barras(-m_centro, &seccion, &mat, lim, &diametros, 2, 12);
    assert_eq!(r.apoyos[1].disposicion, esperada);
    // Tramos: el máximo de las estaciones (9wL²/128 cae en x = 3L/8 = 1,875 m,
    // entre estaciones; la envolvente dada solo tiene las de cada 0,5 m).
    let max1 = m[..11].iter().cloned().fold(f64::NEG_INFINITY, f64::max);
    assert_eq!(r.inferior[0].mu, max1);
    assert_eq!(r.inferior[1].mu, max1);
    // Cortante: a d de la cara de la columna (x = L - d), interpolado; en el
    // extremo sin columna, la sección crítica es el nudo (x = 0) y manda el
    // mayor de los dos: |V(L - d)| = 5wL/8 - w d frente a 3wL/8.
    let t = &r.cortante[0];
    let d = t.d / 1000.0;
    let v_cara = 5.0 * W * L / 8.0 - W * d;
    assert!(
        (t.vu - v_cara).abs() < 1e-9 * v_cara,
        "{} vs {v_cara}",
        t.vu
    );
    assert!((t.x - (L - d)).abs() < 1e-12);
    assert!(v_cara > 3.0 * W * L / 8.0);
    let t2 = &r.cortante[1];
    assert!((t2.vu - v_cara).abs() < 1e-9 * v_cara);
    assert!((t2.x - d).abs() < 1e-12);
}
