// SPDX-License-Identifier: GPL-3.0-or-later
//! Diseño según norma: los cálculos que recorren secciones, solicitaciones y
//! armaduras candidatas. La API pública, los datos de entrada y la presentación
//! siguen en Python (`nervi.design`); aquí va solo el cálculo pesado.
//!
//! Lo que cambia de una norma a otra se pide a un tipo que implementa
//! [`norma::NormaHormigon`]; hoy está [`norma::Aci318_19`].
//!
//! **Experimental**: implementa métodos de ACI 318-19 y todavía no fue revisado
//! por un ingeniero estructural.

pub mod acero;
pub mod armado;
pub mod columna;
pub mod cortante;
pub mod fundacion;
pub mod norma;
pub mod viga;
pub mod viga_continua;
