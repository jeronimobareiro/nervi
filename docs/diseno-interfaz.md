# Diseño de la interfaz de escritorio

Línea de diseño de `nervi.gui`, acordada con el responsable del proyecto el 2026-11-19 (entrada [2026-11-19-03](bitacora/2026-11-19-03-sistema-diseno-interfaz.md)). Todo cambio en la interfaz la sigue y todo control nuevo toma su estilo de este sistema, sin aspecto nativo antiguo. Si hace falta cambiarla, se muestra antes una **muestra visual** (captura o maqueta, en los dos temas), se acuerda con el responsable del proyecto y se documenta acá en el mismo PR.

Este archivo dice **cómo se ve** la interfaz. **Dónde va** cada cosa (zonas de la ventana, qué muestra cada etapa, patrones de interacción y registro de herramientas e íconos) está en la [guía de interfaz](interfaz.md), que es normativa desde el 03/12/2026.

## Principios

- **Plana, sobria y precisa.** Superficies lisas, bordes finos de 1 px, sin degradados ni sombras dibujadas. Un solo color de acento por tema.
- **Un único sistema.** Los colores, radios y alturas salen de un `Tema` en [`python/nervi/gui/estilo.py`](../python/nervi/gui/estilo.py). No se escriben colores sueltos en otros archivos: los dibujos propios (vista 2D, visor 3D, tablas) leen las constantes de `estilo` (`estilo.PANEL`, `estilo.ACENTO`, `estilo.ESTRUCTURA`…) en el momento de dibujar, así cambian con el tema.
- **Controles completos.** Cada control compuesto se estila entero: flecha del desplegable, botones del campo numérico, marca de casillas y opciones, tirador del deslizador. Si la hoja de estilos de Qt define solo el borde y el fondo, Qt dibuja el resto con el relieve biselado de los estilos viejos (el aspecto "Windows 98"). Las flechas y marcas son SVG que `estilo.iconos` genera con los colores del tema.
- **Toda la aplicación.** La hoja se instala con `estilo.aplicar(app, tema)` sobre la `QApplication`, no sobre una ventana, para que diálogos, menús y listas abiertas también la tengan.

## Temas

| Token | A · Claro preciso (por defecto) | B · Nocturno Nervi (oscuro) |
|---|---|---|
| Fondo de ventana | `#F4F5F7` | `#0B132B` |
| Paneles, tablas, menús | `#FFFFFF` | `#0F172A` |
| Campos | `#FFFFFF` con borde | `#131E36` |
| Bordes | `#DFE3E8` / `#C5CBD3` | `#1F2C47` / `#2A3A5C` |
| Texto | `#14171C` · `#4A5260` · `#6B7280` | `#DCE6F5` · `#A9B8D0` · `#7184A3` |
| Acento (selección, pestaña activa, casillas) | `#2563EB` | `#3B82F6` |
| Foco | `#2563EB` | cian `#00E5FF` |
| Botón primario | negro `#14171C` | azul `#3B82F6` |
| Cumple / no cumple | `#15803D` / `#C2410C` | `#22C55E` / `#F97316` |

El oscuro usa los colores del logo y de la maqueta (azul marino, azul y cian). Se elige en **Preferencias › Apariencia** o en el menú del logo (**Tema claro** / **Tema oscuro**) y se guarda en las preferencias (`interfaz/tema`). **Tamaño de letra** (Normal 9,5 pt o Grande 11 pt) cambia el token `tamano` del tema.

Medidas comunes: esquinas de 6 px (4 px dentro de otro control), controles de 28 px de alto, letra del sistema a 9,5 pt.

## Controles

