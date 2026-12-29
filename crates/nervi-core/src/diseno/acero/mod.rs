// SPDX-License-Identifier: GPL-3.0-or-later
//! Diseño de barras de acero (Fase 9, issue #84).
//!
//! - [`perfil`]: perfiles I de doble simetría y sus propiedades calculadas.
//! - [`aisc360`]: verificación según ANSI/AISC 360-22.
//!
//! **Experimental**: falta la revisión de un ingeniero estructural.

pub mod aisc360;
pub mod perfil;
