# 2026-12-22-03 · Segundo orden: P-Δ, carga crítica y estabilidad de pisos (C6)

- **Agente:** Claude (Claude Code, Opus 5.5 y Opus 5.6)
- **Pedido por:** Jerónimo Bareiro
- **Rama / PR / commit:** `claude/project-thread-6r1vf5`
- **Fase de la hoja de ruta:** Fase 2b, tarea C6 (issue #19)

## Qué se pidió

Hacer la tarea C6 del core: análisis P-Δ con matriz geométrica y el factor `δs` de los pórticos desplazables. Al terminar, cerrar C5 en otro PR.

## Qué se hizo

- **Motor** (`crates/nervi-core/src/espacial/segundo_orden.rs`, nuevo):
  - `analizar_pdelta_3d`: cada combinación se resuelve con `K + Kg(N)`, iterando sobre los axiles desde el análisis lineal, en paralelo por combinación.
  - `analizar_pandeo_3d`: factores de carga crítica y formas de pandeo por autovalores, con el Lanczos del análisis modal y el producto interno de `K`.
  - `estabilidad_pisos`: índice `Q = ΣPu·Δo/(Vus·lc)` de cada piso, con el corte de las barras a media altura.
- **Elemento** (`elemento.rs`): matriz geométrica P-Δ (McGuire, ec. 9.9) y consistente (ec. 9.18), y el aporte de los brazos rígidos que siguen el eje de la barra.
- **Error nuevo** `Inestabilidad` (`nervi.InestabilidadError`) cuando la carga supera la crítica.
- **Python:** `Modelo3D.resolver(..., segundo_orden=True)`, `Modelo3D.pandeo` y `Modelo3D.estabilidad`; en `nervi.design.aci318`, `factor_desplazable` (`δs`) y `es_desplazable`.
- **Contrato** propio, `VERSION_CONTRATO_SEGUNDO_ORDEN = 1`. El contrato 3D no cambia.
- `scripts/medir_modelo_calculo.py --resolver` mide también el segundo orden.

## Cómo se verificó

- `crates/nervi-core/tests/segundo_orden.rs`:
  - carga de Euler con cuatro condiciones de borde, y el orden de convergencia de las dos matrices;
  - carga crítica de torsión `GJA/Ip`;
  - columna con axil y carga lateral contra la solución exacta de Timoshenko y Gere;
  - equilibrio en la geometría deformada, también con brazos rígidos;
  - amplificación de un piso igual a `1/(1 - Q)`;
  - inestabilidad al pasar la carga crítica, y resultado idéntico al lineal sin axil.
- `tests/test_segundo_orden.py`: edificio de tres pisos con diafragmas (vuelco en la base con `ΣPΔ`, envolvente, `Q` contra la amplificación del P-Δ).
- **El análisis lineal no cambió:** en un edificio de 8 pisos, los desplazamientos, las reacciones, las fuerzas de extremo, los diagramas y la envolvente dan bit a bit lo mismo que antes. `medir_diseno.py --comparar` da igual a la referencia.
- **Tiempos** (4 núcleos, una corrida; diferencias dentro del ruido):

| Caso | Antes | Después |
|---|---|---|
| Pórtico de referencia, diseño | 3,83 s | 3,41 s |
| Edificio de 20 pisos (6 820 barras), resolver | 0,647 s | 0,613 s |
| Ídem, con envolvente | 0,765 s | 0,690 s |
| Ídem, P-Δ de 2 combinaciones | no existía | 1,04 s |
| Ídem, estabilidad de pisos | no existía | 0,36 s |
| Ídem, carga crítica | no existía | 1,54 s |

## Decisiones tomadas

- **El P-Δ lleva solo el giro de la cuerda**, sin la curvatura de la barra (P-δ). La norma cubre esa parte con `δ` (§6.6.4.5) y sumarla en los dos lados la contaría dos veces. Además, así los diagramas cierran exactamente con las fuerzas de extremo.
- **Carga completa en un paso e iteración sobre los axiles**, en vez del Newton-Raphson por incrementos que menciona el issue. Con esta `Kg` el problema solo depende de los axiles y la iteración converge a la misma solución.
- **La carga crítica usa por defecto la matriz consistente**, que converge más rápido a Euler.
- **Inercias del modelo, sin reducir por fisuración.** El factor de cada norma se decide al integrarlo al dimensionamiento.
- **Los artículos de ACI 318-19 sobre `δs`** (§6.6.4.3, §6.6.4.4.1 y §6.6.4.6.2) se cotejaron con material público de StructurePoint, no con la norma. El límite `δs ≤ 1,5` del método de `Q` no figura en ese material y hay que confirmarlo.
- **Firma DCO:** Jerónimo Bareiro autorizó por escrito, en el hilo del proyecto el 22/12/2026 (eligió «Firmá el PR 176»), que el agente agregue su firma `Signed-off-by` al commit de este PR, con su correo `noreply` de GitHub (AGENTS.md §3.5).

## Documentación actualizada

- `README.md` y sus traducciones, `docs/ESTADO.md`, `docs/hoja-de-ruta.md` (estado de C6 y #19), `docs/convenciones.md` §Segundo orden, `docs/contrato-datos.md`, `docs/especificacion-tecnica.md` §3.6 y `docs/glosario.md`.
- `CONTRIBUTING.md`, `AGENTS.md` y el sitio no cambian: no hay reglas nuevas ni nada nuevo en la aplicación. La sección *Próximos pasos sugeridos* de `ESTADO.md` todavía nombra P-Δ como pendiente: la cambia quien mantiene el proyecto.

## Pendiente y problemas conocidos

- `δs` todavía no entra al dimensionamiento del edificio: es el cierre de C5.
- El pórtico plano no tiene segundo orden propio.
- Falta la revisión de un ingeniero estructural (artículos y límites de `δs`).

## Para quien siga

- El cierre de C5 empieza en `nervi.design.edificio.disenar_columnas`, que hoy supone pórtico no desplazable.
