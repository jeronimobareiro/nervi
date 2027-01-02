// SPDX-License-Identifier: GPL-3.0-or-later
//! Tensiones de contacto bajo una base rígida apoyada en un suelo que no toma
//! tracciones, con carga excéntrica en las dos direcciones.
//!
//! Hipótesis (las de la estática de fundaciones superficiales; por ejemplo Bowles,
//! *Foundation Analysis and Design*, §4-6, y las tablas de Teng para la carga
//! biaxial): la base es rígida, la tensión de contacto es lineal `q = a + b x + c y`
//! donde hay contacto y el suelo no toma tracción, así que se despega donde el
//! plano da negativo. Con la resultante dentro del núcleo central
//! (`|ex|/B + |ey|/L ≤ 1/6`) toda la base apoya y la solución es la de la flexión
//! compuesta; fuera de él se busca el plano `(a, b, c)` que cumple el equilibrio
//! con la parte positiva.
//!
//! Método: los tres valores minimizan la función convexa
//! `Φ(p) = ½ ∫ max(q, 0)² dA − p · t`, con `t = (N, ∫x q, ∫y q)` los valores que
//! exige el equilibrio. Su gradiente es el desequilibrio `H(p) p − t` y su hessiano
//! `H(p) = ∫_{q>0} [1 x y]ᵀ [1 x y] dA`, las integrales exactas de la zona de
//! contacto (un polígono convexo: la base recortada por la recta `q = 0`). El paso
//! de Newton es entonces `p ← H(p)⁻¹ t`, con búsqueda lineal sobre `Φ` para que
//! siempre baje. Las integrales salen de las fórmulas cerradas de los momentos de un
//! polígono (teorema de Green), sin cuadraturas aproximadas.
//!
//! Unidades: m, kN y kPa (kN/m²).

/// Punto del plano de la base, m. El origen es el centro de la base.
pub type Punto = [f64; 2];

/// Integrales de `1, x, y, x², y², xy` sobre un polígono, m², m³ y m⁴.
#[derive(Clone, Copy, Debug, Default, PartialEq)]
pub struct Momentos {
    pub a: f64,
    pub sx: f64,
    pub sy: f64,
    pub xx: f64,
    pub yy: f64,
    pub xy: f64,
}

impl Momentos {
    /// Momentos de un polígono simple con vértices en sentido antihorario
    /// (fórmulas de Green; un polígono vacío o degenerado da cero).
    pub fn de(poligono: &[Punto]) -> Self {
        let mut m = Momentos::default();
        let n = poligono.len();
        if n < 3 {
            return m;
        }
        for i in 0..n {
            let [x0, y0] = poligono[i];
            let [x1, y1] = poligono[(i + 1) % n];
            let cruz = x0 * y1 - x1 * y0;
            m.a += cruz;
            m.sx += (x0 + x1) * cruz;
            m.sy += (y0 + y1) * cruz;
            m.xx += (x0 * x0 + x0 * x1 + x1 * x1) * cruz;
            m.yy += (y0 * y0 + y0 * y1 + y1 * y1) * cruz;
            m.xy += (x0 * y1 + 2.0 * x0 * y0 + 2.0 * x1 * y1 + x1 * y0) * cruz;
        }
        m.a /= 2.0;
        m.sx /= 6.0;
        m.sy /= 6.0;
        m.xx /= 12.0;
        m.yy /= 12.0;
        m.xy /= 24.0;
        m
    }

    /// `(∫q, ∫x q, ∫y q)` de la función lineal `q = p0 + p1 x + p2 y`.
    pub fn lineal(&self, p: &[f64; 3]) -> [f64; 3] {
        [
            p[0] * self.a + p[1] * self.sx + p[2] * self.sy,
            p[0] * self.sx + p[1] * self.xx + p[2] * self.xy,
            p[0] * self.sy + p[1] * self.xy + p[2] * self.yy,
        ]
    }

    /// Matriz `∫ [1 x y]ᵀ [1 x y] dA`.
    fn hessiano(&self) -> [[f64; 3]; 3] {
        [
            [self.a, self.sx, self.sy],
            [self.sx, self.xx, self.xy],
            [self.sy, self.xy, self.yy],
        ]
    }
}

/// Rectángulo `[x0, x1] × [y0, y1]` en sentido antihorario.
pub fn rectangulo(x0: f64, x1: f64, y0: f64, y1: f64) -> Vec<Punto> {
    vec![[x0, y0], [x1, y0], [x1, y1], [x0, y1]]
}

