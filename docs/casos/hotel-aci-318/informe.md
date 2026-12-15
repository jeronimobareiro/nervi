# Informe de brechas · Hotel con losas sin vigas (ACI 318)

_Caso cargado el 14/12/2026 por un agente de IA (Claude) con el servidor `nervi-mcp` y la ventana de Nervi abierta, sobre `main` en `d3d6ca3`. Tabla de estado generada: [`estado.md`](estado.md). Catálogo: [`brechas.json`](brechas.json)._

Este informe cuenta qué pedía el caso, cómo se cargó en Nervi, qué no se pudo cargar o se cargó con un recurso provisorio, cuánto pesa cada cosa en los resultados y qué le falta a Nervi para cargar y calcular el caso entero. No reproduce el enunciado ni sus planos (son de un curso y tienen derechos de autor): los datos que aparecen acá son los mínimos para entender cada brecha.

## 1. Resumen

- **Qué es.** Un hotel de sótano, planta baja y planta alta, de 41,8 × 16,5 m en planta, con losas en dos direcciones apoyadas directamente sobre 28 columnas, muros de sótano en los lados cortos, dos núcleos de escalera y ascensor y una rampa de garaje dentro del sótano. El enunciado pide calcularlo con ACI 318M-08 y las acciones de CIRSOC 101 y 102, para comparar un cálculo a mano con un programa comercial.
- **Qué se logró.** El edificio quedó cargado y calculado en Nervi: 28 columnas, 2 muros, 168 vigas (perimetrales, de huecos y bandas ficticias), 56 losas, 3 combinaciones gravitatorias; modelo generado de 146 nudos y 248 barras con 3 diafragmas, estable. Las reacciones de peso propio más permanente suman unos 17 160 kN, contra unos 17 800 kN estimados a mano (4 %).
- **Qué vale de los resultados.** Las **cargas en columnas y reacciones** por gravedad son razonables. Los **momentos en las losas no sirven para dimensionar** (las losas no se calculan como placas), faltan el **empuje del terreno**, el **viento** y la **nieve**, y no hay **dimensionado de losas, muros ni punzonamiento**.
- **Cuántas brechas.** 42 requisitos revisados: 8 completos, 19 cargados con un recurso provisorio, 14 sin cargar y 1 que no corresponde a Nervi (ver la tabla viva en [`estado.md`](estado.md)).
- **Lo que más falta**, en orden de impacto: (1) losas como placas o, mientras tanto, el método del pórtico equivalente de ACI para losas en dos direcciones; (2) cargas lineales y casos de carga además de D y L (Lr, S, H, W) con sus combinaciones; (3) losas nervadas o reticulares con ábacos; (4) huecos en losas; (5) muros como láminas, con empuje de suelo; (6) losas inclinadas para la rampa; (7) diseño de losas, muros y punzonamiento.

## 2. El caso en pocas palabras

| Dato | Valor usado |
|---|---|
| Planta | 41,80 × 16,50 m entre caras exteriores; ejes en X a 0 / 6,50 / 13,70 / 20,90 / 28,10 / 35,30 / 41,80 m y en Y a 0 / 5,15 / 11,35 / 16,50 m |
| Niveles | fundación −3,40 m; techo de sótano ±0,00; techo de planta baja +3,15; cubierta +6,30 (del corte del DXF) |
| Columnas | 28, de tres tipos: 50×30 (esquinas y lados largos), 50×35 (interiores) y 30×60 (lados cortos), en los tres niveles |
| Muros | de sótano, 30 cm, en los dos lados cortos; uno bajo en el arranque de la rampa |
| Losas | techo de sótano maciza de 30 cm; techo de planta baja y cubierta reticulares 20 + 5 cm con casetón recuperable, intereje 72 cm, con ábacos |
| Vigas | perimetrales descolgadas 25×50 en los dos techos superiores; planas de 30 cm en el perímetro del techo del sótano y en los bordes de los huecos |
| Materiales | hormigón de 250 kg/cm² (24,5 MPa), agregado 20 mm; acero Grade 60 (420 MPa); recubrimiento 35 mm en losas |
| Cargas | permanente 1,80 kN/m²; sobrecarga de hotel según uso; cerramientos 10 kN/m en el perímetro; terraza 3 kN/m; escaleras 10 kN/m; rampa de garaje 4 kN/m²; nieve 0,50 kN/m²; empuje de suelo sobre los muros |
| Normas pedidas | ACI 318M-08 (hormigón), CIRSOC 101 (cargas), CIRSOC 102 (viento) |

