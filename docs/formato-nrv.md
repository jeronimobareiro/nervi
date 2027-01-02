# Formato de archivo `.nrv` (contenedor 1, módulos `modelo` 1, `diseno` 3, `dinamica` 1, `proyecto` 2, `historial` 2, `fisico` 8, `edificio` 3, `calco` 1 y `armados` 1, borrador)

> **Estado: borrador.** Se congela con la versión 1.0.0 de Nervi (decisión del 22/12/2026, entrada 2026-12-22-10; antes estaba previsto con la v0.1.0). Hasta entonces los módulos pueden cambiar, pero desde la 0.0.1, la primera versión publicada, todo cambio de un módulo sigue §6: sube su versión, trae su migración y su archivo de referencia, así un archivo guardado con la 0.0.1 se sigue abriendo.
>
> **Compromiso:** un `.nrv` guardado con cualquier versión publicada de Nervi se abre con todas las versiones posteriores y da los mismos resultados. No se quita nunca la lectura de un formato viejo. Ver §6.

Un archivo `.nrv` guarda un **proyecto de Nervi completo**: geometría, materiales y secciones, apoyos, casos y combinaciones de carga, y (más adelante) normas, criterios de diseño, resultados y estado de la vista. IFC queda para **importar y exportar** (especificación §6): no guarda casos, combinaciones, configuración de normas ni resultados de forma fiable, así que no sirve como formato de trabajo.

La especificación es pública y forma parte del proyecto (GPL-3.0-or-later el código, el formato es libre de implementar por cualquiera).

## 1. Extensión y tipo MIME

| Dato | Valor |
|---|---|
| Extensión | `.nrv` (minúsculas al escribir; al leer, sin distinguir mayúsculas) |
| Tipo MIME | `application/vnd.nervi.proyecto+zip` (no registrado en IANA; registrarlo es opcional y gratuito) |
| Firma | ZIP cuyo primer miembro es `mimetype` sin comprimir (§2.1) |

