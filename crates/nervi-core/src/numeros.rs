// SPDX-License-Identifier: GPL-3.0-or-later
//! Conversiones numéricas explícitas entre coma flotante y enteros.
//!
//! Regla del proyecto (CONTRIBUTING.md §Rust y Python seguros): no se usan
//! conversiones con `as` que puedan truncar, perder el signo o dar la vuelta en
//! silencio. De coma flotante a entero no hay `TryFrom` en la biblioteca estándar,
//! así que esas conversiones pasan por estos ayudantes, que dejan escrito y probado
//! qué hacen en los extremos. Su resultado es exactamente el de `x.floor() as T`
//! (desde Rust 1.45 el `as` de flotante a entero satura en los límites del tipo y
//! lleva `NaN` a 0), así que reemplazarlos no cambia ningún resultado.
//!
//! De entero a entero se usa `T::try_from(x)` y se propaga el error.

/// `⌊x⌋` como `i64`, para la celda de una grilla de búsqueda o una clave de
/// memoria. Satura en `i64::MIN` e `i64::MAX` y lleva `NaN` a 0: un valor fuera
/// de rango solo junta celdas, no se pierde ni cambia de signo.
#[allow(clippy::cast_possible_truncation)] // saturación documentada arriba
pub fn piso_i64(x: f64) -> i64 {
    x.floor() as i64
}

/// `⌊x⌋` como `usize`, para el índice o la cantidad de celdas de una grilla.
/// Lleva los negativos y `NaN` a 0 y satura en `usize::MAX`.
#[allow(clippy::cast_possible_truncation, clippy::cast_sign_loss)] // ídem
pub fn piso_usize(x: f64) -> usize {
    x.floor() as usize
}

#[cfg(test)]
mod pruebas {
    use super::*;

    #[test]
    fn piso_i64_en_rango_y_en_los_extremos() {
        assert_eq!(piso_i64(2.7), 2);
        assert_eq!(piso_i64(-2.2), -3);
        assert_eq!(piso_i64(-0.0), 0);
        assert_eq!(piso_i64(f64::NAN), 0);
        assert_eq!(piso_i64(1e300), i64::MAX);
        assert_eq!(piso_i64(-1e300), i64::MIN);
        assert_eq!(piso_i64(f64::INFINITY), i64::MAX);
    }

    #[test]
    fn piso_usize_en_rango_y_en_los_extremos() {
        assert_eq!(piso_usize(3.999), 3);
        assert_eq!(piso_usize(-5.0), 0);
        assert_eq!(piso_usize(f64::NAN), 0);
        assert_eq!(piso_usize(1e300), usize::MAX);
    }
}
