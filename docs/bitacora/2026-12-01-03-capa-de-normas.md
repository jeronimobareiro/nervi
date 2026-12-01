# 2026-12-01-03 · Capa de normas intercambiable

- **Agente:** Claude (Claude Code)
- **Pedido por:** Jerónimo Bareiro
- **Rama / PR / commit:** `claude/project-thread-y7ab9e`
- **Fase de la hoja de ruta:** C2 (#20, norma decidida) y base de C7, C8, C9 y C11

## Qué se pidió

Preparar el modelo, el motor y la interfaz para incorporar otras normativas en el futuro, sin cambiar resultados. Es el primero de tres aportes acordados (arquitectura aprobada el 01/12/2026): este sin cambios visibles; después el selector de normas en la interfaz y las combinaciones del edificio desde la norma de cargas.

## Qué se hizo

- `python/nervi/normas.py` (nuevo): registro de normas por familia (`cargas`, `hormigon`, `acero`) con `Norma`, `registrar`, `obtener`, `disponibles`, `activas` y `POR_DEFECTO`. Registradas ASCE 7-16 (las combinaciones actuales, con el alias `aci318-19`), ACI 318-19 y AISC 360-22 (sin implementar).
- `crates/nervi-core/src/diseno/norma.rs` (nuevo): trait `NormaHormigon` (`Es`, `εcu`, `α1`, `β1`, `φ` a flexión y flexocompresión, armadura mínima de vigas, separaciones) y `Aci318_19`, con las mismas expresiones que antes. `MaterialViga<N>` y `MaterialColumna<N>` llevan la norma (por defecto `Aci318_19`) y las funciones de `viga.rs` y `columna.rs` son genéricas sobre ella. `nervi-py` expone `NORMAS_HORMIGON`; las firmas no cambian y `VERSION_CONTRATO_DISENO` sigue en 2.
- `nervi.design.combinaciones.generar` busca la norma de cargas en el registro; `normas_disponibles()` suma `ASCE 7-16` a `aci318-19`.
- `nervi.design.proyecto`: `DISENADORES_POR_NORMA` y `norma_hormigon(diseno)`; `disenar` usa los diseñadores de la norma activa. El capítulo de la memoria, la hoja de normativa (`nervi.proyecto`) y la herramienta de diseño del agente de IA leen la norma activa.
- Formato `.nrv`: módulo `diseno` 3, `normas` (una por familia) en lugar de `norma`; migración `diseno_2_a_3`; archivo de referencia `tests/datos/nrv/diseno-v3.nrv` con su `.esperado.json`.
- Interfaz: el rótulo de la norma del panel Diseño, el encabezado de artículos de la tabla de verificaciones y el título *Diseño* de Propiedades leen la norma activa (hoy dicen lo mismo que antes).

## Cómo se verificó

- `python scripts/medir_diseno.py --comparar antes.json`: igual a la referencia. Además, el JSON guardado con `--guardar` antes y después es idéntico salvo los tiempos (armaduras, estados y relaciones bit a bit).
- Tiempos del pórtico de referencia (6 vanos × 10 pisos, 130 barras, 6 combinaciones), tres corridas: antes 3,25 / 2,97 / 2,91 s; después 3,13 / 3,03 / 2,93 s. Sin diferencia.
- `cargo fmt`, `cargo clippy -D warnings` y `cargo test -p nervi-core` en verde, con una prueba nueva de valores de referencia de `Aci318_19`.
- `pytest`: 465 pruebas en verde, con `tests/test_normas.py` (registro, alias, motor y registro con las mismas normas, norma sin diseñadores, migración 2 → 3) y la referencia `diseno-v2.nrv` ahora migrada. En este entorno no había bibliotecas gráficas (`libEGL`), así que las pruebas de la interfaz se omitieron y quedan para el CI. `ruff` en verde.

## Decisiones tomadas

- Norma de cargas por defecto **ASCE 7-16**: las combinaciones implementadas son las de ACI 318-19 §5.3.1, que coinciden con ASCE/SEI 7-16 §2.3.1. Siguen citando ACI 318-19 hasta el tercer aporte, que las pasa a ASCE 7 (acordado con Jerónimo).
- ACI 318-19 queda como está; ACI 318-25 entra después como segunda norma registrada (acordado con Jerónimo).
- Despacho estático en Rust (genéricos) y no un objeto dinámico: misma aritmética y sin costo de tiempo.
- Las funciones de `nervi-py` no suman todavía el argumento `norma`, porque con una sola norma no cambia nada; se agrega con la segunda y sube el contrato.

- **Firma DCO:** Jerónimo Bareiro autorizó por escrito en el hilo del proyecto (01/12/2026, "Firmalo por mi") que el agente agregue su `Signed-off-by` a los commits de este trabajo. Se firmó con su nombre y su correo `noreply` de GitHub.

## Documentación actualizada

- `docs/normas.md` (nuevo, también en el sitio: `mkdocs.yml` y `scripts/preparar_sitio.py`).
- `docs/formato-nrv.md` (§4b versión 3, historial y migraciones), `tests/datos/nrv/README.md`, `docs/contrato-datos.md` (§Norma), `docs/glosario.md`, `AGENTS.md` (regla de normas), `docs/ESTADO.md` y `docs/hoja-de-ruta.md` (C2).
- README, CONTRIBUTING y el sitio público no cambian: lo que puede hacer un usuario es lo mismo.

## Pendiente y problemas conocidos

- Selector de normas en Configuración del proyecto y en la etapa Dimensionamiento (con muestra visual antes).
- Combinaciones del modelo físico desde la norma de cargas (hoy el juego fijo `idealizacion.COMBINACIONES`).
- `Ec = 4700 √f'c` sigue fijo en `nervi.idealizacion`.
- El diseño sigue siendo experimental: falta la revisión de un ingeniero estructural.

## Para quien siga

- Leer `docs/normas.md`. Una norma nueva se suma registrándola en `nervi/normas.py`; nada fuera del registro debe nombrar una norma a mano.