**Choque con otras extensiones.** La única otra aplicación conocida que usa `.nrv` es Nero (compilaciones de Video-CD de Nero Burning ROM / Nero Vision, formato binario de los años 2000, sin tipo MIME registrado). Ningún programa de ingeniería la usa. El riesgo es bajo y se cubre con la firma de §2.1: Nervi y el sistema operativo distinguen un `.nrv` de Nervi por su contenido, no solo por el nombre. Fuentes: [file-extensions.org](https://www.file-extensions.org/extension/nrv), [filext.com](https://filext.com/file-extension/NRV), [file.org](https://file.org/extension/nrv).

## 2. Contenedor

Un `.nrv` es un archivo **ZIP** (como `.docx`, `.odt` o `.3mf`) con esta estructura:

```
proyecto.nrv
├── mimetype            # obligatorio, primer miembro, sin comprimir
├── nervi.json          # obligatorio: manifiesto (versión del contenedor, módulos, generador, fechas)
├── modelo.json         # módulo "modelo", obligatorio: el modelo analítico (§4)
├── diseno.json         # módulo "diseno", opcional: datos de diseño (§4b)
├── dinamica.json       # módulo "dinamica", opcional: masas, modos y espectros (§4c)
├── historial.json      # módulo "historial", opcional: cambios propuestos y aplicados (§4e)
├── fisico.json         # módulo "fisico", opcional: modelo físico del edificio (§4f)
├── edificio.json       # módulo "edificio", opcional: combinaciones, modal, P-Δ y sismo del edificio (§4g)
├── calco.json          # módulo "calco", opcional: calcos de un DXF detrás de las plantas (§4h)
├── armados.json        # módulo "armados", opcional: armados de vigas editados a mano (§4i)
├── resultados/         # módulo "resultados", caché (previsto, §5)
├── vista.json          # módulo "vista", estado de la GUI (previsto)
└── adjuntos/           # módulo "adjuntos": imágenes, memorias (previsto)
```

### 2.1 Firma (`mimetype`)

- Primer miembro del ZIP, nombre exacto `mimetype`, método **STORED** (sin compresión), sin campo extra.
- Contenido: los bytes ASCII `application/vnd.nervi.proyecto+zip`, sin salto de línea.
- Resultado: el archivo empieza con `PK\x03\x04` y en el desplazamiento 30 aparece `mimetypeapplication/vnd.nervi.proyecto+zip`. Es el mismo truco que usan ODF y EPUB, y lo que usa `shared-mime-info` en Linux para reconocerlo (§7.2).

### 2.2 Reglas del ZIP

- Los JSON van en UTF-8 sin BOM, comprimidos con DEFLATE.
- Nombres de miembros en minúsculas, separador `/`, sin rutas absolutas ni `..` (el lector los rechaza).
- El lector ignora los miembros que no conoce y **los conserva** al volver a guardar.
- Límites del lector para no abrir archivos maliciosos: 200 MB descomprimidos por miembro y 10 000 miembros; si se superan, error claro.

### 2.3 Escritura segura

Guardar es: escribir en `proyecto.nrv.tmp` en la misma carpeta, `fsync`, y renombrar sobre `proyecto.nrv` (`os.replace`). Un corte de luz deja el archivo viejo o el nuevo, nunca uno a medias. La GUI puede guardar además una copia `proyecto.nrv.bak` antes de sobrescribir.

## 3. Manifiesto (`nervi.json`)

```json
{
  "formato": "nervi.proyecto",
  "version_esquema": 1,
  "generador": {"nombre": "Nervi", "version": "0.1.0"},
  "creado": "2026-11-10T08:00:00Z",
  "modificado": "2026-11-10T09:30:00Z",
  "modulos": {
    "modelo": {"version": 1, "miembros": ["modelo.json"], "requerido": true}
  }
}
```

| Clave | Tipo | Obligatoria | Contenido |
|---|---|---|---|
| `formato` | texto | sí | Siempre `"nervi.proyecto"`. |
| `version_esquema` | entero ≥ 1 | sí | Versión del **contenedor**: la estructura del ZIP y del manifiesto. No cambia cuando un módulo agrega datos (§6). |
| `modulos` | objeto | sí (§3.1) | Los módulos del proyecto, cada uno con su versión. |
| `generador` | objeto | sí | Programa y versión que escribió el archivo. Solo informativo. |
| `creado`, `modificado` | texto ISO 8601 UTC | no | Fechas. |

Las versiones del formato son independientes de `VERSION_CONTRATO` (el contrato Rust ↔ Python, `docs/contrato-datos.md`) y de la versión del programa.

### 3.1 Módulos

Un proyecto se arma con **módulos**: piezas independientes, cada una con sus archivos dentro del ZIP, su propia versión y sus propias migraciones. Así cada fase de la hoja de ruta agrega su módulo sin tocar los demás: un proyecto de la Fase 1 es un proyecto que solo tiene el módulo `modelo`.

| Clave de `modulos.<nombre>` | Tipo | Contenido |
|---|---|---|
| `version` | entero ≥ 1 | Versión de ese módulo. |
| `miembros` | lista de textos | Archivos del ZIP que le pertenecen. Un nombre que termina en `/` es una carpeta entera (`resultados/`). |
| `requerido` | booleano (omisión `false`) | `true` si el proyecto no se puede usar sin entender ese módulo. |

Nombres de módulo: minúsculas, dígitos y `_`, con `.` para separar un prefijo (`miplugin.algo`). Los nombres sin prefijo están reservados para Nervi.

| Módulo | Estado | Requerido | Contenido |
|---|---|---|---|
| `modelo` | versión 1 | siempre | Modelo analítico: nudos, barras, apoyos, cargas, casos y combinaciones (§4). |
| `diseno` | versión 3 | no | Normas, materiales, criterios y, por barra, tipo de elemento y sección de hormigón (§4b). Solo está si el proyecto tiene datos de diseño. |
| `dinamica` | versión 1 | no | Casos de los que sale la masa, cantidad de modos y espectros de respuesta del pórtico plano (§4c). Solo está si el proyecto tiene datos de dinámica. |
| `proyecto` | versión 2 | no | Datos que identifican el proyecto y salen en la carátula de la memoria, y los capítulos que se excluyen de la memoria (§4d). Solo está si se cargó alguno. |
| `historial` | versión 2 | no | Cambios que propuso un agente de IA, un importador o un complemento y la persona aplicó, deshizo o rehízo (§4e). Solo está si hubo alguno. |
| `fisico` | versión 9 | no | Modelo físico del edificio: destinos (usos de los locales), pisos, ejes, materiales, secciones, columnas, vigas, losas, muros y huecos de las losas, con las cargas por planta (también de techo, nieve y viento), las cargas dibujadas en la planta (puntuales, lineales y en zonas) y el empuje sobre los muros, los vínculos con la fundación, las articulaciones y, en las columnas, la sección por tramo, el pandeo, el recubrimiento y el punto fijo (§4f). Solo está si el proyecto tiene modelo físico. |
| `edificio` | versión 4 | no | Cómo se calcula el modelo generado desde el edificio: combinaciones propias, datos del análisis modal, si se usa segundo orden P-Δ y el sismo de diseño (§4g). Solo está si el proyecto no usa las de la norma. |
| `calco` | versión 1 | no | Calcos del edificio: capas de un DXF que se ven detrás de una planta para dibujar encima (§4h). No son parte de la estructura. Solo está si el proyecto tiene alguno. |
| `armados` | versión 1 | no | Armados de vigas editados a mano en la ventana *Armado de viga*: barra por barra y estribos por zonas (§4i, Idea 12). Solo está si se editó alguno. |
| `resultados` | previsto (§5) | no | Caché de resultados. |
| `vista` | previsto | no | Cámara, capas, selección. |
| `adjuntos` | previsto | no | Imágenes, memorias, planos. |

Reglas del lector:

1. **Módulo conocido, versión igual o menor:** se lee y, si hace falta, se migra (§6).
2. **Módulo desconocido o de versión más nueva, no requerido:** se abre el resto del proyecto, se avisa al usuario y el módulo se **conserva byte a byte** al guardar, con su entrada del manifiesto.
3. **Módulo desconocido o de versión más nueva, requerido:** el archivo no se abre y el error dice qué módulo y qué versión hacen falta ("Este proyecto usa el módulo 'portico_3d'… Actualizá Nervi.").
4. **Manifiesto sin `modulos`:** es un archivo guardado antes de que existieran (noviembre de 2026). Se lee como `{"modelo": {"version": 1, "miembros": ["modelo.json"], "requerido": true}}`.

Un módulo no requerido que hace referencia a `id` del modelo (diseño, resultados) guarda el SHA-256 del `modelo.json` con el que se armó. Si al leerlo no coincide, el programa que lo conoce sabe que el modelo cambió después (por ejemplo, porque lo editó una versión que no conocía el módulo) y lo trata como desactualizado, nunca como válido.

### 3.2 Tipo de proyecto

Cada proyecto es un **Edificio** o una **Estructura de barras** (Idea 10, 08/12/2026). El tipo **no se guarda en una clave propia: se deduce de los módulos**, así que todo archivo guardado antes ya lo tiene y no hizo falta subir ninguna versión ni escribir migraciones:

| Tipo | Valor (`Documento.tipo`) | Cuándo | Qué manda |
|---|---|---|---|
| Edificio | `"edificio"` | el proyecto tiene el módulo `fisico` (§4f), aunque esté vacío | El modelo físico. El modelo de cálculo se genera desde él al calcular; `modelo.json` no se usa y queda como lo dejó `Documento.nuevo`. |
| Estructura de barras | `"barras"` | el proyecto no tiene el módulo `fisico` | `modelo.json`: nudos, barras, apoyos y cargas armados a mano (pórticos, cerchas, vigas continuas). |

`formato.Documento.nuevo(tipo)` crea un proyecto vacío de cada tipo y `formato.TIPOS` da el nombre de cada uno. En la interfaz el tipo se elige al crear el proyecto y no cambia; desde Python, `Proyecto.editar_fisico` puede todavía agregar un modelo físico a un proyecto y volverlo edificio. Una subestructura de barras dentro de un edificio (por ejemplo una cercha de cubierta) irá en un módulo propio del edificio, sin cambiar esta regla.

## 4. Módulo `modelo` (`modelo.json`), versión 1

Cubre lo que hoy modela `nervi.Modelo` (Fase 1, pórtico plano). El esquema formal está en [`esquemas/nrv-modelo-v1.schema.json`](esquemas/nrv-modelo-v1.schema.json) (JSON Schema 2020-12).

```json
{
  "tipo": "portico_2d",
  "unidades": {"fuerza": "kN", "longitud": "m"},
  "nudos": [
    {"id": 1, "x": 0.0, "y": 0.0},
    {"id": 2, "x": 0.0, "y": 3.0},
    {"id": 3, "x": 5.0, "y": 3.0},
    {"id": 4, "x": 5.0, "y": 0.0}
  ],
  "barras": [
    {"id": 1, "i": 1, "j": 2, "E": 2.5e7, "A": 0.09, "I": 6.75e-4},
    {"id": 2, "i": 2, "j": 3, "E": 2.5e7, "A": 0.12, "I": 1.6e-3, "liberaciones": [false, false, true, false, false, false]},
    {"id": 3, "i": 3, "j": 4, "E": 2.5e7, "A": 0.09, "I": 6.75e-4}
  ],
  "apoyos": [
    {"nudo": 1, "ux": true, "uy": true, "rz": true},
    {"nudo": 4, "ux": true, "uy": true, "rz": false}
  ],
  "resortes": [],
  "casos": [
    {"id": 1, "nombre": "D"},
    {"id": 2, "nombre": "L"}
  ],
  "cargas_nodales": [
    {"caso": 2, "nudo": 2, "fx": 10.0}
  ],
  "cargas_barra": [
    {"caso": 1, "barra": 2, "tipo": "uniforme", "ejes": "local", "qy": -12.0},
    {"caso": 2, "barra": 2, "tipo": "puntual", "ejes": "global", "a": 2.5, "py": -20.0},
    {"caso": 1, "barra": 2, "tipo": "trapezoidal", "ejes": "local", "a": 1.0, "b": 4.0, "qy1": -5.0, "qy2": -15.0}
  ],
  "desplazamientos_impuestos": [],
  "combinaciones": [
    {"nombre": "1.2D+1.6L", "factores": {"D": 1.2, "L": 1.6}}
  ],
  "extensiones": {}
}
```

### 4.1 Reglas

- **Identificadores estables.** Nudos, barras y casos llevan un `id` entero positivo, único dentro de su lista, que **no** tiene que ser consecutivo. Las referencias (`i`, `j`, `nudo`, `barra`, `caso`) usan ese `id`, no la posición. Así la GUI puede borrar un nudo sin renumerar el resto, y un `diff` entre versiones del archivo es legible. Al cargar, el lector arma la tabla `id → índice` que pide `nervi.Modelo`.
- **Unidades.** El motor no impone unidades (`docs/convenciones.md`); `unidades` declara en qué sistema consistente están los números, para que la GUI muestre etiquetas y convierta. No se convierte nada al leer. Valores de la versión 1: `fuerza` ∈ {`N`, `kN`, `kgf`, `tf`}, `longitud` ∈ {`mm`, `cm`, `m`}.
- **Convenciones de signos y ejes:** las de `docs/convenciones.md`, sin excepción.
- **Valores por omisión.** Una clave numérica ausente vale 0 (`fx`, `qy`, `kx`…), `liberaciones` ausente vale seis `false`, y en `apoyos` un GDL ausente vale `false`.
- **Números.** Se escriben con la representación más corta que vuelve exactamente al mismo `float64` (lo que hace `json` de Python y `serde_json` con `ryu`): guardar y abrir no cambia ni un bit. `NaN` e `Infinity` están prohibidos.
- **Cargas en barras.** `tipo` ∈ {`uniforme`, `puntual`, `trapezoidal`, `termica`, `momento`}, cada uno con sus claves y ninguna otra: `uniforme` usa `qx, qy` (toda la luz); `puntual` usa `a, px, py` (`a` obligatoria); `trapezoidal` usa `a, b, qx1, qy1, qx2, qy2`, una carga que varía linealmente de `(qx1, qy1)` en `a` a `(qx2, qy2)` en `b`, con `0 ≤ a < b ≤ L`. En la trapezoidal, `a` ausente vale 0 y `b` ausente significa "hasta el nudo j", así la carga sigue a la barra si cambia su longitud. Con `qy1 = qy2` es una uniforme parcial. Es el tipo 2 del contrato de datos v2 (`docs/contrato-datos.md`). `momento` usa `a` (obligatoria, `0 ≤ a ≤ L`) y `mz` (momento concentrado, antihorario positivo); `ejes` se guarda pero no se usa. Es el tipo 4 del contrato. `termica` usa `alfa` (obligatoria, coeficiente de dilatación), `dt` (variación uniforme), `gradiente` (`T(cara -y) - T(cara +y)`) y `h` (canto, obligatorio si hay gradiente); `ejes` se guarda pero no se usa. Es el tipo 3 del contrato.
- **Nombres de casos únicos.** `combinaciones[].factores` referencia casos por `nombre`, igual que `Resultados.combinar`.
- **`extensiones`.** Objeto libre para complementos y pruebas, con claves con prefijo (`"miplugin.algo"`). El lector lo conserva sin interpretarlo. Nada de lo que Nervi necesita para calcular puede vivir ahí.
- **Validación.** Al abrir se valida contra el esquema y además: referencias a `id` existentes, barras con nudos distintos, `E`, `A`, `I` > 0, `0 ≤ a ≤ L` en cargas puntuales y momentos, `0 ≤ a < b ≤ L` en trapezoidales y `h > 0` en térmicas con gradiente. Un error dice archivo, ruta JSON y motivo (por ejemplo `modelo.json: barras[3].j = 17: no existe el nudo 17`).

### 4.2 Lo que viene después (no es parte de la versión 1)

Materiales y secciones con nombre (en lugar de `E, A, I` por barra), y modelo 3D (Fase 2) entran al módulo `modelo` subiendo su versión. Normas y criterios de diseño (Fase 3) van en el módulo propio `diseno`, y las masas y los espectros (Fase 2b) en el módulo propio `dinamica` (§4c), siguiendo la regla de que lo que agrega una fase nueva va en un módulo propio. Las trapezoidales, las térmicas y los momentos en el tramo entraron a la versión 1 antes de congelarla (issues #2, #4 y #3), porque solo agregan un valor de `tipo` y los archivos anteriores siguen siendo válidos. Después del congelamiento, cada agregado sube la versión del módulo que toca y trae su migración (§6). Un `tipo: "portico_2d"` sigue siendo válido para siempre: el 3D se agrega como otro `tipo`, no reemplaza al plano.

## 4b. Módulo `diseno` (`diseno.json`), versión 3

Lo escribe la etapa **Diseño** de la interfaz (Fase 3, `nervi.design.proyecto`). Un proyecto sin datos de diseño no tiene este módulo; un lector que no lo conoce lo conserva sin leerlo (§3.1). Guarda **lo que eligió el usuario**, no resultados: la armadura se recalcula desde el modelo cada vez.

```json
{
  "normas": {"cargas": "ASCE 7-16", "hormigon": "ACI 318-19", "acero": "AISC 360-22"},
  "modelo_sha256": "3f1c…(64 caracteres hexadecimales)",
  "hormigon": {"fc": 25.0},
  "acero": {"fy": 420.0, "fyt": 420.0},
  "criterios": {
    "recubrimiento": 40.0, "d_estribo": 10.0, "d_agregado": 19.0, "seccion_critica_a_d": true,
    "diametros_columna": [12, 16, 20, 25, 32]
  },
  "elementos": [
    {"barra": 2, "tipo": "viga", "b": 250.0, "h": 550.0},
    {"barra": 3, "tipo": "ninguno"}
  ]
}
```

- **Unidades fijas:** MPa para `fc`, `fy` y `fyt`; mm para `recubrimiento` (libre hasta el estribo), `d_estribo`, `d_agregado`, `b` y `h`. No dependen de `modelo.json`.
- `normas` (desde la versión 3): la norma de cada familia de [`normas.md`](normas.md), con las tres claves obligatorias. `cargas` ∈ {`ASCE 7-16`}, `hormigon` ∈ {`ACI 318-19`}, `acero` ∈ {`AISC 360-22`} (los valores válidos son los del registro `nervi.normas`). Hasta la versión 2 se guardaba solo `norma` (la de hormigón, siempre `ACI 318-19`); la migración 2 → 3 la pasa a `normas.hormigon` y completa `cargas` y `acero` con las que la versión 2 usaba sin guardarlas, así que los resultados no cambian. `fyt` es opcional (por omisión, `fy`). `d_estribo` ∈ {6, 8, 10, 12}. `seccion_critica_a_d`: el cortante de diseño de las vigas se toma a `d` de la cara del apoyo (ACI 318-19 §9.4.3.2).
- `diametros_columna` (desde la versión 2): lista sin repetir y no vacía de diámetros en mm, cada uno de {12, 16, 20, 25, 32}. Son las barras entre las que el programa busca la armadura de menor área de cada columna. La migración 1 → 2 la agrega con los cinco diámetros, que es lo que usaba la versión 1 sin guardarlo, así que los resultados no cambian.
- `elementos` solo lista las barras con algún dato propio, por `id` de `modelo.json`, sin repetir. `tipo` ∈ {`auto`, `viga`, `columna`, `ninguno`}; ausente vale `auto` (viga si la barra está más cerca de la horizontal, columna si no). `b` y `h` ausentes valen las del rectángulo con el mismo `A` e `I` de la barra (`h = √(12 I / A)`, `b = A / h`). `h` es el canto en el plano del pórtico.
- Una barra de `elementos` que ya no existe en el modelo se ignora: no es un error, porque el modelo puede cambiar después de guardar el diseño.
- `modelo_sha256` es el SHA-256 de los bytes de `modelo.json` con los que se guardó (§3.1). Si al abrir no coincide, otro programa cambió el modelo sin conocer el diseño: el proyecto se abre igual y se avisa que hay que revisar tipos y secciones.
- `extensiones` (opcional) es un objeto libre, como en `modelo.json`.
- Se valida con `nervi.formato.diseno.validar`; un error dice `diseno.json`, la ruta y el motivo.

## 4c. Módulo `dinamica` (`dinamica.json`), versión 1

Lo escribe la pestaña **Dinámica** de la interfaz (Fase 2b, `nervi.dinamica_plana`). Un proyecto sin datos de dinámica no tiene este módulo. Como `diseno`, guarda **lo que eligió el usuario**: periodos, modos y respuestas se recalculan desde el modelo.

```json
{
  "masas": {"casos": {"D": 1.0, "L": 0.25}},
  "n_modos": 12,
  "espectros": [
    {
      "nombre": "Sismo X",
      "direccion": "X",
      "combinacion": "CQC",
      "amortiguamiento": 0.05,
      "puntos": [[0.0, 0.4], [0.1, 1.0], [0.5, 1.0], [1.0, 0.5], [4.0, 0.125]]
    }
  ]
}
```

- `masas.casos`: `{nombre de caso: factor ≥ 0}`. La masa de cada nudo es `-Fy · factor / g`, con las cargas de barra repartidas a sus nudos por estática, y actúa en X y en Y. `g` sale de la unidad de longitud de `modelo.json` (9,80665 m/s², 980,665 cm/s² o 9806,65 mm/s²). Un caso que ya no existe en el modelo no es un error de formato: el análisis lo informa.
- `n_modos`: entero entre 1 y 200. Si el modelo tiene menos GDL con masa, se calculan los que haya.
- `espectros`: lista, con `nombre` no vacío y sin repetir, `direccion` ∈ {`X`, `Y`} (Y es la vertical del plano), `combinacion` ∈ {`CQC`, `SRSS`} y `amortiguamiento` como fracción del crítico en `[0, 1)`.
- `puntos`: pares `[T, Sa]` con `T` en segundos, estrictamente creciente, y **`Sa` como fracción de `g`** (adimensional), como se dan los espectros de diseño. Entre puntos se interpola linealmente y fuera del rango se toma el extremo.
- `extensiones` (opcional) es un objeto libre.
- Se valida con `nervi.formato.dinamica.validar`; un error dice `dinamica.json`, la ruta y el motivo.

## 4d. Módulo `proyecto` (`proyecto.json`), versión 2

Lo escriben **Configuración del proyecto › Datos del proyecto** y la etapa **Memoria** en la interfaz. Son los datos de la carátula de la memoria y los capítulos que la memoria deja afuera; no cambian ningún resultado. Un proyecto sin ninguno de estos datos no tiene el módulo, y la memoria usa el nombre del archivo como nombre del proyecto.

```json
{
  "datos": {
    "nombre": "Edificio Sur",
    "ubicacion": "Asunción, Paraguay",
    "comitente": "…",
    "autor": "…",
    "fecha": "24/11/2026",
    "revision": "B"
  },
  "memoria": {
    "excluir": ["envolvente", "diseno"]
  }
}
```

- `datos`: objeto con textos libres de hasta 500 caracteres. Todas las claves son opcionales y solo valen `nombre`, `ubicacion`, `comitente`, `autor`, `fecha` y `revision`, que en la carátula son *Proyecto*, *Ubicación*, *Comitente*, *Autor*, *Fecha* y *Revisión*. `fecha` es texto, no una fecha: se escribe como se quiere ver.
- `memoria` (opcional, desde la versión 2): objeto con `excluir`, lista sin repetidos de capítulos que no salen en la memoria. Valen `alcance`, `geometria`, `materiales`, `cargas`, `combinaciones`, `modelo`, `resultados`, `envolvente`, `dinamica`, `diseno` y `dimensionamiento` (`nervi.formato.proyecto.CAPITULOS`); los del edificio son los ocho primeros más `dimensionamiento`, y los del pórtico `envolvente`, `dinamica` y `diseno`. Una clave que no corresponde al tipo de proyecto se ignora al armar la memoria. Se lee con `excluidos(d)` y se escribe con `con_excluidos(d, lista)`, que la ordena y valida.
- `extensiones` (opcional) es un objeto libre.
- Se valida con `nervi.formato.proyecto.validar`; un error dice `proyecto.json`, la ruta y el motivo.

## 4e. Módulo `historial` (`historial.json`), versión 2

Lo escribe `nervi.proyecto` cuando la persona aplica una **propuesta** de cambio que no hizo ella (un agente de IA, un importador o un complemento), y cuando deshace o rehace uno de esos cambios. Las ediciones a mano no se anotan, y la pila de deshacer no se guarda: vive mientras el proyecto está abierto. Sirve para auditar qué cambió en el proyecto, quién lo propuso y sobre qué modelo.

```json
{
  "cambios": [
    {
      "fecha": "2026-11-24T02:10:30Z",
      "accion": "aplicar",
      "parte": "modelo",
      "origen": "ia: Claude",
      "descripcion": "Viga B2 de 25 × 55 cm",
      "resumen": ["Cambia B2 (A, I)"],
      "huella_antes": "sha256:0614bcf6…",
      "huella_despues": "sha256:ab722820…"
    }
  ]
}
```

- `fecha`: UTC, `AAAA-MM-DDTHH:MM:SSZ`.
- `accion` ∈ {`aplicar`, `deshacer`, `rehacer`} y `parte` ∈ {`modelo`, `diseno`, `dinamica`, `fisico`, `edificio`}. La versión 2 suma `fisico` (el edificio) y `edificio` (sus combinaciones y su modal), que desde entonces puede cambiar un agente de IA; un `historial.json` 1 ya es válido como 2 y se migra sin cambios. En un cambio del edificio, `resumen` nombra cada elemento por su código (`Agrega columna C3`, `Cambia viga V2 (seccion)`).
- `origen`: texto no vacío que dice de dónde vino el cambio, con la forma `tipo: nombre` (`ia: Claude`, `importador: DXF`, `complemento: nombre`). Nunca es `persona`.
- `descripcion`: lo que dijo quien propuso el cambio (puede estar vacía). `resumen`: qué cambió, en frases cortas con los `id` del usuario (`Agrega N5`, `Cambia B2 (A, I)`, `Cargas en nudos: 1 → 2`), calculado por Nervi y no por quien propuso.
- `huella_antes` y `huella_despues`: SHA-256 de la parte en forma canónica (claves ordenadas, sin espacios, UTF-8), como `huella_modelo` de [`formato-resultados.md`](formato-resultados.md). En `deshacer` van al revés que en `aplicar`.
- Se guardan los últimos 2000 cambios; al agregar uno más se descarta el más viejo. `extensiones` (opcional) es un objeto libre.
- Se valida con `nervi.formato.historial.validar`; un error dice `historial.json`, la ruta y el motivo.

## 4f. Módulo `fisico` (`fisico.json`), versión 9

El **modelo físico** describe el edificio como lo dibuja quien proyecta: pisos con su nivel, ejes y los elementos (columnas, vigas, losas y muros) con su sección o espesor, material y ubicación (issue #73, Fase 7). Es independiente de `modelo.json`: el modelo analítico de barras se generará desde el físico (#74), y hasta entonces los dos conviven sin referirse uno al otro. Lo escribe `nervi.fisico.ModeloFisico` (API de Python); la edición en la interfaz viene después (#31). Un proyecto sin modelo físico no tiene este módulo.

```json
{
  "unidades": {"longitud": "m"},
  "pisos": [
    {"id": 1, "nombre": "Planta baja", "nivel": 0.0},
    {"id": 2, "nombre": "Piso 1", "nivel": 3.0, "permanente": 1.5, "sobrecarga": 2.0}
  ],
  "ejes": [{"id": 1, "nombre": "A", "p1": [0.0, -1.0], "p2": [0.0, 6.0]}],
  "materiales": [
    {"id": 1, "nombre": "H-25", "tipo": "hormigon", "fc": 25.0, "peso": 25.0},
    {"id": 2, "nombre": "F-24", "tipo": "acero", "fy": 240.0, "fu": 370.0}
  ],
  "secciones": [
    {"id": 1, "nombre": "C 40x40", "forma": "rectangular", "b": 400.0, "h": 400.0},
    {"id": 2, "nombre": "C Ø40", "forma": "circular", "d": 400.0}
  ],
  "columnas": [
    {"id": 1, "nombre": "CA1", "punto": [0.0, 0.0], "desde": 1, "hasta": 2, "seccion": 1, "material": 1},
    {"id": 2, "nombre": "CA2", "punto": [6.0, 0.0], "desde": 1, "hasta": 2, "seccion": 1, "material": 1,
     "apoyo": "elastico", "resortes": [1.0e5, 1.0e5, 4.0e5, 2.0e4, 2.0e4, 1.0e4], "articulada_cabeza": true},
    {"id": 3, "nombre": "CB1", "punto": [6.0, 5.0], "desde": 1, "hasta": 3, "seccion": 1, "material": 1,
     "tramos": [{"piso": 2, "seccion": 2}], "pandeo": [1.2, 1.0], "recubrimiento": 40.0}
  ],
  "vigas": [{"id": 1, "nombre": "V1", "piso": 2, "p1": [0.0, 0.0], "p2": [6.0, 0.0], "seccion": 1, "material": 1, "articulada_p2": true}],
  "losas": [{"id": 1, "nombre": "L101", "piso": 2, "contorno": [[0.0, 0.0], [6.0, 0.0], [6.0, 5.0], [0.0, 5.0]], "espesor": 120.0, "material": 1, "sobrecarga": 3.0}],
  "muros": [{"id": 1, "nombre": "M1", "p1": [0.0, 0.0], "p2": [0.0, 5.0], "desde": 1, "hasta": 2, "espesor": 200.0, "material": 1}],
  "huecos": [{"id": 1, "nombre": "Escalera", "piso": 2, "contorno": [[1.0, 1.0], [3.0, 1.0], [3.0, 2.5], [1.0, 2.5]]}],
  "cargas": [
    {"id": 1, "nombre": "Tabique", "piso": 2, "caso": "permanente", "p1": [0.0, 3.0], "p2": [6.0, 3.0], "valor": 6.0},
    {"id": 2, "piso": 2, "caso": "sobrecarga", "contorno": [[4.0, 3.5], [5.5, 3.5], [5.5, 4.5], [4.0, 4.5]], "valor": 5.0},
    {"id": 3, "piso": 2, "caso": "permanente", "punto": [6.0, 2.5], "valor": 20.0}
  ]
}
```

- **Unidades.** Coordenadas en planta (`p1`, `p2`, `punto`, `contorno`) y niveles en `unidades.longitud` ∈ {`mm`, `cm`, `m`}; dimensiones de secciones (`b`, `h`, `d`) y espesores en **mm**; `fc`, `fy`, `fu` y `E` en **MPa**. No dependen de las unidades de `modelo.json`.
- **Identificadores.** Cada elemento de cada lista lleva un `id` entero ≥ 1, único dentro de su lista y no necesariamente consecutivo; las referencias (`piso`, `desde`, `hasta`, `seccion`, `material`) usan ese `id`. Los puntos son pares `[x, y]` en planta, con números finitos. Las listas ausentes valen `[]`.
- `pisos`: `nombre` (único) y `nivel`, la cota de la cara superior de la losa del piso. No puede haber dos pisos en el mismo nivel. Opcionales (versión 2): `permanente` y `sobrecarga`, las cargas de superficie de las losas del piso en **kN/m²** (≥ 0; ausentes valen 0). `permanente` es la que se suma al peso propio de la losa (pisos, contrapiso, cielorraso, tabiques repartidos); `sobrecarga`, la de uso. Opcionales (versión 5, #150): `techo` (sobrecarga de cubierta, caso `Lr`) y `nieve` (caso `S`) en kN/m² (≥ 0, ausentes valen 0), y `viento` = `[Fx, Fy]`, las fuerzas horizontales del viento sobre ese nivel en **kN**, de cualquier signo, en las direcciones globales X e Y (casos `Wx` y `Wy`).
- `ejes`: `nombre` (único) y dos puntos distintos `p1`, `p2`. Son referencias de dibujo: ningún elemento depende de ellos.
- `materiales`: `nombre` (único) y `tipo` ∈ {`hormigon`, `acero`}. El hormigón lleva `fc` (obligatoria) y `E` (opcional); el acero, `fy` (obligatoria), `fu ≥ fy` y `E` (opcionales). Todos > 0. Sin `E`, lo dará la norma que se use. Opcional (versión 2): `peso`, el peso específico en **kN/m³** (> 0); sin él, el peso propio de las losas de hormigón usa 25 kN/m³.
- `secciones`: `nombre` (único) y `forma` ∈ {`rectangular` (con `b` y `h`), `circular` (con `d`)}. Los perfiles de acero entran con el catálogo (#83) subiendo la versión.
- `columnas`: `punto` en planta, `desde` y `hasta` (pisos, con el nivel de `hasta` mayor que el de `desde`), `seccion`, `material`, y opcionales `nombre` y `angulo` (giro de la sección en planta, en grados, antihorario desde X; ausente vale 0). Opcionales (versión 3): `apoyo`, `resortes`, `articulada_base` y `articulada_cabeza` (ver *Vínculos y articulaciones*, abajo). Opcionales (versión 4): `tramos`, `pandeo` y `recubrimiento` (ver *Columnas de varios tramos*, abajo). Opcionales (versión 7): `fijo` y `alinear` (ver *Punto fijo de las columnas*, abajo).
- `vigas`: `piso` (la cara superior de la viga está en su nivel), `p1` y `p2` distintos, `seccion`, `material` y `nombre` opcional. Opcionales (versión 3): `articulada_p1` y `articulada_p2`.
- `losas`: `piso`, `contorno` (polígono simple de al menos 3 puntos, sin repetir el primero al final, que no se corta a sí mismo y encierra área, en cualquier sentido), `espesor`, `material` de hormigón, `nombre` opcional y `tipo` ∈ {`maciza`} (ausente vale `maciza`). Las nervadas, las mixtas con steel deck y las pretensadas (#101, #92, #102) entran subiendo la versión. Opcionales (versión 2): `permanente` y `sobrecarga` en kN/m² (≥ 0), que reemplazan a las de su piso; desde la versión 5, también `techo` y `nieve`.
- `muros`: eje del muro `p1`–`p2` (distintos), `desde` y `hasta` como las columnas, `espesor`, `material` de hormigón y `nombre` opcional. Opcionales (versión 3): `apoyo` y `resortes`. Opcional (versión 5, #150): `empuje` = `[p_cabeza, p_base]`, la presión del suelo en kN/m² arriba y abajo del muro (lineal con la altura, caso `H`); positiva empuja hacia la izquierda del eje `p1` → `p2` (el suelo está a la derecha) y negativa hacia la derecha.
- `huecos` (versión 6, #148): aberturas en las losas de un piso (escaleras, ascensores, ductos, rampas). `piso`, `contorno` (polígono simple como el de las losas, convexo o no) y `nombre` opcional. Los huecos de un mismo piso no se tocan ni se superponen (dos que se tocan se declaran como uno solo). Un hueco no es un elemento: donde hay un hueco no hay losa, así que no lleva espesor, material ni cargas. Ver *Huecos*, abajo.
- `destinos` (versión 9, C8, #79): el uso de los locales. `nombre` (único), `caso` ∈ {`sobrecarga`, `techo`} (a qué carga de superficie va: `L` o `Lr`), `clave` opcional (la del catálogo de destinos de las normas de cargas, `nervi.usos`, que da la tabla que se cita), `valor` opcional en kN/m² (≥ 0; lo carga quien proyecta: Nervi no transcribe los valores de la norma) y `reducible` opcional (si la sobrecarga se puede reducir por área de influencia; sin él, lo dice el catálogo). Un destino sin `valor` se ignora. Pisos y losas lo nombran con `destino` (id). Un destino que algo usa no se quita.
- `cargas` (versión 8, U19): cargas dibujadas en la planta de un piso. `piso`, `caso` ∈ {`permanente`, `sobrecarga`, `techo`, `nieve`}, `valor` (≥ 0), `nombre` opcional y una sola geometría: `punto` (fuerza de `valor` kN), `p1` y `p2` distintos (carga lineal de `valor` kN/m en `p1` a `valor_fin` kN/m en `p2`; sin `valor_fin`, uniforme; es la única forma que lo lleva) o `contorno` (polígono simple como el de las losas, con `valor` en kN/m²). Ver *Cargas en planta*, abajo.
- Los `nombre` de pisos, ejes, materiales y secciones no se repiten; los de los elementos sí pueden repetirse (la columna `C1` de cada piso). Un `nombre` es un texto no vacío de hasta 100 caracteres.
- `extensiones` (opcional) es un objeto libre.
- La versión 1 no valida superposiciones entre elementos (dos vigas en el mismo lugar, una losa que se sale de sus vigas): eso es tarea de la revisión del modelo, no del formato.
- **Cargas por planta (versión 2, #78).** Se guardan solo las cargas de superficie; su reparto a vigas y muros por áreas tributarias se calcula al pedirlo (`ModeloFisico.repartir_cargas`, `nervi.reparto`) y no se guarda. La migración 1 → 2 no cambia nada: un `fisico.json` 1 ya es válido como 2 (sin cargas, solo el peso propio).
- **Vínculos y articulaciones (versión 3, tarea C4).** `apoyo` ∈ {`empotrado`, `articulado`, `elastico`} es el vínculo con la fundación de una columna o un muro que arranca en la base (el piso más bajo); en los que arrancan más arriba no se usa. Ausente vale `empotrado` (los seis GDL restringidos); `articulado` restringe las tres traslaciones y deja libres los giros; `elastico` pone resortes con `resortes` = `[kx, ky, kz, krx, kry, krz]` en ejes globales, en **kN/m** las traslaciones y **kN·m/rad** los giros, cualquiera sea `unidades.longitud` (todos ≥ 0 y al menos uno > 0; `resortes` va solo con `elastico`). `articulada_base` y `articulada_cabeza` (columnas) y `articulada_p1` y `articulada_p2` (vigas) son `true` o `false` (ausentes valen `false`) y liberan los dos momentos de flexión en ese extremo del elemento; el torsor se transmite. En una viga con brazo rígido, la articulación queda en la cara del apoyo. Si el modelo de cálculo parte el elemento en varias barras, la articulación va solo en el extremo del elemento, no en los puntos donde se partió. La migración 2 → 3 no cambia nada: sin estas claves, columnas y muros siguen empotrados y las barras continuas.
- **Columnas de varios tramos (versión 4, Idea 6).** Una columna va de `desde` a `hasta` pasando por los pisos que haya entre ellos. `tramos` es una lista de objetos `{"piso": id, "seccion": id}`: desde ese piso hacia arriba la columna tiene esa sección, hasta el cambio siguiente o hasta `hasta`; debajo del primer cambio vale `seccion`. Cada `piso` tiene que estar estrictamente entre `desde` y `hasta` y no se repite; el orden de la lista no importa. Dos tramos seguidos con la misma sección valen como uno. `pandeo` es `[kx, ky]`, el factor de longitud efectiva `k` para el pandeo alrededor de los ejes X e Y de la sección (ACI 318-19 §6.6.4.4.3), los dos > 0; sin él, lo decide el diseño. `recubrimiento` es el recubrimiento libre hasta el estribo en **mm** (> 0); sin él vale el de los criterios de diseño del proyecto (`diseno.json` → `criterios.recubrimiento`). El modelo de cálculo parte la columna donde cambia la sección y cada parte lleva la suya; sin `tramos`, todo queda igual que en la versión 3. La migración 3 → 4 no cambia nada.
- **Punto fijo de las columnas (versión 7, issue #144).** `fijo` dice qué punto de la sección está en `punto`: `"centro"` (por omisión; ausente vale eso), el centro de una cara (`"x-"`, `"x+"`, `"y-"`, `"y+"`) o una esquina (`"x-y-"`, `"x+y-"`, `"x-y+"`, `"x+y+"`), en los ejes de la sección (`x` sobre el ancho `b`, girado `angulo`; `y` sobre el alto `h`). En una sección circular, las caras y las esquinas son las del cuadrado circunscrito. El punto fijo no cambia al cambiar la sección, el ángulo o el mismo `fijo`: la columna se acomoda a su alrededor. En una columna con `tramos`, `alinear` dice cómo quedan: `"fijo"` (por omisión; ausente vale eso) todos tienen el mismo punto fijo, así que una cara o una esquina sigue a plomo aunque la sección cambie; `"eje"` todos tienen el eje del tramo de abajo (el punto fijo vale para la sección de la base). El modelo de cálculo pone los nudos de la columna en el punto fijo (adonde llegan las vigas) y un brazo rígido horizontal hasta el eje de cada tramo. La migración 6 → 7 no cambia nada.
- **Casos de techo, nieve, viento y empuje (versión 5, issue #150).** `techo` y `nieve` siguen la regla de las cargas por planta (la de la losa reemplaza a la del piso) y se reparten igual a vigas y muros. `viento` se aplica en el nudo maestro del diafragma del piso, así que un piso con viento necesita losas. Un caso entra en el modelo de cálculo solo si alguna carga lo usa: un edificio sin estas claves tiene los casos `D` y `L` y las mismas combinaciones que antes. La migración 4 → 5 no cambia nada (`fisico_4_a_5`).
- **Huecos (versión 6, #148).** Cada hueco descuenta, de todas las losas de su piso que toca, la parte de su contorno que cae dentro del hueco: bajan juntos el área, el peso propio, la permanente y la sobrecarga. El reparto a vigas y muros (`nervi.reparto`) le resta a cada zona tributaria lo que cae en el hueco; los bordes del hueco no son apoyos. *Losas automáticas* no crea losas en los paños que un hueco tapa entero. No hace falta, ni se admite, inventar elementos sin peso para representar una abertura. La migración 4 → 5 no cambia nada: sin `huecos`, no hay aberturas.
- **Cargas por uso (versión 9, C8).** La `sobrecarga` y el `techo` de una losa salen, en este orden, de su propio valor, del `valor` de su `destino` (que da 0 al caso que no es el suyo), del valor del piso y del `valor` del destino del piso (`nervi.reparto.cargas_losa`). La migración 8 → 9 no cambia nada: sin destinos, las cargas son las de antes.
- **Cargas en planta (versión 8, U19, #78).** Se reparten a vigas y muros con las losas (`nervi.reparto`, en Rust `nervi_core::losas::cargas`) y no se guarda el reparto. Sobre el eje de una viga o un muro la carga va entera a ese elemento; sobre una losa, cada punto va al borde apoyado más cercano, como la carga de la losa (una carga lineal perpendicular a un borde llega como fuerza). Una zona se suma a la carga de la losa; lo que cae fuera de las losas o en un hueco no llega a ningún apoyo y se avisa. En el modelo de cálculo, las fuerzas van como cargas puntuales de barra (o al nudo, con su momento, si caen en un brazo rígido o sobre un muro). Las cargas van con su piso al copiar o quitar una planta. La migración 7 → 8 no cambia nada.
- Se valida con `nervi.formato.fisico.validar`; un error dice `fisico.json`, la ruta y el motivo (por ejemplo `fisico.json: vigas[0].piso: no existe el piso 77`).

## 4g. Módulo `edificio` (`edificio.json`), versión 4

Guarda **cómo se calcula** el modelo generado desde el edificio (tarea C4, #74 y #21 en 3D), aparte de lo que el edificio es (`fisico.json`). Todo es opcional y el módulo solo se escribe si el proyecto tiene algo propio: sin él, el edificio se calcula con las combinaciones que genera la norma de cargas del proyecto (`diseno.json` → `normas.cargas`) y el análisis modal usa la masa que indica esa norma y 12 modos. Lo escribe `Proyecto.editar_edificio` (con deshacer).

```json
{
  "combinaciones": [
    {"nombre": "1.2D+1.6L", "factores": {"D": 1.2, "L": 1.6}},
    {"nombre": "D+L", "factores": {"D": 1.0, "L": 1.0}, "estado": "servicio"}
  ],
  "modal": {"masa": {"D": 1.0, "L": 0.25}, "n_modos": 12},
  "analisis": {"segundo_orden": true}
}
```

Con el sismo de diseño (versión 4):

```json
{
  "combinaciones": [
    {"nombre": "1.4D+L+1.3E", "factores": {"D": 1.4, "L": 1.0, "E": 1.3}}
  ],
  "sismo": {
    "norma": "ASCE 7-16", "SDS": 0.8, "SD1": 0.5, "TL": 8.0, "R": 8.0, "Cd": 5.5,
    "Ie": 1.25, "direcciones": ["X", "Y"], "regla": "100-30", "combinacion": "CQC",
    "amortiguamiento": 0.05, "redundancia": 1.3, "vertical": true,
    "escalado": {"S1": 0.4, "periodo": {"X": 0.5, "Y": 0.5}}
  }
}
```

- `combinaciones` (opcional): lista de combinaciones propias que **reemplaza** a las de la norma. Cada una tiene `nombre` (texto de 1 a 100 caracteres, único, distinto de los casos), `factores` (objeto no vacío con casos del modelo generado, `D`, `L`, `Lr`, `S`, `H`, `Wx` o `Wy` desde la versión 2, y factores finitos de cualquier signo) y `estado` opcional ∈ {`resistencia`, `servicio`} (ausente vale `resistencia`). Una lista vacía deja el edificio sin combinaciones (solo los casos).
- `modal` (opcional): `masa`, los factores de los casos que se convierten en masa (`m = Fz · factor / g`, factores ≥ 0; sin ella, los de la norma de cargas: con ASCE 7-16 §12.7.2, `D` completo), y `n_modos`, entero de 1 a 1000 (sin él, 12).
- `analisis` (opcional, desde la versión 3, #19): `segundo_orden` (verdadero o falso; sin él, falso) dice si las combinaciones se resuelven con P-Δ (`docs/convenciones.md` §Segundo orden). Lo escribe `Proyecto.poner_segundo_orden` (el botón P-Δ de la etapa Cálculo); apagado no se escribe. No cambia el dimensionamiento ni la memoria, que usan el análisis lineal.
- `sismo` (opcional, desde la versión 4; C11, #81): el sismo de diseño por análisis modal espectral (`docs/convenciones.md` §Sismo normativo). `norma` (hoy solo `ASCE 7-16`), `SDS`, `SD1` (en `g`), `TL` (s), `R` y `Cd` son obligatorios y positivos; el resto es opcional: `Ie` (positivo, sin él 1), `direcciones` (lista sin repetidos de `X` e `Y`; sin ella, las dos), `regla` de direcciones ∈ {`100-30`, `SRSS`} (sin ella, `100-30`), `combinacion` entre modos ∈ {`CQC`, `SRSS`} (sin ella, `CQC`), `amortiguamiento` (entre 0 y 1, sin él 0,05), `redundancia` `ρ` (positivo, sin él 1; §12.3.4), `vertical` (verdadero o falso, sin él verdadero: `Ev = 0,2 SDS D` de §12.4.2.2 en las combinaciones de la norma) y `escalado`, con `S1` (en `g`, ≥ 0) y `periodo` (el `T` de §12.8.2 de cada dirección, en s): sin él, las fuerzas no se escalan al cortante basal de §12.9.1.4. Nervi no trae los mapas ni las tablas de la norma: estos valores los da quien proyecta. Con `sismo`, las combinaciones de la norma suman las sísmicas (2.3.6 (6) y (7)) y las propias pueden usar el caso `E` (sin `sismo`, no). La masa (`modal.masa`) no admite `E`. Cada combinación con `E` se resuelve como dos estados, `nombre (+E)` y `nombre (-E)`; el sismo no va con `analisis.segundo_orden`.
- Los resultados no se guardan: se recalculan.
- `extensiones` (opcional) es un objeto libre.
- Una combinación propia que usa un caso que el edificio no tiene (por ejemplo `Wx` sin viento en ningún piso) da un error al calcular que nombra la combinación y el caso.
- La versión 2 (#150) solo admite más casos; la migración 1 → 2 no cambia nada (`edificio_1_a_2`).
- La versión 3 (#19) solo suma `analisis`; la migración 2 → 3 no cambia nada (`edificio_2_a_3`).
- La versión 4 (C11, #81) solo suma `sismo` y el caso `E` en las combinaciones; la migración 3 → 4 no cambia nada (`edificio_3_a_4`).
- Se valida con `nervi.formato.edificio.validar`.

## 4h. Módulo `calco` (`calco.json`), versión 1

Guarda los **calcos** del edificio (Idea 5, M30): las capas de un DXF, por ejemplo un plano de arquitectura, que se ven detrás de una planta como referencia para dibujar encima, con enganche a sus líneas. Un calco no es parte de la estructura: no cambia el modelo físico, el modelo de cálculo ni los resultados. Va en un módulo propio porque lo suma una fase nueva. Lo escriben *Archivo › Importar DXF* en un edificio (`nervi.importar.dxf.importar_edificio`) y `Proyecto.editar_calco` (con deshacer); sin calcos, el módulo no se escribe.

```json
{
  "calcos": [
    {
      "id": 1,
      "nombre": "arquitectura-piso-1.dxf",
      "piso": 2,
      "capas": [
        {"nombre": "ARQ-MUROS", "segmentos": [[-0.2, -0.2, 12.2, -0.2], [12.2, -0.2, 12.2, 5.2]]}
      ]
    }
  ]
}
```

- `calcos`: lista. Cada calco tiene `id` (entero ≥ 1, único), `nombre` (texto de 1 a 255 caracteres; el del archivo de donde salió), `piso` (el `id` de un piso de `fisico.json` donde se ve, o `null` para todas las plantas) y `capas` (lista no vacía).
- Cada capa tiene `nombre` (texto de 1 a 255 caracteres, único dentro del calco) y `segmentos`: lista de `[x1, y1, x2, y2]` con números finitos, en la unidad de longitud del modelo físico y ya en su lugar en la planta. Los arcos y círculos del DXF se guardan en tramos rectos de a lo sumo 10°.
- A lo sumo 2 000 000 segmentos en todo el módulo.
- No se comprueba que `piso` exista: el calco de un piso que se quitó se conserva y no se ve en ninguna planta.
- Qué capas se ven es un estado de la vista: no se guarda.
- `extensiones` (opcional) es un objeto libre.
- Se valida con `nervi.formato.calco.validar`.

## 4i. Módulo `armados` (`armados.json`), versión 1

Guarda los **armados de vigas editados a mano** (Idea 12, editor de armados): cada barra con su tipo, cantidad, diámetro, de dónde a dónde va, capa y extremos, y los estribos por zonas. El armado que propone el dimensionamiento automático no se guarda (se rehace con *Dimensionar*); lo que la persona cambió en la ventana *Armado de viga*, sí. Va en un módulo propio porque lo suma una fase nueva. Lo escribe `Proyecto.editar_armado` (con deshacer); sin armados editados, el módulo no se escribe.

```json
{
  "vigas": [
    {
      "viga": 3,
      "barras": [
        {"marca": "P1", "tipo": "positiva", "cantidad": 2, "diametro": 16,
         "desde": -0.16, "hasta": 6.16, "capa": 1, "extremos": ["gancho", "gancho"]},
        {"marca": "N1", "tipo": "negativa", "cantidad": 2, "diametro": 20,
         "desde": 4.8, "hasta": 6.16, "capa": 1, "extremos": ["recto", "gancho"]}
      ],
      "estribos": [{"desde": 0.2, "hasta": 5.8, "diametro": 8, "ramas": 2, "s": 150}]
    }
  ]
}
```

- `vigas`: lista; cada entrada tiene `viga` (el `id` de una viga de `fisico.json`, único en la lista), `barras` y `estribos` (listas de hasta 500 elementos).
- Abscisas `desde` y `hasta` en **metros** sobre el eje de la viga, desde su punto `p1`, con `hasta > desde`. Pueden salir del eje (negativas o más allá del largo) para entrar en el apoyo extremo.
- Cada barra: `marca` (texto de 1 a 16 caracteres, única en la viga), `tipo` (`positiva`, `negativa`, `montaje`, `refuerzo_inferior` o `refuerzo_superior`; la cara sale del tipo: abajo `positiva` y `refuerzo_inferior`, arriba los demás), `cantidad` (entero ≥ 1), `diametro` (mm, > 0), `capa` (1 la más cercana a la cara, 2 la siguiente) y `extremos` (`["recto" | "gancho", "recto" | "gancho"]`, el de `desde` y el de `hasta`; el gancho es normal de 90°).
- Cada zona de estribos: `desde`, `hasta`, `diametro` (mm, > 0), `ramas` (entero ≥ 2) y `s` (separación en mm, > 0).
- No se comprueba que la viga exista: el armado de una viga que se quitó se conserva y no se usa.
- Se valida con `nervi.formato.armados.validar`.

## 5. Resultados (`resultados/`, reservado)

En la versión actual los resultados **no se guardan**: se recalculan al abrir (un pórtico de 10 000 barras se resuelve en menos de un segundo). El directorio queda reservado para una caché futura con esta regla: cada resultado lleva el SHA-256 de `modelo.json` con el que se calculó, y si no coincide se descarta. Será el módulo no requerido `resultados` (§3.1): un lector que no lo entiende lo conserva sin leerlo, y nunca es fuente de verdad.

## 6. Versiones, migraciones y compatibilidad para siempre

### 6.1 Versiones

1. Cada módulo tiene su versión, un **entero** que sube en 1 con cada cambio de su contenido, compatible o no. No se usa semver: un solo número es más simple de comparar y de migrar.
2. `version_esquema` es la versión del contenedor. Solo cambia si cambia la estructura del ZIP o del manifiesto, algo que no se espera que pase.
3. Un módulo nuevo **no** sube la versión de nada: se agrega a `modulos` (§3.1).

### 6.2 Migraciones

1. Al abrir un módulo con versión **menor** que la que conoce el programa, se aplican en cadena sus migraciones (`migrar_1_a_2`, `migrar_2_a_3`, …) sobre los JSON, antes de validar. Cada migración es una función pura registrada en `MIGRACIONES[módulo][versión]` de `python/nervi/formato/migraciones.py`.
2. Al guardar se escribe siempre la versión actual de cada módulo conocido. Si hubo migración, la GUI avisa y guarda una copia `.bak`.
3. Al abrir un archivo con una versión de contenedor mayor, o un módulo requerido más nuevo: error claro con la versión del archivo y la del programa. No se intenta abrir a medias. Un módulo no requerido más nuevo se conserva sin leer (§3.1).
4. `formato` distinto de `"nervi.proyecto"` o falta de `mimetype`: no es un proyecto de Nervi (por ejemplo, una compilación de Nero), error claro.

### 6.3 Compromiso de compatibilidad

Un `.nrv` guardado con cualquier versión publicada de Nervi se abre con **todas** las versiones posteriores y da los mismos resultados. Por ejemplo, un pórtico plano de la v0.1.0 se abre con la versión de dentro de cinco años. Para que esto no dependa de la memoria de nadie:

1. **Archivos de referencia.** `tests/datos/nrv/` tiene al menos un archivo por cada versión publicada de cada módulo (`modelo-v1.nrv`, después `modelo-v2.nrv`…) con sus resultados esperados (`*.esperado.json`). `tests/test_formato_compatibilidad.py` los abre, los resuelve y compara con tolerancia relativa 1e-9 en cada CI. También exige que exista el archivo de cada versión de cada módulo conocido.
2. **Lo que no se hace nunca:** borrar, regenerar o editar un archivo de referencia; borrar o cambiar una migración publicada; quitar un `tipo` o una clave que una versión publicada pudo escribir. Si una prueba de compatibilidad falla, el error está en el cambio nuevo.
3. **Lo que se hace en cada cambio de un módulo:** subir su versión, escribir la migración desde la versión anterior, agregar el archivo de referencia de la versión nueva y anotarlo en §9 y en la bitácora.
4. **Si cambia el motor:** un resultado distinto en un archivo viejo solo se acepta si corrige un error demostrado. En ese caso se agrega un `*.esperado.json` nuevo junto al viejo, con la explicación en la bitácora; el viejo no se borra.

La compatibilidad hacia adelante (que una versión vieja abra un archivo nuevo) no se promete. Lo que sí se garantiza es que la versión vieja lo diga con claridad, y que conserve lo que no entiende si el módulo no es requerido.

## 7. Asociación de la extensión en el sistema

### 7.1 Windows

El instalador registra (en `HKCU` para instalación por usuario, `HKLM` para todos):

```
HKCR\.nrv                          (Predeterminado) = Nervi.Proyecto.1
                                   Content Type     = application/vnd.nervi.proyecto+zip
HKCR\.nrv\OpenWithProgids          Nervi.Proyecto.1
HKCR\Nervi.Proyecto.1              (Predeterminado) = Proyecto de Nervi
HKCR\Nervi.Proyecto.1\DefaultIcon  (Predeterminado) = "C:\...\Nervi.exe",1
HKCR\Nervi.Proyecto.1\shell\open\command
                                   (Predeterminado) = "C:\...\Nervi.exe" "%1"
```

Si en la máquina ya hay una asociación de Nero para `.nrv`, el instalador **no** la pisa en silencio: agrega Nervi a `OpenWithProgids` y ofrece hacerlo predeterminado. Windows 10/11 igual pide confirmación al usuario la primera vez.

### 7.2 Linux

Archivo `share/mime/packages/nervi.xml` (lo instala el paquete o el AppImage con su integración):

```xml
<?xml version="1.0" encoding="UTF-8"?>
<mime-info xmlns="http://www.freedesktop.org/standards/shared-mime-info">
  <mime-type type="application/vnd.nervi.proyecto+zip">
    <comment>Proyecto de Nervi</comment>
    <sub-class-of type="application/zip"/>
    <generic-icon name="application-x-nervi"/>
    <magic priority="70">
      <match type="string" offset="30" value="mimetypeapplication/vnd.nervi.proyecto+zip"/>
    </magic>
    <glob pattern="*.nrv"/>
  </mime-type>
</mime-info>
```

Y en `nervi.desktop`: `MimeType=application/vnd.nervi.proyecto+zip;` con `Exec=nervi %f`. Después, `update-mime-database` y `update-desktop-database`.

### 7.3 macOS (más adelante)

`UTExportedTypeDeclarations` en el `Info.plist` con identificador `io.github.jeronimobareiro.nervi.proyecto` (dominio invertido de un sitio que el proyecto controla), conforme a `public.zip-archive`, extensión `nrv`.

## 8. Implementación

Implementado en `python/nervi/formato/`:

- `abrir(ruta) -> Documento` y `guardar(documento, ruta, copia_bak=False)`. Un `Documento` tiene el manifiesto, el diccionario de `modelo.json` y los miembros que el programa no interpreta (`otros`), que se conservan al guardar. Se eligió devolver el documento y no un `Modelo` porque `Modelo` no guarda `id`, unidades, combinaciones ni extensiones.
- `construir_modelo(modelo_json) -> (Modelo, Indices)`: el módulo de formato mantiene la tabla `id → índice`; `Modelo` no cambia.
- `desde_modelo(Modelo, combinaciones) -> modelo_json` (los `id` son índice + 1) y `validar(modelo_json)`, escrita a mano según el esquema y §4.1 para no sumar `jsonschema` como dependencia.
- `MODULOS` en `contenedor.py`: los módulos que conoce esta versión y la versión que escribe de cada uno. `Documento.migrado_desde` dice qué módulos se migraron y `Documento.avisos` qué se conservó sin leer.
- `migraciones.py`: una cadena por módulo. Las migraciones publicadas son `diseno_1_a_2`, `diseno_2_a_3` (§4b), `fisico_1_a_2` y `fisico_2_a_3`.
- `fisico.py`: validación del módulo `fisico` (§4f); la API para armarlo está en `nervi.fisico.ModeloFisico`.
- `edificio.py`: validación del módulo `edificio` (§4g); lo edita `nervi.proyecto.Proyecto.editar_edificio`.
- `calco.py`: validación del módulo `calco` (§4h); lo edita `nervi.proyecto.Proyecto.editar_calco`.
- `armados.py`: validación del módulo `armados` (§4i); lo edita `nervi.proyecto.Proyecto.editar_armado`.
- `tests/test_formato_compatibilidad.py` y `tests/datos/nrv/`: archivos de referencia permanentes (§6.3).
- Pruebas en `tests/test_formato.py`: ida y vuelta bit a bit, firma `mimetype`, miembros desconocidos conservados, `id` no consecutivos, versión futura, archivo de Nero, ZIP cualquiera, `mimetype` comprimido, rutas con `..`, referencias rotas y demás reglas de §4.1.
- La GUI (PySide6) solo llama a `nervi.formato`; no escribe JSON por su cuenta.

## 9. Historial del esquema

| Versión | Fecha | Cambio |
|---|---|---|
| Contenedor 1, `modelo` 1 | 2026-11-09 (borrador) | Versión inicial: pórtico 2D de la Fase 1. |
| Contenedor 1, `modelo` 1 | 2026-11-12 (borrador) | Manifiesto con `modulos` (§3.1), versión y migraciones por módulo, archivos de referencia permanentes (§6.3). Los archivos sin `modulos` se siguen leyendo. |
| `diseno` 1 | 2026-11-17 (borrador) | Módulo opcional de datos de diseño (§4b): norma, materiales, criterios, tipo y sección por barra, huella del modelo. Archivo de referencia `tests/datos/nrv/diseno-v1.nrv`. |
| `dinamica` 1 | 2026-11-19 (borrador) | Módulo opcional de análisis dinámico (§4c): casos de masa, cantidad de modos y espectros con `Sa` en fracción de `g`. Archivo de referencia `tests/datos/nrv/dinamica-v1.nrv`. |
| `diseno` 2 | 2026-11-24 (borrador) | `criterios.diametros_columna`: diámetros permitidos para la armadura de columnas (§4b). Migración `diseno_1_a_2` con los cinco diámetros. Archivo de referencia `tests/datos/nrv/diseno-v2.nrv`. |
| `diseno` 3 | 2026-12-01 (borrador) | `normas` reemplaza a `norma`: una norma por familia (cargas, hormigón y acero), §4b y [`normas.md`](normas.md). Migración `diseno_2_a_3`. Archivo de referencia `tests/datos/nrv/diseno-v3.nrv`. |
| `proyecto` 1 | 2026-11-24 (borrador) | Módulo opcional con los datos de la carátula de la memoria (§4d). Archivo de referencia `tests/datos/nrv/proyecto-v1.nrv`. |
| `historial` 1 | 2026-11-24 (borrador) | Módulo opcional de auditoría (§4e): cambios propuestos por un agente de IA, un importador o un complemento, con su origen, resumen y huellas. Archivo de referencia `tests/datos/nrv/historial-v1.nrv`. |
| `historial` 2 | 2026-12-14 (borrador) | `parte` admite `fisico` y `edificio`: los cambios del edificio que hace o propone un agente de IA (`nervi-mcp`). Migración 1 → 2 sin cambios. Archivo de referencia `tests/datos/nrv/historial-v2.nrv`. |
| `fisico` 1 | 2026-11-25 (borrador) | Módulo opcional con el modelo físico del edificio (§4f): pisos, ejes, materiales, secciones, columnas, vigas, losas macizas y muros. Archivo de referencia `tests/datos/nrv/fisico-v1.nrv`. |
| `fisico` 2 | 2026-11-27 (borrador) | Cargas por planta (#78): `permanente` y `sobrecarga` opcionales en pisos y losas, y `peso` opcional en materiales. Migración 1 → 2 sin cambios (`fisico_1_a_2`). Archivo de referencia `tests/datos/nrv/fisico-v2.nrv`. |
| `fisico` 3 | 2026-12-04 (borrador) | Vínculos con la fundación (`apoyo`, `resortes`) de columnas y muros y articulaciones en los extremos de vigas y columnas (tarea C4). Migración 2 → 3 sin cambios (`fisico_2_a_3`). Archivo de referencia `tests/datos/nrv/fisico-v3.nrv`. |
| `fisico` 4 | 2026-12-08 (borrador) | Columnas de varios tramos (Idea 6, tarea U4): `tramos` (sección por tramo), `pandeo` (`[kx, ky]`) y `recubrimiento` (mm) opcionales en las columnas. Migración 3 → 4 sin cambios (`fisico_3_a_4`). Archivo de referencia `tests/datos/nrv/fisico-v4.nrv`. |
| `edificio` 1 | 2026-12-04 (borrador) | Módulo opcional con las combinaciones propias y los datos del análisis modal del edificio (§4g, tarea C4). Archivo de referencia `tests/datos/nrv/edificio-v1.nrv`. |
| `fisico` 5 | 2026-12-15 (borrador) | Casos `Lr`, `S`, `W` y `H` (#150): `techo` y `nieve` opcionales en pisos y losas, `viento` (`[Fx, Fy]` en kN) en pisos y `empuje` (`[p_cabeza, p_base]` en kN/m²) en muros. Migración 4 → 5 sin cambios (`fisico_4_a_5`). Archivo de referencia `tests/datos/nrv/fisico-v5.nrv`. |
| `fisico` 6 | 2026-12-15 (borrador) | Huecos en las losas (#148): lista `huecos` con `piso`, `contorno` y `nombre` opcional. Migración 5 → 6 sin cambios (`fisico_5_a_6`). Archivo de referencia `tests/datos/nrv/fisico-v6.nrv`. |
| `fisico` 7 | 2026-12-16 (borrador) | Punto fijo de las columnas (#144): `fijo` (centro, cara o esquina de la sección) y `alinear` (`fijo` o `eje`) opcionales. Migración 6 → 7 sin cambios (`fisico_6_a_7`). Archivo de referencia `tests/datos/nrv/fisico-v7.nrv`. |
| `fisico` 8 | 2026-12-23 (borrador) | Cargas en planta (U19, #78): lista `cargas` con cargas puntuales, lineales (uniformes o trapeciales) y en zonas de cada piso. Migración 7 → 8 sin cambios (`fisico_7_a_8`). Archivo de referencia `tests/datos/nrv/fisico-v8.nrv`. |
| `edificio` 2 | 2026-12-15 (borrador) | Las combinaciones propias y la masa admiten los casos `Lr`, `S`, `H`, `Wx` y `Wy` (#150). Migración 1 → 2 sin cambios (`edificio_1_a_2`). Archivo de referencia `tests/datos/nrv/edificio-v2.nrv`. |
| `edificio` 3 | 2026-12-23 (borrador) | `analisis.segundo_orden`: las combinaciones se resuelven con P-Δ (#19). Migración 2 → 3 sin cambios (`edificio_2_a_3`). Archivo de referencia `tests/datos/nrv/edificio-v3.nrv`. |
| `edificio` 4 | 2027-01-02 (borrador) | `sismo`: el sismo de diseño de ASCE 7-16 por análisis modal espectral, y el caso `E` en las combinaciones (C11, #81). Migración 3 → 4 sin cambios (`edificio_3_a_4`). Archivo de referencia `tests/datos/nrv/edificio-v4.nrv`. |
| `calco` 1 | 2026-12-08 (borrador) | Módulo opcional con los calcos del edificio: capas de un DXF detrás de una planta (§4h, Idea 5, M30). Archivo de referencia `tests/datos/nrv/calco-v1.nrv`. |
| `armados` 1 | 2026-12-22 (borrador) | Módulo opcional con los armados de vigas editados a mano: barras y estribos por zonas (§4i, Idea 12). Archivo de referencia `tests/datos/nrv/armados-v1.nrv`. |
| `proyecto` 2 | 2026-12-22 (borrador) | `memoria.excluir`: capítulos que la memoria deja afuera, elegidos en la etapa Memoria (§4d, U10). Migración 1 → 2 sin cambios (`proyecto_1_a_2`). Archivo de referencia `tests/datos/nrv/proyecto-v2.nrv`. |