/// Parte del polígono convexo donde `p0 + p1 x + p2 y ≥ 0` (Sutherland-Hodgman
/// con un solo semiplano). Conserva el sentido antihorario.
pub fn recortar(poligono: &[Punto], p: &[f64; 3]) -> Vec<Punto> {
    let f = |q: &Punto| p[0] + p[1] * q[0] + p[2] * q[1];
    let n = poligono.len();
    let mut salida = Vec::with_capacity(n + 1);
    for i in 0..n {
        let a = poligono[i];
        let b = poligono[(i + 1) % n];
        let (fa, fb) = (f(&a), f(&b));
        if fa >= 0.0 {
            salida.push(a);
        }
        if (fa >= 0.0) != (fb >= 0.0) {
            let t = fa / (fa - fb);
            salida.push([a[0] + t * (b[0] - a[0]), a[1] + t * (b[1] - a[1])]);
        }
    }
    salida
}

/// Por qué no hay tensiones de contacto que equilibren la carga.
#[derive(Clone, Copy, Debug, PartialEq)]
pub enum ErrorSuelo {
    /// La carga vertical no comprime la base (kN).
    SinCompresion { n: f64 },
    /// La resultante cae fuera de la base: la base vuelca. Excentricidades en m.
    Volcamiento { ex: f64, ey: f64 },
    /// Medidas no positivas o datos no finitos.
    Datos,
    /// Newton no llegó a la tolerancia (no debería pasar: la función es convexa).
    SinConvergencia,
}

impl std::fmt::Display for ErrorSuelo {
    fn fmt(&self, f: &mut std::fmt::Formatter<'_>) -> std::fmt::Result {
        match self {
            ErrorSuelo::SinCompresion { n } => {
                write!(f, "la carga vertical ({n:.3} kN) no comprime la base")
            }
            ErrorSuelo::Volcamiento { ex, ey } => write!(
                f,
                "la resultante cae fuera de la base (ex = {ex:.3} m, ey = {ey:.3} m): vuelca"
            ),
            ErrorSuelo::Datos => write!(f, "medidas o cargas de la base no válidas"),
            ErrorSuelo::SinConvergencia => {
                write!(f, "no se llegó al equilibrio de las tensiones de contacto")
            }
        }
    }
}

impl std::error::Error for ErrorSuelo {}

/// Tensiones de contacto de una base rectangular.
#[derive(Clone, Debug, PartialEq)]
pub struct Contacto {
    /// Plano `q = p0 + p1 x + p2 y` (kPa, kPa/m) válido donde es positivo.
    pub plano: [f64; 3],
    /// Zona de contacto, en sentido antihorario.
    pub zona: Vec<Punto>,
    /// Tensión máxima y mínima de contacto, kPa (la mínima es 0 si se despega).
    pub q_max: f64,
    pub q_min: f64,
    /// Fracción del área de la base que apoya (1 sin despegue).
    pub fraccion: f64,
    /// Excentricidades de la resultante, m.
    pub ex: f64,
    pub ey: f64,
    /// Pasos de Newton (0 con la base entera apoyada).
    pub iteraciones: usize,
}

impl Contacto {
    /// Tensión en el punto `(x, y)`, kPa (0 donde se despega).
    pub fn q(&self, x: f64, y: f64) -> f64 {
        (self.plano[0] + self.plano[1] * x + self.plano[2] * y).max(0.0)
    }

    /// `(∫q, ∫x q, ∫y q)` sobre la parte del polígono convexo `region` que apoya.
    pub fn integrales(&self, region: &[Punto]) -> [f64; 3] {
        Momentos::de(&recortar(region, &self.plano)).lineal(&self.plano)
    }
}

/// Solución de `h p = t` por la regla de Cramer (`h` simétrica definida positiva
/// cuando la zona de contacto tiene área).
fn resolver3(h: &[[f64; 3]; 3], t: &[f64; 3]) -> Option<[f64; 3]> {
    let det = |m: &[[f64; 3]; 3]| {
        m[0][0] * (m[1][1] * m[2][2] - m[1][2] * m[2][1])
            - m[0][1] * (m[1][0] * m[2][2] - m[1][2] * m[2][0])
            + m[0][2] * (m[1][0] * m[2][1] - m[1][1] * m[2][0])
    };
    let d = det(h);
    if !(d.is_finite() && d > 0.0) {
        return None;
    }
    let mut p = [0.0; 3];
    for (k, pk) in p.iter_mut().enumerate() {
        let mut m = *h;
        for (fila, tf) in m.iter_mut().zip(t) {
            fila[k] = *tf;
        }
        *pk = det(&m) / d;
    }
    Some(p)
}

