# 2026-12-23-12 · Cargas puntuales, lineales y en zonas en la planta (U19)

- **Agente:** Claude (Claude Code, Opus 5.5)
- **Pedido por:** Jerónimo Bareiro
- **Rama / PR / commit:** `claude/project-thread-kfku5i`
- **Fase de la hoja de ruta:** U19 (línea Interfaz), issue #78 (cargas de superficie y su reparto)

## Qué se pidió

Cargas lineales y en zonas sobre la losa, dibujadas en la planta del edificio en la etapa Cargas y repartidas solas a vigas y muros (la persona eligió esta opción el 23/12/2026 y aprobó la maqueta y el criterio de reparto con «Está perfecto»).

## Qué se hizo

- **Motor (Rust).** `nervi_core::losas::cargas`: reparto de cargas puntuales, lineales (uniformes o trapeciales) y en zonas con la regla de las losas, cada punto al borde apoyado más cercano. Las zonas tributarias de cada borde salen del mismo código que reparte las losas (`zonas_losa`, refactorizado de `repartir_losa` sin cambiar su aritmética); son convexas, así que la carga lineal se recorta con Cyrus–Beck y la zona se triangula (orejas) y se corta por semiplanos, con trapecios exactos. Un tramo perpendicular a un borde llega como fuerza. Sobre el eje de una viga o un muro la carga va entera a él. Se restan los huecos y lo que no llega a ningún apoyo queda en `sin_repartir` con su aviso. En `nervi_core::idealizacion`, las fuerzas concentradas van como carga puntual de barra o, en un brazo rígido o sobre un muro, al nudo con su momento (estática exacta).
- **Contratos.** `VERSION_CONTRATO_LOSAS` 2 → 3 (función nueva `repartir_cargas_planta`; `repartir_losas` no cambia) y `VERSION_CONTRATO_IDEALIZACION` 3 → 4 (`puntuales`, `cargas_puntuales`), en `crates/nervi-py` y `docs/contrato-datos.md`.
- **Modelo físico y `.nrv`.** `fisico` 8: lista `cargas` (`piso`, `caso`, `valor`, una geometría `punto`, `p1`/`p2` o `contorno`, `valor_fin` solo en la lineal, `nombre`), migración `fisico_7_a_8` sin cambios, `ModeloFisico.agregar_carga`; copiar, mover y quitar un piso llevan sus cargas. Operación `agregar_carga` para los agentes de IA.
- **Reparto en Python.** `nervi.reparto.RepartoCargas` suma los tramos y las fuerzas de las cargas en planta (`puntuales`, `puntuales_de`, `de_carga`, `cargas_planta`, `sin_repartir`, `avisos_cargas`, `total_cargas`); `nervi.idealizacion` las pasa al modelo generado y suma `Lr` y `S` si una carga los usa.
- **Interfaz (etapa Cargas del edificio), según la maqueta aprobada** (`/mnt/project-files/nervi/gui/cargas-lineales-zonas/`): herramientas *Carga puntual*, *Carga lineal* y *Carga en zona* en la barra de dibujo, que en Cargas muestra solo estas y en Modelo las de geometría (`etapas.herramienta_visible`); panel de la herramienta con caso y q (al inicio y al fin en la lineal); dibujo en la planta con la convención de los planos (zona rayada, tabique como línea doble, banda de flechas sobre una viga, puntual con círculo y cruz); elección con clic, ventana y cruce (en Cargas solo cargas) y Supr (en Cargas solo borra cargas); sección *Cargas en planta* del árbol; Propiedades de la carga con *Se reparte a*; diagrama de la viga con sus fuerzas; pestaña *Cargas en planta*. Ícono nuevo `carga_zona`; `carga_lineal_losa` pasa a estar en uso.
- **Banco.** `scripts/medir_reparto.py --cargas` (un tabique, una zona y una fuerza por losa).

## Cómo se verificó

