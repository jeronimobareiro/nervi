# Estado de las brechas · Hotel de sótano, planta baja y planta alta con losas sin vigas (examen práctico, ACI 318)

<!-- Archivo generado por scripts/informe_brechas.py desde brechas.json: no editar a mano. -->

Informe completo: [informe.md](informe.md). Modelado el 2026-12-14 con Nervi main en d3d6ca3 (PR #139).

La columna **Hoy** es lo que responde el código actual a la sonda de cada brecha: ✅ quiere decir que Nervi ya tiene esa capacidad y que conviene volver a cargar ese punto del caso sin el recurso provisorio.

## Resumen

| Estado en el caso | Cantidad |
|---|---|
| Completo | 8 |
| Aproximado | 19 |
| No cargado | 14 |
| No aplica | 1 |

## Para volver a cargar

Ninguna: todas las sondas de brechas abiertas siguen en ⬜.

## Geometría y elementos

| Id | Requisito | Estado | Impacto | Sonda | Hoy | Issues |
|---|---|---|---|---|---|---|
| G1 | Ejes y grilla de 7 × 4 ejes (luces de 6,50 y 7,20 m en X; 5,15 y 6,20 m en Y). | Completo | bajo | — | — (a mano) | [#73](https://github.com/jeronimobareiro/nervi/issues/73) |
| G2 | Niveles: fundación −3,40 m, techo de sótano ±0,00, techo de planta baja +3,15 y cubierta +6,30 (deducidos del corte del DXF de planos). | Completo | bajo | — | — (a mano) | [#73](https://github.com/jeronimobareiro/nervi/issues/73), [#75](https://github.com/jeronimobareiro/nervi/issues/75) |
| G3 | Tres tipos de columna (50×30, 50×35 y 30×60) con punto fijo distinto según su posición: eje en las interiores, centro de la cara exterior en las de borde y esquina en las de esquina. | Aproximado | bajo | `columnas` acepta `punto_fijo` | ⬜ falta | [#73](https://github.com/jeronimobareiro/nervi/issues/73) |
| G4 | Muros de sótano de 30 cm en los dos lados cortos, desde la fundación hasta el techo del sótano. | Aproximado | medio | — | — (a mano) | [#32](https://github.com/jeronimobareiro/nervi/issues/32), [#74](https://github.com/jeronimobareiro/nervi/issues/74), [#77](https://github.com/jeronimobareiro/nervi/issues/77) |
| G5 | Muro bajo de 30 cm en el arranque de la rampa, entre la fundación y el borde inferior de la rampa (unos 2,9 m bajo el techo del sótano), sin empuje. | No cargado | bajo | `muros` acepta `cota_hasta` | ⬜ falta | [#73](https://github.com/jeronimobareiro/nervi/issues/73) |
| G6 | Rampa de garaje: losa maciza inclinada de 30 cm que sube unos 2,9 m en unos 21,8 m, apoyada en el muro de arranque y en una viga plana de 30 cm en el desembarco, con bordes laterales libres (vigas de ancho nulo). | No cargado | medio | `losas` acepta `cotas` | ⬜ falta | [#32](https://github.com/jeronimobareiro/nervi/issues/32), [#73](https://github.com/jeronimobareiro/nervi/issues/73), [#77](https://github.com/jeronimobareiro/nervi/issues/77) |
| G7 | Vigas descolgadas de 25×50 en el perímetro del techo de planta baja y de la cubierta; vigas planas de 30 cm en el perímetro del techo del sótano (donde no hay muro) y en los bordes de los huecos. | Completo | bajo | — | — (a mano) | [#73](https://github.com/jeronimobareiro/nervi/issues/73) |
| G8 | Huecos de escalera y ascensor en los dos extremos (techo de sótano y techo de planta baja) y hueco de la rampa en el techo del sótano. | Aproximado | medio | `losas` acepta `huecos` | ⬜ falta | [#73](https://github.com/jeronimobareiro/nervi/issues/73), [#78](https://github.com/jeronimobareiro/nervi/issues/78) |

## Losas

| Id | Requisito | Estado | Impacto | Sonda | Hoy | Issues |
|---|---|---|---|---|---|---|
| L1 | Losas bidireccionales apoyadas directamente sobre columnas, sin vigas en los ejes interiores (losa plana). | Aproximado | alto | — | — (a mano) | [#32](https://github.com/jeronimobareiro/nervi/issues/32), [#77](https://github.com/jeronimobareiro/nervi/issues/77), [#86](https://github.com/jeronimobareiro/nervi/issues/86) |
| L2 | Techo de sótano: losa maciza de 30 cm. | Aproximado | alto | — | — (a mano) | [#32](https://github.com/jeronimobareiro/nervi/issues/32), [#86](https://github.com/jeronimobareiro/nervi/issues/86) |
| L3 | Techo de planta baja y cubierta: losa reticular con casetones recuperables, canto 20 + 5 cm, intereje de 72 cm, nervio de 10 cm en la base que crece hasta 12 cm arriba, sin medios casetones. | Aproximado | alto | tipo de losa `nervada` o `reticular` | ⬜ falta | [#101](https://github.com/jeronimobareiro/nervi/issues/101) |
| L4 | Ábacos (zonas macizas alrededor de las columnas) generados automáticamente, de lado no menor a 0,16 veces la luz. | No cargado | medio | `losas` acepta `abacos` | ⬜ falta | [#86](https://github.com/jeronimobareiro/nervi/issues/86), [#101](https://github.com/jeronimobareiro/nervi/issues/101) |
| L5 | Los nervios de las dos direcciones pasan por un punto de paso dado en la plantilla. | No cargado | bajo | `losas` acepta `punto_paso` | ⬜ falta | [#101](https://github.com/jeronimobareiro/nervi/issues/101) |

## Cargas y casos

| Id | Requisito | Estado | Impacto | Sonda | Hoy | Issues |
|---|---|---|---|---|---|---|
| C1 | Peso propio calculado por el programa según los elementos. | Completo | bajo | — | — (a mano) | [#78](https://github.com/jeronimobareiro/nervi/issues/78) |
| C2 | Carga permanente de 1,80 kN/m² en todas las plantas (pisos, cielorrasos, instalaciones y tabiques), nula en la rampa. | Completo | bajo | — | — (a mano) | [#78](https://github.com/jeronimobareiro/nervi/issues/78) |
| C3 | Sobrecarga de uso según CIRSOC 101 para hotel: salones de reunión en planta baja, habitaciones privadas en planta alta y cubierta inaccesible (solo mantenimiento). | Aproximado | medio | norma de cargas `CIRSOC 101` | ⬜ falta | [#79](https://github.com/jeronimobareiro/nervi/issues/79) |
| C4 | Carga lineal permanente de 10 kN/m por cerramientos en todo el perímetro, sobre los ejes de las columnas. | Aproximado | medio | lista `cargas` en el modelo físico | ⬜ falta | [#78](https://github.com/jeronimobareiro/nervi/issues/78) |
| C5 | Carga lineal de 3 kN/m en el perímetro de la cubierta, como sobrecarga. | Aproximado | bajo | lista `cargas` en el modelo físico | ⬜ falta | [#78](https://github.com/jeronimobareiro/nervi/issues/78) |
| C6 | Escalera y ascensor como hueco con 10 kN/m de sobrecarga en el lado de arranque y desembarco de la escalera. | Aproximado | bajo | lista `cargas` en el modelo físico | ⬜ falta | [#78](https://github.com/jeronimobareiro/nervi/issues/78) |
| C7 | Rampa con uso de garaje: 4 kN/m² de sobrecarga y peso propio de la losa de 30 cm. | Aproximado | medio | lista `cargas` en el modelo físico | ⬜ falta | [#73](https://github.com/jeronimobareiro/nervi/issues/73), [#78](https://github.com/jeronimobareiro/nervi/issues/78) |
| C8 | Cubierta de mantenimiento como sobrecarga de techo, separada de la sobrecarga de uso. | Aproximado | bajo | caso `Lr` del edificio | ⬜ falta | [#21](https://github.com/jeronimobareiro/nervi/issues/21), [#79](https://github.com/jeronimobareiro/nervi/issues/79) |
| C9 | Hipótesis adicional de nieve: 0,50 kN/m² en la cubierta. | No cargado | bajo | caso `S` del edificio | ⬜ falta | [#21](https://github.com/jeronimobareiro/nervi/issues/21), [#79](https://github.com/jeronimobareiro/nervi/issues/79) |
| C10 | Empuje del terreno en una hipótesis propia sobre los muros de sótano: relleno de 18 kN/m³ con ángulo de rozamiento interno de 29°, sin agua y con 10 kN/m² de sobrecarga sobre el relleno. | No cargado | alto | caso `H` del edificio | ⬜ falta | [#32](https://github.com/jeronimobareiro/nervi/issues/32), [#77](https://github.com/jeronimobareiro/nervi/issues/77), [#87](https://github.com/jeronimobareiro/nervi/issues/87), [#89](https://github.com/jeronimobareiro/nervi/issues/89) |
| C11 | Viento según CIRSOC 102 (zona llana de Buenos Aires, rodeado de edificios altos). | No cargado | medio | caso `W` del edificio | ⬜ falta | [#80](https://github.com/jeronimobareiro/nervi/issues/80) |
| C12 | Elementos ficticios sin peso (bandas, franjas y vigas auxiliares que hizo falta agregar). | Aproximado | bajo | material con peso nulo | ⬜ falta | [#73](https://github.com/jeronimobareiro/nervi/issues/73) |

## Análisis

| Id | Requisito | Estado | Impacto | Sonda | Hoy | Issues |
|---|---|---|---|---|---|---|
| A1 | Combinaciones de ACI 318M-08 con todas las hipótesis (D, L, Lr, S, H y W). | Aproximado | alto | caso `W` del edificio | ⬜ falta | [#21](https://github.com/jeronimobareiro/nervi/issues/21), [#79](https://github.com/jeronimobareiro/nervi/issues/79), [#80](https://github.com/jeronimobareiro/nervi/issues/80) |
| A2 | Rigidez a torsión de las vigas reducida: 0,001 en vigas donde apoyan losas macizas o en barras de menos de 5 cm, y 0,1 en vigas donde apoyan reticulares. | No cargado | medio | `vigas` acepta `factor_torsion` | ⬜ falta | [#74](https://github.com/jeronimobareiro/nervi/issues/74) |
| A3 | Esfuerzos de diseño de las vigas en la luz libre (cara de los apoyos). | Completo | bajo | — | — (a mano) | [#13](https://github.com/jeronimobareiro/nervi/issues/13), [#74](https://github.com/jeronimobareiro/nervi/issues/74) |
| A4 | Diafragma rígido por piso y empotramiento en la fundación. | Completo | bajo | — | — (a mano) | [#14](https://github.com/jeronimobareiro/nervi/issues/14), [#74](https://github.com/jeronimobareiro/nervi/issues/74) |

## Diseño y detalle

| Id | Requisito | Estado | Impacto | Sonda | Hoy | Issues |
|---|---|---|---|---|---|---|
| D1 | Dimensionado según ACI 318M-08. | Aproximado | medio | norma de hormigon `ACI 318-08` | ⬜ falta | [#20](https://github.com/jeronimobareiro/nervi/issues/20) |
| D2 | Hormigón de 250 kg/cm² con agregado de 20 mm, acero Grade 60, ambiente seco y protegido, recubrimiento de 35 mm en losas. | Completo | bajo | — | — (a mano) | [#21](https://github.com/jeronimobareiro/nervi/issues/21) |
| D3 | Barras en pulgadas: longitudinales de 1/2", 5/8" y 3/4" en columnas, estribos de 3/8", todas las barras longitudinales de una columna iguales. | Aproximado | bajo | estribo de 9.5 mm | ⬜ falta | [#24](https://github.com/jeronimobareiro/nervi/issues/24), [#93](https://github.com/jeronimobareiro/nervi/issues/93) |
| D4 | Tablas de armado de vigas editadas: sin barras de 3/8" ni 7/8" en las longitudinales, piel solo de 3/8" y 1/2", estribos solo de 3/8". | No cargado | bajo | criterio de diseño `diametros_viga` | ⬜ falta | [#22](https://github.com/jeronimobareiro/nervi/issues/22), [#93](https://github.com/jeronimobareiro/nervi/issues/93) |
| D5 | Criterios de detalle de vigas: montaje anclado en pata en extremos y hasta la cara en nudos intermedios, armadura en una capa cuando se pueda, negativos simétricos en vigas de un tramo, estribos simétricos y de un solo diámetro, positivos centrados en el vano y sin ganchos innecesarios; K de torsión de armado 0,50. | No cargado | bajo | — | — (a mano) | [#29](https://github.com/jeronimobareiro/nervi/issues/29), [#93](https://github.com/jeronimobareiro/nervi/issues/93) |
| D6 | Desactivar ciertas comprobaciones del programa (compresión superior e inferior, anclajes y armadura en más de una capa). | No cargado | bajo | criterio de diseño `verificaciones_apagadas` | ⬜ falta | [#22](https://github.com/jeronimobareiro/nervi/issues/22), [#93](https://github.com/jeronimobareiro/nervi/issues/93) |
| D7 | Losas: armadura base #3 cada 15 cm arriba y abajo en las macizas y 1 #4 por nervio en las reticulares; punzonamiento en columnas. | No cargado | alto | — | — (a mano) | [#86](https://github.com/jeronimobareiro/nervi/issues/86), [#101](https://github.com/jeronimobareiro/nervi/issues/101) |
| D8 | Dimensionado de los muros de sótano y de la rampa. | No cargado | medio | — | — (a mano) | [#87](https://github.com/jeronimobareiro/nervi/issues/87), [#89](https://github.com/jeronimobareiro/nervi/issues/89) |
| D9 | Dimensionado de columnas desde el agente de IA. | No cargado | medio | herramienta MCP `disenar_columnas_edificio` | ⬜ falta | [#24](https://github.com/jeronimobareiro/nervi/issues/24) |

## Flujo de trabajo (importar, agente de IA, interfaz)

| Id | Requisito | Estado | Impacto | Sonda | Hoy | Issues |
|---|---|---|---|---|---|---|
| F1 | Planos y plantilla entregados en DWG. | No aplica | bajo | — | — (a mano) | — |
| F2 | Reconocer en el DXF de la plantilla los ejes, las columnas (con su nombre y su punto fijo), los muros, los huecos y las cargas lineales dibujadas. | Aproximado | medio | — | — (a mano) | [#75](https://github.com/jeronimobareiro/nervi/issues/75), [#115](https://github.com/jeronimobareiro/nervi/issues/115) |
| F3 | Armar el edificio entero desde el agente de IA con la ventana abierta. | Aproximado | bajo | — | — (a mano) | — |
| F4 | Saber qué elemento físico causa un mecanismo. | Aproximado | bajo | — | — (a mano) | [#9](https://github.com/jeronimobareiro/nervi/issues/9), [#74](https://github.com/jeronimobareiro/nervi/issues/74) |