/// Iteraciones máximas de Newton. Con la resultante dentro de la base converge en
/// pocas (la función es convexa y el paso es el de Newton exacto).
const ITERACIONES_MAX: usize = 200;
/// Tolerancia relativa del desequilibrio: solo el redondeo de la doble precisión.
const TOLERANCIA: f64 = 1e-13;

/// Tensiones de contacto de una base `bx` × `by` (m) centrada en el origen con la
/// carga vertical `n` (kN, compresión positiva) y los momentos estáticos de la
/// carga `sx = ∫x q dA = n ex` y `sy = ∫y q dA = n ey` (kN·m) respecto del centro.
pub fn contacto(bx: f64, by: f64, n: f64, sx: f64, sy: f64) -> Result<Contacto, ErrorSuelo> {
    if !(bx.is_finite() && by.is_finite() && bx > 0.0 && by > 0.0)
        || !(n.is_finite() && sx.is_finite() && sy.is_finite())
    {
        return Err(ErrorSuelo::Datos);
    }
    if n <= 0.0 {
        return Err(ErrorSuelo::SinCompresion { n });
    }
    let (ex, ey) = (sx / n, sy / n);
    if ex.abs() >= bx / 2.0 || ey.abs() >= by / 2.0 {
        return Err(ErrorSuelo::Volcamiento { ex, ey });
    }
    let base = rectangulo(-bx / 2.0, bx / 2.0, -by / 2.0, by / 2.0);
    let area = bx * by;
    let t = [n, sx, sy];
    // Base entera apoyada: flexión compuesta, q = N/A + 12 Sx x/(by bx³) + 12 Sy y/(bx by³).
    let mut p = [
        n / area,
        12.0 * sx / (by * bx.powi(3)),
        12.0 * sy / (bx * by.powi(3)),
    ];
    let minimo = |p: &[f64; 3]| p[0] - p[1].abs() * bx / 2.0 - p[2].abs() * by / 2.0;
    let mut iteraciones = 0;
    if minimo(&p) < 0.0 {
        // Φ(p) = ½ pᵀ H(p) p − p·t, con H la de la zona de contacto de p.
        let phi = |p: &[f64; 3]| {
            let m = Momentos::de(&recortar(&base, p));
            let l = m.lineal(p);
            0.5 * (p[0] * l[0] + p[1] * l[1] + p[2] * l[2])
                - (p[0] * t[0] + p[1] * t[1] + p[2] * t[2])
        };
        let escala = [n, n * bx.max(by), n * bx.max(by)];
        // Desequilibrio relativo, el mayor de las tres ecuaciones.
        let residuo = |r: &[f64; 3]| {
            (0..3)
                .map(|k| (r[k] - t[k]).abs() / escala[k])
                .fold(0.0, f64::max)
        };
        let mut convergio = false;
        while iteraciones < ITERACIONES_MAX {
            let m = Momentos::de(&recortar(&base, &p));
            let r = m.lineal(&p);
            let res0 = residuo(&r);
            if res0 <= TOLERANCIA {
                convergio = true;
                break;
            }
            iteraciones += 1;
            let nuevo = resolver3(&m.hessiano(), &t).ok_or(ErrorSuelo::SinConvergencia)?;
            let phi0 = phi(&p);
            let mut alfa = 1.0;
            let mut prueba = nuevo;
            // Búsqueda lineal: Φ baja siempre a lo largo de la dirección de Newton.
            // Cerca de la solución la baja de Φ queda debajo del redondeo de Φ; ahí
            // se acepta el paso si baja el desequilibrio.
            for _ in 0..60 {
                if phi(&prueba) < phi0
                    || residuo(&Momentos::de(&recortar(&base, &prueba)).lineal(&prueba)) < res0
                {
                    break;
                }
                alfa *= 0.5;
                for k in 0..3 {
                    prueba[k] = p[k] + alfa * (nuevo[k] - p[k]);
                }
            }
            if prueba == p {
                break;
            }
            p = prueba;
        }
        if !convergio {
            return Err(ErrorSuelo::SinConvergencia);
        }
    }
    let zona = recortar(&base, &p);
    let area_contacto = Momentos::de(&zona).a;
    let valores = base.iter().map(|v| p[0] + p[1] * v[0] + p[2] * v[1]);
    let q_max = valores.clone().fold(f64::NEG_INFINITY, f64::max);
    let q_min = valores.fold(f64::INFINITY, f64::min).max(0.0);
    Ok(Contacto {
        plano: p,
        zona,
        q_max,
        q_min,
        fraccion: area_contacto / area,
        ex,
        ey,
        iteraciones,
    })
}

