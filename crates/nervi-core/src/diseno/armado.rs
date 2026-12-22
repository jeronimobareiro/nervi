// SPDX-License-Identifier: GPL-3.0-or-later
//! Armado de vigas dado barra por barra: capacidad a lo largo de la viga,
//! verificaciones contra la envolvente y búsqueda del armado de menos acero
//! (Idea 12, editor de armados).
//!
//! El diseño automático ([`super::viga_continua`]) elige una disposición por
//! sección de diseño. Acá el armado lo da quien diseña: cada barra con su cara
//! (inferior o superior), cantidad, diámetro, de dónde a dónde va sobre el eje de
//! la viga y en qué capa, y los estribos por zonas. Con eso se calcula, en cada
//! estación de la envolvente:
//!
//! - **Flexión** positiva y negativa por compatibilidad de deformaciones con
//!   todas las capas de barras, traccionadas y comprimidas (ACI 318-19 §22.2:
//!   secciones planas, `εcu`, bloque rectangular, acero elastoplástico y el
//!   hormigón desplazado por las barras comprimidas), con `φ` según `εt`
//!   (§21.2.2). Es la generalización a varias capas de [`super::viga::resistencia`].
//! - **Anclaje de las barras** (§25.4, §9.7.1.1): aparte de la flexión con todas
//!   las barras que pasan por la sección, se verifica la sección contando de cada
//!   barra solo la parte de su área que alcanza a desarrollar desde su extremo más
//!   cercano, `min(1, distancia / largo de anclaje)`, con el largo de anclaje recto
//!   o con gancho que da quien llama (en Python, `nervi.design.aci318.detalle`). Es
//!   la capacidad que se dibuja: el escalón de cada barra es una rampa en su anclaje.
//! - **Cortante** con los estribos de la zona (§22.5.1.1, §22.5.5.1, §22.5.8.5.3,
//!   tope de la sección §22.5.1.2), estribos mínimos (§9.6.3.1, §9.6.3.4) y
//!   separación máxima (§9.7.6.2.2). Con `seccion_critica_a_d`, entre la cara de
//!   un apoyo y la sección a `d` vale el cortante de esa sección (§9.4.3.2), como
//!   en el diseño automático.
//! - **Corte de barras** (§9.7.3.3): la flexión se verifica con la envolvente
//!   desplazada `max(d, 12 db)` a cada lado, así cada barra sigue esa distancia
//!   más allá de donde deja de hacer falta.
//! - `εt` mínimo de vigas (§9.3.3.1), armadura mínima (§9.6.1.2 y §9.6.1.3),
//!   separación libre en cada capa (§25.2.1) y separación máxima de las barras
//!   traccionadas para el control de fisuración (§24.3.2).
//!
//! Unidades: abscisas y largos de anclaje en m, secciones y diámetros en mm, MPa,
//! momentos en kN·m y cortantes en kN.
//!
//! **Experimental**: falta la revisión de un ingeniero estructural.

use std::f64::consts::PI;

use super::norma::NormaHormigon;
use super::viga::SeccionViga;

/// Densidad del acero de armar, kg/m³.
pub const DENSIDAD_ACERO: f64 = 7850.0;

/// Cara de la viga en que va una barra.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Cara {
    Inferior,
    Superior,
}

/// Cómo termina una barra en cada extremo.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Extremo {
    Recto,
    Gancho,
}

/// Una barra (o un grupo de barras iguales) del armado.
#[derive(Clone, Copy, Debug, PartialEq)]
pub struct BarraArmado {
    pub cara: Cara,
    pub cantidad: u32,
    /// Diámetro, mm.
    pub diametro: f64,
    /// De dónde a dónde va sobre el eje de la viga, m.
    pub desde: f64,
    pub hasta: f64,
    /// Capa: 1 la más cercana a la cara, 2 la siguiente.
    pub capa: u32,
    pub extremo_i: Extremo,
    pub extremo_j: Extremo,
    /// Cantidad mínima que admite la búsqueda de [`optimizar`] (por ejemplo 2 en las
    /// barras de esquina que sostienen los estribos).
    pub cantidad_minima: u32,
    /// Si [`optimizar`] puede acortar la barra por su extremo `i` y por su extremo `j`
    /// (no, por ejemplo, en las positivas que entran al apoyo ni en un gancho).
    pub acortable: [bool; 2],
}

/// Estribos de una zona de la viga.
#[derive(Clone, Copy, Debug, PartialEq)]
pub struct ZonaEstribos {
    /// De dónde a dónde, m.
    pub desde: f64,
    pub hasta: f64,
    /// Diámetro (mm), ramas y separación (mm).
    pub diametro: f64,
    pub ramas: u32,
    pub s: f64,
}

/// Largos de anclaje de un diámetro, m: recto de una barra inferior, recto de una
/// superior (con el factor de barra superior) y con gancho.
#[derive(Clone, Copy, Debug, PartialEq)]
pub struct Anclaje {
    pub diametro: f64,
    pub recto_inferior: f64,
    pub recto_superior: f64,
    pub gancho: f64,
}

/// Lo común a todo el armado de una viga.
#[derive(Clone, Debug)]
pub struct DatosViga<'a, N: NormaHormigon> {
    pub seccion: SeccionViga,
    pub fc: f64,
    pub fy: f64,
    pub fyt: f64,
    pub lam: f64,
    pub norma: N,
    /// `εt` mínimo de las secciones con momento (§9.3.3.1).
    pub eps_t_min: f64,
    /// Largos de anclaje por diámetro.
    pub anclajes: &'a [Anclaje],
    /// Caras de los apoyos con columna o muro: abscisa (m) y hacia qué lado está el
    /// tramo (`true`: hacia `+x`).
    pub caras: &'a [(f64, bool)],
    pub seccion_critica_a_d: bool,
}

