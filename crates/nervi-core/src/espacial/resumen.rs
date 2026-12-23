// SPDX-License-Identifier: GPL-3.0-or-later
//! Extremos de los resultados sobre las combinaciones, con la combinación que da
//! cada uno: los esfuerzos de cada elemento físico ([`resumir_elementos`], que junta
//! las barras en que se idealizó) y los valores por nudo ([`extremos_por_valor`]:
//! reacciones, desplazamientos y derivas).
//!
//! Ninguno calcula esfuerzos nuevos ni interpola: comparan los valores que ya dio el
//! análisis en las estaciones de cada combinación, que incluyen los puntos de carga y
//! los de cortante nulo, donde están sus máximos.

use rayon::prelude::*;

use crate::error::ErrorNervi;

/// Cantidad de esfuerzos por estación: `[N, Vy, Vz, T, My, Mz]`.
pub const N_ESFUERZOS: usize = 6;

/// Los diagramas de todas las barras en una combinación, como columnas alineadas.
#[derive(Clone, Copy, Debug)]
pub struct Diagrama<'a> {
    pub barra: &'a [i64],
    pub x: &'a [f64],
    /// `[N, Vy, Vz, T, My, Mz]`.
    pub esfuerzos: [&'a [f64]; N_ESFUERZOS],
}

/// Un máximo y un mínimo con el índice de la combinación que los da. A igual valor
/// manda la primera combinación.
#[derive(Clone, Copy, Debug, PartialEq)]
pub struct Extremos {
    pub max: f64,
    pub min: f64,
    pub comb_max: usize,
    pub comb_min: usize,
}

impl Extremos {
    const VACIO: Self = Self {
        max: f64::NEG_INFINITY,
        min: f64::INFINITY,
        comb_max: 0,
        comb_min: 0,
    };

    fn sumar(&mut self, max: f64, min: f64, comb: usize) {
        if max > self.max {
            self.max = max;
            self.comb_max = comb;
        }
        if min < self.min {
            self.min = min;
            self.comb_min = comb;
        }
    }
}

/// Esfuerzos de un elemento físico sobre todas sus barras y combinaciones.
#[derive(Clone, Copy, Debug, PartialEq)]
pub struct ResumenElemento {
    /// Estaciones leídas; con 0 el elemento no tiene barras y lo demás no vale.
    pub estaciones: usize,
    /// En el principio del eje, en el final y sobre todo el eje.
    pub inicio: [Extremos; N_ESFUERZOS],
    pub fin: [Extremos; N_ESFUERZOS],
    pub eje: [Extremos; N_ESFUERZOS],
    /// Cortante resultante `hypot(Vy, Vz)` más grande (`max` y `comb_max`): se
    /// compone en cada estación de cada combinación, no con los máximos separados.
    pub cortante: Extremos,
}

impl ResumenElemento {
    const VACIO: Self = Self {
        estaciones: 0,
        inicio: [Extremos::VACIO; N_ESFUERZOS],
        fin: [Extremos::VACIO; N_ESFUERZOS],
        eje: [Extremos::VACIO; N_ESFUERZOS],
        cortante: Extremos::VACIO,
    };
}

/// Lo de un elemento en una sola combinación.
#[derive(Clone, Copy)]
struct Parcial {
    estaciones: usize,
    s_inicio: f64,
    s_fin: f64,
    inicio: [f64; N_ESFUERZOS],
    fin: [f64; N_ESFUERZOS],
    max: [f64; N_ESFUERZOS],
    min: [f64; N_ESFUERZOS],
    cortante: f64,
}

impl Parcial {
    const VACIO: Self = Self {
        estaciones: 0,
        s_inicio: f64::INFINITY,
        s_fin: f64::NEG_INFINITY,
        inicio: [0.0; N_ESFUERZOS],
        fin: [0.0; N_ESFUERZOS],
        max: [f64::NEG_INFINITY; N_ESFUERZOS],
        min: [f64::INFINITY; N_ESFUERZOS],
        cortante: f64::NEG_INFINITY,
    };
}

fn invalido<T>(texto: &str) -> Result<T, ErrorNervi> {
    Err(ErrorNervi::ModeloInvalido(texto.to_owned()))
}

fn resumir_uno(
    d: &Diagrama<'_>,
    elemento: &[Option<usize>],
    origen: &[f64],
    n: usize,
) -> Result<Vec<Parcial>, ErrorNervi> {
    let largo = d.barra.len();
    if d.x.len() != largo || d.esfuerzos.iter().any(|e| e.len() != largo) {
        return invalido("los diagramas tienen columnas de largos distintos");
    }
    let mut salida = vec![Parcial::VACIO; n];
    for (k, (&barra, &x)) in d.barra.iter().zip(d.x).enumerate() {
        let Some((destino, s0)) = usize::try_from(barra)
            .ok()
            .and_then(|b| Some((elemento.get(b)?, origen.get(b)?)))
        else {
            return invalido("los diagramas nombran una barra que no está en el modelo");
        };
        let Some(e) = *destino else { continue };
        let Some(p) = salida.get_mut(e) else {
            return invalido("una barra apunta a un elemento que no existe");
        };
        let s = x + s0;
        let v = d.esfuerzos.map(|columna| columna[k]);
        // En una carga puntual hay dos estaciones a la misma abscisa: al principio del
        // eje vale la primera y al final, la última.
        if s < p.s_inicio {
            p.s_inicio = s;
            p.inicio = v;
        }
        if s >= p.s_fin {
            p.s_fin = s;
            p.fin = v;
        }
        for i in 0..N_ESFUERZOS {
            p.max[i] = p.max[i].max(v[i]);
            p.min[i] = p.min[i].min(v[i]);
        }
        p.cortante = p.cortante.max(v[1].hypot(v[2]));
        p.estaciones += 1;
    }
    Ok(salida)
}