- **Botones:** secundario (fondo de panel con borde), `primario` (acción principal de la pantalla, uno por zona), `fantasma` (sin borde, para Cancelar), `peligro` (texto en color negativo, para quitar o borrar). Los botones que alternan van como `segmento` dentro de un `grupo`.
- **Etapas:** `etapa`, ícono y nombre con subrayado de 2 px del color de acento en la activa (ver [Etapas de trabajo](#etapas-de-trabajo)).
- **Campos, numéricos y desplegables:** misma altura, radio y borde; borde de foco del color de foco; con error, `setProperty("error", True)` pinta el borde del color negativo. Flechas en chevrón fino.
- **Lista abierta del desplegable:** rectangular (es una ventana aparte y no puede tener esquinas redondeadas sin que asomen las de la ventana), con borde en los cuatro lados y la opción elegida con fondo de acento suave.
- **Casillas y opciones:** cuadrado de 14 px con esquinas de 4 px y círculo de 14 px; marcadas, rellenas del color de acento con la marca en blanco.
- **Deslizador:** riel de 4 px y tirador **rectangular** macizo del color de acento (no circular).
- **Pestañas:** texto con subrayado de acento en la activa, sin cajas.
- **Tablas:** encabezados en texto tenue y negrita, filas alternadas con el color de fondo, selección con acento suave. Números alineados a la derecha.
- **Avisos:** `aviso` con fondo, borde y texto ámbar; etiquetas de estado `etiqueta`.
- **Punto de estado:** círculo de 8 px, `ok` si está al día y `pendiente` (ámbar `#F59E0B`, igual en los dos temas) si hay algo por hacer. Siempre acompaña a un texto o a una ayuda emergente: el color no es el único aviso.
- **Botones de la barra de estado:** `pie`, borde de 1 px y 16 px de alto útil; abren el apartado de *Configuración del proyecto* de lo que muestran.

### Listas

Aprobado con maqueta el 22/12/2026 (`nervi.gui.listas.Lista`).

- **Filas de 24 px en todas las listas y menús**, o de 28 px con *Preferencias › Interfaz › Densidad › Cómoda*. El alto sale de `estilo.Tema.fila`; ningún control lo fija por su cuenta.
- **Tres columnas fijas:** símbolo (D, L, ELU 1) o ícono, nombre y, en gris a la derecha, un dato (nivel, valor, unidad). El dato también se lee con la lista cerrada, si entra.
- **Grupos** con su nombre en mayúsculas chicas grises, que no se elige. Línea separadora solo entre bloques de distinto tipo, como una acción al pie (*Gestor de plantas*), que no cambia lo elegido ni se lanza con la rueda o las flechas.
- **Orden de uso:** primero el total o la envolvente; después, lo demás por grupo. Lo que existe pero no tiene valor se ve atenuado («sin cargar») y se puede elegir.
- **Números** con coma decimal y signo menos tipográfico (`nervi.rotulos`).
- **Una lista de varias marcas** (enganches, calco) conserva el tilde a la derecha y no se cierra al tocar.
- **Ancho** según el contenido, hasta 360 px. El nombre que no entra se lee entero en la ayuda emergente.
- **El nombre que se muestra es solo un rótulo.** Los resultados, el `.nrv` y la memoria conservan el nombre interno («2.3.1(2): 1.2·D + 1.6·L» se lee «ELU 2 · 1,2 D + 1,6 L», con el artículo en la ayuda emergente).

## Menús y ajustes

Decidido el 23/11/2026 con muestras en los dos temas.

- **Riel de menús** (`nervi.gui.riel`, rehecho con la maqueta aprobada el 22/12/2026). Arriba: Archivo, Editar, Ver, Modelo, Cargas, Calcular y Memoria; abajo: Asistente de IA, Ayuda y Preferencias. En la experiencia *guiada* (por defecto) cada ícono de 20 px lleva su nombre corto debajo, un punto y medio o dos menor que el texto (columna de 64 px, botones de 58 × 46 px); en la *experta*, solo el ícono (52 px, botones de 40 px). Si el alto no alcanza se van los nombres y, después, los botones bajan a 34 px, así el riel no sube el mínimo de la ventana. Cada botón abre su menú **hacia la derecha**; mientras está abierto queda marcado con acento suave. *Preferencias* abre directamente su ventana. El menú del logo se conserva como acceso rápido.
- **Menús por etapa.** *Modelo*, *Cargas*, *Calcular* y *Memoria* juntan lo de su etapa, y *Editar* lo que un programa de dibujo pone ahí (seleccionar, mover, copiar, borrar, buscar). Cada acción lleva su ícono del catálogo (`ventana.ICONOS_ACCION`) y su atajo a la derecha; los grupos se separan con una línea o con un título (`controles.TituloMenu`, `titulo_menu`). Una acción que no corresponde al tipo de proyecto no se ve. *Seleccionar todo* y *Borrar* muestran Ctrl+A y Supr, que siguen siendo de las tablas y los campos cuando ellos tienen el foco. No hay atajos de letra nuevos: M, V, N y D eligen el diagrama.
- **Para desarrolladores.** *Código fuente*, *Consola Python* y *Configurar en mi IA* van al pie de *Ayuda*, apagados por defecto. El menú *Herramientas* se quitó.
- **Ayuda** (`nervi.gui.ayuda`): *Primeros pasos* (F1), el recorrido por las cinco etapas con un botón que lleva a cada una, y *Atajos de teclado*, que se arma con las acciones de la ventana.
- **Íconos propios** de 24 × 24 con trazo de 1,7 px (`estilo.ICONOS_MENU`), en el color del texto secundario o del acento. No se copian íconos de otros programas. Desde el 27/11/2026 todos los íconos de la interfaz salen del [catálogo de íconos](iconos.md) (`nervi.gui.iconos`), con las reglas de la familia y los íconos reservados para las fases futuras.
- **Sin tres puntos.** Las entradas de menú y los botones que abren una ventana van solo con su nombre (*Abrir*, *Guardar como*, *Preferencias*, *Plantas*), sin "…" al final. Decidido el 26/11/2026.
- **Solo acciones que existen.** Un menú no muestra opciones grises de cosas que todavía no hace (complementos, por ejemplo); se agregan cuando llegan. *Deshacer* y *Rehacer* muestran qué deshacen o rehacen y quedan inactivos cuando no hay nada.
- **Dos ventanas de ajustes**, con la misma forma: apartados a la izquierda (`apartados`), contenido en cajas (`caja_ajustes`) con título de `seccion`, buscador arriba y *Restablecer este apartado*, *Cancelar*, *Aplicar* y *Aceptar* abajo.
  - **Preferencias** (`ajustes.Preferencias`): de la persona, en esta computadora. Apartados Interfaz (experiencia *guiada* o *experta*, con tarjetas `tarjeta`, qué se ve, con interruptores `controles.Interruptor`, y la densidad de las filas; 22/12/2026) y Apariencia (tema y tamaño de letra). Una preferencia dice en `control` cómo se elige: `lista`, `tarjetas` o `interruptor`.
  - **Configuración del proyecto** (`ajustes.ConfiguracionProyecto`): dentro del `.nrv`. Apartados Datos del proyecto (carátula de la memoria), Unidades (solo con el modelo vacío, porque cambiarlas exige convertir los valores), Normas (una por familia, ver [Normas](#normas)), Materiales y Diseño (criterios y diámetros permitidos para columnas).
- **Regla para un ajuste nuevo:** si cambiarlo puede cambiar un número del cálculo o de la memoria, va en Configuración del proyecto y en el `.nrv` (con su versión de módulo y migración); si solo cambia cómo se ve o se usa la aplicación, va en Preferencias. Una preferencia se declara una sola vez en `ajustes.PREFERENCIAS` y la ventana se arma sola. Un apartado nuevo aparece recién cuando tiene algo que ajustar.

### Normas

Decidido el 01/12/2026 con una maqueta en los dos temas (capa de normas, [`normas.md`](normas.md)):

- **Configuración del proyecto › Normas:** un desplegable por familia (*Cargas y combinaciones*, *Hormigón armado*, *Acero*) con el ícono de la familia (`cargas`, `hormigon`, `acero`) y una marca a la derecha (*experimental*, *sin diseño todavía*). Las opciones salen del registro `nervi.normas` (`ajustes.combo_normas`); una norma registrada que Nervi todavía no implementa aparece deshabilitada, *en preparación*.
- **Barra contextual de *Dimensionamiento*:** el ícono `norma` (libro con §, abre Configuración › Normas) y el desplegable de la norma de hormigón activa (`Ventana.combo_norma`). Es el mismo dato que Configuración: cambiarlo en un lado se ve en el otro. Se declara en `etapas.CONTROLES_BARRA`.
- Ningún control escribe una norma a mano: el nombre que se ve (Propiedades, encabezado de la tabla de verificaciones) sale de la norma activa.

## Asistente de IA

Decidido el 24/11/2026 con muestras en los dos temas.

- **Ícono en la barra lateral** (`ia`, una chispa), abajo, antes de Ayuda. Se puede ocultar en *Preferencias › Interfaz*; las propuestas pendientes avisan entonces con un botón en la barra de estado (`Ventana.b_propuestas`). No abre un menú: abre y cierra el **panel del asistente** junto a la barra, antes del árbol del modelo. Una `insignia` del color de acento sobre el ícono dice cuántas propuestas esperan.
- **Sin chat.** La persona conversa en su propia app de IA; el panel muestra el estado de la conexión (`conexion`, verde cuando está conectada), las **propuestas pendientes** como `tarjeta` con borde y fondo de acento (descripción, origen, resumen de cambios y los botones *Aplicar* `primario`, *Vista previa* y *Descartar* `fantasma`) y las **consultas del agente** (hora, herramienta en `codigo` y ✓ `bien` o ✕ `mal`).
- *Vista previa* abre el modelo propuesto en una ventana aparte, sin aplicarlo. *Aplicar* se deshace con Ctrl+Z.
- Abajo, *Conectar con mi IA* (`primario`) o *Desconectar*, *Cómo conectar mi app* y el aviso de que lo que lee el agente viaja a su proveedor.

## Importar DXF

Decidido el 24/11/2026 con muestras en los dos temas.

- *Archivo › Importar DXF* abre un diálogo con la misma cabecera y el mismo pie que Preferencias (`barra`, `pie_ajustes`): título y nombre del archivo arriba; *Cancelar* e *Importar* (`primario`) abajo.
- A la izquierda, en cajas (`caja_ajustes`) con su título de `seccion`: **Capas** (una casilla por capa con su cantidad de líneas), **Dibujo** (unidad y tolerancia) y **Opciones** (llevar al origen, que solo se ofrece con el modelo vacío, y empotrar los nudos más bajos), y una nota tenue sobre los ejes del dibujo y Ctrl+Z.
- A la derecha, el modelo que quedaría en una vista 2D, recalculado con cada cambio, sin leyenda de resultados. Si el modelo ya tenía barras, las nuevas van en color de acento. Arriba, cuánto se agrega; abajo, los avisos del importador en palabras. Si las opciones no alcanzan (sin unidad, sin capas), el motivo reemplaza al resumen e *Importar* queda inactivo.

### En un edificio: calco (08/12/2026)

Muestra aprobada por Jerónimo Bareiro el 08/12/2026 (carpeta del proyecto `importar-dxf/edificio/`), que eligió empezar por el calco y dejar el reconocimiento de elementos para la tarea C13.

- En un edificio, *Importar DXF* abre `DialogoCalcoDXF`, con la misma cabecera y pie. La ayuda va en el ícono «?» junto al título, no escrita en el panel.
- **Capas:** una fila por capa con su cantidad de líneas y una lista desplegable con ícono (P4) que dice qué es: *Calco* (`capas`) o *No usar* (`ocultar`). *Ejes*, *Columnas*, *Vigas* y *Muros* ya están en la lista, apagados, con la ayuda «Llega con el reconocimiento del DXF (tarea C13)». Se propone solo por el nombre de la capa (`importar.dxf.rol_sugerido`): cotas, textos y mobiliario en *No usar* y lo demás de calco.
- **Planta:** *Se ve en* una planta del edificio o en *Todas las plantas*. **Dibujo:** unidad y *Llevar el dibujo al origen* (marcado solo con el edificio vacío; sin marcar, el dibujo queda en sus coordenadas para coincidir con lo ya dibujado).
- A la derecha, la planta real con el calco que quedaría, encuadrada para que se vea entero. Arriba, qué queda de calco y dónde, y en tenue lo que no se usa (textos, cotas, bloques). Abajo, *Avisos (N)* como la revisión de geometría: una fila por aviso con el ícono `aviso` (§3.1 de [`interfaz.md`](interfaz.md)).
- **En la planta:** el calco se dibuja detrás de todo en líneas finas grises (`texto_3` al 60 %), como un plano de fondo en dibujo técnico (P10), solo en la etapa Modelo. Los enganches (extremo, medio, cruce, perpendicular, sobre) toman sus líneas y la etiqueta dice la capa («Extremo · calco ARQ-MUROS»). La lista *Calco* de la barra contextual muestra u oculta cada capa (no se guarda ni se deshace) y quita un calco entero (un Ctrl+Z).

## Árbol del modelo

Decidido el 24/11/2026 con muestras en los dos temas (entrada [2026-11-24-07](bitacora/2026-11-24-07-arbol-del-modelo.md)).

- **Panel *Estructura*** (`arbol.ArbolModelo`, nombre de objeto `arbol_modelo`) a la izquierda de la vista, con título `titulo_arbol`. Secciones plegables en este orden: Nudos, Barras, Apoyos, Secciones, Cargas y Combinaciones, separadas por una línea de 1 px del color de borde.
- **Cabecera de sección:** ícono propio de 16 × 16 con trazo de 1,4 px (`arbol.ICONOS_ARBOL`) en texto secundario, título en negrita, contador en texto tenue y chevrón a la derecha (abajo si está abierta, a la derecha si está plegada). Clic en el título: despliega o pliega y, al abrir, muestra su tabla abajo. Clic en el chevrón: solo despliega o pliega. Abren desplegadas Barras, Cargas y Combinaciones, y el árbol recuerda qué abrió la persona mientras dura la sesión.
- **Filas** colgadas de una guía vertical de 1 px: código (`B1`, `N1`, `D`) y detalle en texto secundario (`Columna 30×30`, `Empotrado`, `Permanente`). Con el panel de 300 px o más, a la derecha va un dato tenue (nudos de la barra, coordenadas del nudo, barras que usan la sección); más angosto se oculta en todas las filas a la vez y queda en la ayuda emergente.
- **Dos resaltados:** la barra o el nudo elegido lleva fondo de acento suave con esquinas de 4 px y texto de acento; el caso o la combinación que muestran los diagramas lleva texto de acento y un punto de acento a la derecha.
- Los nombres de los casos salen de su símbolo (ACI 318-19 §5.3: D Permanente, L Sobrecarga, W Viento, E Sismo…); la sección de cada barra es la rectangular equivalente de la etapa Dimensionamiento, en centímetros.

## Modelo físico

Decidido el 25 y el 26/11/2026 con muestras en los dos temas (entrada [2026-11-26-01](bitacora/2026-11-26-01-modelo-fisico-interfaz.md)).

![Modo Edificio con la viga V103 del Piso 1 elegida](img/modelo-fisico.png)

- **Edificio o pórtico plano:** ya no hay selector *Edificio | Cálculo* (ver [Un solo modelo](#un-solo-modelo)). Un proyecto con modelo físico se abre como edificio (`gui.edificio`: la planta, el árbol, las propiedades y las tablas del modelo físico) y uno sin él como pórtico plano. En un edificio, la barra muestra *Planta* con un desplegable de pisos (de arriba hacia abajo, con su nivel), chevrones para subir y bajar en un `grupo` con botones `segmento`, como el selector de modo (`ICONO_SUBIR` e `ICONO_BAJAR`; Re Pág y Av Pág, solo en este modo; se apagan en el piso más alto y en el más bajo) con el botón del gestor de plantas antes de las flechas: ícono del edificio con sus losas y el terreno (`ventana.ICONO_PLANTAS`, 24 × 24 con trazo de 1,7 px como la barra lateral; en el menú Modelo es *Plantas*); Diagrama, Combinación y Valores solo se ven en la vista 3D.
- **Planta** (`PlantaEdificio`): fondo de cuadrícula como la vista 2D; ejes en trazo y punto con su burbuja; losas con relleno tenue, nombre y *Maciza · e = 12 cm · área*; vigas como franjas de su ancho, con nombre y sección; muros como franjas de su espesor con relleno a media transparencia; columnas rellenas con el color de texto, rectangulares o circulares y giradas. Lo elegido va en color de acento. Abajo a la izquierda, una etiqueta con el piso, su nivel y cuántos elementos tiene. Un clic elige el elemento; en el vacío, el piso.
- **Árbol** (mismo `ArbolModelo`, título *Edificio*): Pisos (con su nivel), Ejes, Columnas, Vigas, Losas y Muros del piso que se ve, y Materiales y secciones. Clic en un piso lo muestra; en un elemento, lo elige; en el título de una sección, abre su tabla.
- **Propiedades** (`PropiedadesEdificio`): campos editables (`QLineEdit` alineado a la derecha para números, desplegable para piso, sección, material y tipo) y datos calculados (largo, área, altura). Un valor inválido no cambia nada y deja el motivo en `aviso`. Sin elección, los datos del piso: nivel, entrepiso y cantidades.
- **Tablas** (`TablasEdificio`, en las etapas Modelo y Cargas del panel inferior, en lugar de las tablas del pórtico; en Cargas, solo *Pisos* y *Losas* con sus columnas de carga): una por lista, con *Agregar* y *Eliminar* y, a la derecha, el piso y la cantidad. Columnas, vigas, losas y muros muestran solo los del piso que se ve. Cada cambio pasa por la validación completa del modelo físico y se deshace con Ctrl+Z.
- **Unidades y ejes a la vista** (22/12/2026). Cada valor de Propiedades lleva su unidad en gris a la derecha y cada columna de una tabla, entre corchetes en el título. Un punto se nombra por su cruce de ejes («A-1», `gui.cruces`) y se escribe como `x ; y` o con el nombre del cruce; un punto a más de 1 mm de los ejes muestra sus coordenadas, porque no está en el cruce. Las listas de sección, material y piso muestran las medidas, la resistencia y el nivel. Los números van con coma; al editar se ve el valor completo, así tocar un campo sin escribir no cambia el modelo. El *Id* no se muestra.
- **Tablas que siguen a la elección** (22/12/2026). Elegir un elemento o abrir un grupo del árbol muestra su tabla; estando en la revisión de geometría se sigue ahí. Las que se usan menos van en *Más ▾*. *Agregar*, *Eliminar* y *Exportar* son íconos a la derecha (`boton_tabla`).
- **Gestor de plantas** (`GestorPlantas`): diálogo con la cabecera y el pie de Preferencias. A la izquierda, la tabla de plantas de arriba hacia abajo (nivel, entrepiso, elementos) con *Agregar arriba*, *Agregar abajo* y *Quitar planta* (`peligro`, pide confirmación si hay elementos). A la derecha, dos cajas (`caja_ajustes`): *Planta elegida* (nombre, nivel, altura de entrepiso y *Mover las plantas de arriba*) y *Copiar elementos* (origen, qué listas y a qué plantas). Trabaja sobre una copia: *Aceptar* lo aplica todo como un solo paso de deshacer y *Cancelar* lo descarta.

### Cargas por planta

Muestra del 27/11/2026 en los dos temas (entrada [2026-11-27-02](bitacora/2026-11-27-02-cargas-por-planta.md)).

![Modo Edificio con Cargas y la viga V106 del Piso 1 elegida](img/cargas-planta.png)

- **Etapa *Cargas*** (desde el 01/12/2026 reemplaza al botón *Cargas* de la barra contextual, ver [Etapas de trabajo](#etapas-de-trabajo)): la planta muestra las cargas y, en la barra contextual, *Caso* con su desplegable: *Total de servicio*, *Peso propio*, *Permanente* y *Sobrecarga* (`edificio.CASOS_VISTA`). El ícono de la etapa es `iconos.CATALOGO["cargas_planta"]` (la losa con sus líneas de quiebre, para no confundirlo con las flechas de las cargas de barra).
- **Planta con cargas:** las zonas tributarias de cada losa con sus líneas de quiebre a trazos (`TEXTO_3`); en cada losa, su nombre y `PP · D · L` en kN/m² sobre una pastilla del color del panel; en cada viga, su nombre y la fuerza que recibe en el caso elegido (`V106 · 81,2 kN`). La viga o el muro elegido resalta su zona tributaria con el acento a 22 %. Una losa que no se puede repartir lleva el borde a trazos en `NEGATIVO` y *Sin repartir*.
- **Propiedades:** de la planta, *Permanente* y *Sobrecarga* editables bajo *Cargas de las losas* (en kN/m², además del peso propio). De una losa, sus cargas (vacías toman las del piso, que se ven como texto de ejemplo), el peso propio que resulta y, si no se reparte, el motivo en `aviso`. De una viga o un muro, *Cargas de losas*: el diagrama del caso elegido (`DiagramaCarga`, acento con relleno al 16 % y el máximo arriba), una tabla por caso con la fuerza en kN y el máximo en kN/m (el caso elegido en acento) y el área tributaria.
- **Tablas:** *Pisos* y *Losas* suman *Permanente* y *Sobrecarga* en kN/m², y *Materiales* el *Peso* en kN/m³. En *Losas*, una carga que se toma del piso se ve en `TEXTO_3` con su explicación al pasar el mouse; al editarla queda vacía.

### Ventana Columna (Idea 6)

Implementada el 08/12/2026 según la maqueta aprobada (`nervi/gui/columnas/` en los archivos del proyecto), parte hormigón (entrada [2026-12-08-02](bitacora/2026-12-08-02-columnas-por-tramo.md)).

![Ventana Columna con tres tramos de 40, 35 y 30 cm y el tramo de arriba elegido](img/columna.png)

- **Se abre** en la etapa Modelo con doble clic sobre una columna de la planta o con *Columna completa…* de Propiedades (`etapas.EMERGENTES`). Patrón P3: trabaja sobre una copia y *Aceptar* es un solo Ctrl+Z; Enter acepta y Esc cancela.
- **Cabecera:** ícono `columnas` en acento, nombre editable y la ubicación en planta en una etiqueta.
- **Izquierda**, en cajas con su título: *Plantas* (desde y hasta), *Ubicación* (ángulo), *Vínculo en la base* (segmentado Empotrada, Articulada, Elástica con los íconos `vinculo_empotrado`, `vinculo_articulado` y `vinculo_elastico` desde U5; con Elástica aparecen los seis resortes; si la columna no nace en la base, el segmentado queda deshabilitado con una nota), *Extremos* (desde U5: Base y Cabeza, Continua o Articulada, con los íconos `base_*` y `cabeza_*`) y *Datos para el diseño* (pandeo `k` en X e Y, recubrimiento en mm y hormigón). Lo que viene del proyecto se ve como texto de ayuda en gris; al escribir un valor queda propio de la columna, y vacío vuelve al del proyecto.
- **Centro:** *Sección por tramo*, una fila por entrepiso de arriba hacia abajo con el nombre del piso, sus niveles y la sección con su ícono (`seccion_rectangular` o `seccion_circular`); *Igual en todos* (`copiar`); y la caja *Tramo elegido* con el tipo (segmentado Rectangular o Circular) y las medidas en cm, como se nombran las secciones.
- **Derecha:** alzado con los niveles a trazos, nombre y cota de cada piso, la altura de cada entrepiso, cada tramo con su ancho a escala y su sección escrita (el elegido en acento) y el símbolo del vínculo en la base con la convención habitual (rayado, triángulo o resorte, P10) y un círculo hueco junto a la base o la cabeza articulada; abajo, la mini planta con el ángulo.
- **Pie:** *Copiar de…* (menú con las otras columnas: ángulo, hormigón, vínculo, datos para el diseño y la sección de los entrepisos que comparten), la ayuda de teclado, el aviso de un dato inválido (deshabilita *Aceptar*), *Cancelar* y *Aceptar*.
- Fuera de esta primera versión: anclaje al eje, alinear tramos, coeficientes de empotramiento y rigidez axil, desnivel y altura de apoyo, vínculo *Ninguno*, sección libre dibujada y el selector de otros materiales (acero U12, madera y mixta U18).

### Dibujar en la planta

Muestra del 28/11/2026 (entrada [2026-11-28-05](bitacora/2026-11-28-05-dibujar-edificio.md)), según la muestra aprobada del plan de dibujo con el mouse.

![Herramienta Viga con un voladizo desde C1, enganche polar y largo junto al cursor](img/dibujar-edificio.png)

- **Barra *Dibujar*** (en *Edificio*, `gui.dibujo.HERRAMIENTAS`): *Seleccionar*, *Eje*, *Columna*, *Viga*, *Losa* y *Muro* como `QToolButton` `segmento` con su ícono del catálogo, en un `grupo`; uno solo marcado. Esc vuelve a *Seleccionar*.
- **Lista desplegable *Enganches*** (`gui.dibujo.ENGANCHES`, Idea 2, aprobada con muestra el 02/12/2026): un botón con el ícono `enganches` (imán) abre una lista (`ventana.MenuEnganches`) con *Grilla* (con su paso, 0,50 m), *Ejes*, *Extremos*, *Medio*, *Cruces*, *Perpendicular*, *Sobre el elemento*, *Polar* y *Prolongaciones y cruce de guías*, cada uno con su ícono del catálogo (en `ACENTO` si está prendido, `TEXTO_2` si no) y una tilde en `ACENTO` a la derecha. Tocar una opción la prende o apaga sin cerrar la lista; la ayuda del botón dice cuáles están prendidos. *Orto F8* queda afuera, como botón `segmento`. Se recuerdan en las preferencias (`dibujo/<clave>`). Con todos prendidos el enganche es el de antes; Orto sigue usando las líneas polares aunque *Polar* esté apagado.
- **Planta mientras se dibuja:** el tramo en curso en acento con trazo de 2 px; la guía polar o la prolongación a trazos (`TEXTO_3`); la marca del enganche con forma por tipo (cuadrado en extremos y puntos, triángulo en el medio, cruz en cruces, rombo en la grilla) y una pastilla con *Tipo · elemento* y *largo · ángulo°*. El paño que tomaría la losa se rellena con el acento al 18 %.
- **Generación automática** (Idea 5, *Modelo esencial*, aprobada con muestra el 04/12/2026): después de *Muro*, separados por un espacio, *Grilla de ejes* (`grilla_ejes`), *Vigas automáticas* (`vigas_auto`) y *Losas automáticas* (`losas_auto`), solo con ícono. *Grilla de ejes* abre su ventana emergente (`gui.generacion.DialogoGrilla`, patrón P3: cajas *Ejes verticales*, *Ejes horizontales* y *Ubicación*; pie con el resumen, *Cancelar* y *Aceptar*) y la planta muestra los ejes nuevos a trazo y punto en el acento con su nombre en una pastilla; un valor que no se entiende deja el motivo en un `aviso` y apaga *Aceptar* (P7). *Vigas* y *Losas automáticas* no enganchan ni toman clics: la planta muestra lo que se agregaría (vigas a trazos de 4 px en el acento, losas con borde a trazos y relleno del acento al 12 %) y el panel de la herramienta lleva sección o espesor, material y el botón `primario` *Agregar N vigas* o *Agregar N losas* (apagado si no hay nada); Enter hace lo mismo y Esc cancela.

![Vigas automáticas con la vista previa en la planta y el panel de la herramienta](img/generacion-vigas.png)

En tema oscuro, la ventana *Grilla de ejes* con su vista previa: [`img/generacion-grilla-oscuro.png`](img/generacion-grilla-oscuro.png).
- **Revisión de geometría** (Idea 5, M32 y M33, aprobada con muestra el 04/12/2026): última pestaña de las tablas del edificio en Modelo, *Revisión de geometría (N)* con la cantidad de problemas. Columnas *Problema* (ícono `aviso` y texto en `aviso_texto`), *Elementos* (`C6 · V5`), *Detalle* en `TEXTO_2` y un botón *Ver* (`encuadrar`, solo ícono) que va al piso, elige el primer elemento, marca el punto en la planta con un círculo punteado de 22 px en `aviso_texto` y lo acerca (3 veces el encuadre, `Navegable.centrar`); doble clic en la fila hace lo mismo. Mientras se ve la pestaña, la esquina de la barra de pestañas lleva *Tolerancia* (en la unidad del modelo, 1 cm por omisión) y *Fusionar N nudos cercanos* con el ícono `fusionar`, apagado si no hay nada que juntar. Sin problemas, la tabla deja lugar a «Sin problemas de geometría» en `tenue`. La revisión se hace solo con la pestaña a la vista.

![Pestaña Revisión de geometría con Ver sobre un nudo cercano](img/revision-geometria.png)
- **Elegir varios y editarlos juntos** (Idea 5, M1 y M3, aprobados con muestra el 04/12/2026): con *Seleccionar*, arrastrar más de 6 px en la planta dibuja el rectángulo en `ACENTO` con relleno al 8 %: **ventana** de izquierda a derecha con borde continuo, **cruce** de derecha a izquierda con borde a trazos, y arriba la pista «Ventana · Shift suma, Ctrl quita» o «Cruce · …». Lo elegido se pinta en `ACENTO` en la planta y queda marcado en el árbol y en la tabla. Propiedades dice «3 VIGAS ELEGIDAS» y los nombres, y muestra solo lo que se puede compartir (sin coordenadas, contorno ni nombre): un desplegable con «(varios)» primero cuando los valores difieren, o un campo vacío con «(varios)» de ayuda; tocar «(varios)» o dejar el campo vacío no cambia nada. Con tipos mezclados, solo la cantidad por tipo y la nota «Para editarlos juntos, elegí elementos de un solo tipo».

![Cruce en la planta y Propiedades de 7 vigas elegidas](img/elegir-varios.png)
- **Mover, Copiar y Elegir por filtro** (Idea 5, M4, M5 y M2, aprobados con muestra el 04/12/2026): *Mover* (`mover`) y *Copiar* (`copiar`) van después de la generación automática, separados por un espacio, solo con ícono. Actúan sobre lo elegido (P1); sin nada elegido, la barra de estado dice «✕ Elegí primero los elementos a mover» y se vuelve a Seleccionar. Clic en el punto base y en el destino, con los enganches y la entrada numérica de siempre (la cota del trazo dice distancia y ángulo); mientras tanto lo elegido se ve en el destino a trazos en el acento (vigas y muros con trazo de 3 px, columnas y losas con borde a trazos y relleno al 12 %). Mover es un Ctrl+Z y vuelve a Seleccionar con lo movido elegido; Copiar deja una copia por clic desde el mismo punto base, cada una un Ctrl+Z, hasta Esc. El panel de la herramienta dice *MOVER* o *COPIAR* y cuántos elementos están elegidos. *Elegir por filtro* va al pie de Propiedades en Modelo cuando no hay un elemento elegido (o hay varios): título `seccion` con el ícono `filtro`, *Tipo*, *Sección* (columnas y vigas), *Material*, *Pisos* (*Este piso* o *Todos*) y el botón *Elegir N vigas* con la cuenta al día.

![Mover con la vista previa en el destino](img/mover.png)
- **Entrada numérica** (`EntradaNumerica`): al escribir un número aparece junto al cursor con *Largo* y *Ángulo*; Tab pasa de uno al otro, Enter fija el punto y Esc la cierra. Sin ángulo, sigue la dirección del cursor.
- **Panel de la herramienta** (`PanelHerramienta`, en lugar de Propiedades): título *Nueva viga* (o columna, losa, muro, eje), *Sección* y *Material* con *Automática* primero (la más usada del modelo o una por defecto), *Espesor* en losas y muros, *Encadenar tramos* y *Partir en cada columna*, y una ayuda breve en `TEXTO_2`.
- Clic derecho cancela el tramo; Backspace saca el último punto; cada elemento creado es un Ctrl+Z.

### Dibujar en la vista 2D

Muestra del 28/11/2026 (entrada [2026-11-28-06](bitacora/2026-11-28-06-dibujar-calculo.md)), con la misma línea que la planta.

![Herramienta Puntual sobre el pórtico de ejemplo: cargas del caso D y enganche al medio de B2](img/dibujar-calculo.png)

- **Barras *Dibujar* y *Enganche*** del pórtico plano, en la barra de dibujo: Nudo, Barra y Apoyo en la etapa *Modelo* y Puntual y Repartida en *Cargas* ([Etapas de trabajo](#etapas-de-trabajo)) (`gui.dibujo_calculo.HERRAMIENTAS_CALCULO` y `ENGANCHES_CALCULO`): Seleccionar, Nudo, Barra, Apoyo, Puntual y Repartida con los íconos del catálogo; la misma lista *Enganches* (Grilla, Nudos, Medio, Cruces, Perpendicular, Sobre la barra, Polar y Prolongaciones y cruce de guías) y Orto F8. Los enganches se recuerdan aparte de los de la planta (`dibujo_calculo/<clave>`). Elegir una herramienta pasa a la vista de frente; pasar a 3D vuelve a Seleccionar.
- **Vista mientras se dibuja:** el mismo trazo, guía, marca y pastillas que la planta (`gui.dibujo.Dibujo`). Con Puntual y Repartida, las cargas del caso elegido en acento: flechas largas de 2 px para las concentradas, una fila de flechas cortas de 1,2 px con su línea para las repartidas y un arco con punta para los momentos, a tamaño fijo en pantalla.
- **Panel de la herramienta** (`PanelCalculo`, en lugar de Propiedades): título (*Nueva barra*, *Apoyo*, *Carga puntual*…), y solo las filas de la herramienta: E, A e I con sus unidades; Tipo de apoyo; Caso (desplegable editable: un nombre nuevo crea el caso), Fx, Fy y Mz o qx y qy, y Ejes (Globales o Locales de la barra). Ayuda breve en `TEXTO_2`.
- El modelo vacío se ve a 40 px por metro, para empezar a dibujar; al primer clic la vista se queda donde está (no sigue al encuadre automático) hasta que se pulsa F.

## Un solo modelo

Decidido el 28/11/2026 con muestras en los dos temas (entrada [2026-11-28-11](bitacora/2026-11-28-11-un-solo-modelo-interfaz.md)): el edificio manda, el pórtico plano queda aparte.

- **Sin selector *Edificio | Cálculo*: dos tipos de proyecto** (Idea 10, aprobada el 02/12/2026). Cada proyecto es un *Edificio* o una *Estructura de barras* y lo elige quien lo crea: la pantalla de inicio (*Archivo › Nuevo proyecto*, Ctrl+N; hasta el 22/12/2026, *Nuevo edificio*) empieza un modelo físico vacío, del que el modelo de cálculo se genera solo (`Proyecto.modelo_calculo`, #74), y *Nueva estructura de barras* un pórtico, cercha o viga continua armado a mano con nudos, barras y apoyos. El tipo no cambia después y se ve siempre en la barra de título (§Barra de título propia). Cada tipo tiene solo sus herramientas: en un edificio no están las tablas de nudos y barras ni las herramientas del modelo de cálculo (tampoco en el buscador), y ningún agente propone nudos y barras; en una estructura de barras no están *Plantas* ni las herramientas del edificio. *Importar DXF* arma barras en una estructura de barras; en un edificio deja las capas de calco (§Importar DXF). *Calcular* (F5) resuelve lo que corresponda: el edificio, en 3D, con los casos `D` y `L` y las combinaciones de la norma de cargas del proyecto, nombradas con su artículo (con ASCE 7-16, `2.3.1(1): 1.4·D` y `2.3.1(2): 1.2·D + 1.6·L`); las tablas de *Cargas* las listan con la norma como detalle.
- **Las etapas mandan sobre la ventana.** El panel inferior no tiene fila de pestañas de primer nivel: la etapa elegida arriba dice qué se ve y solo quedan sus pestañas. Desde el 01/12/2026 son *Modelo › Cargas › Cálculo › Dimensionamiento* (ver [Etapas de trabajo](#etapas-de-trabajo)).
- **Modelo de cálculo** (`gui.resultados_edificio.PanelModeloCalculo`): las barras generadas, sus nudos, tipo, de qué elemento salen, su tramo sobre el eje y sus brazos rígidos, con la nota *Generado del edificio · N nudos · B barras · D diafragmas · solo lectura*. Se cambia el edificio y el modelo se vuelve a generar.
- **Por elemento** (`PanelResultadosEdificio`): *Vigas*, *Columnas* y *Muros* son pestañas de primer nivel (22/12/2026); en vigas, el piso, M izq., M⁺ máx., M⁻ máx., M der. y |V| máx.; en columnas y muros, N en la base, N mín., N máx., |Mz| máx, |My| máx, |Vy| máx, |Vz| máx y T máx (U6, 22/12/2026: el cortante va por plano local, como el momento). Los esfuerzos se leen sobre el elemento del edificio aunque el cálculo lo haya partido en barras (`ModeloCalculo.resumen`); una viga apoyada sobre un muro dice *sobre muro*. Clic en una fila: elige el elemento. Con una envolvente se agrega *Gobierna* (en vigas, la combinación del mayor momento; en columnas y muros, la de la mayor compresión), en los extremos del eje va el valor más negativo, y *Reacciones*, *Desplazamientos* y *Derivas* llevan una fila con los máximos y otra con los mínimos: no son simultáneos. La ayuda emergente de cada número dice qué combinación lo da.
- **Diagramas en la planta** (`gui.diagramas_planta`, 22/12/2026). El diagrama de cada viga del piso se rebate a un costado de su eje, con una sola escala por piso (el mayor mide 0,18 del largo medio de las vigas): el momento del lado traccionado (M− arriba, M+ abajo), V y δ con el positivo arriba (δ en mm). «Arriba» es el de la lectura de un plano: en una viga vertical, la izquierda. My y Vz van hacia el lado que tienen en el espacio. N va escrito al lado de cada columna y muro, al pie del tramo que llega al piso. Colores `positivo` y `negativo`, relleno suave y números en el apoyo y el tramo, que se corren hacia adentro de su viga si pisan otro. Una envolvente dibuja la parte positiva de los máximos y la negativa de los mínimos, en la planta y en 3D; en un pórtico de frente quedan afuera las barras oblicuas a su plano. Abajo a la izquierda: piso, esfuerzo, combinación y unidad.
- **Vista del edificio:** *Planta* | *3D*. En 3D y en la etapa *Cálculo*, arriba a la izquierda, *Mostrar* *Físico* · *Analítico* · *Ambos* (`segmento` en un `grupo`; Idea 10): las piezas con volumen (columnas, vigas colgadas de su nivel, muros y losas, sólidas con el color de su material o, en la vista alámbrica, en `TEXTO_3` translúcido), el modelo de cálculo (barras, nudos, brazos rígidos en `ACENTO`, diafragmas con su maestro y empotramientos) o los dos. En *Modelo* y *Cargas* el 3D muestra solo el edificio que se dibuja: el modelo analítico se mira, no se edita. Las barras se dibujan siempre: un clic en una elige el elemento del que sale y lo resalta. Los diagramas son del plano `x-y` local de cada barra (en vigas, la flexión vertical) con una sola escala; llevan números solo en las vigas (momento y cortante) o en columnas y muros (axil), y ninguno con más de 300 barras.
- **Consola** Python: un panel propio (*Ayuda › Para desarrolladores › Consola Python*), no una pestaña de las etapas.

### Etapas de trabajo

Decidido el 01/12/2026 con el esquema de la arquitectura y una maqueta en los dos temas (entrada [2026-12-01-01](bitacora/2026-12-01-01-etapas-de-trabajo.md)): la pantalla se ordena por la instancia del trabajo, no por el tipo de panel.

- **Cinco etapas** (`gui.etapas`, sin Qt; la ventana las aplica en `Ventana._aplicar_etapa`): *Modelo › Cargas › Cálculo › Dimensionamiento › Memoria*. *Memoria* se encendió el 22/12/2026 (U10, ver [Etapa Memoria](#etapa-memoria)). Ctrl+1 a Ctrl+5 (también en el buscador, *Ir a …*). Las antiguas *Geometría*, *Análisis*, *Resultados* y *Diseño* pasan a *Modelo*, *Cálculo* (análisis y resultados juntos) y *Dimensionamiento*. Una etapa con datos al día lleva ✓ en su nombre.
- **Se edita en dos.** *Modelo* y *Cargas* editan; en *Cálculo* y *Dimensionamiento* un clic solo elige: la planta y la vista 2D no borran con Supr, las propiedades son texto y la barra de dibujo no se ve.
- **Qué cambia con la etapa:**

| | Modelo | Cargas | Cálculo | Dimensionamiento |
|---|---|---|---|---|
| Barra de dibujo | Edificio: Eje, Columna, Viga, Losa, Muro. Pórtico: Nudo, Barra, Apoyo | Pórtico: Puntual y Repartida | — | — |
| Barra contextual | Vista, pisos | Vista, pisos, *Caso* (en planta) | Vista, pisos, Diagrama, Plano, Pórtico, Combinación y Valores; en 3D, además, Mostrar | Vista, *Norma* (ícono `norma` y desplegable con la norma de hormigón) |
| Árbol (título del panel) | *Edificio* o *Estructura*: la geometría | *Cargas*: casos, cargas por piso, losas del piso, combinaciones y variables del proyecto (edificio); cargas y combinaciones (pórtico) | *Cálculo*: estado, combinaciones (eligen el diagrama), casos y modelo de cálculo (edificio); combinaciones, cargas, barras y nudos (pórtico) | *Dimensionamiento*: barras y secciones |
| Propiedades | Geometría, sin cargas | Solo las cargas (de la planta, la losa o lo que recibe la viga o el muro) | Solo lectura: datos y *Esfuerzos* de la combinación que se ve | Diseño de la barra elegida (pórtico) |
| Panel inferior | Tablas sin columnas de carga | *Pisos* y *Losas* con sus cargas (edificio); casos, cargas y combinaciones (pórtico) | Resultados, *Modelo de cálculo*, *Revisión* y *Dinámica* (pórtico) | Diseño |
| Vista | Planta o frente sin resultados | Planta con zonas tributarias y cargas | Planta del edificio con diagramas (o 3D), o el pórtico con diagramas | Planta o frente |

- **Solo íconos** (pedido del 01/12/2026, con la maqueta aprobada el mismo día): los botones de la fila superior y de las barras contextual y de dibujo no llevan palabras. El nombre va en la ayuda emergente y en el nombre accesible (`ventana._solo_icono`); las etiquetas tenues (*Vista*, *Planta*, *Diagrama*, *Combinación*, *Caso*, *Dibujar*, *Enganche*) se quitan y los desplegables dicen lo suyo al pasar el mouse. En la fila de etapas, cada una es su ícono (`etapas.ICONOS`: `modelo`, `cargas_planta`, `momento_flector`, `armadura`, `memoria`), separadas por una flecha (desde el 22/12/2026, ver abajo); la activa suma su nombre y las que están al día, un ✓. Buscar es la lupa. Íconos nuevos del catálogo: los cinco enganches (`enganche_grilla`, `enganche_ejes`, `enganche_extremos`, `enganche_medio`, `enganche_cruces`), `orto`, `proyeccion_paralela`, `proyeccion_perspectiva`, `valores` y `dimensionar` (reservado para el dimensionamiento del edificio).
- **Flechas entre etapas** (`controles.FlechaEtapa`, elegidas por Jerónimo Bareiro el 22/12/2026 entre 18 candidatas): ángulo de 9 × 14 px, trazo recto de 2,5 px con puntas a escuadra, plano y sin degradado. En `acento` desde *Modelo* hasta la etapa activa y en `borde_fuerte` las que faltan.
- **Calcular** (`controles.BotonCalcular`, `primario`): triángulo de 16 px, «Calcular» en negrita, punto de 8 px con el estado del cálculo (`pendiente` u `ok`) y «F5» más chico al 70 %. El lugar del punto está siempre reservado: el botón no cambia de ancho.
- **Cada etapa recuerda su vista** (planta, frente o 3D) mientras el proyecto no cambie de tipo; la primera vez, el edificio entra a *Cálculo* en la planta con el diagrama (22/12/2026; antes, en 3D). Si la planta que se ve no tiene vigas, como la base, pasa a la más baja que tiene.
- Calcular (F5) pasa a *Cálculo*, Diseñar a *Dimensionamiento*, y elegir una herramienta de dibujo pasa a la etapa que la tiene. *Revisión* y *Dinámica* son pestañas de *Cálculo*.

### Etapa Memoria

Encendida el 22/12/2026 (U10, muestra aprobada «con vista previa»; entrada [2026-12-22-07](bitacora/2026-12-22-07-memoria-edificio.md)). Es la última etapa y no edita el modelo: muestra la memoria de cálculo tal como sale en el PDF.

- **Lienzo:** las páginas del PDF, una debajo de otra, dibujadas con pypdfium2 (`gui.memoria.VistaPaginas`, objeto `paginas`) sobre el fondo del tema; cada página es blanca con sombra de borde y la que se eligió en el árbol lleva el borde en el acento. No hay barra de dibujo, selector de vista ni panel inferior: al salir de la etapa la ventana los repone como estaban.
- **Árbol (*Capítulos*):** los capítulos y subcapítulos del índice del PDF. Un clic lleva a su página; la casilla de cada capítulo lo incluye o lo excluye y se guarda en el módulo `proyecto` del `.nrv` (`memoria.excluir`, versión 2); como la carátula, no suma un paso de Ctrl+Z.
- **Propiedades:** la carátula (nombre, autor, fecha, revisión; se guardan al salir del campo) y el estado: páginas, normas, elementos que no cumplen y el aviso de módulo experimental del dimensionamiento.
- **Barra contextual:** *Abrir PDF* (ícono `imprimir`, abre el PDF de la vista previa en el visor del sistema) y *Exportar memoria* (ícono `exportar`, botón `primario`, guarda el PDF donde se elija; Ctrl+P sigue funcionando desde cualquier etapa).
- **Cuándo se rehace:** al entrar en la etapa y, mientras se está en ella, 400 ms después de que cambien el modelo, los resultados, el diseño, la dinámica o los datos de la memoria. Si falta calcular, la memoria del edificio calcula con la envolvente y diseña (salvo que se excluya *Dimensionamiento*); un error del cálculo se muestra en el estado, sin ventana emergente.
- **Contenido del edificio** (`memoria.edificio.memoria_edificio`): alcance, geometría (pisos, una planta por cada planta distinta con ejes, losas, huecos, muros, vigas y columnas, y las que no cumplen en rojo; axonometría; tablas de elementos), materiales, cargas (con el control de equilibrio ΣR = Σcargas por caso), combinaciones, modelo de cálculo, resultados (derivas, reacciones por combinación, pórticos por eje con la envolvente y esfuerzos por elemento) y dimensionamiento (resumen, vigas, columnas y verificaciones detalladas de los elementos que no cumplen más un ejemplo de cada tipo).

### Paneles acoplables

Muestra del 28/11/2026 (entrada [2026-11-28-07](bitacora/2026-11-28-07-paneles-acoplables.md)), en tema oscuro con el asistente abierto.

![Ventana con los paneles Asistente de IA y Estructura a la izquierda y Tablas y resultados abajo](img/paneles-acoplables.png)

- **Barras fijas** (`QToolBar` que no se mueven): la superior y la contextual arriba y el riel de menús a la izquierda, fuera del área de los paneles, así los paneles se acoplan entre ellas y la vista.
- **Barra de dibujo** (`barra_dibujo`, en la fila de la contextual; ver [Barra de dibujo en grupos](#barra-de-dibujo-en-grupos)): las herramientas y enganches del modo que se ve, en una barra que se mueve con su asa a cualquier borde (a los costados se pone vertical: sus `QBoxLayout` cambian de dirección) o se desacopla.
- **Paneles** (`gui.paneles.crear_panel`): Estructura (izquierda; su título dice *Edificio* en ese modo), Propiedades (izquierda, debajo del árbol; ver *Distribución de fábrica*), Tablas y resultados (abajo, solo debajo de la vista: las esquinas son de los paneles laterales) y Asistente de IA (izquierda, junto al riel, cerrado al empezar). Barra de título propia (`TituloPanel`, fondo `PANEL`): el nombre con el estilo de `titulo_arbol` y dos botones `boton_panel` de 14 px, *Desacoplar* (`desacoplar`, cambia a *Acoplar* cuando flota) y *Cerrar* (`cerrar`). Se arrastra por el título; doble clic desacopla o acopla. Separadores de 1 px en `BORDE`, en `ACENTO` al pasar el mouse.
- **Ver > Paneles**: una casilla por panel y por la barra de dibujo, *Guardar distribución…* (pide el nombre), *Distribuciones guardadas* (cada una se aplica con un clic, y *Borrar*) y *Restablecer distribución*.
- **Distribución de fábrica** (Idea 11, pedida el 02/12/2026; desde el 03/12/2026): a la izquierda, junto al riel, una sola columna con el árbol arriba y Propiedades abajo, apilados (no en pestañas), cada uno con su barra de título; Propiedades con algo más de la mitad del alto. El lienzo a la derecha y las tablas debajo del lienzo. Es la de la primera vez y la de *Restablecer distribución*; la versión de distribución pasó a 2, así que quien tenía guardada la de antes (Propiedades a la derecha) abre con esta.
- La ventana guarda su tamaño, posición y distribución al cerrar (`ventana/geometria` y `ventana/estado` en las preferencias) y las recupera al abrir; las distribuciones con nombre van en `distribuciones/<nombre>`.

## Visor

Decidido el 28/11/2026 con muestras en los dos temas (entrada [2026-11-28-08](bitacora/2026-11-28-08-visor-unico.md)): un solo visor en lugar de una vista 2D y otra 3D, y un giro que no tumba el modelo. Se eligió dibujar las vistas planas con Qt (como hasta ahora, con dibujo y enganche) y la vista 3D con VTK, que resuelve las caras ocultas en la placa de video y aguanta modelos grandes; se descartó dibujar todo con Qt.

![Vista 3D girando alrededor de un punto de la viga B2, con la brújula de vistas abajo a la derecha](img/visor-3d.png)

- **Selector *Vista*** (`Ventana.selector_vista`), primer control de la barra contextual: *Planta* (`vista_planta`) y *3D* en un edificio, *Frente* (`vista_alzado`) y *3D* (`vista_3d`) en un pórtico plano, como `QToolButton` `segmento` con ícono y texto en un `grupo`; en 3D, además, *Paralela* | *Perspectiva* (paralela por defecto). *Frente* y *Lateral* de un pórtico del edificio se suman después. En un edificio, la brújula siempre mira en 3D.
- **Un mismo visor:** pasar de *Frente* a *3D* parte de la cámara que muestra lo mismo que la vista de frente y la lleva a la isométrica con una transición de 220 ms; volver la lleva al encuadre de la vista de frente y recién ahí cambia de lienzo, sin salto. Arrastrar con el botón derecho en la vista de frente pasa a 3D sin transición y sigue girando.
- **Navegación igual en todas las vistas:** rueda, acercar o alejar hacia el cursor; botón del medio (o Mayús + izquierdo en 3D), desplazar; `F` o `Inicio`, encuadrar; doble clic con el medio, encuadrar. Girar: botón derecho arrastrado (en 3D también el izquierdo); un clic derecho sin arrastrar sigue terminando el trazo de la herramienta. Clic izquierdo, elegir.
- **Giro tipo plato** (`gui.camara3d.Camara3D`): acimut alrededor de Z y elevación de −90° a 90°, sin rolido (la Z del modelo siempre vertical en pantalla). Gira alrededor del punto del modelo que está bajo el cursor al empezar (si no hay, del centro del modelo), que queda fijo en la pantalla y se marca con un punto de `ACENTO` mientras se gira. 0,4° por píxel.
- **Brújula de vistas: cubo de vistas** (`gui.brujula.Brujula`, Idea 8, diseño aprobado el 01/12/2026 con la maqueta interactiva v2; implementado el 03/12/2026, entrada [2026-12-03-02](bitacora/2026-12-03-02-pantalla-carga-cubo-propiedades.md)), abajo a la derecha de la vista de frente y de la 3D, sobre la barra de coordenadas, en una tarjeta cuadrada de fondo `PANEL` y borde `BORDE` sin redondeo:
  - Cubo proyectado con la cámara, caras en `FONDO` con aristas en `borde_fuerte` y la grilla de zonas en `BORDE`; rótulo recto y centrado en cada cara, en mayúsculas (ARRIBA, FRENTE, DERECHA, ATRÁS, IZQUIERDA, ABAJO), en `TEXTO_2` y en `ACENTO` la cara de la vista actual. Cada cara tiene 9 zonas: centro (cara), franjas (aristas) y cuadraditos (esquinas), 26 vistas. La zona de la vista actual va con `ACENTO` al 18 % y la que está bajo el mouse al 28 %, en todas las caras que la comparten.
  - Clic en una zona: mira desde ahí con la transición del visor y encuadra (de frente, en un pórtico, vuelve a la vista plana). Si el puntero se movió más de 3 px es órbita, no clic: arrastrar el cubo gira tipo plato (0,4° por píxel) sin cambiar el zoom, alrededor del centro del modelo.
  - Anillo en `borde_fuerte` por fuera del cubo con N, E, S y O en cuadraditos (N en `ACENTO`), que giran con el acimut y nunca quedan tapados (Y es el norte). Arrastrar el anillo gira solo en planta; clic en un punto cardinal gira en planta hasta dejarlo arriba, con la misma elevación.
  - Botones de 20 px en las esquinas con íconos del catálogo: arriba a la izquierda *Vista inicial* (`vista_inicial`); arriba a la derecha *Girar 90°* a la izquierda y a la derecha (`girar_antihorario`, `girar_horario`); abajo a la derecha *Más opciones* (`mas_opciones`): Paralela o Perspectiva, fijar la vista actual como inicial, volver a la inicial, tamaño del cubo (chico, mediano, grande), mostrar anillo y mostrar flechas. En una vista de cara aparecen ▲ ▼ ◀ ▶ para pasar a la cara vecina.
  - Debajo, el nombre de la vista (*Frente*, *Arista Frente · Derecha*, *Esquina Arriba · Frente · Derecha* o *Vista libre*) y los ángulos (giro · elevación); abajo a la izquierda, el triedro X (`NEGATIVO`), Y (`OK`), Z (`ACENTO`) que sigue la cámara (en la maqueta iba en la esquina del lienzo; acá queda dentro de la tarjeta para no ocupar la esquina de la etiqueta del piso, zona 6 de la guía).
  - Vista inicial: la esquina Arriba · Frente · Derecha (45°, 35,26°), o la que se fije en el menú. Tamaño, anillo, flechas y vista inicial se guardan en las preferencias (`visor/…`).
  - Reemplaza a la brújula circular con los ejes como bolitas (28/11/2026).

![Cubo de vistas en el tema claro: esquina, frente con flechas, vista libre con una arista resaltada, planta y vista desde abajo](img/brujula-cubo-claro.png)
- **Vista 3D:** grilla del terreno en el plano del nudo más bajo, cada 1 m en `BORDE` y marcada cada 5 m en `borde_fuerte` (se agranda de a 5 si salen más de 60 líneas); botones de zoom y encuadre arriba a la derecha como en la vista de frente, con *Cargas* en el mismo grupo. La ayuda de navegación («Arrastrar: girar · Medio: desplazar · Rueda: zoom · F: encuadrar») ya no flota sobre el dibujo: sale 8 s en la barra de estado al pasar a 3D (Idea 9, aprobado por Jerónimo Bareiro el 04/12/2026, [`interfaz.md`](interfaz.md) §3.1). Las etiquetas de valores van sobre `PANEL`, así se leen en los dos temas.
- **Aspecto del 3D: estilo A · Técnico lineal** (Idea 9, decidida el 02/12/2026 con la maqueta `gui/visor-3d-estilos/`; implementado el 04/12/2026, entrada [2026-12-04-02](bitacora/2026-12-04-02-visor-3d-tecnico-lineal.md)). Se dibuja como un plano de cálculo, todo sin luces (`lighting=False`) y sin tubos ni esferas: barras de 2,2 px en `estructura` (la elegida, 3,5 px en `acento`); nudos como cuadraditos huecos de 7 px (borde `estructura`, relleno `panel`), como en la vista de frente; apoyos con su símbolo en trazo de 1,2 px `texto_2`: empotramiento como placa con rayado hacia abajo, articulación como pirámide con la punta en el nudo y deslizante como pirámide sobre una placa; cargas en trazo de 1 px `texto` con punta chica, las distribuidas con la línea que une las colas, y su valor («q = 34.00 kN/m», «P = 15.00 kN»); diagramas con relleno al 10 %, contorno de 1,3 px y ordenadas cada 0,5 m al 55 %, en `positivo` y `negativo`, con los valores en negrita del color de su signo sobre una caja `panel`; deformada en trazo discontinuo de 1,75 px en `acento` (como en la vista de frente); ejes de proyecto del edificio en trazo y punto `texto_3` con su burbuja en el terreno. Las piezas del edificio (*Mostrar: Edificio*) van al 12 % con aristas de 1 px en la **vista alámbrica**; por defecto van sólidas (abajo).
  - **Tipografía igual a la vista de frente:** los rótulos de VTK usan el archivo de la fuente de la interfaz (`vista3d.archivo_fuente`: `fc-match` en Linux y macOS, el registro de fuentes en Windows; si no se encuentra, la de VTK) a 8 pt pasados a píxeles con los ppp y la escala de la pantalla (`Vista3D.tam_texto`). La etiqueta del diagrama es un `QLabel#etiqueta_lienzo` sobre el lienzo, abajo a la izquierda: la misma etiqueta chica con borde `borde` y fondo `panel` de la vista de frente, con la misma notación, «Momento [kN·m] · combinación». `vista3d.capturar` la dibuja igual en las imágenes sin ventana.
  - **Vista sólida del edificio por material (por defecto desde el 26/12/2026)**, pedida por Jerónimo Bareiro con la muestra `gui/volumenes-material/` («que la vista propuesta sea la predeterminada y que sea una opción la vista alámbrica»). En la planta y en el 3D, en todas las etapas. **3D:** cada columna, viga, muro y losa con su sección real (la losa extruida hacia abajo en su espesor, sin sus huecos), sombreado plano con la luz de la escena (`ambient` 0,25, `diffuse` 0,65, sin brillo) y el color de su **material** (`estilo.COLORES_MATERIAL`: hormigón `#B4B9C0`, acero `#4F7398`, iguales en los dos temas por P10); aristas de 1 px `#5B6270` (claro) o `#2A3346` (oscuro), las de cada losa entera y no las de sus piezas; la pieza elegida en `acento`; en Dimensionamiento, el color del estado (cumple, no cumple, sin diseño); en Cálculo, al 35 % para que se vean las barras y los diagramas. **Planta:** la losa en el color del material al 35 % sobre `panel`, la banda (viga de 1 m de ancho o más, #149) al 60 % con borde `texto_3`, la viga al 95 % con borde `estructura`, columnas y muros cortados llenos (`estructura`; el acero, con su color); rótulos cortos que no se pisan: en la viga solo sus medidas (`30 × 30`, la banda `Banda 280 × 30` adentro) y solo si entran a lo largo; en la losa el nombre acortado al ancho del paño y debajo espesor y área si entran, en el tramo más ancho de adentro si la losa está recortada; en el hueco el rótulo acortado a su ancho. Con las cargas del caso (Cargas) la losa vuelve al relleno tenue para que se vean las zonas tributarias. **Vista alámbrica** (la de antes, como opción): botón `vista_alambrica` en el grupo de zoom y encuadre del lienzo (planta y 3D del edificio), casilla *Ver › Vista alámbrica* y *Preferencias › Interfaz › Vista alámbrica del edificio*; los tres son el mismo ajuste (`interfaz/alambrica`, apagado por defecto).
  - **Estilo B · Sólido CAD** (barras con su sección extruida, zapatas, diagramas como cintas): es para las barras ya dimensionadas y espera a la etapa Dimensionamiento (C5/U7). Queda preparado `Escena.dimensionadas` (hoy vacío) y `escena3d.ESTILOS`: cada barra se dibujará según su estado y en un modelo pueden convivir los dos.

![Edificio en 3D con el estilo técnico lineal, tema claro](img/visor-3d-tecnico-claro.png)
![Edificio en 3D con el estilo técnico lineal, tema oscuro](img/visor-3d-tecnico-oscuro.png)

## Convenciones técnicas en los dibujos

Regla de Jerónimo Bareiro del 03/12/2026 ([`interfaz.md`](interfaz.md) P10): en los dibujos de elementos, deformadas y diagramas de esfuerzos mandan la nomenclatura y los colores técnicos de uso común en la ingeniería estructural, aunque no combinen con la paleta de la app. Los tokens de dibujo de `estilo.py` (`estructura`, `positivo`, `negativo`…) se ajustan a esa convención y no al revés.

## Ventanas de aviso

Aprobado por Jerónimo Bareiro el 03/12/2026 (entrada [2026-12-03-02](bitacora/2026-12-03-02-pantalla-carga-cubo-propiedades.md)). Las ventanas modales que avisan algo salen de `gui.avisos` y siguen la tabla de avisos de [`interfaz.md`](interfaz.md) §3.1:

- Ícono del catálogo de 36 px a la izquierda, sin los íconos nativos del sistema: `aviso` en `aviso_texto` para lo que no se pudo hacer y los errores, `info` en `acento` para lo informativo y `ayuda` en `acento` para las preguntas.
- Botones en español (*Aceptar*, *Cancelar*, *Descartar*, *Sí*, *No*, *Guardar*, *Cerrar*) con el estilo de los botones del tema. *Mostrar detalles…* y los diálogos de archivos se traducen con la traducción de Qt (`qtbase_es`), que se carga al arrancar.
- El error inesperado lleva el detalle técnico desplegable.
- **Ícono universal de ayuda** (`avisos.IconoAyuda`): un «?» de 16 px (`ayuda`) en `texto_3`, en `acento` con el mouse encima, junto al título del panel; la ayuda aparece al pasar el mouse, sin clic. Reemplaza al texto de ayuda escrito al pie del panel de cada herramienta.

## Pantalla de carga

Idea 4, diseño aprobado el 03/12/2026 con la maqueta `gui/pantalla-carga/` de los archivos del proyecto; implementada el mismo día (`gui.pantalla_carga`, entrada [2026-12-03-02](bitacora/2026-12-03-02-pantalla-carga-cubo-propiedades.md)). Toma la línea de la carátula de la memoria.

![Pantalla de carga en el tema claro, en el paso 2 de 5](img/pantalla-carga-claro.png)

- **Ventana** sin marco y translúcida (`Qt.FramelessWindowHint | Qt.SplashScreen` con `WA_TranslucentBackground`), con la tarjeta de 640 × 380 px centrada en la pantalla: esquinas de 10 px, borde de 1 px en `BORDE`, fondo `PANEL` al 86 % (claro) o al 84 % (oscuro) y sombra suave. Fuera de la tarjeta todo es transparente. Toma el tema de las preferencias.
- **Rótulo** alineado a la derecha, a 44 px del borde y a 104 px de arriba, con un ancho común de 190 px: sobretítulo «ANÁLISIS Y DISEÑO ESTRUCTURAL» en `ACENTO`, negrita, 9,5 px, espaciado letra a letra con `QFontMetricsF` para ocupar justo ese ancho; logotipo recortado a su caja visible con la geometría de `nervi.memoria.marca` (tonos de la carátula en el claro, isotipo cian #00E5FF en el oscuro); «Versión X.Y.Z» a la izquierda y el mes y año a la derecha en `TEXTO_3`, 11,5 px. Sin filete.
- **Pie:** el paso actual en `TEXTO_2` (12,5 px) con «k / n» a la derecha, una barra de 3 px en `ACENTO` sobre `PRESIONADO` y «Software libre de análisis y diseño estructural · GPL-3.0» en `TEXTO_3`, 11 px.
- **Triángulo de isotipos** arriba a la izquierda, sin fondo y saliéndose de la tarjeta: 6 filas en grilla (paso de 48 × 56 px, isotipo de 30 px de alto), la fila f con 6 − f isotipos (21), el primero en (−50, −76) respecto de la tarjeta. La opacidad baja de 0,95 a 0,45 por diagonal.
- **Aparición:** desde el inicio, los 21 como contornos tenues (`TEXTO_3` al 45 %, 0,8 px). Al llegar a la fracción f de la carga quedan completos round(f · 21), de a uno cada 110 ms y por diagonales desde la esquina: trazo `ACENTO` en 0,45 s, relleno de 0,4 a 0,8 s (cada isotipo como grupo con su opacidad) y el trazo se apaga en 0,3 s. Al terminar, los que faltan entran cada 30 ms, la pantalla se funde en 0,2 s y deja al frente la ventana, que ya está abierta detrás.
- **Pasos reales** (`app.PASOS_CARGA`): iniciar la interfaz, cargar el núcleo de cálculo (`nervi._core`), cargar normas, preparar el visor 3D (importa PyVista y VTK, lo que más tarda) y abrir el proyecto. `--sin-pantalla-carga` o `NERVI_SIN_PANTALLA_CARGA=1` arrancan sin ella.

## Pantalla de inicio

Aprobada con maqueta animada el 22/12/2026 (`nervi.gui.inicio` y `nervi.gui.fondo_inicio`).

- **Cuándo se ve:** al abrir Nervi sin un archivo, siempre, y con *Archivo › Nuevo proyecto* (Ctrl+N). Ocupa toda la ventana. No se cierra con Esc ni con un clic afuera; si había un proyecto abierto, *Volver al proyecto* la cierra sin tocarlo. Minimizar, maximizar y cerrar siguen arriba a la derecha, y la franja de arriba arrastra la ventana.
- **Tarjeta:** 840 px de ancho, esquinas de 6 px, translúcida y quieta. Tipo de proyecto (dos tarjetas), norma de cargas, hormigón y unidades; *Crear proyecto*, *Abrir* y *Desde un DXF*; hasta tres recientes con su tipo y su fecha (*hoy 15:10*, *ayer*, *15/12*), y dos ejemplos. En una ventana chica se desplaza por dentro.
- **Fondo:** la interfaz desenfocada 5 px, **quieta y sin acercamiento**; al abrir Nervi, con el edificio de ejemplo. Se mueven solo el patrón diagonal del isotipo y tres luces azules y cian, en un ciclo de 24 s.
- **Consumo:** lo quieto se dibuja una sola vez. La cantidad de cuadros, entre 8 y 20 por segundo, se ajusta a lo que tarda cada uno. Se detiene al cerrarla, con la ventana minimizada, con otro programa adelante o si el sistema pide reducir las animaciones.
- **Salida** (*La N vuelve a su lugar*, 0,8 s): la tarjeta se desvanece en 260 ms, el isotipo viaja a la barra en 560 ms desde los 140 y la interfaz se enfoca en 460 ms desde los 300. Con animaciones reducidas, un fundido de 150 ms.
- Mientras se ve, los atajos de la interfaz de atrás no hacen nada, Tab no sale de la tarjeta y los paneles sueltos se esconden.

## Barra de título propia

Muestra aprobada el 28/11/2026 (entrada [2026-11-28-09](bitacora/2026-11-28-09-barra-de-titulo-propia.md)), en tema claro.

![Ventana sin la barra del sistema: la fila superior lleva el logo, el archivo, las etapas, Buscar, Calcular y los botones de la ventana](img/barra-titulo.png)

- La barra de título del sistema no sigue los temas: la dibuja el gestor de ventanas (Windows, KWin, Mutter…). Por defecto Nervi la quita (`nervi.gui.marco`) y la **fila superior hace de barra de título**: logo con el menú Archivo, botones rápidos (Idea 3, aprobada con muestra el 02/12/2026: *Guardar*, *Abrir*, *Deshacer* y *Rehacer*, `QToolButton#rapido` solo con ícono a 16 px, que siguen a su acción: deshabilitados cuando no hay qué deshacer y con la ayuda «Deshacer: … (Ctrl+Z)»; con la ventana angosta se ocultan como el «Sin guardar»), nombre del archivo, etapas, Buscar, Calcular y, al final, un separador de 1 px (`separador_ventana`, `BORDE`) y *Minimizar*, *Maximizar* / *Restaurar* y *Cerrar*.
- **Tipo de proyecto** (Idea 10, muestra aprobada el 08/12/2026, `nervi/gui/tipo-proyecto/` en los archivos del proyecto): después del nombre del archivo, un rótulo `QWidget#tipo_proyecto` de 22 px de alto con borde `BORDE` y esquinas `rc`: ícono del catálogo a 14 px en `TEXTO_2` (`plantas` para *Edificio*, `barras` para *Estructura de barras*) y el nombre en `QLabel#tipo` (`TEXTO_2`, un punto menos). Es un rótulo, no un control: no se pulsa, la ayuda explica el tipo y el nombre accesible es «Tipo de proyecto: …». Con la ventana angosta queda solo el ícono.
- La fila mide 40 px (`marco.ALTO_BARRA`). Buscar es un botón con la lupa y, en la experiencia guiada, «Buscar  Ctrl+K» (el nombre completo va en la ayuda y el texto accesible); Calcular lleva nombre, estado y atajo; 8 px entre Calcular y el separador.
- Botones de la ventana (`boton_ventana`, `boton_cerrar_ventana`): 46 × 40 px, planos y sin esquinas redondeadas, íconos `minimizar`, `maximizar`, `restaurar` y `cerrar` del catálogo a 16 px en `TEXTO_2`. Al pasar el mouse, fondo `HOVER`; *Cerrar* va en `CERRAR_VENTANA` (el rojo de cerrar de los sistemas, igual en los dos temas) con el ícono en `SOBRE_CERRAR_VENTANA`.
- Arrastran la ventana las partes vacías de la fila y sus etiquetas; doble clic maximiza o restaura. Se redimensiona desde una franja de 5 px en los bordes (`marco.BORDE`).
- **Windows**: la ventana conserva el estilo de ventana con marco y solo se le quita el área que dibujaba el sistema (`WM_NCCALCSIZE`); `WM_NCHITTEST` le dice qué es barra (`HTCAPTION`), borde o *Maximizar* (`HTMAXBUTTON`, para el menú de distribuciones de Snap en Windows 11). Así siguen Snap, Win + flechas, la sombra, las esquinas redondeadas y las animaciones.
- **Linux** (X11 y Wayland): ventana sin marco con un margen de 5 px y una línea de 1 px en `BORDE_FUERTE`; el arrastre y el redimensionado los hace el gestor de ventanas (`startSystemMove`, `startSystemResize`).
- *Preferencias › Apariencia › Barra de título* vuelve a la del sistema operativo (se aplica al volver a abrir Nervi).

### Barra de dibujo en grupos

Aprobado con maqueta el 22/12/2026 (`nervi.gui.barra`).

- **Una sola fila** con la barra contextual: el lienzo gana el alto de la segunda.
- **Grupos con sentido de obra**, sin fondo y separados por una línea de 1 px (`linea_barra`): Seleccionar, *Elementos*, *Generar*, *Editar*, enganches y Orto.
- **El piso es un solo control** (`piso`): bajar, lista con el nivel y subir, dentro de un mismo borde. Al lado, el gestor de plantas.
- **Los enganches muestran su resumen** («Extremos, Medio +7») si hay lugar.
- **Con menos lugar se pliega de a un paso** (`barra.NIVELES`): se va el resumen, *Editar* pasa a desplegable, después *Elementos*; si ni así entra, la barra baja a una fila propia. Vuelve sola al agrandar.
- **Un grupo plegado** (`plegable`) muestra el ícono de la herramienta marcada; sin ninguna, el del grupo.
- La barra se sigue pudiendo mover a un costado o soltar; ahí va abierta y sin resumen.

### Ventana angosta o baja

La ventana tiene que entrar en media pantalla de 1280 px (Snap de Windows, o una pantalla de 1920 px con escala de 150 %) y en el alto útil de una de 1366 × 768 con escala de 125 %: su mínimo es de unos 620 × 560 px en todas las etapas (error E1, entrada 2026-12-01-06). Si el sistema le da menos que el mínimo, Windows la recorta: se pierden *Cerrar* y la parte de abajo. Por eso:

- Los textos que pueden ser largos (nombre del archivo, «Sin guardar», barra de estado, títulos de los paneles) son `paneles.EtiquetaRecortable`: se recortan con «…» y no fijan el ancho de la ventana.
- Con la ventana angosta (`Ventana._ajustar_etapas`), la etapa activa muestra solo su ícono (el nombre sigue en la ayuda emergente), se van las flechas entre etapas y «Sin guardar», *Calcular* queda en el ícono y el punto (44 px), las unidades y las normas salen de la barra de estado, los controles de la fila se juntan (6 px en vez de 10) y los controles de *Cálculo* de la barra contextual (diagrama, combinación, valores) y la norma de *Dimensionamiento* bajan a una segunda fila: con el visor 3D, esa barra pedía unos 1000 px. Vuelve sola al agrandar.
- Cada panel acoplado va dentro de un área desplazable (`paneles.desplazable`, objeto `desplazable_panel`): por debajo de 160 × 90 px de contenido aparecen barras de desplazamiento en vez de agrandar la ventana. Con el panel de tamaño normal no se ven.
- Las vistas de dibujo (pórtico y planta) bajan hasta 240 × 160 px (`navegacion.MINIMO_VISTA`).
- Un control nuevo de la fila superior o de la barra de estado no puede subir ese mínimo: `tests/test_gui_ventana_chica.py` lo comprueba en todas las etapas.

## Cómo agregar algo

1. Usá los nombres de objeto existentes (`primario`, `fantasma`, `peligro`, `segmento`, `seccion`, `tenue`, `aviso`…) antes de crear uno nuevo.
2. Si hace falta un estilo nuevo, agregalo en `estilo.qss` con tokens del tema, nunca con un color fijo ni con `setStyleSheet` en el widget (salvo colores de estado calculados, que igual salen de `estilo`).
3. Probalo en los dos temas. `tests/test_estilo.py` comprueba que la hoja estile las partes de los controles compuestos.