/// Envolvente de la viga en sus estaciones, ordenadas por abscisa: `s` (m sobre el
/// eje), `Mz` (kN·m, positivo tracciona abajo) y `Vy` (kN).
#[derive(Clone, Copy, Debug)]
pub struct EnvolventeViga<'a> {
    pub s: &'a [f64],
    pub mz_max: &'a [f64],
    pub mz_min: &'a [f64],
    pub vy_max: &'a [f64],
    pub vy_min: &'a [f64],
}

/// Por qué no se puede calcular un armado.
#[derive(Clone, Debug, PartialEq)]
pub enum ErrorArmado {
    /// Un dato fuera de rango, con su descripción.
    Dato(String),
    /// Falta el largo de anclaje de un diámetro, mm.
    SinAnclaje(f64),
}

impl std::fmt::Display for ErrorArmado {
    fn fmt(&self, f: &mut std::fmt::Formatter<'_>) -> std::fmt::Result {
        match self {
            ErrorArmado::Dato(t) => write!(f, "{t}"),
            ErrorArmado::SinAnclaje(d) => write!(f, "falta el largo de anclaje del Ø{d}"),
        }
    }
}

/// Resistencia a flexión de una sección con varias capas de barras.
#[derive(Clone, Copy, Debug, PartialEq, Default)]
pub struct FlexionCapas {
    /// Momento nominal y de diseño, kN·m, y `φ`.
    pub mn: f64,
    pub phi: f64,
    pub phi_mn: f64,
    /// Profundidad del eje neutro, mm, y deformación de la capa más traccionada.
    pub c: f64,
    pub eps_t: f64,
    /// Área (mm²) y altura útil al baricentro (mm) de las barras de la cara
    /// traccionada; `dt` es la de la capa extrema.
    pub area: f64,
    pub d: f64,
    pub dt: f64,
}

/// Lo que da el armado en una estación.
#[derive(Clone, Copy, Debug, PartialEq, Default)]
pub struct Estacion {
    /// Momento positivo (tracciona abajo) y negativo, contando de cada barra la
    /// parte que alcanza a desarrollar (la capacidad que se dibuja).
    pub positivo: FlexionCapas,
    pub negativo: FlexionCapas,
    /// `Av/s` de los estribos (mm²/mm), `φVn` (kN) y el tope de la sección
    /// `φ(Vc + 0.66 √f'c bw d)` (kN).
    pub av_s: f64,
    pub phi_vn: f64,
    pub vu_max_seccion: f64,
    /// Altura útil para cortante, mm.
    pub d_cortante: f64,
}

/// Una verificación: la relación solicitación/resistencia más alta y dónde.
#[derive(Clone, Copy, Debug, PartialEq)]
pub struct Control {
    pub relacion: f64,
    pub estacion: usize,
    pub solicitacion: f64,
    pub resistencia: f64,
}

/// Las verificaciones del armado. `None`: no aplica (sin solicitación de ese tipo).
#[derive(Clone, Debug, PartialEq, Default)]
pub struct Verificaciones {
    /// `Mu ≤ φMn` positivo y negativo, kN·m.
    pub flexion_positiva: Option<Control>,
    pub flexion_negativa: Option<Control>,
    /// `εt ≥ εt,min` (solicitación: el mínimo; resistencia: `εt`).
    pub eps_t_positiva: Option<Control>,
    pub eps_t_negativa: Option<Control>,
    /// Armadura mínima, mm²: `As,min ≤ As` o `4/3 As,req ≤ As` (§9.6.1.3).
    pub minima_positiva: Option<Control>,
    pub minima_negativa: Option<Control>,
    /// `Vu ≤ φVn` y `Vu ≤ φ(Vc + Vs,tope)`, kN.
    pub cortante: Option<Control>,
    pub seccion_cortante: Option<Control>,
    /// Estribos: `Av/s,min ≤ Av/s` (mm²/mm) y `s ≤ s,max` (mm).
    pub estribos_minimos: Option<Control>,
    pub separacion_estribos: Option<Control>,
    /// Ancho que necesita la capa más cargada contra el de la viga, mm.
    pub separacion_libre: Option<Control>,
    /// Separación entre barras traccionadas contra la máxima de §24.3.2, mm.
    pub fisuracion: Option<Control>,
    /// `Mu ≤ φMn` contando de cada barra solo lo que alcanza a desarrollar desde sus
    /// extremos (§25.4, §9.7.1.1), kN·m.
    pub anclaje: Option<Control>,
}

impl Verificaciones {
    fn todas(&self) -> [&Option<Control>; 13] {
        [
            &self.flexion_positiva,
            &self.flexion_negativa,
            &self.eps_t_positiva,
            &self.eps_t_negativa,
            &self.minima_positiva,
            &self.minima_negativa,
            &self.cortante,
            &self.seccion_cortante,
            &self.estribos_minimos,
            &self.separacion_estribos,
            &self.separacion_libre,
            &self.fisuracion,
            &self.anclaje,
        ]
    }

    /// Si todas cumplen (relación ≤ 1, con la tolerancia de `Verificacion.cumple`).
    pub fn cumple(&self) -> bool {
        self.todas()
            .iter()
            .all(|c| c.map_or(true, |c| c.relacion <= 1.0 + 1e-9))
    }

    /// La mayor relación (0 si no hay ninguna).
    pub fn relacion(&self) -> f64 {
        self.todas()
            .iter()
            .filter_map(|c| c.map(|c| c.relacion))
            .fold(0.0, f64::max)
    }
}

/// Resultado de [`verificar`].
#[derive(Clone, Debug, PartialEq)]
pub struct ResultadoArmado {
    pub estaciones: Vec<Estacion>,
    pub verificaciones: Verificaciones,
    /// Peso del acero, kg: barras longitudinales y estribos.
    pub peso_barras: f64,
    pub peso_estribos: f64,
}

fn area_barra(d: f64) -> f64 {
    PI * d * d / 4.0
}

fn anclaje(tabla: &[Anclaje], d: f64) -> Result<&Anclaje, ErrorArmado> {
    tabla
        .iter()
        .find(|a| (a.diametro - d).abs() < 1e-9)
        .ok_or(ErrorArmado::SinAnclaje(d))
}