/// Resume los `diagramas` (uno por combinación) por elemento físico. `elemento[b]` es
/// la posición del elemento de la barra `b` (`None`: no interesa), entre `0` y `n`, y
/// `origen[b]` la abscisa sobre el eje del elemento donde empieza la parte flexible de
/// la barra. En paralelo por combinación; el resultado no depende de los hilos.
pub fn resumir_elementos(
    diagramas: &[Diagrama<'_>],
    elemento: &[Option<usize>],
    origen: &[f64],
    n: usize,
) -> Result<Vec<ResumenElemento>, ErrorNervi> {
    if elemento.len() != origen.len() {
        return invalido("'elemento' y 'origen' van uno por barra");
    }
    let parciales = diagramas
        .par_iter()
        .map(|d| resumir_uno(d, elemento, origen, n))
        .collect::<Result<Vec<_>, _>>()?;
    let mut salida = vec![ResumenElemento::VACIO; n];
    for (comb, por_elemento) in parciales.iter().enumerate() {
        for (r, p) in salida.iter_mut().zip(por_elemento) {
            if p.estaciones == 0 {
                continue;
            }
            r.estaciones += p.estaciones;
            for i in 0..N_ESFUERZOS {
                r.inicio[i].sumar(p.inicio[i], p.inicio[i], comb);
                r.fin[i].sumar(p.fin[i], p.fin[i], comb);
                r.eje[i].sumar(p.max[i], p.min[i], comb);
            }
            r.cortante.sumar(p.cortante, p.cortante, comb);
        }
    }
    Ok(salida)
}

/// Máximo y mínimo de cada valor sobre las combinaciones: `valores[c]` son los de la
/// combinación `c`, todas con el mismo largo. Vacío sin combinaciones.
pub fn extremos_por_valor(valores: &[&[f64]]) -> Result<Vec<Extremos>, ErrorNervi> {
    let n = valores.first().map_or(0, |v| v.len());
    if valores.iter().any(|v| v.len() != n) {
        return invalido("las combinaciones tienen cantidades de valores distintas");
    }
    let mut salida = vec![Extremos::VACIO; n];
    for (comb, fila) in valores.iter().enumerate() {
        for (e, &v) in salida.iter_mut().zip(*fila) {
            e.sumar(v, v, comb);
        }
    }
    Ok(salida)
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn junta_las_barras_de_un_elemento_y_dice_que_combinacion_manda() {
        // Un elemento de dos barras (0 y 2); la barra 1 no interesa.
        let barra = [0, 0, 1, 2, 2];
        let x = [0.0, 1.0, 0.0, 0.0, 1.0];
        let cero = [0.0; 5];
        let (vy, vz) = ([3.0, 0.0, 99.0, 1.0, 0.0], [4.0, 0.0, 99.0, 1.0, 0.0]);
        let (a, b) = ([-1.0, 2.0, 99.0, 2.0, -3.0], [-2.0, 1.0, 99.0, 1.0, -3.0]);
        let d1 = Diagrama {
            barra: &barra,
            x: &x,
            esfuerzos: [&cero, &vy, &vz, &cero, &cero, &a],
        };
        let d2 = Diagrama {
            esfuerzos: [&cero, &cero, &cero, &cero, &cero, &b],
            ..d1
        };
        let r =
            resumir_elementos(&[d1, d2], &[Some(0), None, Some(0)], &[0.0, 0.0, 1.0], 2).unwrap();
        assert_eq!(r[0].estaciones, 8);
        assert_eq!((r[0].inicio[5].min, r[0].inicio[5].comb_min), (-2.0, 1));
        assert_eq!((r[0].inicio[5].max, r[0].inicio[5].comb_max), (-1.0, 0));
        // A igual valor, la primera combinación.
        assert_eq!((r[0].fin[5].min, r[0].fin[5].comb_min), (-3.0, 0));
        assert_eq!((r[0].eje[5].max, r[0].eje[5].comb_max), (2.0, 0));
        assert_eq!((r[0].cortante.max, r[0].cortante.comb_max), (5.0, 0));
        assert_eq!(r[1].estaciones, 0);
    }

    #[test]
    fn rechaza_datos_que_no_coinciden() {
        let d = Diagrama {
            barra: &[3],
            x: &[0.0],
            esfuerzos: [&[0.0]; 6],
        };
        assert!(resumir_elementos(&[d], &[Some(0)], &[0.0], 1).is_err());
        assert!(extremos_por_valor(&[&[1.0], &[1.0, 2.0]]).is_err());
    }

    #[test]
    fn extremos_de_cada_valor() {
        let r = extremos_por_valor(&[&[1.0, -5.0], &[3.0, -5.0]]).unwrap();
        assert_eq!(
            (r[0].max, r[0].comb_max, r[0].min, r[0].comb_min),
            (3.0, 1, 1.0, 0)
        );
        assert_eq!((r[1].max, r[1].comb_max), (-5.0, 0));
    }
}
