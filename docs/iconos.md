# Catálogo de íconos

_Creado el 2026-11-27, entrada [2026-11-27-01](bitacora/2026-11-27-01-catalogo-de-iconos.md)._

Todos los íconos de la interfaz salen de un único lugar: [`python/nervi/gui/iconos.py`](../python/nervi/gui/iconos.py). Ahí están los que la aplicación ya muestra y los **reservados** para las fases de la hoja de ruta, con la fase o el issue que los necesita. Cualquier aporte que necesite un ícono lo toma de este catálogo; no dibuja uno propio dentro de su módulo.

![Catálogo de íconos, tema claro](img/iconos-claro.png)

La lámina en tema oscuro está en [`img/iconos-oscuro.png`](img/iconos-oscuro.png). Un punto azul marca los íconos que ya están en uso.

## Cómo se usa

```python
from nervi.gui import estilo, iconos

# Botón con sus tres estados: reposo (texto_2), marcado (acento) y deshabilitado.
boton.setIcon(iconos.qicon("vista_3d", estilo.actual, 20, boton.devicePixelRatioF()))
boton.setIconSize(QSize(20, 20))
boton.setToolTip(iconos.CATALOGO["vista_3d"].nombre)

# Imagen suelta en un color del tema.
etiqueta.setPixmap(iconos.pixmap("aviso", estilo.AVISO_TEXTO, 16, etiqueta.devicePixelRatioF()))

# SVG en texto, para la hoja de estilos o un archivo.
texto = iconos.svg("memoria", estilo.TEXTO_2, 24)
```

- `CATALOGO[clave]` devuelve un `Icono` con `nombre` (para la ayuda emergente y el nombre accesible), `grupo`, `cuerpo` (los trazos SVG), `uso` y `en_uso`.
- `pixmap()` guarda en caché cada combinación de ícono, color, tamaño y escala de pantalla.
- Al cambiar de tema, volvé a pedir los íconos con el tema nuevo (como hace `VentanaPrincipal._iconos_riel`).

## Reglas de la familia

Son las de la barra lateral, aprobadas el 19/11/2026 junto con la [línea de diseño](diseno-interfaz.md):

- **Grilla de 24 × 24** (`viewBox="0 0 24 24"`), con un margen de unas 2 unidades. Solo trazo, sin relleno, con puntas y uniones redondeadas. Los íconos del árbol del modelo conservan su grilla original de 16 (campo `rejilla`) para verse exactamente igual que antes.
- **Columna, viga y losa** (rediseñadas en la grilla de 24, aprobadas el 23/12/2026): siguen el dibujo de los planos (P10). La columna es la sección llena con sus ejes; la viga, un tramo en planta rayado; la losa, el paño con la doble flecha de su dirección de trabajo.
- **Trazo de 1,7 unidades**, que se ve de 1,7 px a 24 px y de 1,4 px a 20 px. A 16 px o menos se engrosa a 2,1 unidades para que la línea siga midiendo 1,4 px, como en el árbol.
- **Tamaños:** 24 px en la barra lateral, 20 px en botones de herramientas, 18 px en botones agrupados (`segmento`), 16 px en árboles, tablas y menús.
- **Color siempre del tema** de [`estilo.py`](../python/nervi/gui/estilo.py): `texto_2` en reposo, `acento` activo o marcado, `deshabilitado` inactivo. Los estados usan sus colores (`ok`, `negativo`, `aviso_texto`). Nunca un color fijo dentro del cuerpo del ícono.
- **Vínculos y extremos (U5, aprobado el 22/12/2026):** dos variantes. La **A** (en uso) sigue la convención de los planos de estructura (P10): terreno rayado bajo el empotramiento y el apoyo articulado, resorte para el elástico, y círculo hueco para el extremo articulado; va en botones, Propiedades, la planta y los dibujos. La **B** (`*_macizo`, reservada) es maciza para leerse a 16 px en el árbol. Como la familia es solo trazo, lo macizo se logra con trazos superpuestos, nunca con `fill`.
- **Dibujos propios.** No se copian íconos ni capturas de otros programas ([`AGENTS.md`](../AGENTS.md) §4).