/// Largo necesario para desarrollar la barra desde cada extremo, m.
fn largos_anclaje(b: &BarraArmado, tabla: &[Anclaje]) -> Result<(f64, f64), ErrorArmado> {
    let a = anclaje(tabla, b.diametro)?;
    let recto = match b.cara {
        Cara::Inferior => a.recto_inferior,
        Cara::Superior => a.recto_superior,
    };
    let largo = |e: Extremo| match e {
        Extremo::Recto => recto,
        Extremo::Gancho => a.gancho,
    };
    Ok((largo(b.extremo_i), largo(b.extremo_j)))
}

/// Parte del área de la barra que cuenta en `x` (0 fuera de la barra).
fn desarrollo(b: &BarraArmado, la: (f64, f64), x: f64) -> f64 {
    if x < b.desde - 1e-9 || x > b.hasta + 1e-9 {
        return 0.0;
    }
    let lado = |dist: f64, l: f64| if l > 0.0 { (dist / l).max(0.0) } else { 1.0 };
    lado(x - b.desde, la.0)
        .min(lado(b.hasta - x, la.1))
        .min(1.0)
}

/// Una capa de barras en una sección: área que cuenta (mm²), distancia de su
/// baricentro a la cara (mm), cantidad de barras, suma de diámetros y el mayor.
#[derive(Clone, Copy, Debug, Default)]
struct Capa {
    area: f64,
    momento: f64,
    y_min: f64,
    n: u32,
    suma_db: f64,
    dmax: f64,
}

/// Las dos capas de una cara en `x`. Cada barra a `y_capa + db/2` de la cara, con
/// la segunda capa sobre la primera a la separación de la norma (§25.2.2), como
/// [`super::viga`].
fn capas_en<N: NormaHormigon>(
    d: &DatosViga<'_, N>,
    barras: &[BarraArmado],
    largos: &[(f64, f64)],
    cara: Cara,
    x: f64,
    con_desarrollo: bool,
) -> [Capa; 2] {
    let s = &d.seccion;
    let mut capas = [Capa {
        y_min: f64::INFINITY,
        ..Capa::default()
    }; 2];
    // Diámetro mayor de la primera capa (para ubicar la segunda).
    let mut dmax1 = 0.0_f64;
    for b in barras {
        if b.cara == cara && b.capa <= 1 && b.desde - 1e-9 <= x && x <= b.hasta + 1e-9 {
            dmax1 = dmax1.max(b.diametro);
        }
    }
    let base1 = s.recubrimiento + s.d_estribo;
    let base2 = if dmax1 > 0.0 {
        base1 + dmax1 + d.norma.separacion_entre_capas()
    } else {
        base1
    };
    for (b, la) in barras.iter().zip(largos) {
        if b.cara != cara {
            continue;
        }
        let f = if con_desarrollo {
            desarrollo(b, *la, x)
        } else if b.desde - 1e-9 <= x && x <= b.hasta + 1e-9 {
            1.0
        } else {
            0.0
        };
        if f <= 0.0 {
            continue;
        }
        let (k, base) = if b.capa <= 1 { (0, base1) } else { (1, base2) };
        let y = base + b.diametro / 2.0;
        let n = f64::from(b.cantidad);
        let a = n * area_barra(b.diametro) * f;
        let c = &mut capas[k];
        c.area += a;
        c.momento += a * y;
        c.y_min = c.y_min.min(y);
        c.n += b.cantidad;
        c.suma_db += n * b.diametro;
        c.dmax = c.dmax.max(b.diametro);
    }
    capas
}

/// Resistencia a flexión con las barras de la cara traccionada `tr` y de la
/// comprimida `co` (distancias a sus caras), por bisección sobre el eje neutro.
fn flexion_capas<N: NormaHormigon>(
    d: &DatosViga<'_, N>,
    tr: &[Capa; 2],
    co: &[Capa; 2],
) -> FlexionCapas {
    let s = &d.seccion;
    let h = s.h;
    // Capas como (área, profundidad desde la fibra comprimida).
    let mut capas: Vec<(f64, f64)> = Vec::with_capacity(4);
    let (mut area_t, mut mom_t, mut y_ext) = (0.0, 0.0, f64::INFINITY);
    for c in tr.iter().filter(|c| c.area > 0.0) {
        let y = c.momento / c.area;
        capas.push((c.area, h - y));
        area_t += c.area;
        mom_t += c.momento;
        y_ext = y_ext.min(c.y_min);
    }
    if area_t <= 0.0 {
        return FlexionCapas {
            phi: d.norma.phi_flexion(d.fy, f64::INFINITY),
            eps_t: f64::INFINITY,
            ..FlexionCapas::default()
        };
    }
    for c in co.iter().filter(|c| c.area > 0.0) {
        capas.push((c.area, c.momento / c.area));
    }
    let dd = h - mom_t / area_t;
    let dt = h - y_ext;
    let (fc, fy, b1) = (d.fc, d.fy, d.norma.beta1(d.fc));
    let (es, eps_cu, alfa1) = (d.norma.es(), d.norma.eps_cu(), d.norma.alfa1(fc));
    let tension = |eps: f64| (es * eps).min(fy).max(-fy); // §20.2.2.1
                                                          // Fuerza neta de compresión menos tracción con el eje neutro en `c`.
    let neta = |c: f64| {
        let a = b1 * c;
        let mut f = alfa1 * fc * s.b * a; // §22.2.2.4.1
        for &(ai, di) in &capas {
            f -= ai * tension(eps_cu * (di - c) / c);
            if di < a {
                f -= ai * alfa1 * fc; // hormigón desplazado por la barra
            }
        }
        f
    };
    let (mut lo, mut hi) = (1e-9 * dd, dd);
    let mut vueltas = 0;
    while neta(hi) < 0.0 && vueltas < 64 {
        hi *= 2.0;
        vueltas += 1;
    }
    for _ in 0..200 {
        let mid = 0.5 * (lo + hi);
        if neta(mid) < 0.0 {
            lo = mid;
        } else {
            hi = mid;
        }
        if hi - lo < 1e-10 * dd {
            break;
        }
    }
    let c = 0.5 * (lo + hi);
    let a = b1 * c;
    let cc = alfa1 * fc * s.b * a;
    // Momentos respecto de la fibra comprimida.
    let mut mn = -cc * a / 2.0;
    for &(ai, di) in &capas {
        mn += ai * tension(eps_cu * (di - c) / c) * di;
        if di < a {
            mn += ai * alfa1 * fc * di;
        }
    }
    let mn = mn / 1e6;
    let eps_t = eps_cu * (dt - c) / c;
    let phi = d.norma.phi_flexion(fy, eps_t);
    FlexionCapas {
        mn,
        phi,
        phi_mn: phi * mn,
        c,
        eps_t,
        area: area_t,
        d: dd,
        dt,
    }
}

