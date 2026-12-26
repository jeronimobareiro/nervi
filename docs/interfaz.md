# Guía de interfaz

**Regla normativa** desde el 03/12/2026 (entrada [2026-12-03-01](bitacora/2026-12-03-01-guia-de-interfaz.md)), aprobada por el responsable del proyecto con la lámina de abajo. Es el plano de la ventana: dice **dónde** va cada cosa y **cómo se comporta**. Todo aporte que sume o mueva algo en la interfaz se ubica según esta guía y completa su [lista de control](#lista-de-control) en el PR.

Cómo se reparte la documentación de la interfaz:

| Pregunta | Dónde está |
|---|---|
| ¿En qué zona y en qué etapa va? ¿Cómo se usa? | Esta guía |
| ¿Cómo se ve (colores, controles, medidas)? | [`diseno-interfaz.md`](diseno-interfaz.md) y `python/nervi/gui/estilo.py` |
| ¿Qué ícono lleva? | [`iconos.md`](iconos.md) y `python/nervi/gui/iconos.py` |
| ¿Dónde está la regla en el código? | `python/nervi/gui/etapas.py` (qué ve cada etapa) y `Ventana._aplicar_etapa` |

Si esta guía y el código no coinciden, manda la guía: o se corrige el código o se cambia la guía en el mismo PR, con muestra visual y acuerdo del responsable del proyecto (ver [Cómo se cambia esta guía](#cómo-se-cambia-esta-guía)).

![Lámina de la guía: las diez zonas de la ventana, qué muestra cada una en cada etapa y los patrones de interacción](img/guia-interfaz-claro.png)

En tema oscuro: [`img/guia-interfaz-oscuro.png`](img/guia-interfaz-oscuro.png). La lámina se genera con `gen.py` en la carpeta del proyecto `nervi/gui/guia-interfaz/`.

## 1. Las diez zonas

La ventana tiene diez zonas fijas. Todo lo que se agregue va en **una** de ellas; no se crean zonas nuevas sin cambiar esta guía. Las zonas son **lógicas**: un panel acoplable puede moverse a otro borde (como pasó con la distribución de fábrica de la Idea 11, que puso Propiedades debajo del árbol) y sigue siendo la misma zona, con las mismas reglas.

| N.º | Zona | Qué lleva | Regla |
|---|---|---|---|
| 1 | **Fila superior** (barra de título) | Logo con el menú Archivo, botones rápidos (Guardar, Abrir, Deshacer, Rehacer), nombre del archivo y tipo de proyecto, etapas, Buscar, Calcular y los botones de la ventana | **Transversal**: igual en todas las etapas. Nada propio de una etapa. No puede subir el ancho mínimo de la ventana (`tests/test_gui_ventana_chica.py`). |
| 2 | **Barra contextual** | El selector de vista primero; después los controles de la etapa (piso, caso, combinación, diagrama, norma, acciones de la etapa) | Solo controles que cambian **qué se ve** o que lanzan una acción de la etapa. Se declaran por etapa (`etapas.CONTROLES_BARRA`). |
| 3 | **Barra de dibujo** | Herramientas que crean o cambian el modelo y la lista de enganches | Solo en las etapas que editan (Modelo y Cargas). Una herramienta marcada a la vez; Esc vuelve a Seleccionar. Comparte la fila con la contextual y va en grupos separados por una línea: Seleccionar, *Elementos*, *Generar* (siempre desplegable), *Editar*, enganches y Orto (22/12/2026). |
| 4 | **Riel de menús** | Archivo, Editar, Ver, Modelo, Cargas, Calcular, Memoria; abajo Asistente de IA, Ayuda y Preferencias | **Transversal**. Un menú muestra solo lo que ya existe ([`diseno-interfaz.md`](diseno-interfaz.md) §Menús y ajustes). |
| 5 | **Árbol** | Las colecciones de la etapa; el título del panel es el nombre de la etapa (en Modelo, *Edificio* o *Estructura*; cada tipo de proyecto tiene el suyo, Idea 10) | Secciones por etapa (`etapas.SECCIONES_PORTICO`, `filas_cargas`, `filas_calculo`). Elegir una fila elige en toda la ventana (P2). |
| 6 | **Lienzo** (visor) | Planta, frente o 3D con lo que la etapa dibuja | Los superpuestos van en sus cuatro esquinas fijas: arriba a la izquierda, qué se muestra (*Mostrar*); arriba a la derecha, zoom y encuadre; abajo a la izquierda, la etiqueta del piso o del diagrama; abajo a la derecha, brújula y escala. Nada más flota sobre el dibujo. |
| 7 | **Propiedades** | Lo elegido, o la herramienta activa (panel de la herramienta) | Edita en Modelo y Cargas; texto de solo lectura en Cálculo y Dimensionamiento. Lo que no entra en una columna de campos va a una ventana emergente (zona 10). |
| 8 | **Tablas** (panel inferior) | Las listas de la etapa, en pestañas de la etapa | Sin pestañas de primer nivel: la etapa elige cuáles se ven y qué columnas (`etapas.TABLAS_EDIFICIO`, `COLUMNAS_CARGA`). *Agregar* y *Eliminar* solo donde se edita. |
| 9 | **Barra de estado** | Estado del cálculo con su punto de color, unidades y normas activas (dos botones que abren *Configuración del proyecto* en ese apartado), resumen del modelo, aviso de versión preliminar, el mensaje de la herramienta que espera algo y, por 8 s al pasar a 3D, cómo se maneja el visor (Idea 9, aprobado el 04/12/2026) | **Transversal**. Los mensajes son una frase corta que dice qué hacer y cómo salir («Elegí el elemento a editar · Esc cancela»). |
| 10 | **Ventanas emergentes** | Trabajo largo sobre un elemento o un conjunto: ajustes, gestor de plantas, importar DXF, editor de armado, definición de columna | Cabecera y pie de Preferencias (P3). Cada una pertenece a una etapa, salvo Preferencias, Configuración del proyecto y la **pantalla de inicio**, que son transversales. La de inicio no es una ventana aparte: se superpone a toda la ventana (22/12/2026). |

## 2. Qué muestra cada zona en cada etapa

Las etapas son *Modelo › Cargas › Cálculo › Dimensionamiento* y *Memoria* al final (encendida el 22/12/2026, U10). Solo **Modelo** y **Cargas** editan. Las zonas 1, 4 y 9 son transversales y no figuran.

| Zona | Modelo | Cargas | Cálculo | Dimensionamiento | Memoria |
|---|---|---|---|---|---|
| 2 · Barra contextual | Vista (Planta o Frente, 3D), Piso, Plantas con subir y bajar | Vista, Piso, Plantas con subir y bajar, Caso, Combinaciones del edificio (U5) | Vista (3D, Paralela o Perspectiva), Diagrama; en un edificio, Plano local (x-y o x-z) y Pórtico (desplegable con ícono: todo el edificio o el pórtico de un eje); Combinación, Segundo orden P-Δ (edificio), Valores | Vista, Norma (ícono y desplegable), Editar armado (Idea 12) | Abrir PDF y Exportar memoria (primario) |
| 3 · Barra de dibujo | Edificio: Seleccionar; *Elementos* (Eje, Columna, Viga, Losa, Muro, Hueco); *Generar* (Grilla de ejes, Vigas automáticas, Losas automáticas); *Editar* (Mover, Copiar, Articulación, Borrar). Barras: Nudo, Barra, Apoyo. Lista de enganches y Orto | Barras: Seleccionar, Puntual y Repartida sobre nudos y barras. Edificio: Seleccionar; *Cargas* (Carga puntual, Carga lineal, Carga en zona) en la planta que se ve (U19) y Borrar; los grupos de Modelo no se ven. Enganches y Orto | No se ve | No se ve | No se ve |
| 5 · Árbol | *Edificio*: pisos, ejes, columnas, vigas, losas, muros, materiales y secciones. *Estructura*: nudos, barras, apoyos, secciones | *Cargas*: casos, cargas por piso, losas del piso, cargas en planta del piso (U19), combinaciones y variables del proyecto (barras: cargas y combinaciones) | *Cálculo*: estado (con P-Δ, la mayor amplificación de deriva), combinaciones (eligen el diagrama), casos y modelo de cálculo | *Dimensionamiento*: elementos con su estado cumple o no cumple, secciones | Capítulos y subcapítulos de la memoria, con casilla para incluir o excluir cada uno (se guarda en el `.nrv`) y clic para ir a su página |
| 6 · Lienzo | Planta o frente sin resultados; dibujo y enganche; en un edificio, el calco de la planta detrás de todo (M30) | Planta con zonas tributarias y cargas del caso, y las cargas en planta (U19) con la convención de los planos de cargas: zona rayada con su valor, carga lineal sobre la losa como línea doble (tabique) y sobre una viga o un muro como banda de flechas del lado de afuera, puntual como círculo con cruz; con un caso lateral, el viento del piso en el centro de su diafragma o el empuje de suelo sobre cada muro (convención de planos: centro de masa, terreno rayado) | Planta del piso con el diagrama sobre cada viga y sus valores (22/12/2026); 3D con diagramas en el plano local elegido, o un pórtico de frente con la flexión en su plano; *Mostrar* Físico, Analítico o Ambos | Planta o frente con el estado de cada elemento | Páginas de la memoria, dibujadas con pypdfium2 sobre el fondo del tema |
| 7 · Propiedades | Geometría del elemento o panel de la herramienta; en columnas y muros que arrancan en la base, el vínculo con la fundación, y en vigas y columnas, sus extremos (U5) | Solo las cargas (de la planta, la losa, la viga o el muro), cada una con el símbolo del caso y el artículo de la norma de cargas activa que la define (`normas.cita_caso`); en una viga o un muro, lo que recibe con sus fuerzas concentradas; en una carga en planta (U19), caso, valor, puntos, resultante, dónde cae y *Se reparte a* (lo que recibe cada viga y muro, con el total); con una herramienta de cargas, su panel (caso y valor) | Datos y esfuerzos en lo que se ve (lectura), con una envolvente, qué combinación gobierna y, con P-Δ, el \|M\| máx. en primer orden y en P-Δ con su amplificación | Resumen del diseño del elemento (lectura); se edita en la ventana de armado | Datos de la carátula (nombre, autor, fecha, revisión) y estado (páginas, normas, elementos que no cumplen, aviso de experimental) |
| 8 · Tablas | Pisos, ejes, columnas, vigas, losas, muros, materiales y secciones, sin columnas de carga (con *Vínculo* y las articulaciones de los extremos, U5); *Revisión de geometría* (edificio, Idea 5) | Pisos (D, L, Lr, S, Wx, Wy), losas (D, L, Lr, S), muros (empuje H y lado del suelo) y *Cargas en planta* (U19); títulos con el símbolo del caso | Vigas, columnas y muros con sus esfuerzos y la combinación que gobierna (con P-Δ, también *Ampl. \|M\| P-Δ*), reacciones, desplazamientos, derivas, *Segundo orden* (con P-Δ: deriva por piso en los dos análisis, amplificación y `1/(1 - Q)`), modelo de cálculo, revisión y dinámica | Diseño por elemento y verificaciones | — |
| 10 · Emergentes | Gestor de plantas, Grilla de ejes, Importar DXF, Columna completa (Idea 6) | Combinaciones del edificio (U5) | — | Editor de armado (Idea 12) | Guardar como (Exportar memoria, también Ctrl+P desde cualquier etapa) |

**Cargas en distintos niveles de un edificio** (pedido del 03/12/2026): se cargan en la etapa Cargas, en la planta que se ve, y se pasa de nivel con Plantas o Re Pág y Av Pág, como al dibujar en Modelo. Desde el 23/12/2026 (U19, maqueta aprobada en `gui/cargas-lineales-zonas/`) la barra de dibujo de Cargas tiene *Carga puntual*, *Carga lineal* y *Carga en zona*: se dibujan con el mismo enganche que la geometría y se reparten solas a vigas y muros (sobre el eje de una viga o un muro la recibe entera; sobre una losa, cada punto va al borde apoyado más cercano). Se eligen con Seleccionar (también con ventana y cruce, que en Cargas solo toman cargas), se borran con Supr y se editan en Propiedades y en la pestaña *Cargas en planta*. Las cargas sobre columnas quedan para más adelante.

## 3. Patrones de interacción

Cada interacción nueva usa uno de estos patrones. Si ninguno sirve, se propone uno nuevo con muestra visual y se agrega acá.

- **P1 · Primero la herramienta, después el elemento.** Toda acción que actúa sobre un elemento del modelo se lanza desde un ícono. Si ya hay un elemento elegido, actúa sobre él. Si no, la ventana queda esperando: el cursor cambia, la barra de estado dice qué elegir y cómo salir («Elegí el elemento a editar · Esc cancela»), al pasar el mouse se resaltan solo los elementos válidos y un clic en el lienzo, el árbol o la tabla lanza la acción. **Esc** siempre cancela y vuelve a Seleccionar. El editor de armado (Idea 12) es el ejemplo de referencia.
- **P2 · Una sola elección.** Lo elegido es uno en toda la ventana: el elemento marcado en el lienzo es la fila marcada del árbol y de la tabla, y es lo que muestra Propiedades. Un clic en el vacío elige el piso (edificio) o nada. Cambiar de etapa conserva la elección si el elemento existe en la nueva etapa. En la planta del edificio la elección puede ser de varios (Idea 5, M1, aprobado con muestra el 04/12/2026): con *Seleccionar*, arrastrar de izquierda a derecha es una **ventana** (elige lo que queda entero dentro, borde continuo) y de derecha a izquierda un **cruce** (elige lo que toca, borde a trazos); Shift suma y Ctrl quita, con clic o con rectángulo. Sigue siendo una sola elección: los mismos elementos marcados en la planta, el árbol y la tabla (Shift o Ctrl en la tabla también eligen varias filas). Propiedades edita juntos los datos que comparten (M3, «(varios)» donde difieren, un Ctrl+Z) y Supr los borra a todos en un Ctrl+Z.
- **P3 · Ventana emergente.** Para lo que no entra en Propiedades o lleva varios pasos. Cabecera con el título y, si recorre elementos, ◀ elemento ▶; contenido en cajas (`caja_ajustes`) con su título de `seccion`; pie con *Cancelar* (`fantasma`), *Aplicar* y *Aceptar* (`primario`). Trabaja sobre una copia: *Aceptar* aplica todo como **un solo** Ctrl+Z y *Cancelar* lo descarta. No bloquea la lectura del lienzo cuando lo que se edita se ve en él.
- **P4 · Desplegable con ícono.** Un grupo de opciones que se prenden y apagan, o una lista de valores, va en un desplegable que muestra su valor o su resumen (la lista de enganches dice cuáles están prendidos), con el ícono de cada opción. Tocar una opción no cierra la lista. Esquinas rectas y borde en los cuatro lados. Filas, grupos y columnas: [`diseno-interfaz.md`](diseno-interfaz.md) §Listas.
- **P5 · Solo ícono.** Los botones de las barras (zonas 1, 2 y 3) no llevan palabras: el nombre y el atajo van en la ayuda emergente y en el nombre accesible (`ventana._solo_icono`). Los íconos salen solo del catálogo. Los desplegables muestran su valor. **Excepción aprobada el 22/12/2026:** *Calcular* lleva su nombre y su atajo, porque es la acción más usada, y la etapa activa, el suyo. Desde el mismo día la persona elige en *Preferencias › Interfaz* la experiencia **guiada** (por defecto: el riel, *Calcular* y *Buscar* llevan su nombre) o la **experta** (solo íconos, *Calcular* incluido). Las etapas y las barras 2 y 3 van solo con ícono en las dos.
- **P6 · Se edita en dos etapas.** Modelo y Cargas editan; Cálculo y Dimensionamiento son de lectura: un clic elige, Supr no borra y Propiedades es texto. La única edición después del cálculo es la del armado, en su ventana emergente, y marca el diseño como modificado a mano. **Excepción aprobada el 16/12/2026 (U7):** la ventana emergente *Resolver no cumplimientos* del edificio puede cambiar la sección o el material de los elementos que no cumplen con una solución calculada por el motor; el cambio es un solo Ctrl+Z, vence el cálculo y el diseño, y la ventana calcula y dimensiona de nuevo.
- **P7 · Todo cambio se deshace.** Cada cambio del modelo, del diseño o de los ajustes del proyecto es un paso de Ctrl+Z, y los botones rápidos dicen qué deshacen. Un valor inválido no cambia nada y deja el motivo en un `aviso` junto al campo.
- **P8 · Cambiar de etapa lleva a la herramienta.** Elegir una herramienta pasa a la etapa que la tiene; Calcular (F5) pasa a Cálculo; Diseñar, a Dimensionamiento. Cada etapa recuerda su vista.
- **P9 · Avisos con criterio único** (regla de Jerónimo Bareiro, 03/12/2026). Cómo se le avisa algo a la persona (un error, una confirmación, un pedido) sale de la tabla de [§3.1 Avisos al usuario](#31-avisos-al-usuario). Si un caso nuevo no entra en ninguno de esos mecanismos, o se quiere cambiar uno, primero se muestra la propuesta al responsable del proyecto y se le pregunta si es correcta; con su visto bueno se suma a la tabla con la fecha, en el mismo PR que el código. Así, el próximo error o aviso usa la misma solución que el anterior.
- **P10 · Las convenciones técnicas van por encima del estilo de Nervi** (regla de Jerónimo Bareiro, 03/12/2026). La nomenclatura y los códigos de colores técnicos para representar elementos, deformadas y diagramas de esfuerzos (por ejemplo, el lado de las fibras traccionadas en el diagrama de momentos, los signos y rótulos N, V y M, la deformada como línea discontinua o los símbolos de apoyos y articulaciones) mandan sobre el diseño y los colores propios de la app. Si una forma de dibujar o de nombrar es universal o de uso común en la ingeniería civil y estructural, se usa aunque no combine con la paleta de `estilo.py`, porque así la interpreta quien la lee. La paleta de Nervi queda para la interfaz: controles, paneles, acentos y lo que no tiene una convención técnica. Si hay duda sobre cuál es la convención, se consulta con el responsable (como en P9) y lo acordado se anota en [`convenciones.md`](convenciones.md) o en [`diseno-interfaz.md`](diseno-interfaz.md).

### 3.1 Avisos al usuario

Los mecanismos para avisarle algo a la persona. Un caso nuevo usa el de su fila. Si no entra en ninguna, se sigue P9: primero la propuesta, después el visto bueno y recién ahí entra a esta tabla. La columna *Estado* dice desde cuándo el mecanismo tiene el visto bueno del responsable; uno que todavía no lo tenga dice «a confirmar».

Toda ventana modal de aviso sale de `gui.avisos` (`aviso`, `informacion`, `pregunta`): ícono del catálogo en los colores del tema (`aviso` en `aviso_texto`, `info` y `ayuda` en `acento`), nunca el ícono nativo del sistema, y botones en español (*Aceptar*, *Cancelar*, *Descartar*, *Sí*, *No*), con la traducción de Qt cargada para *Mostrar detalles…* y los diálogos de archivos. Aprobado el 03/12/2026.

| Caso | Mecanismo | Código | Estado |
|---|---|---|---|
| Error inesperado: una excepción que el código no previó (por ejemplo, el error E2) | Ventana de aviso modal *Error inesperado* que dice que no se pudo terminar lo pedido, con el tipo y el mensaje del error y el detalle técnico desplegable para informarlo. Además se escribe en la consola. Ningún fallo queda en silencio. | `gui.app.avisar_errores` (`sys.excepthook`) con `avisos.aviso` | aprobado el 03/12/2026 |
| Una acción pedida no se pudo hacer por algo previsto: abrir, guardar, importar, exportar o conectar | Ventana de aviso modal con un título que dice qué no se pudo hacer («No se pudo guardar») y el motivo. Si falta un componente instalable, el título es «Falta un componente» y el texto dice cómo instalarlo. | `avisos.aviso` | aprobado el 03/12/2026 |
| Un paso de dibujo o de edición no se puede hacer (regla del modelo, valor inválido) | Mensaje en la barra de estado (zona 9) que empieza con «✕», durante 6 s, sin cortar el trabajo | `statusBar().showMessage("✕ …", 6000)` | aprobado el 03/12/2026 |
| Error del cálculo (modelo inválido o inestable) | Mensaje en la barra de estado durante 8 s, más el panel de revisión con el problema y, si es un mecanismo, el nudo marcado en el dibujo | `Ventana._error_calculo` | aprobado el 03/12/2026 |
| Una acción terminó bien (guardado, exportado, deshecho) | Mensaje en la barra de estado durante 4 a 6 s, con lo que se hizo y dónde | `statusBar().showMessage(…)` | aprobado el 03/12/2026 |
| Algo del archivo no se leyó entero (partes de una versión más nueva) | Ventana informativa modal con la lista | `avisos.informacion` | aprobado el 03/12/2026 |
| Hay que decidir antes de seguir (cambios sin guardar, borrar algo con dependencias) | Pregunta modal con los botones de cada salida | `avisos.pregunta` | aprobado el 03/12/2026 |
| Problemas de geometría del modelo físico (nudos cercanos, elementos superpuestos o muy cortos, columnas sin apoyo, losas sin cerrar): son avisos, no errores | Pestaña *Revisión de geometría (N)* en las tablas de Modelo, una fila por problema con el ícono `aviso` en `aviso_texto`, los elementos y el detalle; *Ver* (`encuadrar`) va al piso, elige el elemento, marca el punto en la planta con un círculo punteado en `aviso_texto` y lo acerca. No interrumpe ni abre ventanas | `gui.revision.PanelRevision`, `EstadoEdificio.marcar` | aprobado el 04/12/2026 (muestra de la Idea 5) |
| Ayuda de una herramienta o de un control (qué espera y cómo se usa) | Ícono universal de ayuda «?» (`ayuda` del catálogo, 16 px, en `texto_3` y en `acento` con el mouse encima) junto al título del panel, que muestra el texto con solo pasar el mouse, sin clic. No se escribe la ayuda en el panel. La frase en la barra de estado («Elegí… · Esc cancela», zona 9) queda para cuando una herramienta espera que se elija algo en el dibujo (*Editar armado*) | `avisos.IconoAyuda`, `dibujo.AYUDAS` | aprobado el 03/12/2026 (pedido de Jerónimo: más minimalista) |
| Hay elementos dimensionados que no cumplen la norma (edificio, etapa Dimensionamiento) | Botón en la barra de la etapa (zona 2) con el ícono `aviso` y la cantidad, en `negativo`, que solo aparece si algo no cumple; abre la ventana emergente *Resolver no cumplimientos* (por qué no cumple y soluciones calculadas). Además, cada elemento se pinta en la planta y el 3D en `ok`, `negativo` o `texto_3` según cumpla, no cumpla o no tenga diseño. No interrumpe ni abre ventanas por su cuenta | `Ventana.b_resolver` (U7, paso 5) | aprobado el 16/12/2026 (muestra en `gui/dimensionamiento-edificio/`) |
| Parte de una carga en planta no llega a ningún apoyo (cae fuera de las losas, en un hueco o en una losa que no se reparte, U19) | El rótulo de la carga en la planta suma «sin apoyo N kN» con el borde en `negativo` (como la losa que no se reparte) y Propiedades suma el renglón *Sin apoyo* en `negativo` en *Se reparte a*, con el motivo en la ayuda emergente. No interrumpe ni abre ventanas | `PlantaEdificio._cargas_planta`, `PropiedadesEdificio._carga_planta` | aprobado el 23/12/2026 |
| Cómo se maneja una vista al entrar en ella (ayuda de navegación del 3D) | Mensaje en la barra de estado (zona 9) durante 8 s; nunca un texto fijo sobre el dibujo (zona 6) | `statusBar().showMessage(Vista3D.AYUDA, 8000)` en `Ventana.mostrar_vista` | aprobado el 04/12/2026 |

## 4. Registro de herramientas e íconos

Todo botón, desplegable o ventana de la interfaz figura acá con su zona, su etapa y su ícono del catálogo. Un aporte que agrega uno lo suma en el mismo PR; uno que quita uno lo borra. Estado: **hecho** (está en el código), **aprobado** (diseño acordado, falta el código) o **pendiente** (registrado, falta el motor o el diseño).

### Zona 1 · Fila superior (transversal)

| Control | Ícono | Código | Estado |
|---|---|---|---|
| Logo y menú Archivo | logo | `Ventana` | hecho |
| Guardar, Abrir, Deshacer, Rehacer (Idea 3) | `guardar`, `abrir`, `deshacer`, `rehacer` | `Ventana.botones_rapidos` | hecho |
| Tipo de proyecto, Edificio o Estructura de barras (Idea 10; rótulo, no control) | `plantas`, `barras` | `Ventana.tipo_proyecto`, `Ventana._pintar_tipo` | hecho |
| Etapas | `modelo`, `cargas_planta`, `momento_flector`, `armadura`, `memoria` | `etapas.ICONOS` | hecho (Memoria desde el 22/12/2026, U10) |
| Flechas entre etapas: en `acento` hasta la activa y en `borde_fuerte` lo que falta | dibujada (`controles.FlechaEtapa`) | `Ventana.flechas_etapa` | hecho (aprobado con maqueta el 22/12/2026) |
| Buscar (Ctrl+K) | `buscar` | `Ventana` | hecho |
| Calcular (F5): ícono, nombre, punto de estado del cálculo y atajo; con la ventana angosta, ícono y punto | `calcular` | `Ventana.b_calcular`, `controles.BotonCalcular` | hecho (con nombre y estado desde el 22/12/2026) |
| Minimizar, Maximizar o Restaurar, Cerrar | `minimizar`, `maximizar`, `restaurar`, `cerrar` | `marco` | hecho |

### Zona 2 · Barra contextual

| Control | Etapa | Ícono | Código | Estado |
|---|---|---|---|---|
| Vista: Planta, Frente, 3D | todas | `vista_planta`, `vista_alzado`, `vista_3d` | `Ventana.selector_vista` | hecho |
| Paralela, Perspectiva | todas, en 3D | `proyeccion_paralela`, `proyeccion_perspectiva` | `Ventana` | hecho |
| Piso (lista con el nivel a la derecha y *Gestor de plantas* al pie, 22/12/2026), Plantas, Subir, Bajar | Modelo, Cargas | `plantas`, `subir`, `bajar` | `Ventana.combo_planta`, `ICONO_PLANTAS` | hecho |
| Caso: total, gravitatorias y laterales, con el valor del piso a la derecha (22/12/2026) | Cargas | — (desplegable) | `Ventana.combo_caso`; ofrece Wx, Wy y H solo si el edificio los usa (`edificio.casos_vista`) | hecho |
| Combinaciones del edificio (U5): botón solo con ícono junto al caso que abre la ventana *Combinaciones del edificio*; también *Combinaciones del edificio* en el buscador (Ctrl+K), que pasa a Cargas | Cargas (edificio) | `combinaciones` | `Ventana.b_combinaciones`, `Ventana.editar_combinaciones`, `etapas.CONTROLES_BARRA` | hecho (entrada 2026-12-22-08) |
| Calco (Idea 5, M30): lista desplegable (P4) con una opción por capa, que se muestra u oculta sin cerrar la lista, y *Quitar el calco* (un Ctrl+Z). Solo si la planta que se ve tiene calco | Modelo (edificio, en planta) | `capas`; opciones `capas` y `borrar` | `Ventana.b_calco`, `EstadoEdificio.calco_oculto` | hecho |
| Diagrama M, V, N, δ, cada ícono con su letra (22/12/2026); en un edificio se ven en la planta y en 3D. Con una envolvente, δ se apaga: cada combinación tiene su deformada | Cálculo | `momento_flector`, `cortante`, `axil`, `deformada` | `ventana.ICONOS_DIAGRAMA`, `LETRAS_DIAGRAMA`, `gui.diagramas_planta` | hecho |
| Plano local x-y (Mz, Vy) o x-z (My, Vz), solo en un edificio (U6) | Cálculo | `plano_xy`, `plano_xz` | `ventana.ICONOS_PLANO`, `escena3d.PLANOS` | hecho (22/12/2026) |
| *Pórtico*: desplegable con ícono, todo el edificio o el pórtico de un eje mirado de frente, con la flexión en su plano (U6). Desde la planta, elegir un pórtico pasa a su vista de frente y volver a la planta vuelve a todo el edificio | Cálculo | `vista_3d`, `vista_alzado` | `ventana.combo_portico`, `escena3d.portico` | hecho (22/12/2026) |
| Combinación: primero la envolvente ELU (y la ELS si hay propias de servicio), que es lo que se ve al calcular; después resistencia (ELU), servicio (ELS) si hay propias y casos solos, con nombre corto (22/12/2026) | Cálculo | — (desplegable) | `Ventana.combo`, `nervi.rotulos` | hecho |
| Segundo orden P-Δ (#19, muestra aprobada el 23/12/2026 en `gui/p-delta/`): botón solo con ícono, prendido o apagado, junto a la combinación. Prende el análisis P-Δ de las combinaciones, se guarda en el proyecto (un Ctrl+Z) y calcula de nuevo si ya había resultados; los diagramas, tablas y Propiedades pasan a segundo orden con la comparación contra el primero, y la etiqueta del dibujo suma «· P-Δ». Pasar la carga crítica se avisa como un error del cálculo (§3.1). Solo en edificios | Cálculo (edificio) | `p_delta` | `Ventana.b_pdelta`, `Ventana._segundo_orden`, `Proyecto.poner_segundo_orden` | hecho (entrada 2026-12-23-13) |
| Valores | Cálculo | `valores` | `Ventana.b_valores` | hecho |
| Norma | Dimensionamiento | `norma` | `Ventana.b_norma`, `combo_norma` | hecho |
| Dimensionar (edificio; F6, también en el menú *Calcular*): botón principal solo con ícono que dimensiona vigas y columnas | Dimensionamiento | `dimensionar` | `Ventana.b_dimensionar`, `Ventana.dimensionar_edificio` | hecho (U7, paso 2) |
| Resolver no cumplimientos (edificio): ícono `aviso` con la cantidad, solo si algo no cumple (§3.1) | Dimensionamiento | `aviso` | `Ventana.b_resolver`, `Ventana.resolver_no_cumplimientos` | hecho (U7, paso 5) |
| Editar armado (Idea 12, edificio): con una viga elegida abre la ventana *Armado de viga*; si no, espera que se elija una en la planta o el 3D (P1: cursor en cruz, la viga bajo el mouse resaltada en la planta, «Elegí la viga a editar · Esc cancela» en la barra de estado). También con doble clic en una viga de la pestaña *Diseño del edificio* | Dimensionamiento | `editar_armado` | `Ventana.b_editar_armado`, `gui.armado.ElegirArmado` | hecho (entrada 2026-12-22-04) |

### Zona 3 · Barra de dibujo

Una herramienta nueva entra en uno de los grupos de `ventana.GRUPOS_EDIFICIO` o `ventana.GRUPOS_BARRAS`; no se agrega suelta. *Borrar* (`borrar`, `Ventana.b_borrar`, hecho el 22/12/2026) borra lo elegido, como Supr.

| Control | Etapa | Ícono | Código | Estado |
|---|---|---|---|---|
| Seleccionar | Modelo, Cargas | `seleccionar` | `dibujo.HERRAMIENTAS` | hecho |
| Eje, Columna, Viga, Losa, Muro | Modelo (edificio) | `ejes`, `columnas`, `vigas`, `losas`, `muros` | `dibujo.HERRAMIENTAS` | hecho |
| Hueco (#148): clic dentro de un paño sin losa cerrado por vigas y muros (el paño entero es hueco) o, dentro de una losa, vértice por vértice como *Losa*; un Ctrl+Z por hueco. En la planta, contorno continuo y cruz en diagonal sin relleno, con nombre y área (convención de los planos de estructura, P10); la losa no se pinta adentro. Se elige, mueve, copia y borra como los demás elementos; pestaña y sección *Huecos* en Modelo; en 3D la losa se dibuja sin el hueco | Modelo (edificio) | `abertura` | `dibujo.HERRAMIENTAS`, `PlantaEdificio._huecos` | hecho |
| Punto fijo de la columna (#144, maqueta aprobada el 16/12/2026, `gui/punto-fijo/`): desplegable *Punto fijo* con ícono en el panel de la herramienta Columna (*Automático*: interiores por el centro, de borde por la cara exterior y de esquina por la esquina, según los ejes extremos; Espacio pasa al siguiente) y la columna nueva punteada con la marca del punto fijo (círculo con cruz en el acento); en Propiedades de una columna, *Punto fijo* y, con varios tramos, *Alinear tramos* (al punto fijo o al eje); en la planta, nueve tiradores sobre la columna elegida (el lleno es el punto fijo; un clic en otro lo cambia en un Ctrl+Z: ese punto queda donde estaba el anterior y la columna se acomoda) | Modelo (edificio) | `fijo_auto`, `fijo_centro`, `fijo_xm`, `fijo_xp`, `fijo_ym`, `fijo_yp`, `fijo_xm_ym`, `fijo_xp_ym`, `fijo_xm_yp`, `fijo_xp_yp` | `dibujo.PanelHerramienta`, `dibujo.NOMBRES_FIJO`, `PlantaEdificio.tiradores`, `PropiedadesEdificio._punto_fijo` | hecho |
| Nudo, Barra, Apoyo | Modelo (barras) | `nudos`, `barras`, `apoyos` | `dibujo_calculo.HERRAMIENTAS_CALCULO` | hecho |
| Puntual, Repartida | Cargas (barras) | `carga_puntual`, `carga_repartida` | `dibujo_calculo.HERRAMIENTAS_CALCULO` | hecho |
| Carga puntual, Carga lineal y Carga en zona (U19, maqueta aprobada el 23/12/2026, `gui/cargas-lineales-zonas/`): la puntual con un clic, la lineal con dos (encadenadas como un tabique, con q al inicio y al fin; vacío es uniforme) y la zona como una losa (clic en un paño o vértice por vértice); caso y valor en el panel de la herramienta; un Ctrl+Z por carga. Se ven solo en Cargas; las de Modelo, solo en Modelo | Cargas (edificio) | `carga_puntual`, `carga_lineal_losa`, `carga_zona` | `dibujo.HERRAMIENTAS`, `dibujo.CARGAS_PLANTA`, `etapas.herramienta_visible`, `PlantaEdificio._cargas_planta` | hecho |
| Enganches (lista, Idea 2; en grupos *Puntos*, *Sobre elementos* y *Guías* desde el 22/12/2026) | Modelo, Cargas | `enganches` y `enganche_*` | `ventana.MenuEnganches`, `dibujo.ENGANCHES` | hecho |
| Orto (F8) | Modelo, Cargas | `orto` | `ICONOS_ENGANCHE` | hecho |
| Grilla de ejes (Idea 5, M14): abre su ventana emergente con vista previa en la planta | Modelo (edificio) | `grilla_ejes` | `dibujo.HERRAMIENTAS`, `gui.generacion.DialogoGrilla` | hecho |
| Vigas automáticas y Losas automáticas (Idea 5, M15 y M16): vista previa punteada en la planta y *Agregar N* en el panel de la herramienta (o Enter), un solo Ctrl+Z | Modelo (edificio) | `vigas_auto`, `losas_auto` | `dibujo.HERRAMIENTAS`, `DibujoEdificio.agregar_automaticos` | hecho |
| Seleccionar con ventana y cruce, Shift suma y Ctrl quita (Idea 5, M1); Propiedades de varios (M3) | Modelo (edificio) | `seleccionar` | `PlantaEdificio.elegir_en_rectangulo`, `EstadoEdificio.elegir_varios`, `PropiedadesEdificio._varios`, `nervi.seleccion` | hecho |
| Mover y Copiar lo elegido (Idea 5, M4 y M5): punto base y destino con enganche y entrada numérica, vista previa a trazos; Mover vuelve a Seleccionar, Copiar sigue copiando | Modelo (edificio) | `mover`, `copiar` | `dibujo.HERRAMIENTAS`, `DibujoEdificio._transformar`, `ModeloFisico.mover`, `copiar` | hecho |
| Articulación (U5, muestra aprobada el 22/12/2026 en `gui/vinculos-combinaciones/`): clic sobre una viga cerca de su punta articula o vuelve continuo ese extremo, un Ctrl+Z por clic; el extremo bajo el mouse se resalta en el acento. En la planta (Modelo), convención de los planos de estructura (P10): círculo hueco en la cara del apoyo para cada extremo articulado (vigas, y base o cabeza de columnas, desplazado en diagonal) y el símbolo del vínculo con la fundación (empotrado o articulado con el terreno rayado, elástico con resorte; variante A del catálogo) junto a columnas y muros que no están empotrados. En Propiedades, *Vínculo con la fundación* (Empotrado, Articulado, Elástico con sus seis resortes en kN/m y kN·m/rad; Elástico no cambia nada hasta escribir un resorte mayor que cero, P7) y *Extremos* (vigas: Extremo 1 y 2 con la columna que lo apoya; columnas: Base y Cabeza), con botones segmentados de ícono y texto; los mismos datos en las tablas (*Vínculo*, *Art. 1*, *Art. 2*, *Art. base*, *Art. cabeza*) y en la ventana *Columna* | Modelo (edificio) | `articulacion`; `vinculo_empotrado`, `vinculo_articulado`, `vinculo_elastico`, `extremo_continuo`, `extremo_articulado`, `base_continua`, `base_articulada`, `cabeza_continua`, `cabeza_articulada` | `dibujo.HERRAMIENTAS`, `DibujoEdificio.articular`, `dibujo.punto_rotula`, `PropiedadesEdificio._vinculo`, `PropiedadesEdificio._extremos`, `PlantaEdificio._rotulas`, `PlantaEdificio._vinculos`, `edificio.cambios_de` | hecho (entrada 2026-12-22-08) |
| Elegir por filtro (Idea 5, M2), ventana chica que se abre desde el ícono del título del árbol (22/12/2026; antes, al pie de Propiedades): tipo, sección, material y pisos, y *Elegir N* | Modelo (edificio) | `filtro` | `edificio.FiltroElementos`, `Ventana.b_filtro`, `seleccion.filtrar` | hecho |
| Resto del Modelo esencial (Idea 5: M26, M36, M37) | Modelo | `medir`, `planta_tipo`, `reemplazar` | — | aprobado en muestra (04/12/2026), en tandas (U8) |
| Cotas en la planta (Idea 1, parte de M25; lámina 1 de usabilidad aprobada el 22/12/2026, muestra en `gui/cotas/`): cotas entre ejes paralelos encadenadas abajo (ejes verticales) y a la derecha (horizontales), con trazo oblicuo a 45°, valor con coma decimal paralelo a la línea y, con tres ejes o más, la cota total en una segunda línea; luz de cada viga (`L = 6,00`) debajo de ella, salvo en Cálculo, donde van los diagramas (P10). Se muestran u ocultan con el botón *Cotas* del lienzo (abajo a la derecha, sobre el cuadro de coordenadas y escala, con el estilo de los botones de zoom; pedido el 23/12/2026), con *Ver > Cotas* (casilla) o con *Preferencias > Interfaz > Cotas en la planta*; los tres son el mismo ajuste, encendido por defecto | Todas (planta del edificio) | `cotas` | `nervi.gui.cotas`, `cotas.BotonCotas`, `PlantaEdificio._cotas`, `Ventana.mostrar_cotas` | hecho (entrada 2026-12-23-11) |
| Cotas a mano y medición rápida (Idea 1, resto de M25 y M26) | Modelo | `medir` | — | pendiente (U9) |

### Zona 4 · Riel de menús (transversal)

Un botón por menú, con los íconos de `estilo.ICONOS_MENU` (`nervi.gui.riel`). Las acciones llevan el ícono de `ventana.ICONOS_ACCION`. Hecho el 22/12/2026.

| Menú | Qué lleva |
|---|---|
| Archivo | Nuevo proyecto (Ctrl+N, abre la pantalla de inicio), Abrir, Abrir reciente, Abrir ejemplo, Guardar, Guardar como; *Intercambio*: Importar DXF, Exportar resultados; Configuración del proyecto, Salir |
| Editar | Deshacer, Rehacer; Seleccionar todo el piso, Seleccionar por filtro; Mover, Copiar, Articular un extremo de viga, Borrar lo elegido; Buscar |
| Ver | *Vista*; *Diagramas*; Paneles, Restablecer distribución |
| Modelo | Edificio: Gestor de plantas, Grilla de ejes, Vigas y Losas automáticas, Materiales y secciones, Revisión de geometría. Barras: sus tablas |
| Cargas | Edificio: Cargas por piso, Viento por piso, Combinaciones del edificio. Barras: casos, cargas y combinaciones. Norma de cargas |
| Calcular | Calcular (F5), Análisis modal y espectral (barras), Dimensionar vigas y columnas (F6), Revisar el modelo |
| Memoria | Vista previa, Exportar (Ctrl+P), Datos de la carátula |
| Ayuda | Primeros pasos (F1), Atajos de teclado, Abrir ejemplo, Informar un error, Acerca de; *Para desarrolladores* (apagado por defecto) |

### Zona 6 · Superpuestos del lienzo

| Control | Esquina | Código | Estado |
|---|---|---|---|
| *Mostrar* Físico, Analítico, Ambos (Idea 10) | arriba a la izquierda, solo 3D del edificio en Cálculo | `gui.vista3d`, `escena3d.MOSTRAR` | hecho |
| *Vista alámbrica* del edificio (26/12/2026, muestra `gui/volumenes-material/`): botón solo con ícono, prendido o apagado, al final del grupo de zoom y encuadre; por defecto apagado (vista sólida por material). Mismo ajuste que *Ver › Vista alámbrica* y *Preferencias › Interfaz* | arriba a la derecha, planta y 3D del edificio, todas las etapas | `navegacion.BotonesNavegacion.agregar_alambrica`, `Ventana.mostrar_alambrica` | hecho |
| Acercar, Alejar, Encuadrar (y Cargas en 3D) | arriba a la derecha | `navegacion`, `vista3d` | hecho |
| Etiqueta del piso o del diagrama | abajo a la izquierda | `edificio.PlantaEdificio`, `vista2d`, `vista3d` (`QLabel#etiqueta_lienzo`) | hecho (el 3D usa la etiqueta chica desde la Idea 9, 04/12/2026) |
| Brújula (cubo de vistas, Idea 8) y escala | abajo a la derecha | `gui.brujula`; íconos `vista_inicial`, `girar_antihorario`, `girar_horario`, `mas_opciones` | hecho (cubo de vistas desde el 03/12/2026) |

### Zona 8 · Tablas

| Control | Etapa | Ícono | Código | Estado |
|---|---|---|---|---|
| Tablas del edificio: Pisos, Columnas, Vigas, Losas, Muros y *Más ▾* (Ejes, Huecos, Materiales, Secciones); la pestaña sigue a lo elegido en el árbol o la planta (22/12/2026) | Modelo, Cargas | — | `edificio.TablasEdificio` | hecho |
| Agregar, Eliminar y Exportar a planilla (`.xlsx`, una hoja por tabla), a la derecha de cada tabla; también *Archivo › Intercambio › Exportar tablas a planilla* (22/12/2026) | Modelo, Cargas | `agregar`, `quitar`, `exportar`; menú, `tabla` | `edificio.EditorFisico`, `Ventana.exportar_tablas`, `nervi.planilla` | hecho |
| Vigas, Columnas y Muros con sus esfuerzos, pestañas de primer nivel, y la columna *Gobierna* con una envolvente; la ayuda de cada número dice su combinación (22/12/2026) | Cálculo (edificio) | — | `resultados_edificio.PanelResultadosEdificio` | hecho |
| Pestaña *Cargas en planta* (U19): nombre, tipo, caso, valor (y al fin, en la lineal), puntos, dónde cae, largo o área y resultante; se editan el nombre, el caso, los valores y los puntos | Cargas (edificio) | — | `edificio.COLUMNAS["cargas"]`, `etapas.TABLAS_EDIFICIO` | hecho |
| Con P-Δ prendido (#19): columna *Ampl. \|M\| P-Δ* en Vigas, Columnas y Muros y pestaña *Segundo orden* (por piso: ΣP, deriva en primer orden y con P-Δ, amplificación y `1/(1 - Q)` para comparar, de la combinación que se ve); sin P-Δ la pestaña no se ve | Cálculo (edificio) | — | `PanelResultadosEdificio._comparacion`, `_recargar_segundo_orden`, `nervi.amplificacion` | hecho (entrada 2026-12-23-13) |
| Pestaña *Revisión de geometría (N)* (Idea 5, M32): problemas con *Ver* por fila | Modelo (edificio) | `aviso`, `encuadrar` | `gui.revision.PanelRevision`, `etapas.TABLAS_EDIFICIO` | hecho |
| *Tolerancia* y *Fusionar N nudos cercanos* (Idea 5, M33), en la esquina de la barra de pestañas mientras se ve la revisión; un solo Ctrl+Z | Modelo (edificio) | `fusionar` | `gui.revision.EsquinaRevision` | hecho |
| Pestaña *Diseño del edificio* (U7, paso 3): una fila liviana por viga y tramo de columna de la planta que se ve (sección, armadura resumida y relación en `ok`, `negativo` o `texto_3`), elegir una fila elige en la planta y al revés; doble clic abre sus verificaciones con el artículo de la norma; al pie, el estado del diseño | Dimensionamiento (edificio) | — | `gui.diseno_edificio.PanelDisenoEdificio`, `DialogoVerificaciones` | hecho |

### Zona 9 · Barra de estado (transversal)

| Control | Ícono | Código | Estado |
|---|---|---|---|
| Estado del cálculo: punto y texto. Ámbar (`pendiente`) sin calcular o desactualizado, verde (`ok`) al día, sin punto con el modelo vacío | dibujado (`controles.PuntoEstado`) | `Ventana.punto_estado`, `lbl_estado`, `controles.EstadoCalculo` | hecho (22/12/2026) |
| Unidades: abre *Configuración del proyecto › Unidades* | — | `Ventana.b_unidades`, `controles.BotonPie` | hecho (22/12/2026) |
| Propuestas de la IA pendientes: solo con el asistente oculto en el riel (*Preferencias › Interfaz*); abre el panel | `ia` | `Ventana.b_propuestas` | hecho (22/12/2026) |
| Normas de cargas y de hormigón: abre *Configuración del proyecto › Normas* | `norma` | `Ventana.b_normas`, `controles.BotonPie` | hecho (22/12/2026) |

### Zona 10 · Ventanas emergentes

| Ventana | Etapa | Código | Estado |
|---|---|---|---|
| Pantalla de inicio (propuesta K): tipo de proyecto, normas y unidades, *Crear proyecto* (`nuevo`), *Abrir* (`abrir`), *Desde un DXF* (`importar`), recientes, ejemplos, *Volver al proyecto*, Preferencias (`preferencias`) y Primeros pasos (`ayuda`). Se superpone a toda la ventana con el fondo animado de [`diseno-interfaz.md`](diseno-interfaz.md) §Pantalla de inicio | transversal | `gui.inicio.PantallaInicio`, `Ventana.mostrar_inicio` | hecho (22/12/2026, entrada 2026-12-22-17) |
| Preferencias, Configuración del proyecto | transversal | `ajustes` | hecho |
| Importar DXF | Modelo | `gui.importar` (`DialogoImportarDXF` en Estructura de barras; `DialogoCalcoDXF` en Edificio) | hecho. En un edificio cada capa queda de calco o no se usa; ejes, columnas, vigas y muros están en la lista, apagados, hasta la tarea C13. Los avisos van en una lista *Avisos (N)* con el ícono `aviso`, como la revisión de geometría, y la ayuda en el ícono «?» de la cabecera (§3.1), en los dos diálogos. Solo se lee DXF en texto: la ayuda lo dice y un DWG da el aviso *No se pudo importar el DXF* (`avisos.aviso`) que pide exportarlo a DXF (#158) |
| Gestor de plantas | Modelo | `edificio.GestorPlantas` | hecho |
| Grilla de ejes (Idea 5, M14) | Modelo | `gui.generacion.DialogoGrilla` | hecho |
| Columna completa (Idea 6): doble clic sobre una columna de la planta o *Columna completa…* de Propiedades | Modelo (`etapas.EMERGENTES`) | `gui.columna.DialogoColumna` | hecho, parte hormigón (U4, 08/12/2026); punto fijo con selector de nueve puntos y *Alinear tramos* (#144, 16/12/2026) |
| Combinaciones del edificio (U5): *Origen* De la norma (lectura, con la norma y su artículo) o *Propias*, que parte de las de la norma; tabla con nombre, estado límite (Resistencia o Servicio) y un factor por caso; *Agregar*, *Duplicar*, *Subir*, *Bajar*, *Quitar* y *Traer las de la norma*. Trabaja sobre una copia (P3): *Aplicar* o *Aceptar* guardan en un Ctrl+Z (`Proyecto.editar_edificio`, sin tocar la masa modal) y un valor inválido no cambia nada y deja el motivo al pie en `aviso` con «✕», como en *Columna*. El árbol de Cargas marca las propias con *propia* | Cargas (`etapas.EMERGENTES`) | `gui.combinaciones.DialogoCombinaciones`, `combinaciones.leer_filas`, `Proyecto.combinaciones_norma_edificio` | hecho (entrada 2026-12-22-08) |
| Vista previa de una propuesta de la IA (solo en las del modelo de barras; las del edificio, el diseño o la dinámica se revisan por su resumen en la tarjeta) | transversal (panel del asistente) | `gui.asistente` | hecho |
| Configurar en mi IA (registra `nervi-mcp` en la app de IA elegida: Claude Desktop, Claude Code, Gemini CLI, Cursor, VS Code, LM Studio u otra, con copiar configuración) | transversal (panel del asistente, también en el buscador) | `gui.asistente.DialogoConfigurarIA`, `ia.clientes` | hecho (muestra aprobada el 14/12/2026). Solo agrega la entrada `nervi` al archivo de la app elegida, deja `.bak` y no toca un archivo con JSON inválido; el resultado va a la barra de estado y los errores por `avisos` (§3.1) |
| Armado de viga (Idea 12): ◀ ▶ y lista para recorrer las vigas, herramientas *Seleccionar*, *Positiva*, *Negativa*, *Montaje*, *Estribos*, *Refuerzo* y *Corte* sobre el alzado editable con tiradores, *Deshacer* y *Rehacer* propios, *Proponer armado*, *Optimizar acero* e *Igual a…*; diagrama `Mu` contra `φMn`, secciones de control (A–A, B–B y las que se agregan), tabla de barras y estribos editable, verificaciones con su artículo (doble clic: corte en ese lugar) y acero en kg y kg/m³ contra la propuesta. *Aplicar* guarda un Ctrl+Z por viga cambiada (`Proyecto.editar_armado`); los errores de edición van al pie en `aviso` con «✕», como en *Columna* | Dimensionamiento | `gui.armado.DialogoArmado`, `nervi.design.armado` | hecho (entrada 2026-12-22-04, maqueta aprobada en `gui/armado/`) |
| Resolver no cumplimientos (edificio; muestra v3 con *Resolver todo* aprobada el 22/12/2026): problemas agrupados por sección (misma sección, mismo problema) con *Resueltos N de M*; *Qué pasa* en palabras con el detalle técnico (verificaciones y artículos) desplegable; miniplanta del piso con lo que cambia; soluciones como tarjetas (sección nueva sobre la anterior, relación, hormigón que suma y armadura) que aparecen a medida que el motor las calcula en un hilo aparte, con la **recomendada** (la menor sección que cumple) marcada y *A mano*; *Aplicar …* en un solo Ctrl+Z (excepción de P6), pasa al problema siguiente y deja *Deshacer*. **Resolver todo** aplica la recomendada a cada grupo por rondas, recalculando después de cada cambio, con *Detener*, resultado y *Deshacer todo* (un solo Ctrl+Z) | Dimensionamiento | `gui.resolver.DialogoResolver`, `nervi.design.soluciones` (`preparar`, `probar`, `recomendada`, `grupos`, `resolver_todo`), `Proyecto.aplicar_solucion`, `Proyecto.aplicar_resolver_todo` | hecho (U7, paso 5; v3 el 22/12/2026) |
| Exportar memoria en PDF (Ctrl+P) | Memoria (botón primario) y transversal con Ctrl+P | `nervi.memoria`, `gui.memoria.EtapaMemoria` | hecho (error E2 corregido el 03/12/2026; etapa Memoria con vista previa, entrada 2026-12-22-07) |
| Pantalla de carga al iniciar (Idea 4) | transversal, antes de la ventana | `gui.pantalla_carga` | hecho |
| Aviso de error inesperado (ningún fallo en silencio) | transversal | `gui.app.avisar_errores` | hecho |

Los paneles (Árbol, Propiedades, Tablas, Asistente de IA, Consola Python) están en [`diseno-interfaz.md`](diseno-interfaz.md) §Paneles acoplables; la distribución de fábrica de la Idea 11 (Propiedades debajo del árbol, a la izquierda) está hecha desde el 03/12/2026 y no cambia las zonas.

## 5. Dónde va algo nuevo

Antes de escribir código, respondé en orden:

1. **¿En qué etapa se usa?** Si cambia el modelo o las cargas, en Modelo o Cargas. Si muestra resultados, en Cálculo. Si diseña o verifica, en Dimensionamiento. Si sirve en todas (abrir, guardar, buscar, ajustes), es transversal y va en la zona 1, 4 o 9, o en un menú.
2. **¿Qué es?** Un modo de trabajo sobre el dibujo es una herramienta (zona 3, solo si la etapa edita). Algo que cambia qué se ve, o una acción de la etapa, es un control de la barra contextual (zona 2). Una colección es una sección del árbol (5) y, si se edita en lista, una tabla (8). Los datos de un elemento van en Propiedades (7). Un trabajo largo o con mucha información es una ventana emergente (10).
3. **¿Qué patrón usa?** Uno de P1 a P8.
4. **¿Qué ícono lleva?** Uno del catálogo; si falta, se suma al catálogo con su muestra ([`iconos.md`](iconos.md)).
5. **¿Se declara en `etapas.py`?** Toda herramienta, sección del árbol, tabla, columna o control de la barra contextual que dependa de la etapa se declara ahí y `Ventana._aplicar_etapa` la muestra solo en su etapa.

Si la respuesta no entra en ninguna zona o patrón, no se fuerza: se propone el cambio de la guía con una muestra visual.

## Lista de control

La plantilla de PR ([`.github/pull_request_template.md`](../.github/pull_request_template.md)) la trae en la sección **Interfaz**. Todo PR que toque `python/nervi/gui/` la completa (o escribe «no aplica»):

- [ ] Lo nuevo está en una zona y una etapa de esta guía, y lo sumé al [registro](#4-registro-de-herramientas-e-íconos) (o lo quité, si se fue).
- [ ] Lo que depende de la etapa está declarado en `etapas.py` y se ve solo en su etapa; solo Modelo y Cargas editan.
- [ ] Usa un patrón de interacción de la guía (P1 a P8): Esc cancela, una sola elección, cada cambio es un Ctrl+Z.
- [ ] Los botones de las barras van solo con ícono del catálogo, con nombre y atajo en la ayuda emergente y el nombre accesible.
- [ ] Toma su estilo de `estilo.py` en los dos temas, sin colores sueltos ni aspecto nativo, y mostré una muestra visual antes si cambia el diseño.
- [ ] No sube el ancho ni el alto mínimo de la ventana (`tests/test_gui_ventana_chica.py`).
- [ ] Si dibuja elementos, deformadas o diagramas, sigue la convención técnica de la profesión antes que los colores de Nervi (P10).
- [ ] Si avisa algo a la persona, usa un mecanismo de [§3.1](#31-avisos-al-usuario). Si es uno nuevo, se lo mostré al responsable antes y lo sumé a la tabla con su visto bueno (P9).
- [ ] Actualicé esta guía, [`diseno-interfaz.md`](diseno-interfaz.md) y [`iconos.md`](iconos.md) si cambian.

## Cómo se cambia esta guía

Esta guía cambia como la línea de diseño: con una muestra visual en los dos temas (la lámina actualizada o una maqueta), acordada con el responsable del proyecto y en el mismo PR que el código que la usa. Lo acordado se anota con la fecha en la sección que cambia. Los ajustes que solo actualizan el registro (un control nuevo que ya sigue la guía) no necesitan muestra aparte.