## Cómo se agrega o se cambia un ícono

1. Si el que necesitás está **reservado**, usalo y pasalo a `en_uso=True` en el mismo PR, con el lugar donde aparece en `uso`.
2. Si no existe, agregalo al grupo que corresponda en `iconos.py`, siguiendo las reglas de arriba, y sumalo a la tabla de esta página.
3. Para cambiar el dibujo de uno en uso o agregar uno nuevo, mostrá antes una muestra en los dos temas y esperá el acuerdo, como cualquier cambio de diseño. La lámina se regenera con:

   ```bash
   python scripts/lamina_iconos.py            # escribe docs/img/iconos-claro.png y -oscuro.png
   ```

4. `tests/test_iconos.py` controla que las claves no se repitan, que los cuerpos tengan solo formas sin color ni relleno, que los íconos en uso dibujen igual que antes y que esta página liste todo el catálogo.

## Familia de cargas

Para no confundir las cargas de la planta con las de las barras, la familia sigue una regla de dibujo (aprobada el 27/11/2026 junto con el botón *Cargas* del modo Edificio, hoy la etapa *Cargas*):

- **Cargas en barras y nudos** (modo Cálculo): flechas sobre una **línea sola**, la barra: `carga_puntual`, `carga_repartida`, `carga_trapezoidal`, `momento` y `temperatura`.
- **Cargas en losas** (modo Edificio): sobre una **losa en planta**, un rectángulo, nunca sobre una línea sola: `cargas_planta` (losa con sus líneas de quiebre: cargas de superficie y su reparto, ícono de la etapa *Cargas*) y `carga_lineal_losa` (tabique sobre la losa) y `carga_zona` (zona rayada dentro de la losa). La carga puntual en la planta usa `carga_puntual`, como en la vista 2D.
- **Genéricas:** `cargas` es la sección del árbol del modelo; `combinaciones` y `envolvente`, las combinaciones.

## Lista completa

### Menús

| Clave | Nombre | Estado | Uso |
|---|---|---|---|
| `archivo` | Archivo | en uso | Barra lateral |
| `editar` | Editar | en uso | Barra lateral (flecha de deshacer) |
| `modelo` | Modelo | en uso | Barra lateral; etapa Modelo |
| `calcular` | Calcular | en uso | Barra lateral |
| `ver` | Ver | en uso | Barra lateral |
| `herramientas` | Herramientas | reservado | Menú Herramientas (se quitó el 22/12/2026) |
| `ia` | Asistente de IA | en uso | Barra lateral |
| `ayuda` | Ayuda | en uso | Barra lateral |
| `preferencias` | Preferencias | en uso | Barra lateral |

### Archivo y edición