/// Estribos de la zona que contiene `x` (`None` si no hay).
fn zona_en(estribos: &[ZonaEstribos], x: f64) -> Option<&ZonaEstribos> {
    estribos
        .iter()
        .find(|z| z.desde - 1e-9 <= x && x <= z.hasta + 1e-9)
}

/// Valor lineal de `y` en `xc` sobre las estaciones `s` (ordenadas); fuera, el
/// del extremo. En un salto vale el de la estación de la derecha.
fn interpolar(s: &[f64], y: &[f64], xc: f64) -> f64 {
    let k = s.partition_point(|&v| v < xc);
    if k == 0 {
        return y[0];
    }
    if k >= s.len() {
        return y[s.len() - 1];
    }
    let (x0, x1) = (s[k - 1], s[k]);
    if x1 <= x0 || xc >= x1 {
        return y[k];
    }
    y[k - 1] + (y[k] - y[k - 1]) * (xc - x0) / (x1 - x0)
}

fn validar<N: NormaHormigon>(
    d: &DatosViga<'_, N>,
    barras: &[BarraArmado],
    estribos: &[ZonaEstribos],
    env: &EnvolventeViga<'_>,
) -> Result<Vec<(f64, f64)>, ErrorArmado> {
    let err = |t: &str| Err(ErrorArmado::Dato(t.to_string()));
    let s = &d.seccion;
    if [s.b, s.h, d.fc, d.fy, d.fyt, d.lam]
        .iter()
        .any(|v| v.is_nan() || *v <= 0.0)
    {
        return err("b, h, f'c, fy, fyt y λ tienen que ser positivos");
    }
    let n = env.s.len();
    if n == 0
        || [env.mz_max, env.mz_min, env.vy_max, env.vy_min]
            .iter()
            .any(|a| a.len() != n)
    {
        return err("la envolvente tiene que tener estaciones y arreglos del mismo largo");
    }
    if env.s.windows(2).any(|w| w[1] < w[0]) {
        return err("las estaciones tienen que estar ordenadas por abscisa");
    }
    for b in barras {
        if b.cantidad == 0 || b.diametro.is_nan() || b.diametro <= 0.0 {
            return err("cada barra tiene que tener cantidad y diámetro positivos");
        }
        if b.desde.is_nan() || b.hasta.is_nan() || b.hasta <= b.desde {
            return err("cada barra tiene que terminar después de donde empieza");
        }
        if b.capa == 0 || b.capa > 2 {
            return err("la capa de una barra es 1 o 2");
        }
    }
    for z in estribos {
        if z.hasta.is_nan() || z.desde.is_nan() || z.hasta <= z.desde {
            return err("cada zona de estribos tiene que terminar después de donde empieza");
        }
        if z.ramas == 0 || z.s.is_nan() || z.s <= 0.0 || z.diametro.is_nan() || z.diametro <= 0.0 {
            return err("los estribos tienen que tener diámetro, ramas y separación positivos");
        }
    }
    barras
        .iter()
        .map(|b| largos_anclaje(b, d.anclajes))
        .collect()
}

/// Peso del armado, kg: barras (con `extra` m por barra para ganchos) y estribos.
fn pesos(
    seccion: &SeccionViga,
    barras: &[BarraArmado],
    extra: &[f64],
    estribos: &[ZonaEstribos],
) -> (f64, f64) {
    let kg = |area_mm2: f64, largo_m: f64| area_mm2 * 1e-6 * largo_m * DENSIDAD_ACERO;
    let p_barras = barras
        .iter()
        .enumerate()
        .map(|(k, b)| {
            let largo = b.hasta - b.desde + extra.get(k).copied().unwrap_or(0.0);
            f64::from(b.cantidad) * kg(area_barra(b.diametro), largo)
        })
        .sum();
    let p_estribos = estribos
        .iter()
        .map(|z| {
            let n = ((z.hasta - z.desde) * 1000.0 / z.s + 1e-9).floor() + 1.0;
            n * kg(area_barra(z.diametro), largo_estribo(seccion, z) / 1000.0)
        })
        .sum();
    (p_barras, p_estribos)
}

/// Largo de un estribo cerrado, mm: el rectángulo por el eje de la barra, con una
/// rama interior por cada rama de más de dos, y dos ganchos de 135° de
/// `max(6 db, 75 mm)` de extensión (§25.3.2).
pub fn largo_estribo(s: &SeccionViga, z: &ZonaEstribos) -> f64 {
    let ancho = s.b - 2.0 * s.recubrimiento - z.diametro;
    let alto = s.h - 2.0 * s.recubrimiento - z.diametro;
    let interiores = f64::from(z.ramas.saturating_sub(2));
    2.0 * (ancho + alto) + interiores * alto + 2.0 * (6.0 * z.diametro).max(75.0)
}

fn control(rel: f64, k: usize, sol: f64, res: f64, actual: &mut Option<Control>) {
    if actual.map_or(true, |c| rel > c.relacion) {
        *actual = Some(Control {
            relacion: rel,
            estacion: k,
            solicitacion: sol,
            resistencia: res,
        });
    }
}

fn relacion(sol: f64, res: f64) -> f64 {
    if res > 0.0 {
        sol / res
    } else if sol > 0.0 {
        f64::INFINITY
    } else {
        0.0
    }
}