- Rust: 9 pruebas de integración nuevas (`crates/nervi-core/tests/cargas_planta.rs`: la zona de la maqueta contra el cálculo a mano, zona igual a la losa, tabique que cruza la losa, lineal sobre vigas, puntuales, lineal oblicua, huecos y fuera de las losas, unidades en centímetros y equilibrio de cargas variadas), 2 unitarias y 2 de la idealización (estática exacta de las fuerzas y fuerza sobre un muro).
- Python: `tests/test_cargas_planta.py` (formato, resultantes, reparto a mano, equilibrio, sin cargas igual que antes, modelo generado, copiar y mover, agentes de IA, centímetros, ventana de elección) y `tests/test_gui_cargas_planta.py` (herramientas por etapa, dibujo con un Ctrl+Z, elección, Propiedades, árbol, tabla, Supr y lo que no llega a ningún apoyo). Archivo de referencia nuevo `tests/datos/nrv/fisico-v8.nrv` con su `.esperado.json`.
- Exactitud: sin cargas en planta, las salidas del reparto y de la idealización son bit a bit las de antes (comparadas con la versión anterior en el edificio de `medir_reparto`, con y sin huecos, y en el del ejemplo).
- Banco de tiempos (`scripts/medir_reparto.py`, 2000 losas y 4400 vigas): sin cargas, antes mejor 0,017 s y mediana 0,020 s, después 0,017 s y 0,018 s; con huecos, 0,023 s; con 6000 cargas en planta, 0,039 s. `scripts/medir_modelo_calculo.py`: antes 0,123 s y 0,127 s, después 0,122 s y 0,127 s.

## Decisiones tomadas

- Criterio de reparto (aprobado): sobre una viga o un muro la carga va entera a él; sobre una losa, cada punto va al borde apoyado más cercano, la misma regla que la losa. Por eso un tabique perpendicular a un borde llega como fuerza y no como carga repartida.
- En la etapa Cargas, Supr y la ventana de elección solo actúan sobre las cargas en planta, para que la geometría se cambie solo en Modelo.
- Lo que no llega a ningún apoyo se muestra en el rótulo de la carga y en Propiedades en `negativo`, como la losa que no se reparte. Jerónimo le dio el visto bueno el 23/12/2026 (P9) y quedó registrado en la tabla de avisos (`docs/interfaz.md` §3.1).
- La barra de dibujo en grupos (`GRUPOS_EDIFICIO`, entrada 2026-12-22-14) llegó a `main` antes de unir este trabajo: las tres herramientas van en el grupo *Cargas*, que se ve solo en Cargas junto a Seleccionar y Borrar, como en la maqueta.

## Documentación actualizada

- `docs/ESTADO.md`, `docs/hoja-de-ruta.md` (U19 y #78), `docs/interfaz.md` (§2, zonas 3, 5 a 8 y §3.1), `docs/formato-nrv.md` (`fisico` 8), `docs/contrato-datos.md` (losas 3, idealización 4), `docs/iconos.md` y su lámina, `docs/glosario.md` y `tests/datos/nrv/README.md`. README, CONTRIBUTING y AGENTS.md no cambian: no hay pasos nuevos para aportar.

## Pendiente y problemas conocidos

- Cargas sobre columnas (U19 lo pide; quedan para otro aporte).
- Confirmar con la persona el aviso de lo que no llega a ningún apoyo (§3.1, P9).
- Mover y copiar cargas desde la planta (por ahora se cambian sus puntos en Propiedades o en la tabla).

## Para quien siga

- El motor está en `crates/nervi-core/src/losas/cargas.rs` (fuentes y método en su documentación) y su integración en `nervi.reparto._repartir_planta`. La interfaz, en `gui/dibujo.py` (`CARGAS_PLANTA`, `_crear_carga`) y `gui/edificio.py` (`_cargas_planta`, `_carga_planta`, columnas `cargas`).

## Firma

- Firma DCO: el 23/12/2026 a las 14:46 UTC, Jerónimo Bareiro autorizó por escrito en el hilo («Firmalo por mi») que el agente firme en su nombre los commits de este trabajo (`AGENTS.md` §3.5). Se firmó como `Jerónimo Bareiro <345933350+bareirojero@users.noreply.github.com>`.