#[cfg(test)]
mod pruebas {
    use super::*;

    fn cerca(a: f64, b: f64, tol: f64) -> bool {
        (a - b).abs() <= tol * b.abs().max(1.0)
    }

    #[test]
    fn momentos_de_un_rectangulo() {
        let m = Momentos::de(&rectangulo(0.0, 2.0, 0.0, 3.0));
        assert!(cerca(m.a, 6.0, 1e-15));
        assert!(cerca(m.sx, 6.0, 1e-15));
        assert!(cerca(m.sy, 9.0, 1e-15));
        assert!(cerca(m.xx, 8.0 * 3.0 / 3.0, 1e-15));
        assert!(cerca(m.yy, 2.0 * 27.0 / 3.0, 1e-15));
        assert!(cerca(m.xy, 4.0 * 9.0 / 4.0, 1e-15));
    }

    #[test]
    fn carga_centrada_y_dentro_del_nucleo() {
        let c = contacto(2.0, 3.0, 600.0, 0.0, 0.0).unwrap();
        assert_eq!(c.iteraciones, 0);
        assert!(cerca(c.q_max, 100.0, 1e-15));
        // Flexión compuesta: q = N/A (1 ± 6 ex/B ± 6 ey/L).
        let (ex, ey) = (0.1, 0.2);
        let c = contacto(2.0, 3.0, 600.0, 600.0 * ex, 600.0 * ey).unwrap();
        assert!(cerca(
            c.q_max,
            100.0 * (1.0 + 6.0 * ex / 2.0 + 6.0 * ey / 3.0),
            1e-14
        ));
        assert!(cerca(
            c.q_min,
            100.0 * (1.0 - 6.0 * ex / 2.0 - 6.0 * ey / 3.0),
            1e-14
        ));
        assert_eq!(c.fraccion, 1.0);
    }

    #[test]
    fn despegue_en_una_direccion() {
        // e > L/6: triángulo de largo 3 (L/2 − e) y q_max = 2N / (3 B (L/2 − e)).
        let (b, l, n, e) = (2.0, 3.0, 600.0, 0.8);
        let c = contacto(l, b, n, n * e, 0.0).unwrap();
        let u = l / 2.0 - e;
        assert!(
            cerca(c.q_max, 2.0 * n / (3.0 * b * u), 1e-12),
            "{}",
            c.q_max
        );
        assert!(cerca(c.fraccion, 3.0 * u / l, 1e-12));
        assert_eq!(c.q_min, 0.0);
    }

    #[test]
    fn despegue_biaxial_con_zona_triangular() {
        // Pirámide de tensiones con vértice en una esquina e intersecciones a y b:
        // volumen q0 a b / 6 y resultante a (a/4, b/4) de la esquina.
        let (bx, by, n) = (2.0, 2.0, 500.0);
        let (u, v) = (0.3, 0.2);
        let c = contacto(bx, by, n, n * (bx / 2.0 - u), n * (by / 2.0 - v)).unwrap();
        assert!(c.iteraciones > 0);
        assert!(
            cerca(c.q_max, 3.0 * n / (8.0 * u * v), 1e-12),
            "{}",
            c.q_max
        );
        assert!(cerca(
            c.fraccion,
            (4.0 * u) * (4.0 * v) / 2.0 / (bx * by),
            1e-12
        ));
    }

    #[test]
    fn equilibrio_en_despegue_general() {
        let (bx, by, n) = (2.5, 1.8, 900.0);
        for &(ex, ey) in &[(0.5, 0.2), (-0.7, 0.35), (0.2, -0.6), (1.0, 0.7)] {
            let c = contacto(bx, by, n, n * ex, n * ey).unwrap();
            let i = c.integrales(&rectangulo(-bx / 2.0, bx / 2.0, -by / 2.0, by / 2.0));
            assert!(cerca(i[0], n, 1e-12));
            assert!(cerca(i[1], n * ex, 1e-12));
            assert!(cerca(i[2], n * ey, 1e-12));
        }
    }

    #[test]
    fn errores() {
        assert_eq!(
            contacto(2.0, 2.0, -1.0, 0.0, 0.0),
            Err(ErrorSuelo::SinCompresion { n: -1.0 })
        );
        assert!(matches!(
            contacto(2.0, 2.0, 100.0, 100.0, 0.0),
            Err(ErrorSuelo::Volcamiento { .. })
        ));
        assert_eq!(contacto(0.0, 2.0, 1.0, 0.0, 0.0), Err(ErrorSuelo::Datos));
    }
}