/// Calcula la capacidad del armado en cada estación de `env` y lo verifica.
/// `extra` es el largo de más de cada barra por sus ganchos (m), solo para el peso.
pub fn verificar<N: NormaHormigon>(
    d: &DatosViga<'_, N>,
    barras: &[BarraArmado],
    extra: &[f64],
    estribos: &[ZonaEstribos],
    env: &EnvolventeViga<'_>,
) -> Result<ResultadoArmado, ErrorArmado> {
    let largos = validar(d, barras, estribos, env)?;
    Ok(calcular(d, barras, &largos, extra, estribos, env))
}

fn calcular<N: NormaHormigon>(
    d: &DatosViga<'_, N>,
    barras: &[BarraArmado],
    largos: &[(f64, f64)],
    extra: &[f64],
    estribos: &[ZonaEstribos],
    env: &EnvolventeViga<'_>,
) -> ResultadoArmado {
    let s = &d.seccion;
    let n = &d.norma;
    let pico = env
        .mz_max
        .iter()
        .chain(env.mz_min)
        .map(|v| v.abs())
        .fold(1.0_f64, f64::max);
    let tol_m = 1e-9 * pico;
    let pico_v = env
        .vy_max
        .iter()
        .chain(env.vy_min)
        .map(|v| v.abs())
        .fold(1.0_f64, f64::max);
    let tol_v = 1e-9 * pico_v;
    let phi_v = n.phi_cortante();
    let rf = n.raiz_fc_cortante(d.fc);
    let d_sin = s.h - s.recubrimiento - s.d_estribo - 8.0;
    let v_abs: Vec<f64> = env
        .vy_max
        .iter()
        .zip(env.vy_min)
        .map(|(a, b)| a.abs().max(b.abs()))
        .collect();
    let mut v = Verificaciones::default();
    let mut estaciones = Vec::with_capacity(env.s.len());
    // En cada estación, la sección con todas las barras que pasan (flexión, εt,
    // armadura mínima, separaciones y cortante) y con la parte que alcanza a
    // desarrollar cada una (anclaje y diagrama de capacidad).
    type Secciones = (
        FlexionCapas,
        FlexionCapas,
        [Capa; 2],
        [Capa; 2],
        FlexionCapas,
        FlexionCapas,
    );
    let secciones: Vec<Secciones> = env
        .s
        .iter()
        .map(|&x| {
            let inf = capas_en(d, barras, largos, Cara::Inferior, x, false);
            let sup = capas_en(d, barras, largos, Cara::Superior, x, false);
            let inf_d = capas_en(d, barras, largos, Cara::Inferior, x, true);
            let sup_d = capas_en(d, barras, largos, Cara::Superior, x, true);
            (
                flexion_capas(d, &inf, &sup),
                flexion_capas(d, &sup, &inf),
                inf,
                sup,
                flexion_capas(d, &inf_d, &sup_d),
                flexion_capas(d, &sup_d, &inf_d),
            )
        })
        .collect();
    // §9.7.3.3: cada barra sigue `max(d, 12 db)` más allá de donde deja de hacer
    // falta. Se verifica con la envolvente desplazada esa distancia a cada lado: el
    // momento de diseño en `x` es el mayor entre `x - a` y `x + a`.
    let db_max = barras.iter().map(|b| b.diametro).fold(0.0, f64::max);
    let decalaje = |r: &FlexionCapas| {
        let dd = if r.area > 0.0 { r.d } else { d_sin };
        dd.max(12.0 * db_max) / 1000.0
    };
    let desplazada = |m: &[f64], k: usize, a: f64| {
        let x = env.s[k];
        let i = env.s.partition_point(|&t| t < x - a - 1e-12);
        let j = env.s.partition_point(|&t| t <= x + a + 1e-12);
        m[i..j].iter().copied().fold(m[k], f64::max)
    };
    let mz_neg: Vec<f64> = env.mz_min.iter().map(|m| -m).collect();
    for (k, &x) in env.s.iter().enumerate() {
        let (pos, neg, inf, sup, pos_d, neg_d) = secciones[k];
        let (inf, sup) = (&inf, &sup);
        // Flexión, εt y armadura mínima en cada sentido con momento.
        let mu_pos = desplazada(env.mz_max, k, decalaje(&pos));
        let mu_neg = desplazada(&mz_neg, k, decalaje(&neg));
        // Anclaje (§25.4, §9.7.1.1, §9.7.3.4): la sección con lo que cada barra
        // desarrolla, contra el momento de la estación sin desplazar (la
        // prolongación más allá del corte ya la cuenta la flexión con la
        // envolvente desplazada).
        for (mu, r) in [(env.mz_max[k], &pos_d), (mz_neg[k], &neg_d)] {
            if mu > tol_m {
                control(relacion(mu, r.phi_mn), k, mu, r.phi_mn, &mut v.anclaje);
            }
        }
        for (mu, r, tr, co, fl, et, mi) in [
            (
                mu_pos,
                &pos,
                &inf,
                &sup,
                &mut v.flexion_positiva,
                &mut v.eps_t_positiva,
                &mut v.minima_positiva,
            ),
            (
                mu_neg,
                &neg,
                &sup,
                &inf,
                &mut v.flexion_negativa,
                &mut v.eps_t_negativa,
                &mut v.minima_negativa,
            ),
        ] {
            if mu <= tol_m {
                continue;
            }
            control(relacion(mu, r.phi_mn), k, mu, r.phi_mn, fl);
            if r.area > 0.0 {
                control(relacion(d.eps_t_min, r.eps_t), k, d.eps_t_min, r.eps_t, et);
                // §9.6.1.2, o §9.6.1.3: alcanza con 3/4 del área (As ≥ 4/3 As,req).
                let as_min = n.armadura_minima_viga(d.fc, d.fy, s.b, r.d);
                let rel = if r.area >= as_min {
                    as_min / r.area
                } else {
                    let tr75 = escalar(tr, 0.75);
                    let r75 = flexion_capas(d, &tr75, co);
                    (as_min / r.area).min(relacion(mu, r75.phi_mn))
                };
                control(rel, k, as_min, r.area, mi);
            } else {
                control(f64::INFINITY, k, d.eps_t_min, 0.0, et);
            }
        }
        // Separación libre y fisuración de cada capa de cada cara con barras.
        for (capas, traccionada) in [(inf, env.mz_max[k] > tol_m), (sup, -env.mz_min[k] > tol_m)] {
            for c in capas.iter().filter(|c| c.n > 0) {
                let sep = n.separacion_libre_minima(c.dmax, s.d_agregado);
                let nec = 2.0 * (s.recubrimiento + s.d_estribo)
                    + c.suma_db
                    + (f64::from(c.n) - 1.0) * sep;
                control(nec / s.b, k, nec, s.b, &mut v.separacion_libre);
            }
            let c = &capas[0];
            if traccionada && c.n > 1 {
                // §24.3.2 con fs = 2/3 fy y cc al estribo.
                let fs = 2.0 / 3.0 * d.fy;
                let cc = s.recubrimiento + s.d_estribo;
                let s_max = (380.0 * 280.0 / fs - 2.5 * cc).min(300.0 * 280.0 / fs);
                let s_bar = (s.b - 2.0 * cc - c.dmax) / (f64::from(c.n) - 1.0);
                control(relacion(s_bar, s_max), k, s_bar, s_max, &mut v.fisuracion);
            }
        }
        // Cortante.
        let dv = match (pos.area > 0.0, neg.area > 0.0) {
            (true, true) => pos.d.min(neg.d),
            (true, false) => pos.d,
            (false, true) => neg.d,
            _ => d_sin,
        };
        let zona = zona_en(estribos, x);
        let av_s = zona.map_or(0.0, |z| f64::from(z.ramas) * area_barra(z.diametro) / z.s);
        let fyt = d.fyt.min(n.fyt_max_cortante()); // §20.2.2.4
        let av_s_min = n.av_s_minima(rf, s.b, fyt);
        let vc = if av_s > 0.0 && av_s >= av_s_min * (1.0 - 1e-12) {
            n.vc_con_estribos(d.lam, rf, s.b, dv)
        } else {
            let a_min = if pos.area > 0.0 && neg.area > 0.0 {
                pos.area.min(neg.area)
            } else {
                pos.area.max(neg.area)
            };
            n.vc_sin_estribos(d.lam, rf, a_min / (s.b * dv), s.b, dv)
        };
        let tope = n.vs_tope_seccion(rf, s.b, dv);
        let vs = (av_s * fyt * dv).min(tope);
        let phi_vn = phi_v * (vc + vs) / 1e3;
        let vu_max = phi_v * (n.vc_con_estribos(d.lam, rf, s.b, dv) + tope) / 1e3;
        // Cortante de diseño: entre la cara y d, el de la sección a d (§9.4.3.2).
        let mut vu = v_abs[k];
        if d.seccion_critica_a_d {
            for &(xc, hacia_mas) in d.caras {
                let dm = dv / 1000.0;
                let dentro = if hacia_mas {
                    x >= xc - 1e-9 && x < xc + dm
                } else {
                    x <= xc + 1e-9 && x > xc - dm
                };
                if dentro {
                    let xd = if hacia_mas { xc + dm } else { xc - dm };
                    let a = interpolar(env.s, env.vy_max, xd).abs();
                    let b = interpolar(env.s, env.vy_min, xd).abs();
                    vu = a.max(b);
                }
            }
        }
        if vu > tol_v {
            control(relacion(vu, phi_vn), k, vu, phi_vn, &mut v.cortante);
            control(relacion(vu, vu_max), k, vu, vu_max, &mut v.seccion_cortante);
            // §9.6.3.1: estribos mínimos si Vu > φ 0.083 λ √f'c bw d.
            let umbral = phi_v * n.coef_estribos_minimos() * d.lam * rf * s.b * dv / 1e3;
            if vu > umbral {
                control(
                    relacion(av_s_min, av_s),
                    k,
                    av_s_min,
                    av_s,
                    &mut v.estribos_minimos,
                );
            }
            if let Some(z) = zona {
                let vs_req = (vu * 1e3 / phi_v - vc).max(0.0);
                let s_max = n.separacion_maxima_estribos(vs_req.max(av_s * fyt * dv), rf, s.b, dv);
                control(
                    relacion(z.s, s_max),
                    k,
                    z.s,
                    s_max,
                    &mut v.separacion_estribos,
                );
            }
        }
        estaciones.push(Estacion {
            positivo: pos_d,
            negativo: neg_d,
            av_s,
            phi_vn,
            vu_max_seccion: vu_max,
            d_cortante: dv,
        });
    }
    let (peso_barras, peso_estribos) = pesos(s, barras, extra, estribos);
    ResultadoArmado {
        estaciones,
        verificaciones: v,
        peso_barras,
        peso_estribos,
    }
}