| Clave | Nombre | Estado | Uso |
|---|---|---|---|
| `nuevo` | Nuevo | en uso | Menú Archivo; pantalla de inicio (Crear proyecto) |
| `abrir` | Abrir | en uso | Menú Archivo; barra de título (botones rápidos) |
| `guardar` | Guardar | en uso | Menú Archivo; barra de título (botones rápidos) |
| `importar` | Importar | en uso | Menú Archivo: DXF, IFC (#25, #75) |
| `exportar` | Exportar | en uso | Etapa Memoria: exportar el PDF (U10); tablas del edificio a planilla; más adelante IFC y DXF (#29, #95, #98) |
| `imprimir` | Imprimir | en uso | Etapa Memoria: abrir el PDF para imprimirlo (U10); láminas (#95) |
| `deshacer` | Deshacer | en uso | Edición gráfica (#31); barra de título (botones rápidos) |
| `rehacer` | Rehacer | en uso | Edición gráfica (#31); barra de título (botones rápidos) |
| `copiar` | Copiar | en uso | Barra de dibujo del edificio: copiar lo elegido (Idea 5, M5); edición gráfica, copiar plantas (#31, #73); *Copiar de…* e *Igual en todos* de la ventana Columna (Idea 6) |
| `borrar` | Borrar | en uso | Tablas y edición gráfica (#31); ventana Combinaciones (U5) |
| `agregar` | Agregar | en uso | Tablas y listas; ventana Combinaciones (U5) |
| `quitar` | Quitar | en uso | Tablas y listas |
| `cerrar` | Cerrar | en uso | Título de los paneles acoplables; barra de título de la ventana; diálogos |
| `minimizar` | Minimizar | en uso | Barra de título propia de la ventana |
| `maximizar` | Maximizar | en uso | Barra de título propia de la ventana |
| `restaurar` | Restaurar | en uso | Barra de título propia de la ventana (maximizada) |
| `desacoplar` | Desacoplar | en uso | Título de los paneles acoplables: desacoplar o volver a acoplar |
| `buscar` | Buscar | en uso | Paleta de comandos (fila superior) |
| `subir` | Subir | en uso | Modo Edificio: subir una planta |
| `bajar` | Bajar | en uso | Modo Edificio: bajar una planta |

### Vista y navegación

| Clave | Nombre | Estado | Uso |
|---|---|---|---|
| `seleccionar` | Seleccionar | en uso | Barras Dibujar de la planta y de la vista 2D |
| `desplazar` | Desplazar | reservado | Visor 3D y planta (#30) |
| `orbitar` | Orbitar | reservado | Visor 3D (#30) |
| `vista_inicial` | Vista inicial | en uso | Brújula de vistas: volver a la vista inicial (Idea 8) |
| `girar_antihorario` | Girar 90° a la izquierda | en uso | Brújula de vistas: girar en planta (Idea 8) |
| `girar_horario` | Girar 90° a la derecha | en uso | Brújula de vistas: girar en planta (Idea 8) |
| `mas_opciones` | Más opciones | en uso | Brújula de vistas: menú ⋯ (Idea 8) |
| `acercar` | Acercar | en uso | Planta del edificio y vista 2D (zoom); visor 3D (#30) |
| `alejar` | Alejar | en uso | Planta del edificio y vista 2D (zoom); visor 3D (#30) |
| `encuadrar` | Encuadrar todo | en uso | Planta del edificio y vista 2D (zoom); visor 3D (#30) |
| `vista_3d` | Vista 3D | en uso | Selector Vista del visor: vista 3D (#30) |
| `vista_alambrica` | Vista alámbrica | en uso | Vista alámbrica del edificio en la planta y el 3D (Ver › Vista alámbrica, 26/12/2026) |
| `vista_planta` | Vista en planta | en uso | Selector Vista: planta del edificio (#30, #73) |
| `vista_alzado` | Vista en alzado | en uso | Selector Vista del visor: vista de frente (#30); alzados del edificio (#73) |
| `rejilla` | Rejilla | reservado | Edición gráfica (#31) |
| `capas` | Capas | reservado | Capas del plano DXF (#75) |
| `medir` | Medir | reservado | Edición gráfica (#31) |
| `cotas` | Cotas | en uso | Menú Ver > Cotas de la planta (U9); planta y láminas (#95) |
| `ocultar` | Ocultar | reservado | Árbol del modelo y capas |
| `enganche_grilla` | Enganche a la grilla | en uso | Barras Enganche: grilla |
| `enganche_ejes` | Enganche a los ejes | en uso | Barra Enganche de la planta: ejes |
| `enganche_extremos` | Enganche a los extremos | en uso | Barras Enganche: extremos y nudos |
| `enganche_medio` | Enganche al medio | en uso | Barras Enganche: punto medio |
| `enganche_cruces` | Enganche a los cruces | en uso | Barras Enganche: cruces |
| `enganches` | Enganches | en uso | Barras de dibujo: lista desplegable de enganches |
| `enganche_perpendicular` | Enganche perpendicular | en uso | Barras Enganche: pie de la perpendicular |
| `enganche_sobre` | Enganche sobre el elemento | en uso | Barras Enganche: el punto más cercano sobre un elemento |
| `enganche_polar` | Enganche polar | en uso | Barras Enganche: líneas polares desde el punto anterior |
| `enganche_guias` | Enganche a las guías | en uso | Barras Enganche: prolongaciones y cruce de guías |
| `orto` | Ortogonal (F8) | en uso | Barras Enganche: Orto (F8) |
| `proyeccion_paralela` | Proyección paralela | en uso | Visor 3D: proyección paralela |
| `proyeccion_perspectiva` | Perspectiva | en uso | Visor 3D: perspectiva |

### Modelo de cálculo

| Clave | Nombre | Estado | Uso |
|---|---|---|---|
| `nudos` | Nudos | en uso | Árbol del modelo |
| `barras` | Barras | en uso | Árbol del modelo |
| `apoyos` | Apoyos | en uso | Árbol del modelo |
| `secciones` | Secciones | en uso | Árbol del modelo |
| `empotramiento` | Empotramiento | reservado | Edición de apoyos del pórtico (#31); en el edificio lo reemplaza vinculo_empotrado (U5) |
| `apoyo_articulado` | Apoyo articulado | reservado | Edición de apoyos del pórtico (#31); en el edificio lo reemplaza vinculo_articulado (U5) |
| `apoyo_movil` | Apoyo móvil | reservado | Edición de apoyos (#31) |
| `resorte` | Apoyo elástico | reservado | Apoyos elásticos y suelo (#88); en el edificio lo reemplaza vinculo_elastico (U5) |
| `articulacion` | Articulación | en uso | Herramienta Articulación de la planta del edificio (U5); variante B del extremo articulado, a 16 px |
| `vinculo_empotrado` | Empotrado | en uso | Vínculo con la fundación de columnas y muros (U5) y ventana Columna |
| `vinculo_articulado` | Articulado | en uso | Vínculo con la fundación de columnas y muros (U5) y ventana Columna |
| `vinculo_elastico` | Elástico | en uso | Vínculo con la fundación de columnas y muros (U5) y ventana Columna |
| `extremo_continuo` | Continuo | en uso | Extremos de las vigas del edificio (U5) |
| `extremo_articulado` | Articulado | en uso | Extremos de las vigas del edificio (U5) |
| `base_continua` | Base continua | en uso | Extremos de las columnas del edificio (U5) |
| `base_articulada` | Base articulada | en uso | Extremos de las columnas del edificio (U5) |
| `cabeza_continua` | Cabeza continua | en uso | Extremos de las columnas del edificio (U5) |
| `cabeza_articulada` | Cabeza articulada | en uso | Extremos de las columnas del edificio (U5) |
| `vinculo_empotrado_macizo` | Empotrado (macizo) | reservado | Árbol del edificio a 16 px (U5, variante B) |
| `vinculo_articulado_macizo` | Articulado (macizo) | reservado | Árbol del edificio a 16 px (U5, variante B) |
| `vinculo_elastico_macizo` | Elástico (macizo) | reservado | Árbol del edificio a 16 px (U5, variante B) |
| `extremo_continuo_macizo` | Continuo (macizo) | reservado | Árbol del edificio a 16 px (U5, variante B) |
| `brazo_rigido` | Brazo rígido | reservado | Brazos rígidos (#13) |
| `diafragma` | Diafragma rígido | reservado | Diafragma por piso (#14) |
| `masa` | Masa | reservado | Masas para dinámica (#16) |
| `combinaciones` | Combinaciones | en uso | Árbol del modelo |
| `materiales` | Materiales | en uso | Árbol del modelo físico |

### Modelo físico

| Clave | Nombre | Estado | Uso |
|---|---|---|---|
| `plantas` | Plantas | en uso | Modo Edificio: gestor de plantas |
| `pisos` | Pisos | en uso | Árbol del modelo físico |
| `ejes` | Ejes | en uso | Árbol del modelo físico |
| `columnas` | Columnas | en uso | Árbol del modelo físico; barra de dibujo |
| `seccion_rectangular` | Sección rectangular | en uso | Sección por tramo de la ventana Columna (Idea 6) |
| `seccion_circular` | Sección circular | en uso | Sección por tramo de la ventana Columna (Idea 6) |
| `vigas` | Vigas | en uso | Árbol del modelo físico; barra de dibujo |
| `losas` | Losas | en uso | Árbol del modelo físico; barra de dibujo |
| `muros` | Muros | en uso | Árbol del modelo físico |
| `cota_nivel` | Nivel | reservado | Cotas de piso en alzado (#73) |
| `abertura` | Abertura en losa | en uso | Herramienta *Hueco* de la etapa Modelo, sección *Huecos* del árbol (#148); huecos de muros (#86) reservado |
| `fijo_centro` | Punto fijo: Centro | en uso | Punto fijo de la columna: herramienta Columna, Propiedades y ventana Columna (#144) |
| `fijo_xm` | Punto fijo: Cara X− | en uso | Punto fijo de la columna: herramienta Columna, Propiedades y ventana Columna (#144) |
| `fijo_xp` | Punto fijo: Cara X+ | en uso | Punto fijo de la columna: herramienta Columna, Propiedades y ventana Columna (#144) |
| `fijo_ym` | Punto fijo: Cara Y− | en uso | Punto fijo de la columna: herramienta Columna, Propiedades y ventana Columna (#144) |
| `fijo_yp` | Punto fijo: Cara Y+ | en uso | Punto fijo de la columna: herramienta Columna, Propiedades y ventana Columna (#144) |
| `fijo_xm_ym` | Punto fijo: Esquina X− Y− | en uso | Punto fijo de la columna: herramienta Columna, Propiedades y ventana Columna (#144) |
| `fijo_xp_ym` | Punto fijo: Esquina X+ Y− | en uso | Punto fijo de la columna: herramienta Columna, Propiedades y ventana Columna (#144) |
| `fijo_xm_yp` | Punto fijo: Esquina X− Y+ | en uso | Punto fijo de la columna: herramienta Columna, Propiedades y ventana Columna (#144) |
| `fijo_xp_yp` | Punto fijo: Esquina X+ Y+ | en uso | Punto fijo de la columna: herramienta Columna, Propiedades y ventana Columna (#144) |
| `fijo_auto` | Punto fijo automático | en uso | Herramienta Columna: centro, cara o esquina según los ejes extremos (#144) |
| `escalera` | Escalera | reservado | Escaleras (#89) |
| `fundacion` | Fundación | reservado | Fundaciones (#88) |
| `pilote` | Pilotes | reservado | Fundaciones profundas (#88) |
| `tanque` | Tanque | reservado | Tanques (#89) |
| `contencion` | Muro de contención | reservado | Muros de contención (#89) |
| `grilla_ejes` | Grilla de ejes | en uso | Barra de dibujo del edificio: grilla de ejes en un paso (Idea 5, M14) |
| `vigas_auto` | Vigas automáticas | en uso | Barra de dibujo del edificio: vigas sobre los ejes entre columnas (Idea 5, M15) |
| `losas_auto` | Losas automáticas | en uso | Barra de dibujo del edificio: losas en los paños cerrados (Idea 5, M16) |
| `mover` | Mover | en uso | Barra de dibujo del edificio: mover lo elegido con punto base y destino (Idea 5, M4) |
| `filtro` | Elegir por filtro | en uso | Título del árbol: elegir por tipo, sección, material o piso (Idea 5, M2) |
| `revision_geometria` | Revisión de geometría | en uso | Menús Modelo y Calcular: revisión del modelo (Idea 5, M32) |
| `fusionar` | Fusionar nudos | en uso | Pestaña *Revisión de geometría*: *Fusionar N nudos cercanos* (Idea 5, M33) |
| `planta_tipo` | Planta tipo | reservado | Plantas tipo vinculadas (Idea 5, M36) |
| `reemplazar` | Reemplazar en todo el modelo | reservado | Reemplazar una sección o material en todo el modelo (Idea 5, M37) |

### Cargas

| Clave | Nombre | Estado | Uso |
|---|---|---|---|
| `cargas` | Cargas | en uso | Árbol del modelo; carga puntual |
| `carga_puntual` | Carga puntual | en uso | Barra Dibujar de la vista 2D: carga puntual en nudos y barras; etapa Cargas del edificio: carga puntual en la planta (U19) |
| `carga_repartida` | Carga repartida | en uso | Barra Dibujar de la vista 2D: carga repartida en barras |
| `carga_trapezoidal` | Carga trapezoidal | reservado | Cargas trapezoidales en barras (#2, #31) |
| `cargas_planta` | Cargas de la planta | en uso | Etapa Cargas |
| `carga_lineal_losa` | Carga lineal en losa | en uso | Etapa Cargas del edificio: carga lineal en la planta, tabiques (U19, #78) |
| `carga_zona` | Carga en zona | en uso | Etapa Cargas del edificio: carga de superficie en una zona de la losa (U19, #78) |
| `momento` | Momento concentrado | reservado | Momentos puntuales (#3, #31) |
| `temperatura` | Temperatura | reservado | Cargas térmicas (#4) |
| `uso` | Cargas por uso | en uso | *Asignar destino* (Cargas) y sección *Destinos* del árbol (#79) |
| `viento` | Viento | en uso | Menú Cargas: viento por piso; viento según norma (#80) |
| `sismo` | Sismo | reservado | Sismo estático y espectro normativo (#81) |
| `nieve` | Nieve | reservado | Caso de carga S (#79) |
| `empuje_suelo` | Empuje de suelo | reservado | Caso H, muros de contención (#89) |
| `envolvente` | Envolvente | reservado | Combinaciones y envolventes (#21) |

### Análisis y resultados

| Clave | Nombre | Estado | Uso |
|---|---|---|---|
| `deformada` | Deformada | en uso | Diagrama Deformada |
| `ventana_deformada` | Ventana de deformada | en uso | Abre la ventana de deformada con caso, variable, emulación y vistas (Idea 13) |
| `reproducir` | Emular | en uso | Ventana de deformada: emular (animar) la deformada (Idea 13) |
| `pausa` | Pausa | en uso | Ventana de deformada: detener la emulación (Idea 13) |
| `al_extremo` | Ir al extremo | en uso | Ventana de deformada: llevar la fase al 100 % (Idea 13) |
| `momento_flector` | Momento flector | en uso | Diagramas de esfuerzos; etapa Cálculo |
| `cortante` | Cortante | en uso | Diagramas de esfuerzos |
| `axil` | Esfuerzo axil | en uso | Diagramas de esfuerzos |
| `plano_xy` | Plano x-y local (Mz, Vy) | en uso | Diagramas del edificio en el plano x-y local; etapa Cálculo (U6) |
| `plano_xz` | Plano x-z local (My, Vz) | en uso | Diagramas del edificio en el plano x-z local; etapa Cálculo (U6) |
| `reacciones` | Reacciones | reservado | Resultados de apoyos |
| `modal` | Modos de vibración | en uso | Menú Calcular: análisis modal y espectral (#17) |
| `espectro` | Espectro de respuesta | reservado | Espectro de respuesta (#18, #81) |
| `p_delta` | P-Δ | en uso | Etapa Cálculo del edificio: prender el segundo orden P-Δ (#19) |
| `tabla` | Tabla | en uso | Tablas del modelo y resultados; origen *Propias* de la ventana Combinaciones (U5) |
| `grafico` | Gráfico | reservado | Curvas y gráficos de resultados |
| `valores` | Valores en el diagrama | en uso | Etapa Cálculo: números sobre los diagramas |

### Diseño de hormigón

| Clave | Nombre | Estado | Uso |
|---|---|---|---|
| `norma` | Norma | en uso | Barra de Dimensionamiento: norma de hormigón (capa de normas, [`normas.md`](normas.md)) |
| `hormigon` | Hormigón armado | en uso | Etapa Diseño: hormigón (#22, #24); Configuración › Normas |
| `armadura` | Armadura | en uso | Etapa Dimensionamiento; modelo de armado (#93) |
| `estribos` | Estribos | en uso | Cortante y detalle de vigas (#23, #93); ventana Armado de viga (Idea 12) |
| `interaccion` | Diagrama de interacción | reservado | Columnas: interacción biaxial (#24) |
| `flecha` | Flecha | reservado | Servicio: flechas (#90) |
| `fisuracion` | Fisuración | reservado | Servicio: fisuración (#90) |
| `losa_nervada` | Losa nervada | reservado | Losas nervadas (#101) |
| `pretensado` | Pretensado | reservado | Losas pretensadas (#102) |
| `predimensionar` | Predimensionar | en uso | Botón *Predimensionado* de la barra de Modelo (#82) |
| `deriva` | Deriva de piso | reservado | Servicio: derivas (#90) |
| `vibracion` | Vibración de entrepiso | reservado | Servicio: vibraciones (#90) |
| `dimensionar` | Dimensionar todo | en uso | Etapa Dimensionamiento del edificio (Fase 3 y 10); ventana Armado de viga: proponer armado (Idea 12) |
| `editar_armado` | Editar armado | en uso | Etapa Dimensionamiento: abre la ventana Armado de viga (Idea 12) |
| `positiva` | Armadura positiva | en uso | Ventana Armado de viga: barras inferiores (Idea 12) |
| `negativa` | Armadura negativa | en uso | Ventana Armado de viga: barras superiores (Idea 12) |
| `montaje` | Armadura de montaje | en uso | Ventana Armado de viga: barras de montaje (Idea 12) |
| `refuerzo` | Refuerzo | en uso | Ventana Armado de viga: barras de refuerzo (Idea 12) |
| `cortar` | Corte | en uso | Ventana Armado de viga: sección de control (Idea 12) |
| `optimizar` | Optimizar | en uso | Ventana Armado de viga: optimizar acero (Idea 12) |

### Diseño de acero y mixtas

| Clave | Nombre | Estado | Uso |
|---|---|---|---|
| `acero` | Perfil de acero | en uso | Catálogo de perfiles y barras de acero (#83, #84); Configuración › Normas |
| `perfil_frio` | Perfil conformado en frío | reservado | Perfiles conformados en frío (#100) |
| `union_apernada` | Unión apernada | reservado | Uniones de acero (#85) |
| `union_soldada` | Unión soldada | reservado | Uniones de acero, planos de taller (#85, #94) |
| `placa_base` | Placa base | reservado | Placas base (#85) |
| `mixta` | Sección mixta | reservado | Vigas y columnas mixtas (#91) |
| `losa_colaborante` | Losa colaborante | reservado | Losa colaborante con chapa (#92) |

### Documentos e intercambio

| Clave | Nombre | Estado | Uso |
|---|---|---|---|
| `memoria` | Memoria de cálculo | en uso | Etapa Memoria (U10, 22/12/2026); memoria PDF (#28) |
| `plano_dxf` | Plano de arquitectura | reservado | Importar DXF y reconocer el plano (#75) |
| `reconocer` | Reconocer plano | reservado | Reconocer ejes, columnas, muros y losas (#75) |
| `comparar` | Comparar revisiones | reservado | Revisiones del plano (#76) |
| `ifc` | Intercambio IFC | reservado | Importar y exportar IFC (#25, #27, #98) |
| `lamina` | Lámina | reservado | Láminas con rótulo (#95) |
| `planilla` | Planilla de armaduras | reservado | Planillas de armaduras y doblado (#29) |
| `computo` | Cómputo y presupuesto | reservado | Cómputos métricos y presupuesto (#96) |
| `versiones` | Versiones | reservado | Control de versiones de la entrega (#97) |

### Estados

| Clave | Nombre | Estado | Uso |
|---|---|---|---|
| `ok` | Cumple | reservado | Verificaciones que cumplen |
| `no_cumple` | No cumple | reservado | Verificaciones que no cumplen |
| `aviso` | Aviso | en uso | Nudo inestable, avisos del cálculo; ventanas de aviso (`gui.avisos`) |
| `info` | Información | en uso | Notas y ayudas; ventanas informativas (`gui.avisos`) |
| `preliminar` | Preliminar | reservado | Módulos experimentales sin revisión |
| `bloqueado` | Bloqueado | reservado | Elementos fijados, versiones cerradas (#97) |
