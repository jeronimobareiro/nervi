# 2026-12-22-01 · Etapa Dimensionamiento del edificio: tabla, colores y Resolver no cumplimientos (U7, pasos 3 a 5)

- **Agente:** Claude (Opus 5.5), Claude Code
- **Pedido por:** Jerónimo Bareiro
- **Rama / PR / commit:** `claude/project-thread-n2du8k`
- **Fase de la hoja de ruta:** U7, etapa *Dimensionamiento* del edificio (camino crítico C5 → U7)

## Qué se pidió

Terminar la etapa *Dimensionamiento* del edificio con la muestra v2 aprobada el 16/12/2026: los pasos 3 (tabla liviana por elemento), 4 (estado en planta, 3D, árbol y Propiedades) y 5 (ventana *Resolver no cumplimientos*), «si podés unilos todos en un solo PR».

## Qué se hizo

- **Paso 3 · Tabla por elemento** (`nervi.gui.diseno_edificio.PanelDisenoEdificio`): la pestaña *Diseño del edificio* muestra una fila por viga y por tramo de columna de la planta que se ve, con piso, sección, armadura resumida («sup. 785 · inf. 226 mm² · eØ10 c/20» en vigas, la disposición en columnas) y la relación en verde, naranja o gris. Elegir una fila elige el elemento en la planta y al revés (P2). Doble clic abre sus verificaciones con solicitación, resistencia, relación y artículo de la norma (`DialogoVerificaciones`). Al pie, el estado: sin dimensionar, al día (cuántos no cumplen y sin diseño) o desactualizado.
- **Paso 4 · Estado en toda la ventana:**
  - Planta (`PlantaEdificio.estados`): vigas, columnas y muros en `ok`, `negativo` o `texto_3` con leyenda *Cumple · No cumple · Sin diseño*; el rótulo de la viga suma la relación o «no cumple».
  - 3D (`Vista3D.estados`, `escena3d.orden_piezas`, `Escena.colores_cajas`): las mismas piezas pintadas por estado.
  - Árbol (`filas_arbol`): estado, grupo *No cumplen* y las vigas y columnas de la planta que se ve con su estado.
  - Propiedades (`propiedades`): sección *Diseño · experimental* con el estado y la armadura del elemento elegido (columnas, la del tramo de la planta que se ve).
  - Los colores solo se ven con el diseño al día; un cambio del edificio los quita.
- **Paso 5 · Resolver no cumplimientos:**
  - Botón `Ventana.b_resolver` (ícono `aviso` y la cantidad, en `negativo`, solo si algo no cumple; P9 y §3.1).
  - Ventana emergente `DialogoResolver`: lista de lo que no cumple con su causa corta, el porqué (mensajes y verificaciones que fallan con su artículo) y soluciones propuestas.
  - `nervi.design.soluciones.proponer` arma secciones rectangulares más grandes (vigas +10 cm de alto, +5 de ancho y alto, +20 de alto; columnas +10, +20 y +10x+20). Cada propuesta se prueba calculando y dimensionando el edificio entero con el motor, sobre una copia, y dice la relación que logra y lo que dejaría de cumplir.
  - *Aplicar también a …* suma los elementos que no cumplen con la misma sección (`parecidos`). *Cambiar a mano* abre el elemento en Modelo.
  - `Proyecto.aplicar_solucion` cambia la sección (la reusa si ya existe, si no agrega `V 25x60`; en una columna, solo la del tramo que no cumple, y une los tramos que quedan iguales) en **un solo Ctrl+Z**, calcula y dimensiona de nuevo; la barra de estado dice qué se hizo y cuántos quedan.

## Cómo se verificó

- `tests/test_soluciones_edificio.py` (7 pruebas): vigas resueltas juntas; proponer no cambia el proyecto; **lo aplicado da exactamente el mismo diseño que la propuesta** (estados, relaciones, apoyos y tramos); un solo deshacer vuelve al modelo anterior; reuso de una sección igual; en columnas cambia solo el tramo que no cumple y los tramos iguales se unen; sin diseño al día no propone ni aplica.
- `tests/test_gui_dimensionamiento.py` (6 pruebas): panel, elección en los dos sentidos, verificaciones, planta, botón y Propiedades; árbol; orden de las piezas del 3D igual a sus cajas; Resolver aplica, deja todo en verde, oculta el botón y se deshace con un Ctrl+Z; *a mano* abre Modelo; sin no cumplimientos no hay botón. La prueba del paso 2 lee el estado del panel nuevo.
- Suite completa de Python: 975 pruebas en verde. `ruff` y `mypy` en verde. Los dos módulos nuevos no entran en la lista de deuda de `mypy`.
- Capturas reales de la ventana en los dos temas (paso por paso, con el ejemplo `edificio_fisico.py` y 35 kN/m² en L102) en la carpeta de la muestra.
- Tiempos, edificio de `scripts/medir_modelo_calculo.py` (6 vanos, 10 pisos, 12 kN/m²):
  - Dimensionar: 5,0 s, de los que 3,6 s son el diseño de columnas en Rust.
  - Proponer tres secciones para 330 vigas: 16 s, que son tres dimensionamientos enteros. Aplicar las secciones validaba el modelo entero una vez por elemento (7,9 s con 330 vigas); ahora se valida una sola vez.
  - En el ejemplo chico, proponer tarda 0,25 s.
  - No cambia ningún cálculo: las propuestas llaman al mismo motor.

## Decisiones tomadas

- Las propuestas se prueban con el cálculo y el diseño enteros del edificio, no con una estimación. Agrandar una sección cambia las rigideces y los esfuerzos de todo el pórtico, y solo así lo propuesto es exactamente lo que queda al aplicar (regla de exactitud).
- Solo se proponen secciones rectangulares; una circular se cambia a mano.
- **Firma DCO:** Jerónimo Bareiro autorizó por escrito, en el hilo del proyecto el 16/12/2026 («firmalo por mi»), que el agente agregue su firma `Signed-off-by` a los commits de este trabajo, con su correo `noreply` de GitHub (AGENTS.md §3.5). Vale también para estos commits, que siguen el mismo pedido.
- El dimensionamiento sigue sin guardarse en el `.nrv`. No cambia ningún módulo del formato.

## Documentación actualizada

- `docs/interfaz.md`: *Resolver no cumplimientos* (botón y ventana) pasa a hecho con su código; fila nueva de la pestaña *Diseño del edificio* en la zona 8.
- `docs/ESTADO.md` y `docs/hoja-de-ruta.md`: U7 hecha (experimental) y C5 ya visible en la interfaz.
- No hizo falta tocar README ni el sitio: las capturas del sitio se regeneran aparte con `scripts/capturas_sitio.py`.

## Pendiente y problemas conocidos

- Proponer en un edificio grande tarda lo que tres dimensionamientos enteros (16 s con 330 vigas), con el cursor de espera. Para bajarlo sin perder exactitud: probar las propuestas en paralelo o acelerar el diseño de tramos de columna en Rust (`columnas_tramos`), que es lo que más pesa.
- Los muros todavía no se diseñan; las vigas apoyadas en un muro en toda su longitud quedan sin diseño.
- El editor de armado (Idea 12) y el estilo B del 3D (sólido por estado) siguen pendientes.
- El diseño según norma sigue siendo experimental, pendiente de revisión de un ingeniero estructural (C7).

## Para quien siga

- Empezá por `nervi/gui/diseno_edificio.py` (panel, árbol, Propiedades y Resolver) y `nervi/design/soluciones.py` (propuestas). `Ventana._actualizar_dimensionamiento` reparte el estado a la planta, el 3D, el árbol y el botón.
