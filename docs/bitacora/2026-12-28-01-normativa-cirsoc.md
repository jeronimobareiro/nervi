# 2026-12-28-01 · Normativa argentina CIRSOC: combinaciones y hormigón en el motor

- **Agente:** Claude (Opus 5.5)
- **Pedido por:** Jerónimo Bareiro
- **Rama / PR / commit:** `claude/project-thread-myg8fp`
- **Fase de la hoja de ruta:** capa de normas (#20), Idea 7 de la bitácora de ideas
- **Firma DCO:** la agrega Claude en nombre de Jerónimo Bareiro, con su correo `noreply` de GitHub, por su autorización escrita en el hilo del pedido ("firmala por mi", 28/12/2026), según AGENTS.md §3.5.

## Qué se pidió

Avanzar en el núcleo con la Idea 7: incorporar la normativa argentina IRAM/CIRSOC sobre la capa de normas intercambiables, empezando por las combinaciones de CIRSOC 101/201 y el diseño de hormigón de CIRSOC 201, con el cálculo en Rust, API de Python y verificación contra ejemplos publicados. La NBR brasileña queda para después.

## Qué se hizo

- `crates/nervi-core/src/diseno/norma.rs`: `Cirsoc201_2005` implementa `NormaHormigon` con cada artículo citado: `β1` desde 30 MPa (§10.2.7.3), `φ` de transición entre `fy/Es` (§10.3.3) y 0,005 (§10.3.4) con 0,70 en columnas zunchadas (§9.3.2.2), `As,min` (§10.5.1), separaciones (§7.6.1, §7.6.2, §3.3.2), y el cortante de §11: `√f'c ≤ 8,3` (§11.1.2), `Vc = √f'c bw d / 6` (§11.3.1.1), tope `(2/3) √f'c bw d` (§11.5.7.9), umbral `φ Vc / 2` (§11.5.6.1), `Av,min` con 1/16 y 1/3 (§11.5.6.3) y separación `d/2 ≤ 400` o `d/4 ≤ 200` mm (§11.5.5).
- `crates/nervi-core/src/diseno/cortante.rs`: la separación máxima del caso sin estribos sale de la norma en lugar de un `min(d/2, 600)` fijo (con ACI 318-19 da lo mismo bit a bit).
- `crates/nervi-py/src/diseno.rs`: las diez funciones de sección reciben `norma` (por defecto ACI 318-19), con despacho estático por la macro `con_norma!`; `NORMAS_HORMIGON` suma `CIRSOC 201-2005`; `VERSION_CONTRATO_DISENO` sube a 3 (número asignado por el coordinador).
- `python/nervi/design/normas/cirsoc101_2005.py` (nuevo): combinaciones de CIRSOC 201-2005 §9.2.1 (9-1) a (9-7) y de servicio (§9.5), con `f1` (`reducir_sobrecarga`) y `f2` (opción nueva `nieve_sin_evacuar` de `design.generar`), y `CITAS_CASOS`. Registrada como norma de cargas `CIRSOC 101-2005` en `nervi.normas`.
- `python/nervi/design/cirsoc201.py` (nuevo): `Materiales`, `resistencia_flexion`, `armadura_flexion` (armadura simple), `armadura_cortante`, `elegir_estribos` y `separacion_maxima`, con los mismos tipos de resultado que `nervi.design.aci318`. `CIRSOC 201-2005` queda registrada como norma de hormigón sin módulo (*en preparación*).

## Cómo se verificó

- `crates/nervi-core/tests/cirsoc201.rs` y `tests/test_cirsoc.py`: ejemplo 2.I.1 de *Ejemplos de aplicación del Reglamento Argentino de Estructuras de Hormigón* (INTI-CIRSOC, 2005), H-25, bw = 120 mm, d = 366 mm, Mu = 52 kN·m → As = 415 mm² (igual al publicado y a la solución cerrada con 1e-6); ejemplo 3.I, H-20, bw = 200 mm, d = 575 mm, Vu = 174,6 kN → Vc = 85,7 kN (85,8 publicado), Av/s = 609 mm²/m, mínimo 159 mm²/m y separación máxima 287,5 mm (0,29 m publicado). Además: `φ` 0,70 de columnas zunchadas, separación de 200 mm con cortante alto, combinaciones contra una lista hecha a mano y diferencias esperadas con ACI 318-19.
- `cargo fmt`, `cargo clippy -D warnings`, `cargo test -p nervi-core` (211 pruebas), `ruff`, `mypy` sin errores nuevos y `pytest` (798 pasan; las de interfaz no corrieron en este entorno, que no tiene las bibliotecas gráficas de Qt).
- Exactitud y tiempos: `python scripts/medir_diseno.py --comparar` contra `main` da **igual a la referencia** (tolerancia 1e-12) en el pórtico de 130 barras; diseño 2,92 s antes y 3,04 s después (ruido de la máquina: la rama de ACI 318-19 compila igual que antes).

## Decisiones tomadas

- La norma de cargas se llama `CIRSOC 101-2005` porque es el reglamento de cargas, pero sus combinaciones son las de CIRSOC 201-2005 §9.2.1: CIRSOC 101 no las define y las remite a cada material (§1.1.3). Con acero (CIRSOC 301) habrá que ver si se separan.
- El viento de CIRSOC 102 es de servicio, por eso 1,6 W y 0,8 W. Si se cambia de ASCE 7-16 a CIRSOC en un edificio, el viento cargado tiene que ser el que corresponde a cada reglamento; se documentó en `docs/normas.md`.
- `H` que se opone no lleva 0,9: CIRSOC 201 §9.2.1 lo pasa del lado de la resistencia, así que cada combinación con `H` se genera también sin él.
- `φ` usa `fy/Es` como límite de compresión controlada y no el 0,002 que el reglamento permite para ADN 420 (da un `φ` algo menor, del lado seguro).
- `Vc` sin estribos usa la expresión simplificada de §11.3.1.1, no la detallada de §11.3.2.1 (pide `Vu d / Mu` en cada sección).
- CIRSOC 201-2005 no se marca *implementada* en el registro: sin diseñadores del proyecto la interfaz ofrecería una norma que da error al dimensionar. La prueba que exigía que motor y registro tuvieran exactamente las mismas normas pasa a exigir que cada norma implementada tenga su tipo en el motor y que cada norma del motor esté registrada.
- Las combinaciones se generan en Python, como las de ASCE 7-16: arman listas de factores, no recorren barras.

## Documentación actualizada

- `docs/normas.md`: tabla de familias, sección nueva *Normativa argentina (CIRSOC)*, motor y pendientes.
- `docs/contrato-datos.md`: contrato del diseño versión 3 y el argumento `norma`.
- `docs/ESTADO.md`: capa de normas con la normativa argentina y la versión del contrato.
- README, sitio y hoja de ruta no cambian: CIRSOC todavía no dimensiona proyectos desde la interfaz.

## Pendiente y problemas conocidos

- Revisión de un ingeniero estructural (los dos módulos son experimentales).
- CIRSOC 201-2005 en el diseño del proyecto: diseñadores con sus citas, doble armadura, columnas (`Pn,max`, esbeltez), servicio, y el diseño por lotes del edificio (`vigas_continuas`, `columnas_tramos`, armado) con `norma`.
- `fyt` máximo de 420 MPa: el reglamento admite más en mallas soldadas, que Nervi no arma.
- CIRSOC 301, 102, 104 e INPRES-CIRSOC 103; normativa brasileña ABNT NBR.

## Para quien siga

- Empezar por `docs/normas.md` §Normativa argentina y `crates/nervi-core/src/diseno/norma.rs`. El paso natural es un paquete de diseñadores de CIRSOC en `DISENADORES_POR_NORMA` que reutilice `nervi.design.cirsoc201` y, en Rust, el argumento `norma` en `vigas_continuas` y `columnas_tramos`.
