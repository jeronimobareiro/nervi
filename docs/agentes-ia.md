# Conectar un agente de IA (`nervi-mcp`)

Nervi trae un servidor [MCP](https://modelcontextprotocol.io) (Model Context Protocol) para que el agente de IA que ya usa la persona trabaje con Nervi: consulte un proyecto (modelo, desplazamientos, reacciones, diagramas, envolventes, verificaciones, modos), lo arme y lo cambie (un edificio con pisos, ejes, columnas, vigas, losas y muros, o una estructura de barras), lo calcule y lo dimensione, siempre con el motor de Nervi. Sirve para pedir en lenguaje natural ("agregá un piso igual al 1 con vigas de 20 × 50", "¿qué combinación manda en la viga V2?") y para que el agente explique los resultados.

**El agente nunca produce un número de resultado.** Cada cifra sale del motor de Nervi a través de una herramienta, sin redondear, y el servidor le pide al agente que diga de qué herramienta y de qué caso o combinación la sacó. La responsabilidad del cálculo sigue siendo de la persona profesional que firma.

**El agente no cambia lo que ve la persona sin su visto bueno.** Con la ventana abierta, cada cambio (del edificio, de las barras, del diseño, de las combinaciones o de la dinámica) llega como *propuesta*: Nervi calcula un resumen de lo que cambia ("Agrega columna C5", "Cambia B2 (A, I)") y la persona lo aplica o lo descarta; lo aplicado se puede deshacer con Ctrl+Z y queda anotado en el historial del `.nrv` con su origen. Con `nervi-mcp --editar` el agente trabaja en **su propio proyecto**, nuevo o abierto desde un archivo: ahí sus cambios se aplican directamente, se pueden deshacer, quedan en el historial del `.nrv` y el archivo solo cambia cuando lo guarda (dejando la versión anterior como `.bak`).

## Instalación

**Con el instalador** no hace falta nada más: `nervi-mcp` viene junto a Nervi.

- **Windows:** `nervi-mcp.exe` está en la carpeta donde se instaló Nervi (por omisión `C:\Program Files\Nervi\nervi-mcp.exe`). En la configuración de la app de IA, `"command"` es esa ruta completa.
- **Linux (AppImage):** `Nervi-….AppImage mcp` lanza el servidor en vez de la ventana. En la configuración, `"command"` es la ruta del AppImage y `"args": ["mcp"]` (o `["mcp", "ruta/al/portico.nrv"]` para un archivo, o `["mcp", "--editar"]` para el proyecto propio del agente).
- **Linux (.rpm, Fedora y derivadas):** el paquete deja `nervi-mcp` en `/usr/bin`. En la configuración, `"command"` es `nervi-mcp` (y `"args"`, la ruta del `.nrv` si se quiere un archivo).

**Con Python:**

```bash
pip install "nervi[ia]"
```

Suma el SDK oficial de MCP (licencia MIT) y el comando `nervi-mcp`. Funciona con las versiones 1.x y 2.x del SDK.

## Cómo se usa

La app de IA lanza `nervi-mcp` y le habla por la entrada y salida estándar (`stdio`). Hay tres modos:

- **Con la ventana abierta** (`nervi-mcp`, sin argumentos). En Nervi, la persona toca el ícono del asistente (✦) en la barra lateral y luego **Conectar con mi IA** (también está en el buscador, Ctrl+K). En ese panel aparecen las propuestas del agente para aplicarlas, verlas antes o descartarlas, y cada consulta que hace. Desde ahí el agente consulta lo que está abierto, aunque no esté guardado, ve lo que la persona tiene seleccionado ("¿cuánto momento tiene esta barra?") y puede dejar propuestas. Al desconectar o cerrar Nervi, el agente deja de tener acceso y lo dice.
- **En su propio proyecto** (`nervi-mcp --editar`, o `nervi-mcp --editar ruta/al/proyecto.nrv` para empezar desde un archivo). No necesita la ventana. El agente crea un proyecto (`nuevo_proyecto`) o abre uno (`abrir_proyecto`), lo edita directamente, lo calcula y lo dimensiona, deshace lo que haga falta y lo guarda con `guardar_proyecto`: sin ruta, en el archivo que abrió; si el archivo ya existe, la versión anterior queda como `.nrv.bak`, y un archivo que no es el abierto solo se reemplaza si la persona lo pidió (`sobrescribir`). No abandona cambios sin guardar salvo que se le diga (`descartar_cambios`). Conviene que trabaje sobre una copia del proyecto y que la persona lo abra en Nervi para revisarlo.
- **Con un archivo** (`nervi-mcp ruta/al/portico.nrv`). Solo lectura, no necesita la ventana. Si la persona vuelve a guardar el archivo, la consulta siguiente ve lo nuevo.

Con la ventana y con un archivo, lo que se calcula para responder (el análisis, el diseño, la dinámica) se hace sobre una copia: no cambia lo que ve la persona ni el archivo.

El canal con la ventana escucha solo en `127.0.0.1`, en un puerto que elige el sistema, y exige un secreto que Nervi genera al conectar y deja en un archivo que solo puede leer el usuario (`%APPDATA%\Nervi\canal.json` en Windows, `~/.config/nervi/canal.json` en Linux y macOS). Al desconectar, el archivo se borra y el secreto deja de valer.

### Configurar en mi IA (desde la ventana)

En el panel del asistente, **Configurar en mi IA…** (también en el buscador, Ctrl+K) registra `nervi-mcp` en la app que la persona ya usa, sin editar archivos a mano:

| App | Archivo que se toca |
|---|---|
| Claude Desktop | `claude_desktop_config.json` (`mcpServers`) |
| Claude Code | `~/.claude.json` (`mcpServers`) |
| Gemini CLI | `~/.gemini/settings.json` (`mcpServers`) |
| Cursor | `~/.cursor/mcp.json` (`mcpServers`) |
| VS Code | `mcp.json` del usuario (`servers`, con `"type": "stdio"`) |
| LM Studio · IA local gratuita | `~/.lmstudio/mcp.json` (`mcpServers`) |
| Otra app MCP | ninguno: *Copiar configuración* |

Se elige el modo (con la ventana abierta, con propuestas, o en su propio proyecto con `--editar`) y se ve el JSON antes de escribirlo. Solo se agrega o reemplaza la entrada `nervi`: el resto del archivo queda igual, la versión anterior queda como `.bak` y un archivo con JSON inválido no se toca. El comando que se registra es el de esta instalación (el AppImage, el `nervi-mcp` junto al ejecutable, el del `PATH` o `python -m nervi.ia.servidor`). Después hay que reiniciar la app de IA. Desde Python: `configurar(cliente("lmstudio"), "ventana")` de `nervi.ia.clientes`.

### Claude Desktop

En `claude_desktop_config.json` (menú *Configuración → Desarrollador → Editar configuración*):

```json
{
  "mcpServers": {
    "nervi": {
      "command": "nervi-mcp"
    }
  }
}
```

Así se conecta con la ventana abierta. Para consultar un archivo fijo, agregá `"args": ["C:\\Proyectos\\portico.nrv"]`. Si `nervi-mcp` no está en el `PATH`, poné la ruta completa del ejecutable (en Windows, algo como `C:\\Users\\vos\\AppData\\Local\\Programs\\Python\\Python313\\Scripts\\nervi-mcp.exe`) o usá `"command": "python", "args": ["-m", "nervi.ia.servidor"]`.

### Claude Code

```bash
claude mcp add nervi -- nervi-mcp                     # ventana abierta
claude mcp add nervi-portico -- nervi-mcp portico.nrv  # un archivo, solo lectura
claude mcp add nervi-editar -- nervi-mcp --editar      # proyecto propio del agente
```

### Gemini CLI y otros clientes con servidores locales

Gemini CLI (`~/.gemini/settings.json`), VS Code, Cursor, LM Studio y la mayoría de los clientes MCP aceptan servidores locales por `stdio` con la misma forma: un `command` (`nervi-mcp`) y, si se quiere un archivo fijo, sus `args` (la ruta del `.nrv`). La clave exacta del archivo de configuración cambia de un cliente a otro; está en la documentación de cada uno.

### ChatGPT y clientes que solo aceptan servidores remotos

Algunos clientes, como ChatGPT en la web, solo se conectan a servidores MCP remotos por HTTP, no a programas locales. `nervi-mcp` no abre ningún puerto hacia afuera de la computadora, así que con ellos no funciona. No está previsto un chat propio con clave de API (decisión del 14/12/2026, [`hoja-de-ruta.md`](hoja-de-ruta.md)): para una opción gratuita y local conviene LM Studio u otra app MCP de escritorio.

## Herramientas

Las de consulta son de solo lectura (`readOnlyHint`) y devuelven JSON. Nudos y barras se nombran como en la interfaz (`N3`, `B2`); también se acepta el número solo. Los elementos del edificio se nombran por su código (`C3`, `V2`: su nombre o la letra de la lista y su `id`) o su `id`. Las unidades son las del modelo y vienen en cada respuesta. Todo cálculo lo hace el motor en Rust por la misma API que usa la interfaz, y las pruebas comprueban que las herramientas dan exactamente esos números.

| Herramienta | Qué devuelve |
|---|---|
| `resumen_proyecto` | Unidades, cantidades, casos, combinaciones con sus factores, apoyos, si hay datos de diseño y de dinámica, la revisión del modelo y la huella de `modelo.json` |
| `leer_modelo` | `modelo.json` completo ([`formato-nrv.md`](formato-nrv.md) §4) |
| `leer_datos(parte)` | Una parte completa del proyecto como se guarda: `modelo`, `fisico` (el edificio), `diseno`, `edificio` (combinaciones y modal del edificio) o `dinamica`; si no está, la de por defecto |
| `revisar_modelo` | Avisos de la revisión del modelo, los del panel de la interfaz |
| `calcular` | Calcula el proyecto y dice si es estable: en barras, los casos y combinaciones; en un edificio, genera el modelo de cálculo 3D (con brazos rígidos y diafragmas) y lo resuelve con `D`, `L` y las combinaciones del edificio |
| `listar_resultados` | Nombres de los casos y de las combinaciones |
| `leer_nudo(nudo, resultado?)` | Desplazamientos `ux, uy, rz` y, si tiene apoyo, reacciones `Rx, Ry, Mz`, en un caso o combinación o en todos |
| `leer_barra(barra, resultado)` | Fuerzas de extremo en ejes locales, diagramas N, V, M y deformada por estación, y el máximo y el mínimo de N, V y M con su posición |
| `envolvente_barra(barra)` | Máximo y mínimo de N, V y M sobre todas las combinaciones, con la combinación y la posición de cada uno |
| `leer_reacciones(resultado?)` | Reacciones de cada apoyo en un caso o combinación; sin `resultado`, la envolvente con la combinación que manda |
| `leer_verificaciones(barra?)` | Diseño de hormigón armado (ACI 318-19, experimental): estado, armadura y cada verificación con solicitación, resistencia, relación y artículo. Solo si el proyecto tiene datos de diseño |
| `leer_modos` | Periodo, frecuencia y masa participante en X e Y de cada modo. Solo si el proyecto tiene datos de dinámica con masa |
| `esfuerzos_edificio(lista, resultado?)` | Edificio: `N, Vy, Vz, T, My, Mz` de cada columna, viga o muro al principio, al final, máximo y mínimo en un caso o combinación; sin `resultado`, la envolvente con la combinación y la posición de cada extremo |
| `leer_elemento_edificio(lista, elemento, resultado?)` | Edificio: diagramas de un elemento por estación (abscisa `s` sobre su eje y barra del modelo de cálculo), o su envolvente |
| `modos_edificio` | Edificio: análisis modal con la masa de los casos del edificio (periodos, frecuencias, masa participante en X, Y y Z, y masa y centro de masa de cada diafragma) |
| `disenar_edificio(vigas?)` | Edificio: vigas continuas de hormigón armado (experimental) con armadura superior por apoyo, inferior por tramo, estribos y cada verificación con su artículo |
| `disenar_columnas(columnas?)` | Edificio: columnas de hormigón armado (experimental) a flexocompresión biaxial, un diseño por tramo entre pisos (`nervi.design.edificio.disenar_columnas`): armadura con barras iguales en el perímetro, solicitación que manda, resistencia axial, esbeltez y momentos magnificados (ACI 318-19 §6.6.4.5) y cada verificación con su artículo. Los estribos de columnas todavía no se diseñan |
| `reacciones_edificio(resultado?)` | Edificio: reacciones `Rx, Ry, Rz, Mx, My, Mz` de cada apoyo de la base con su posición, en un caso o combinación (con su suma, para el equilibrio) o, sin `resultado`, la envolvente con la combinación de cada máximo y mínimo. Sirven para las fundaciones |
| `derivas_edificio(resultado?)` | Edificio: desplazamientos `ux, uy, rz` del centro de cada piso con diafragma y deriva de piso en X e Y, con nivel y altura, en un caso o combinación o en la envolvente. Con el segundo orden P-Δ prendido y una combinación, suma por piso la deriva de primer orden, la P-Δ y su amplificación (`nervi.amplificacion.pisos`) |
| `reparto_losas(piso?, elemento?)` | Edificio: cómo llegan las cargas de las losas y de las cargas en planta a vigas y muros (`nervi.reparto`). Sin `elemento`, el área tributaria y la fuerza de cada caso por viga y muro, los totales con el equilibrio y los avisos; con `elemento` (`V2`, `M1`), sus tramos trapezoidales y fuerzas concentradas, y de qué losa o carga sale cada uno |
| `proponer_soluciones(lista, elemento, juntos?)` | Edificio: las secciones rectangulares más grandes que prueba la ventana *Resolver no cumplimientos* para una viga o columna que no cumple (`nervi.design.soluciones`), cada una con el edificio dimensionado de nuevo sobre una copia: si cumple, con qué relación, qué deja de cumplir y cuál se recomienda. No cambia el proyecto |
| `opciones_proyecto` | Qué acepta el proyecto: normas de cada familia con la activa (y si tienen diseño en Nervi), casos de carga del edificio con el artículo que los define y los que puede tener, combinaciones vigentes y su origen, y los valores válidos y por defecto de los datos de diseño. Para no inventar claves en `reemplazar_datos` |

Para editar hay cuatro herramientas. Con la ventana abierta dejan **propuestas**; en el proyecto propio (`--editar`) **aplican** el cambio, que se puede deshacer. Con un archivo de solo lectura no están.

| Herramienta | Qué hace |
|---|---|
| `editar_edificio(operaciones, descripcion)` | Arma o cambia el edificio con una lista de operaciones que se aplican en orden y entran todas o ninguna: `agregar_piso`, `agregar_eje`, `agregar_grilla`, `agregar_material`, `agregar_seccion`, `agregar_columna` (con `tramos`, `pandeo`, `apoyo`, `fijo`…; `editar` cambia `fijo` y la columna se acomoda alrededor de su `punto`), `agregar_viga`, `agregar_losa`, `agregar_muro`, `agregar_hueco`, `vigas_automaticas`, `losas_automaticas`, `copiar_piso`, `cambiar_nivel`, `editar`, `editar_varios`, `mover`, `copiar`, `quitar`, `quitar_varios`, `quitar_piso` y `fusionar_nudos` (los métodos de `nervi.fisico.ModeloFisico`). Un argumento puede usar el resultado de una operación anterior del lote con `"$k"` o `"$k[i]"` (por ejemplo el `id` del piso recién creado). Pisos, materiales y secciones se nombran por su `id` o por su nombre, que es único en el edificio (`"piso": "Piso 1"`, `"material": "H-25"`), también en `tramos`, `destinos`, los `cambios` de `editar` y el `id` de `editar` o `quitar` cuando la lista es la suya, aunque se hayan creado antes en el mismo lote. La descripción de la herramienta lista cada operación con sus argumentos |
| `editar_barras(operaciones, descripcion)` | Lo mismo para una estructura de barras: `agregar_nudo`, `agregar_barra` (usa, crea y parte nudos como el dibujo con el mouse), `partir_barra`, `poner_apoyo`, `agregar_caso`, `agregar_carga_nudo`, `agregar_carga_barra`, `poner_combinacion`, `quitar_combinacion`, `editar`, `quitar_barra` y `quitar_nudo` |
| `reemplazar_datos(parte, datos, descripcion)` | Reemplaza una parte completa (la de `leer_datos` con lo pedido cambiado): datos de diseño, combinaciones del edificio, dinámica, o el modelo entero |
| `aplicar_solucion(lista, elemento, b, h, juntos?, descripcion?)` | Pone la sección rectangular `b × h` (mm) en una viga o en el tramo que no cumple de una columna, y en los `juntos`, como *Aplicar* en *Resolver no cumplimientos* (`nervi.design.soluciones.aplicar`): usa una sección igual si ya existe o agrega una |

Ejemplo de lote:

```json
[
  {"operacion": "agregar_piso", "nombre": "Piso 2", "nivel": 6.0},
  {"operacion": "copiar_piso", "origen": "Piso 1", "destinos": ["Piso 2"]}
]
```

En el proyecto propio (`--editar`) hay cinco más: `nuevo_proyecto(tipo, longitud?, fuerza?)`, `abrir_proyecto(ruta)`, `guardar_proyecto(ruta?, sobrescribir?)`, `deshacer` y `rehacer`.

Con la ventana abierta hay cuatro más:

| Herramienta | Qué hace |
|---|---|
| `leer_seleccion` | El nudo o la barra que la persona tiene seleccionado y la combinación que está mirando |
| `proponer_modelo(modelo, descripcion)` | Deja pendiente un `modelo.json` nuevo (el de `leer_modelo` con lo pedido cambiado) con su resumen de cambios; la persona lo aplica o lo descarta. Si el modelo propuesto no es válido, dice por qué |
| `proponer_dxf(ruta, capas?, unidad?, tolerancia_mm?, al_origen?, empotrar_base?)` | Deja pendiente lo que agregaría *Archivo › Importar DXF* con ese dibujo de la computadora (mismo importador, sin IA en el medio), y devuelve las capas del dibujo, lo que se agrega y los avisos |
| `listar_propuestas` | Las propuestas que siguen pendientes; una que ya no aparece fue aplicada o descartada |

Publica también cuatro **recetas** (*prompts* de MCP, `nervi.ia.recetas`), pedidos armados que la persona elige en su app de IA para las tareas de siempre; cada una dice qué herramientas usar y en qué orden, lo que ayuda sobre todo a los modelos locales chicos:

| Receta | Para qué |
|---|---|
| `revisar_proyecto` | Revisar el proyecto antes de calcular: normas, avisos, reparto de losas y estabilidad |
| `explicar_elemento(elemento, resultado?)` | Explicar de dónde sale la carga de un elemento, qué combinación manda y cómo se dimensionó |
| `armar_edificio(descripcion)` | Armar un edificio a partir de una descripción en palabras, en lotes chicos y revisando cada etapa |
| `auditar_dimensionamiento` | Lo que no cumple y con qué sección se resolvería, más derivas de piso y reacciones para las fundaciones, sin aplicar nada |

Además publica dos recursos: `nervi://modelo` (el `modelo.json`) y, con un archivo o en el proyecto propio, `nervi://resultados` (todos los resultados sin redondear, en el formato de [`formato-resultados.md`](formato-resultados.md)).

Cuando una consulta no se puede responder (un nudo que no existe, un modelo inestable, un proyecto sin datos de diseño), la herramienta devuelve un error con el motivo en palabras, y el servidor le pide al agente que lo explique en vez de suplirlo.

## Sin MCP

Las mismas herramientas están en `nervi.ia.herramientas` como funciones comunes de Python, para scripts o para otros protocolos:

```python
from nervi.ia.herramientas import FuenteArchivo, FuenteTrabajo, Herramientas

h = Herramientas(FuenteArchivo("portico.nrv"))
h.envolvente_barra("B2")["envolvente"]["M"]

t = Herramientas(FuenteTrabajo())  # proyecto propio, edificio vacío
t.editar_edificio([{"operacion": "agregar_piso", "nombre": "PB", "nivel": 0.0}], "Planta baja")
```

## Privacidad

`nervi-mcp` no se conecta a internet. Lo que el agente lee del proyecto llega al proveedor de IA que use la persona, con las condiciones de ese proveedor; conviene tenerlo en cuenta con proyectos confidenciales.