fn escalar(capas: &[Capa; 2], f: f64) -> [Capa; 2] {
    let mut c = *capas;
    for k in &mut c {
        k.area *= f;
        k.momento *= f;
    }
    c
}

/// Resultado de [`optimizar`].
#[derive(Clone, Debug, PartialEq)]
pub struct Optimizado {
    pub barras: Vec<BarraArmado>,
    pub resultado: ResultadoArmado,
    /// Peso antes y después, kg.
    pub peso_antes: f64,
    pub peso_despues: f64,
}

/// Busca, partiendo de un armado que cumple, otro que cumpla con menos acero sin
/// mover las barras de lugar: baja cantidades (hasta `cantidad_minima`) y
/// diámetros (a los de `diametros`, ordenados), quedándose en cada paso con el
/// cambio que más peso ahorra, y después acorta cada extremo `acortable` de a
/// `paso` metros (búsqueda binaria sobre la cantidad de pasos). Los estribos no
/// cambian.
/// Si el armado de partida no cumple, lo devuelve como está.
#[allow(clippy::too_many_arguments)]
pub fn optimizar<N: NormaHormigon>(
    d: &DatosViga<'_, N>,
    barras: &[BarraArmado],
    extra: &[f64],
    estribos: &[ZonaEstribos],
    env: &EnvolventeViga<'_>,
    diametros: &[f64],
    paso: f64,
) -> Result<Optimizado, ErrorArmado> {
    use rayon::prelude::*;
    let largos = validar(d, barras, estribos, env)?;
    if paso.is_nan() || paso <= 0.0 {
        return Err(ErrorArmado::Dato(
            "el paso tiene que ser positivo".to_string(),
        ));
    }
    for &db in diametros {
        anclaje(d.anclajes, db)?;
    }
    let inicial = calcular(d, barras, &largos, extra, estribos, env);
    let peso = |r: &ResultadoArmado| r.peso_barras + r.peso_estribos;
    let peso_antes = peso(&inicial);
    let mut actual: Vec<BarraArmado> = barras.to_vec();
    let mut res = inicial;
    if !res.verificaciones.cumple() {
        return Ok(Optimizado {
            barras: actual,
            resultado: res,
            peso_antes,
            peso_despues: peso_antes,
        });
    }
    let evaluar = |bs: &[BarraArmado]| -> Option<ResultadoArmado> {
        let la: Result<Vec<_>, _> = bs.iter().map(|b| largos_anclaje(b, d.anclajes)).collect();
        let r = calcular(d, bs, &la.ok()?, extra, estribos, env);
        r.verificaciones.cumple().then_some(r)
    };
    // 1. Cantidades y diámetros: el cambio que más ahorra, mientras haya.
    loop {
        let mut cambios: Vec<Vec<BarraArmado>> = Vec::new();
        for (k, b) in actual.iter().enumerate() {
            if b.cantidad > b.cantidad_minima.max(1) {
                let mut c = actual.clone();
                c[k].cantidad -= 1;
                cambios.push(c);
            }
            if let Some(&menor) = diametros.iter().rev().find(|&&x| x < b.diametro - 1e-9) {
                let mut c = actual.clone();
                c[k].diametro = menor;
                cambios.push(c);
            }
        }
        let mejor = cambios
            .into_par_iter()
            .filter_map(|c| evaluar(&c).map(|r| (c, r)))
            .min_by(|a, b| peso(&a.1).total_cmp(&peso(&b.1)));
        match mejor {
            Some((c, r)) if peso(&r) < peso(&res) - 1e-9 => {
                actual = c;
                res = r;
            }
            _ => break,
        }
    }
    // 2. Largos: cada extremo, por búsqueda binaria de cuántos pasos se acorta.
    for k in 0..actual.len() {
        for extremo in [false, true] {
            if !actual[k].acortable[usize::from(extremo)] {
                continue;
            }
            let largo = actual[k].hasta - actual[k].desde;
            let max_pasos = crate::numeros::piso_usize(((largo - paso) / paso + 1e-9).max(0.0));
            let probar =
                |m: usize, base: &[BarraArmado]| -> Option<(Vec<BarraArmado>, ResultadoArmado)> {
                    let mut c = base.to_vec();
                    let delta = m as f64 * paso;
                    if extremo {
                        c[k].hasta -= delta;
                    } else {
                        c[k].desde += delta;
                    }
                    evaluar(&c).map(|r| (c, r))
                };
            let (mut lo, mut hi) = (0usize, max_pasos);
            let mut mejor: Option<(Vec<BarraArmado>, ResultadoArmado)> = None;
            while lo < hi {
                let mid = (lo + hi).div_ceil(2);
                match probar(mid, &actual) {
                    Some(par) => {
                        lo = mid;
                        mejor = Some(par);
                    }
                    None => hi = mid - 1,
                }
            }
            if let Some((c, r)) = mejor {
                if lo > 0 {
                    actual = c;
                    res = r;
                }
            }
        }
    }
    let peso_despues = peso(&res);
    Ok(Optimizado {
        barras: actual,
        resultado: res,
        peso_antes,
        peso_despues,
    })
}