Los datos de geometría salieron de los dos DXF (plantilla y planos), que la persona exportó desde los DWG originales; el agente los leyó fuera de Nervi (con `ezdxf`) porque el importador de Nervi, en un edificio, solo usa el DXF como calco.

## 3. Cómo se cargó

El agente trabajó con la ventana abierta: cada lote de cambios llegó como propuesta y la persona la aplicó. Fueron seis propuestas, más la creación manual de un proyecto de tipo edificio (el que estaba abierto era de barras y el agente no puede cambiar el tipo).

1. **Pisos, material, secciones y ejes** (`editar_edificio`): 4 pisos con permanente y sobrecarga, hormigón de 24,5 MPa, secciones de columnas y vigas, grilla de 7 × 4 ejes.
2. **Columnas, muros, vigas y losas** (un lote de 210 operaciones): 28 columnas ubicadas por su centro, 2 muros de sótano, 168 tramos de viga partidos en cada cruce y 61 losas con `losas_automaticas`, más los materiales y secciones de los recursos provisorios de la §4.
3. **Huecos y cargas especiales**: se quitaron las 5 losas que cayeron dentro de los huecos, se cargaron las franjas de escalera y rampa y se subió la sobrecarga de la cubierta.
4. **Datos de diseño** (`reemplazar_datos diseno`): f'c, fy, recubrimiento, agregado y diámetros.
5. **Combinaciones** (`reemplazar_datos edificio`): 1,4D; 1,2D + 1,6L; D + L de servicio.
6. **Apoyos en los muros**: el primer cálculo dio un mecanismo (ver G4) y se agregaron cuatro pilares ficticios dentro de los muros.

Después `calcular` resolvió el edificio y `esfuerzos_edificio` dio los esfuerzos de columnas y muros.

### Control global

| Caso | Nervi (suma de reacciones) | Estimación a mano | Diferencia |
|---|---|---|---|
| D (peso propio + permanente) | ≈ 17 160 kN | ≈ 17 830 kN | −4 % |
| L (sobrecarga) | ≈ 4 855 kN en columnas más lo que toman los muros | ≈ 5 340 kN | del orden de lo que llevan los muros |

La estimación a mano suma losas (peso propio más 1,8 kN/m² por el área neta de cada piso), vigas con su carga de fachada, la reacción de la rampa, columnas y muros. La diferencia en D está dentro de lo que se espera de redondear el peso de las columnas y de los recursos provisorios.

Valores de referencia de la combinación 1,2D + 1,6L en la base: columnas interiores C10, C11 y C12 ≈ 1 550 kN; C20 ≈ 1 480 kN; C27 ≈ 1 185 kN con un momento de ≈ 174 kN·m por la viga del desembarco de la rampa; columnas de esquina ≈ 455 kN.

## 4. Brechas, una por una

Cada brecha tiene un identificador que se repite en [`brechas.json`](brechas.json) y en [`estado.md`](estado.md). *Impacto* es cuánto cambia los resultados del caso: **alto** (los resultados de ese aspecto no sirven), **medio** (cambian de forma apreciable) o **bajo** (detalle o dato que no gobierna).

### 4.1 Geometría y elementos

**G1 · Ejes y grilla — completo.** `agregar_grilla` con las separaciones del DXF.

