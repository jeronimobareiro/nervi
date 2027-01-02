// SPDX-License-Identifier: GPL-3.0-or-later
//! Fundaciones superficiales: tensiones en el suelo y dimensionamiento del
//! hormigón armado según la norma del proyecto.
//!
//! - [`suelo`]: tensiones de contacto de una base rígida sobre un suelo que no toma
//!   tracciones, con carga excéntrica en las dos direcciones y despegue.
//! - [`zapata`]: zapatas aisladas rectangulares de altura constante: verificación
//!   del suelo con las combinaciones de servicio y, con las mayoradas, punzonado
//!   con transferencia de momento, cortante en una dirección, flexión y armado en
//!   las dos direcciones y anclaje de las barras. Lo que cambia de una norma a otra
//!   se pide a [`super::norma::NormaHormigon`] (ACI 318-19 capítulo 13 y
//!   CIRSOC 201-2005 capítulo 15).
//!
//! Las cargas son las **reacciones del análisis** en el pie de la columna (la fuerza
//! que el apoyo ejerce sobre la estructura, en ejes globales con Z hacia arriba,
//! `docs/convenciones.md` §Reacciones), así que las combinaciones del edificio
//! entran tal cual.
//!
//! **Experimental**: falta la revisión de un ingeniero estructural.

pub mod suelo;
pub mod zapata;