#[cfg(test)]
mod pruebas {
    use super::*;
    use crate::diseno::norma::Aci318_19;
    use crate::diseno::viga::{resistencia, MaterialViga};

    const SEC: SeccionViga = SeccionViga {
        b: 250.0,
        h: 500.0,
        recubrimiento: 40.0,
        d_estribo: 10.0,
        d_agregado: 19.0,
    };

    fn anclajes() -> Vec<Anclaje> {
        [10.0, 12.0, 16.0, 20.0]
            .iter()
            .map(|&db| Anclaje {
                diametro: db,
                recto_inferior: 0.047 * db,
                recto_superior: 0.061 * db,
                gancho: 0.02 * db,
            })
            .collect()
    }

    fn datos(anc: &[Anclaje]) -> DatosViga<'_, Aci318_19> {
        DatosViga {
            seccion: SEC,
            fc: 25.0,
            fy: 420.0,
            fyt: 420.0,
            lam: 1.0,
            norma: Aci318_19,
            eps_t_min: 0.004,
            anclajes: anc,
            caras: &[],
            seccion_critica_a_d: false,
        }
    }

    fn barra(cara: Cara, n: u32, db: f64, desde: f64, hasta: f64) -> BarraArmado {
        BarraArmado {
            cara,
            cantidad: n,
            diametro: db,
            desde,
            hasta,
            capa: 1,
            extremo_i: Extremo::Gancho,
            extremo_j: Extremo::Gancho,
            cantidad_minima: 2,
            acortable: [true, true],
        }
    }

    #[test]
    fn una_capa_igual_a_resistencia_simple() {
        // Barras solo abajo, en el medio de la barra: lo mismo que `viga::resistencia`.
        let anc = anclajes();
        let d = datos(&anc);
        let bs = [barra(Cara::Inferior, 3, 16.0, 0.0, 6.0)];
        let s = [3.0];
        let z = [0.0];
        let env = EnvolventeViga {
            s: &s,
            mz_max: &[100.0],
            mz_min: &z,
            vy_max: &z,
            vy_min: &z,
        };
        let r = verificar(&d, &bs, &[0.0], &[], &env).unwrap();
        let e = r.estaciones[0].positivo;
        let dd = 500.0 - 40.0 - 10.0 - 8.0;
        let ref_ = resistencia(
            250.0,
            dd,
            3.0 * area_barra(16.0),
            &MaterialViga::new(25.0, 420.0),
            0.0,
            0.0,
            dd,
        );
        assert!((e.d - dd).abs() < 1e-9);
        assert!((e.mn - ref_.mn).abs() < 1e-8 * ref_.mn);
        assert!((e.c - ref_.c).abs() < 1e-7 * ref_.c);
        assert_eq!(e.phi, ref_.phi);
    }

    #[test]
    fn compresion_igual_a_resistencia_doble() {
        // Con barras arriba: lo mismo que `viga::resistencia` con armadura comprimida.
        let anc = anclajes();
        let d = datos(&anc);
        let bs = [
            barra(Cara::Inferior, 4, 20.0, 0.0, 6.0),
            barra(Cara::Superior, 2, 12.0, 0.0, 6.0),
        ];
        let s = [3.0];
        let z = [0.0];
        let env = EnvolventeViga {
            s: &s,
            mz_max: &[100.0],
            mz_min: &z,
            vy_max: &z,
            vy_min: &z,
        };
        let r = verificar(&d, &bs, &[0.0, 0.0], &[], &env).unwrap();
        let e = r.estaciones[0].positivo;
        let dd = 500.0 - 50.0 - 10.0;
        let ref_ = resistencia(
            250.0,
            dd,
            4.0 * area_barra(20.0),
            &MaterialViga::new(25.0, 420.0),
            2.0 * area_barra(12.0),
            56.0,
            dd,
        );
        assert!(
            (e.mn - ref_.mn).abs() < 1e-8 * ref_.mn,
            "{} {}",
            e.mn,
            ref_.mn
        );
    }

    #[test]
    fn el_anclaje_reduce_la_capacidad_cerca_del_extremo() {
        let anc = anclajes();
        let d = datos(&anc);
        let mut b = barra(Cara::Inferior, 3, 16.0, 0.0, 6.0);
        b.extremo_i = Extremo::Recto;
        let s = [0.0, 0.376, 0.752, 3.0];
        let z = [0.0; 4];
        let env = EnvolventeViga {
            s: &s,
            mz_max: &[1.0; 4],
            mz_min: &z,
            vy_max: &z,
            vy_min: &z,
        };
        let r = verificar(&d, &[b], &[0.0], &[], &env).unwrap();
        let a = |k: usize| r.estaciones[k].positivo.area;
        assert_eq!(a(0), 0.0);
        // A medio anclaje (ld = 0,752 m), la mitad del área.
        assert!((a(1) - 0.5 * a(3)).abs() < 1e-9 * a(3));
        assert!((a(2) - a(3)).abs() < 1e-9 * a(3));
        // La flexión cuenta toda la barra; el anclaje, lo desarrollado: en el
        // extremo recto no hay capacidad anclada.
        let v = &r.verificaciones;
        let flexion = v.flexion_positiva.map_or(f64::NAN, |c| c.relacion);
        assert!(flexion < 1.0);
        let anclaje = v.anclaje.map_or((0, 0.0), |c| (c.estacion, c.relacion));
        assert_eq!(anclaje.0, 0);
        assert!(anclaje.1 > 1.0);
        assert!(!v.cumple());
    }

    #[test]
    fn cortante_con_estribos() {
        let anc = anclajes();
        let d = datos(&anc);
        let bs = [barra(Cara::Inferior, 3, 16.0, 0.0, 6.0)];
        let est = [ZonaEstribos {
            desde: 0.0,
            hasta: 6.0,
            diametro: 8.0,
            ramas: 2,
            s: 150.0,
        }];
        let s = [3.0];
        let z = [0.0];
        let env = EnvolventeViga {
            s: &s,
            mz_max: &z,
            mz_min: &z,
            vy_max: &[100.0],
            vy_min: &z,
        };
        let r = verificar(&d, &bs, &[0.0], &est, &env).unwrap();
        let e = r.estaciones[0];
        let dd = 442.0;
        let av_s = 2.0 * area_barra(8.0) / 150.0;
        let vc = 0.17 * 25.0_f64.sqrt() * 250.0 * dd;
        let esperado = 0.75 * (vc + av_s * 420.0 * dd) / 1e3;
        assert!((e.phi_vn - esperado).abs() < 1e-9 * esperado);
        let c = r.verificaciones.cortante.unwrap();
        assert!((c.relacion - 100.0 / esperado).abs() < 1e-12);
    }

    #[test]
    fn optimizar_baja_el_peso_y_sigue_cumpliendo() {
        let anc = anclajes();
        let d = datos(&anc);
        let bs = [
            barra(Cara::Inferior, 3, 20.0, 0.0, 6.0),
            barra(Cara::Superior, 2, 12.0, 0.0, 6.0),
        ];
        let est = [ZonaEstribos {
            desde: 0.0,
            hasta: 6.0,
            diametro: 8.0,
            ramas: 2,
            s: 150.0,
        }];
        let s: Vec<f64> = (0..=12).map(|k| 0.5 * f64::from(k)).collect();
        let mz: Vec<f64> = s.iter().map(|x| 40.0 * x * (6.0 - x) / 9.0).collect();
        let z = vec![0.0; s.len()];
        let env = EnvolventeViga {
            s: &s,
            mz_max: &mz,
            mz_min: &z,
            vy_max: &z,
            vy_min: &z,
        };
        let o = optimizar(
            &d,
            &bs,
            &[0.0, 0.0],
            &est,
            &env,
            &[10.0, 12.0, 16.0, 20.0],
            0.05,
        )
        .unwrap();
        assert!(o.peso_despues < o.peso_antes);
        assert!(o.resultado.verificaciones.cumple());
        assert!(o.barras.iter().all(|b| b.cantidad >= 2));
    }
}