**G2 · Niveles — completo.** Los niveles se midieron a mano en el corte del DXF de planos (cara superior de las losas y cara superior de las zapatas). Cuando Nervi reconozca planos (#75), los cortes y las cotas de nivel son un buen candidato.

**G3 · Punto fijo de las columnas — aproximado, impacto bajo.** El caso fija cada columna por un punto distinto según su posición (eje, centro de la cara exterior o esquina). Nervi solo ubica la columna por su centro, así que el agente calculó cada centro con el tamaño de la sección. Dos consecuencias: (a) si después se cambia la sección, la cara que tenía que quedar fija se mueve; (b) en las esquinas hubo que correr la columna 10 cm para que las dos vigas de borde lleguen al mismo nudo. Además, la plantilla dibuja cuatro columnas de 50×40 y el enunciado solo tiene tres tipos: se tomaron como 50×30. **Falta:** un `punto_fijo` (centro, cara o esquina) en `agregar_columna`, que la interfaz y el `.nrv` respeten al cambiar la sección.

**G4 · Muros de sótano — aproximado, impacto medio.** Hoy un muro es una columna ancha equivalente. Las vigas que apoyan en todo su largo sobre el muro le pasan su carga (aviso "su carga pasa al muro"), pero una viga que **llega** a un punto intermedio del muro no queda unida a nada: las vigas de borde de los huecos de escalera del techo del sótano quedaron con 12 nudos sueltos en `uz` y el cálculo dio mecanismo. Se resolvió con cuatro pilares ficticios de 30×30 dentro de los muros. **Falta:** muros como láminas (#32, #77) o, como paso intermedio, que el modelo generado una a un muro cualquier viga que llega a él (y que el mensaje de mecanismo nombre la viga física, ver F4).

**G5 · Muro bajo del arranque de la rampa — no cargado, impacto bajo.** Va de la fundación a una cota intermedia sin piso. Columnas y muros solo van de piso a piso. La carga que toma va directo a la fundación, así que no cambia la superestructura, pero sí las reacciones. **Falta:** elementos verticales hasta una cota cualquiera, o pisos parciales (un nivel que existe solo en una zona, lo que en otros programas se llama *grupo*).

**G6 · Rampa — no cargada, impacto medio.** Es una losa maciza de 30 cm inclinada, de unos 21,8 m de largo y 2,9 m de desnivel, apoyada abajo en el muro bajo y arriba en una viga plana del techo del sótano, con bordes laterales libres. Nervi no tiene losas ni vigas inclinadas. Se calculó a mano su reacción superior (peso propio sobre la longitud inclinada y sobrecarga sobre la proyección, mitad a cada apoyo) y se cargó sobre la viga del desembarco con los recursos de C4 y C7. **Falta:** losas con cota en cada vértice (o al menos entre dos pisos), vigas inclinadas, y para que trabaje como placa, láminas.

**G7 · Vigas descolgadas y planas — completo.** La viga plana se modeló con el canto de la losa (30×30 en el techo del sótano, 30×25 en el reticular).

**G8 · Huecos en las losas — aproximado, impacto medio.** Las losas de Nervi no tienen huecos. Se cerraron los paños con vigas en los bordes de los huecos y se quitaron a mano las cinco losas que `losas_automaticas` creó dentro de los huecos. Los paños que rodean el hueco de escalera quedaron como polígonos no convexos de 8 vértices, que el reparto por áreas tributarias no reparte bien (avisa que no reparte losas no convexas). **Falta:** huecos como polígonos interiores de la losa, con o sin vigas de borde; que `losas_automaticas` respete un paño marcado como hueco; y repartir losas con huecos.

### 4.2 Losas

**L1 · Losas sin vigas sobre columnas — aproximado, impacto alto.** Es la brecha central del caso. El modelo de cálculo de Nervi es un pórtico espacial: las losas aportan el diafragma rígido y su carga, que se reparte a las vigas del borde por áreas tributarias. Una losa plana no tiene vigas interiores, así que toda la carga iría al perímetro. Para que la carga llegue a las columnas interiores se agregaron **bandas** sobre los ejes interiores:

- sección de 2 500 mm de ancho por el canto de la losa (2 500×300 en la maciza, 2 500×250 en la reticular), que es más o menos una franja de columna;
- un material con peso específico casi nulo (0,001 kN/m³, ver C12), para no contar dos veces el peso propio de la losa;
- partidas en cada cruce, así las losas automáticas salen como paños entre ejes.

Con eso las **cargas axiales en las columnas** salen bien (lo confirma el control global). Pero los **momentos de la losa no son confiables** y quedan del lado inseguro: el reparto tributario le da a cada dirección solo una parte de la carga, mientras que en una losa en dos direcciones cada dirección tiene que llevar la carga completa (momento estático total). Los momentos que llegan a las columnas por la losa también quedan subestimados. **Falta**, de mayor a menor alcance:

1. Láminas para losas (#32, mallado y unión con el pórtico #77), que dan momentos de placa en todo el paño.
2. Como paso intermedio, el **método del pórtico equivalente** o el **método directo** de ACI 318 para losas en dos direcciones (ACI 318-19 cap. 8): pórticos por eje con la losa como viga-placa de ancho tributario y la carga completa en cada dirección, momento estático total, reparto a franjas de columna y centrales. Se puede armar sobre lo que ya hay (pórtico espacial, brazos rígidos, envolventes) sin esperar a las láminas, y alcanza para la mayoría de los edificios de losa plana regulares como este.
3. Punzonamiento (D7) y flechas (#90), que dependen de lo anterior.

**L2 · Losa maciza de 30 cm — aproximado, impacto alto.** Como L1.

**L3 · Losa reticular 20 + 5 — aproximado, impacto alto.** Solo existe el tipo `maciza`. Se cargó una maciza de **107 mm**, el espesor que da el mismo peso: por cada metro cuadrado, 5 cm de capa de compresión más los nervios en dos direcciones de 20 cm de alto y unos 11 cm de ancho medio cada 72 cm, menos el cruce, ≈ 0,107 m³ ≈ 2,66 kN/m². El espesor que da la misma inercia sería de unos 170 mm (sección T de 72 cm de ala), pero como la losa no trabaja como placa en el modelo, el espesor solo cambia el peso. La rigidez a flexión la dan las bandas de 2 500×250. **Falta:** el tipo de losa nervada o reticular (#101) con canto de casetón, capa de compresión, intereje y ancho de nervio (con su variación) en una o dos direcciones, que calcule peso propio y rigidez equivalente, y zonas macizas.

**L4 · Ábacos — no cargados, impacto medio.** El caso los genera alrededor de cada columna con un lado no menor a 0,16 veces la luz. No están ni en el peso ni en la rigidez. Con luces de 6,2 a 7,2 m, cada ábaco es de unos 2,3 × 2,3 m macizos en 25 cm: 5,3 m² × (6,25 − 2,66) kN/m² ≈ 19 kN más por columna interior y por piso respecto de la retícula, unos 450 kN en todo el edificio (2,5 % de D). **Falta:** ábacos o macizados en la losa, con tamaño automático, que sumen peso y rigidez y se usen en el punzonamiento.

**L5 · Punto de paso de los nervios — no cargado, impacto bajo.** Depende de L3. **Falta:** el origen de la retícula en la losa nervada.

### 4.3 Cargas y casos

**C1 · Peso propio — completo.** Nervi lo calcula con el espesor de las losas y el peso del material (25 kN/m³), y las barras con su sección.

**C2 · Permanente de 1,80 kN/m² — completo.** En los tres pisos; cero en las franjas ficticias, como pide el caso para la rampa.

**C3 · Sobrecarga de uso según CIRSOC 101 — aproximado, impacto medio.** Nervi no tiene tabla de usos ni la norma CIRSOC 101. El agente eligió 5,0 kN/m² (salones de reunión de hotel, techo de sótano), 2,0 kN/m² (habitaciones privadas, techo de planta baja) y 0,96 kN/m² (cubierta inaccesible). Esos valores hay que revisarlos contra la tabla de la norma. **Falta:** cargas por uso según norma (#79) y, si se quiere trabajar con normas argentinas, la familia CIRSOC en el registro de normas (`nervi.normas`).

**C4 · Cerramientos de 10 kN/m en el perímetro — aproximado, impacto medio.** No hay cargas lineales en el modelo físico. Recurso provisorio: subir el peso específico del material de las vigas perimetrales para que su peso propio sume los 10 kN/m:

| Viga | Peso propio real | Peso específico usado | Peso total |
|---|---|---|---|
| 25×50 (techo de planta baja y cubierta) | 3,13 kN/m | 105 kN/m³ | 13,13 kN/m |
| 30×30 (techo de sótano) | 2,25 kN/m | 136,1 kN/m³ | 12,25 kN/m |

Funciona para el análisis porque el peso propio va al caso D, pero (a) el material dice algo falso y cualquier cosa que use su peso (masa sísmica, cómputos) sale mal, (b) no sirve para cargas de otro caso. En los lados cortos del techo de sótano la viga está sobre el muro y la carga baja directo por él. **Falta:** cargas lineales sobre vigas, muros y losas, por caso, en kN/m, uniformes o trapezoidales, dibujadas en planta, guardadas en el `.nrv`, repartidas al modelo de cálculo y editables en la interfaz. Es lo pendiente de #78 y es la mejora con más relación beneficio/esfuerzo de todo este informe: elimina los recursos de C4, C5, C6 y C7.

**C5 · Terraza de 3 kN/m como sobrecarga — aproximado, impacto bajo.** Se cargó como +0,52 kN/m² sobre toda la cubierta (3 kN/m × 115,4 m de perímetro ÷ 672 m²): el total es correcto, pero se lo llevan las bandas interiores en vez de las vigas del perímetro. **Falta:** lo mismo que C4.

**C6 · Escaleras de 10 kN/m de sobrecarga — aproximado, impacto bajo.** Recurso: una franja de losa de 0,50 m dentro de cada hueco, entre la viga del borde del hueco y una viga ficticia de 10×10 (material con E = 250 MPa y peso casi nulo), con 20 kN/m² de sobrecarga. La mitad llega a la viga del borde (10 kN/m) y la otra mitad a la viga ficticia, que la pasa a las vigas del hueco cerca del borde. **Falta:** lo mismo que C4.

**C7 · Rampa de garaje — aproximado, impacto medio.** Reacción superior calculada a mano y cargada sobre la viga del desembarco (eje 6, entre C20 y C27):

| Parte | Cálculo | Valor | Cómo se cargó |
|---|---|---|---|
| Permanente | 7,5 kN/m² × 21,94 m de largo inclinado ÷ 2 | ≈ 82,3 kN/m | peso específico de 939,4 kN/m³ en la viga 30×30 |
| Sobrecarga | 4 kN/m² × 21,75 m de proyección ÷ 2 | ≈ 43,5 kN/m | franja de 0,50 m con 87 kN/m², con viga ficticia |

Esa carga concentrada explica el momento grande de C27. **Falta:** modelar la rampa (G6) o, mientras tanto, cargas lineales (C4).

**C8 · Sobrecarga de techo separada — aproximado, impacto bajo.** La cubierta de mantenimiento es sobrecarga de techo (`Lr` en ACI y ASCE 7), con sus propios factores en las combinaciones. Quedó dentro de `L`. **Falta:** un caso `Lr` del edificio con su carga por piso.

**C9 · Nieve de 0,50 kN/m² — no cargada, impacto bajo.** El modelo generado solo tiene `D` y `L` (`nervi.idealizacion.CASOS`). En las combinaciones gravitatorias la nieve entra con el mismo factor que la sobrecarga de techo y es menor (0,50 contra 0,96 kN/m²), así que no gobierna. **Falta:** un caso `S`.

**C10 · Empuje del terreno sobre los muros de sótano — no cargado, impacto alto.** El caso pide una hipótesis propia con relleno de 18 kN/m³, ángulo de rozamiento interno de 29°, sin agua y con 10 kN/m² de sobrecarga sobre el relleno. No se cargó nada: los muros solo reciben cargas verticales, no hay casos horizontales y un muro es una columna ancha. Para tener una idea del orden: con el coeficiente de empuje activo de Rankine para 29° (≈ 0,35) y 3,4 m de altura, el empuje es de unos 36 kN/m de triángulo más 12 kN/m por la sobrecarga, ≈ 48 kN por metro de muro; en reposo (≈ 0,52) es bastante más. Eso flexiona el muro entre la fundación y la losa y empuja el diafragma del techo del sótano. **Falta:** un caso `H` con su factor en las combinaciones; cargas de superficie sobre muros que varíen con la altura; el cálculo del coeficiente de empuje (activo o en reposo, a elección) desde los datos del suelo; y muros como láminas para que trabajen como placa (#32, #77); después, el diseño de muros de contención (#87, #89).

**C11 · Viento según CIRSOC 102 — no cargado, impacto medio.** No hay casos horizontales ni norma de viento. **Falta:** cargas de viento según norma (#80): caso `W`, presiones por fachada según exposición y altura, fuerzas por piso en el diafragma, y combinaciones con viento.

**C12 · Elementos sin peso — aproximado, impacto bajo.** El validador exige peso específico mayor que cero; se usó 0,001 kN/m³ en las bandas, franjas y vigas ficticias. **Falta:** permitir peso nulo o marcar un elemento como sin peso o no estructural. Deja de hacer falta cuando no haya que inventar elementos (L1, C4).

### 4.4 Análisis

**A1 · Combinaciones — aproximado, impacto alto.** Con solo `D` y `L` se cargaron 1,4D; 1,2D + 1,6L y D + L de servicio (las gravitatorias de ACI 318M-08 §9.2 que se pueden armar con esos dos casos). Faltan todas las que tienen `Lr`, `S`, `H` y `W`. **Falta:** los casos de C8 a C11 y las combinaciones generadas desde la norma de cargas (hoy solo está ASCE 7-16).

**A2 · Rigidez a torsión de las vigas — no cargado, impacto medio.** El caso reduce la rigidez a torsión de las vigas a 0,001 donde apoyan losas macizas (y en barras de menos de 5 cm) y a 0,1 donde apoyan reticulares, una práctica común para no armar a torsión de compatibilidad. En Nervi las vigas trabajan con su rigidez a torsión completa (Saint-Venant de la sección rectangular), lo que lleva momento torsor a las vigas de borde y momento a las columnas de borde. **Falta:** un factor de rigidez a torsión por viga (`factor_torsion`), que llegue al pórtico espacial, y una regla para ponerlo según el tipo de losa.

**A3 · Esfuerzos en la cara de los apoyos — completo.** Los brazos rígidos del modelo generado ya dan los esfuerzos en la cara de columnas y muros.

**A4 · Diafragma y vínculos — completo.** Un diafragma rígido por piso y columnas empotradas en la base. El caso no da datos de suelo.

### 4.5 Diseño y detalle

**D1 · ACI 318M-08 — aproximado, impacto medio.** Nervi implementa ACI 318-19 y registra ACI 318-25; la decisión del proyecto (#20) es usar la edición vigente. Para comparar con la edición 2008 habría que registrarla como otra norma de hormigón (`NormaHormigon` en `nervi-core`). Más razonable: dejar dicho en la memoria qué edición se usó y comparar los resultados con cuidado (factores φ, límites de cuantía y detalles cambiaron entre ediciones).

**D2 · Materiales y recubrimiento — completo.** f'c 24,5 MPa, fy = fyt = 420 MPa, agregado 20 mm, recubrimiento 35 mm. **Mejora:** recubrimiento por tipo de elemento (hoy es uno solo para todo).

**D3 · Barras en pulgadas — aproximado, impacto bajo.** Los diámetros se dan en mm y el estribo solo puede ser 6, 8, 10 o 12 mm. Se usaron 12, 16 y 20 mm para 1/2", 5/8" y 3/4", y estribo de 10 mm para el de 3/8" (9,5 mm). La diferencia de área es de hasta un 11 % en el estribo (79 contra 71 mm²). **Falta:** catálogo de barras con designación ASTM (#3 a #11) además del métrico.

**D4 · Diámetros por tipo de armadura de vigas — no cargado, impacto bajo.** Los criterios solo tienen `diametros_columna`. **Falta:** diámetros permitidos para longitudinal, piel y estribos de vigas.

**D5 · Criterios de detalle de vigas — no cargado, impacto bajo.** Anclaje del montaje, armadura en una capa, simetrías, refuerzos centrados, ganchos, factor de armado a torsión. Nervi da la armadura requerida y las verificaciones, no un despiece. **Falta:** el modelo de armado (#93) con reglas de detalle configurables, y la planilla y los planos (#29).

**D6 · Apagar verificaciones — no cargado, impacto bajo.** El caso desactiva ciertas comprobaciones del programa comercial (compresión superior e inferior, anclajes, armadura en más de una capa). Antes de sumar algo así conviene decidir si Nervi debe permitirlo; si sí, que quede guardado en el diseño y citado en la memoria.

**D7 · Losas y punzonamiento — no cargado, impacto alto.** Armadura base #3 cada 15 cm en la maciza y 1 #4 por nervio en la reticular, refuerzos y punzonamiento en columnas. Nervi no dimensiona losas. **Falta:** diseño de losas macizas (#86) y nervadas (#101) con armadura base y refuerzos, y punzonamiento; necesita esfuerzos de placa (L1).

**D8 · Muros — no cargado, impacto medio.** **Falta:** diseño de muros (#87) y de contención (#89), con el empuje de C10.

**D9 · Columnas desde el agente — no cargado, impacto medio.** El motor dimensiona columnas biaxiales por tramo (C5, tanda 3) desde Python, pero `nervi-mcp` solo expone `disenar_edificio` para vigas. **Falta:** una herramienta MCP para las columnas del edificio.

### 4.6 Flujo de trabajo

**F1 · DWG — no aplica.** La persona exportó los DWG a DXF. Nervi no lee formatos propietarios por regla del proyecto; conviene decirlo en la ayuda de *Importar DXF*.

**F2 · Reconocer la plantilla — aproximado, impacto medio.** La plantilla traía capas de ejes, columnas con su nombre, puntos fijos, muros, huecos y cargas lineales dibujadas. Todo eso se leyó fuera de Nervi. **Falta:** reconocer el DXF de arquitectura (C13, #75, #115) con un mapa de capas a elementos.

**F3 · Edificio desde el agente con la ventana abierta — aproximado, impacto bajo.** El agente no puede pasar el proyecto abierto de barras a edificio (lo hizo la persona) y hubo que aplicar seis propuestas a mano, de a una. **Falta:** que el agente pueda proponer un proyecto nuevo de edificio con la ventana abierta, y revisar y aplicar juntas varias propuestas encadenadas.

**F4 · Mensaje de mecanismo del edificio — aproximado, impacto bajo.** El error dio los números de nudo del modelo generado (75 a 86) y hubo que deducir que eran las vigas de los huecos. **Falta:** que nombre los elementos físicos de esos nudos.

## 5. Qué hace falta para cargar y calcular el caso entero

Ordenado para que cada paso destrabe el siguiente y se pueda volver a cargar el caso por partes. Entre paréntesis, las brechas que cierra y la tarea o issue de la [hoja de ruta](../../hoja-de-ruta.md).

### Paso 1 · Cargas lineales y casos de carga (camino corto, alto valor)

1. **Cargas lineales** en el modelo físico: lista nueva `cargas` en `fisico.json` (subir la versión del módulo, con migración y archivo de referencia en `tests/datos/nrv/`), cada una con caso, elemento o polilínea en planta, valor en kN/m (uniforme o trapezoidal), reparto a vigas, muros o losas en `nervi_core::losas`/`idealizacion`, operación `agregar_carga` en `nervi.ia.operaciones` y edición en la interfaz (etapa *Cargas*). Cierra C4 a C7 y elimina el recurso de los materiales pesados. (#78)
2. **Casos de carga del edificio** además de `D` y `L`: `Lr`, `S`, `H` y `W` como mínimo, con cargas por piso o por elemento, en `idealizacion.CASOS` y el módulo `edificio`, y **combinaciones generadas desde la norma de cargas** con todos ellos. Cierra C8, C9 y A1 (y prepara C10 y C11). (#21, #79)
3. **Peso nulo** o elementos sin peso (C12), por si sigue haciendo falta algún elemento auxiliar.

Con este paso, volver a cargar el caso deja solo las brechas de losas, muros, rampa y diseño.

### Paso 2 · Geometría que falta

4. **Huecos en losas** (polígonos interiores) y reparto de losas no convexas o con huecos. Cierra G8. (#73, #78)
5. **Punto fijo de columnas** (centro, cara o esquina). Cierra G3. (#73)
6. **Elementos hasta una cota cualquiera** o pisos parciales, y **losas y vigas inclinadas**. Cierra G5 y, con el paso 4, G6. (#73)
7. **Unión de vigas a un punto intermedio de un muro** en el modelo generado y **mensaje de mecanismo por elemento físico**. Cierra G4 (en parte) y F4. (#74, #9)
8. **Factor de rigidez a torsión por viga**. Cierra A2. (#74)

### Paso 3 · Losas en dos direcciones

9. **Losas nervadas o reticulares** con su geometría, peso y rigidez, **ábacos** con tamaño automático y **punto de paso**. Cierra L3 a L5. (#101)
10. **Método del pórtico equivalente o directo** (ACI 318-19 cap. 8) como camino intermedio para losas sobre columnas: pórticos por eje con la carga completa en cada dirección, reparto a franjas, y las bandas ya no son ficticias. Cierra L1 y L2 en lo que importa para diseñar este caso. (#86)
11. **Láminas** para losas y muros, mallado y unión con el pórtico espacial: la solución general para L1, L2, G4, G6 y C10. (C12, #32, #77)

### Paso 4 · Acciones horizontales

12. **Empuje de suelo** sobre muros (caso `H`, carga variable con la altura, coeficiente desde los datos del suelo). Cierra C10. (#87, #89)
13. **Viento** según norma, con presiones por fachada y fuerzas en el diafragma. Cierra C11. (C11, #80)
14. Si se quiere usar normas argentinas, **CIRSOC 101 y 102** en el registro de normas; si no, ASCE 7 con su tabla de usos. Cierra C3. (#79, #20)

### Paso 5 · Diseño

15. **Herramienta MCP para columnas** del edificio. Cierra D9. (C5)
16. **Diseño de losas** macizas y nervadas con armadura base y refuerzos, **punzonamiento** y flechas. Cierra D7. (C15, #86, #101, #90)
17. **Diseño de muros** y de contención. Cierra D8. (C15, #87, #89)
18. **Catálogo de barras ASTM** en pulgadas y diámetros por tipo de armadura de vigas. Cierra D3 y D4. (#93)
19. **Modelo de armado** con reglas de detalle configurables; decidir si se permite apagar verificaciones. Cierra D5 y D6. (C10, #93, #29)

### Paso 6 · Flujo

20. **Reconocer la plantilla DXF** (ejes, columnas con nombre y punto fijo, muros, huecos, cargas dibujadas). Cierra F2. (C13, #75, #115)
21. **Proyecto nuevo de edificio** desde el agente con la ventana abierta y **aplicar varias propuestas juntas**. Cierra F3.

Con los pasos 1 y 2 el caso se puede volver a cargar sin ningún elemento ficticio salvo las bandas; con el paso 3 se pueden diseñar las losas; con el 4, completar las combinaciones; con el 5, dimensionar todo menos el despiece.

## 6. El mecanismo: cómo se mantiene al día

El informe es una foto del 14/12/2026. Para que no quede viejo sin que nadie lo note:

- [`brechas.json`](brechas.json) es el catálogo: una entrada por requisito con su área, cómo se cargó, su estado (`completo`, `aproximado`, `no_cargado`, `no_aplica`), el impacto, lo que falta, los issues y una **sonda**.
- Una **sonda** es una pregunta chica al código de hoy, sin calcular nada: si una lista del modelo físico acepta una clave (`losas` acepta `huecos`), si existe un tipo de losa, un caso del edificio, una norma, un criterio de diseño o una herramienta MCP. Las sondas están en [`scripts/informe_brechas.py`](../../../scripts/informe_brechas.py) y solo usan la API pública y los validadores del `.nrv`.
- `python scripts/informe_brechas.py --escribir` arma [`estado.md`](estado.md): un resumen, la tabla de cada área con lo que responde cada sonda (**Hoy**: ✅ ya está, ⬜ falta) y la sección **Para volver a cargar**, que lista las brechas abiertas cuya sonda ya da ✅.
- `tests/test_informe_brechas.py` corre en la CI: valida el catálogo y falla si `estado.md` no es lo que daría el código actual. Así, el día que alguien agregue, por ejemplo, la clave `huecos` a las losas, esa prueba le avisa: regenera `estado.md`, ve la brecha G8 en *Para volver a cargar*, vuelve a cargar ese punto del caso y pasa G8 a `completo` (con una entrada en la bitácora).
- Las sondas usan nombres tentativos (`huecos`, `punto_fijo`, `factor_torsion`, `cargas`…). Si la capacidad llega con otro nombre, la sonda no lo detecta: quien la implemente actualiza la sonda en `brechas.json` en el mismo PR. Las brechas sin sonda (por ejemplo L1, que depende de cómo se resuelvan las losas) se revisan a mano.
- Un caso nuevo se suma con una carpeta en `docs/casos/` con su `informe.md` y su `brechas.json`; el script y la prueba lo toman solos. Ver [`../README.md`](../README.md).

## 7. Anexo: recursos provisorios usados en el modelo

Para quien abra el `.nrv` del caso (no está en el repositorio):

| Elemento | Dónde | Para qué |
|---|---|---|
| Material *Concreto sin peso (bandas/franjas)*, 0,001 kN/m³ | bandas 2 500×300 y 2 500×250 sobre los ejes interiores; franjas de escalera y rampa | llevar la carga de las losas a las columnas sin sumar peso (L1, C6, C7) |
| Material *Concreto viga perim 25x50 +10kN/m fachada*, 105 kN/m³ | vigas perimetrales de techo de planta baja y cubierta | cerramientos (C4) |
| Material *Concreto viga plana perim 30x30 +10kN/m fachada*, 136,1 kN/m³ | vigas perimetrales del techo de sótano | cerramientos (C4) |
| Material *Concreto viga desembarco rampa +82.3kN/m D*, 939,4 kN/m³ | viga del eje 6 entre C20 y C27, techo de sótano | permanente de la rampa (C7) |
| Material *Ficticio*, E = 250 MPa, 0,001 kN/m³, sección 10×10 | vigas a 0,50 m del borde de los huecos de escalera y de la viga del desembarco | cerrar las franjas cargadas (C6, C7) |
| Losas *Franja escalera (10 kN/m L)*, 20 kN/m² de sobrecarga | dentro de los huecos de escalera, dos pisos | sobrecarga de escaleras (C6) |
| Losa *Franja rampa (43.5 kN/m L)*, 87 kN/m² de sobrecarga | junto a la viga del desembarco | sobrecarga de la rampa (C7) |
| Sobrecarga de la cubierta 1,48 en vez de 0,96 kN/m² | piso *Cubierta* | terraza de 3 kN/m (C5) |
| Pilares *Apoyo muro* 30×30 | dentro de los muros de sótano, donde llegan las vigas de los huecos | evitar el mecanismo (G4) |
| Losa equivalente de 107 mm | techo de planta baja y cubierta | peso de la reticular (L3) |
