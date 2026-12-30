# Hoja de ruta de Nervi

_Plan de desarrollo a partir de la Fase 1. Redactado el 2026-11-09, entrada [2026-11-09-10](bitacora/2026-11-09-10-hoja-de-ruta.md)._

Este documento baja a tareas concretas la hoja de ruta por fases de la [especificación técnica](especificacion-tecnica.md) §7. Cada fase es un **hito** (milestone) en GitHub y cada tarea es un **issue** con etiquetas, pensado para que estudiantes, cátedras y grupos de investigación puedan tomar una parte y entregarla completa.

- Qué está hecho hoy: [`ESTADO.md`](ESTADO.md).
- Qué se hizo y por qué: [`bitacora/`](bitacora/).
- Cómo aportar: [`CONTRIBUTING.md`](../CONTRIBUTING.md).

## Visión

_Ampliada el 2026-11-24, entrada [2026-11-24-13](bitacora/2026-11-24-13-vision-y-hoja-de-ruta.md)._

Nervi es un programa libre y colaborativo para que los ingenieros **diseñen, predimensionen y dimensionen estructuras de hormigón armado, acero y mixtas**, y entreguen la documentación de obra completa. El recorrido que guía este plan es el de un proyecto real:

1. El arquitecto entrega su plano en **DXF** (o IFC, si lo tiene). Nervi reconoce ejes, columnas, muros y losas y propone una estructura inicial, y sigue las revisiones del plano sin rehacer el modelo.
2. El ingeniero predimensiona, genera las cargas según la norma (uso, viento y sismo) y calcula el edificio: pórticos, losas y muros, fundaciones con los datos del suelo y elementos especiales (escaleras, tanques, contención).
3. Dimensiona y verifica cada elemento según norma, en hormigón armado, acero (barras y uniones) y mixtas, con verificaciones de servicio (derivas, flechas, vibraciones).
4. Entrega la memoria de cálculo, los cómputos métricos y el presupuesto, las planillas de armaduras y de doblado, los planos de detalle de hormigón (varillas, armados, cortes) y de acero (uniones y soldaduras) en láminas con rótulo en DXF y PDF, y un IFC estructural para coordinar con el arquitecto. Cada documento sabe qué versión del cálculo lo respalda.

El DWG queda fuera del alcance: se trabaja en DXF (decisión del 24/11/2026).

## Punto de partida

_Actualizado el 2026-11-24 (fechas ajustadas a lo hecho)._ La Fase 0 (repositorio, CI, reglas) y casi toda la Fase 1 están en `main`: motor de pórtico plano en Rust con API Python y todos los tipos de carga (trapezoidales, térmicas y momentos en el tramo), diagnóstico de mecanismos, biblioteca `verification/`, formato `.nrv`, memoria de cálculo en PDF e interfaz de escritorio con tema claro y nocturno, panel de estructura, preferencias y configuración del proyecto. Para cerrar la Fase 1 faltan ejemplos transcriptos de libros (#6) y el material didáctico (#10).

Las fases siguientes ya empezaron en paralelo: el pórtico espacial con brazos y diafragma rígido (Fase 2a), masas, análisis modal y espectro de respuesta (Fase 2b, el del plano también en la interfaz) y el diseño de vigas y columnas según ACI 318-19 con su etapa en la interfaz (Fase 3, experimental). En paralelo avanza la integración con agentes de IA: la persona conecta su propia IA, que consulta el proyecto abierto y deja propuestas que ella aplica o descarta, con el panel del asistente ya en la ventana (ver la línea transversal más abajo). El detalle está en [`ESTADO.md`](ESTADO.md).

## Principios que valen para todas las fases

- **Rendimiento (regla prioritaria).** Todo cálculo que recorra barras, nudos, combinaciones o puntos (análisis, diseño, envolventes, diagramas de interacción) va en Rust y se expone a Python con la misma API; Python queda para la interfaz, la memoria PDF, los ejemplos y los prototipos. Cada migración se mide antes y después con el banco de tiempos (`scripts/medir_diseno.py`) y pasa las mismas pruebas. Plan aprobado el 19/11/2026: fases 0 (banco de tiempos), 1 (columnas en Rust) y 2 (flexión de vigas en Rust) hechas: el pórtico de referencia pasó de 132 s a 2,4 s. Cortante y servicio quedaron en Python porque se midió que no pesan (menos de 1 ms por viga). Las fases 3 y 4 no se hacen por ahora: medido en un pórtico de 750 barras, envolventes y acceso a diagramas pesan 0,1 s de 12 s y el diseño ya usa todos los núcleos; el resto del tiempo es la búsqueda de la armadura óptima de columnas, que queda como está (decisión del 19/11/2026). **Exactitud:** ninguna optimización baja tolerancias ni exactitud; toda migración da exactamente los mismos resultados.
- **Interfaz.** Un único sistema de diseño ([`diseno-interfaz.md`](diseno-interfaz.md)), con tema claro por defecto y oscuro de la marca; los cambios de diseño se acuerdan con una muestra visual. Cada tarea U se ubica antes según la [guía de interfaz](interfaz.md) (zona, etapa y patrón). Los íconos de cada fase ya están reservados en el [catálogo de íconos](iconos.md).
- **Documentación al día.** Cada aporte actualiza en el mismo PR el README y sus traducciones, `ESTADO.md`, este plan, el sitio y lo que corresponda ([`CONTRIBUTING.md`](../CONTRIBUTING.md) §Documentación al día).

## Hitos

Cada tarea y cada hito lleva su estado:

| Ícono | Qué significa |
|:-:|---|
| ✅ | Hecho: funciona, está verificado y se puede usar. |
| 🧪 | Hecho, pero **experimental o preliminar**: funciona y tiene pruebas, pero todavía no lo revisó un ingeniero o no está verificado con ejemplos publicados. No usar para proyecto. |
| 🚧 | En desarrollo: ya empezó y falta terminarlo. |
| ⬜ | Pendiente: todavía no empezó (o espera una decisión). |

| Hito | Entregable | Criterio de salida | Depende de | Horizonte tentativo | Estado al 29/12/2026 |
|---|---|---|---|---|---|
| **Fase 1 · Cierre del pórtico plano** | Cargas trapezoidales, momentos y térmicas; biblioteca `verification/`; material didáctico | Todos los tipos de carga de la §3 con casos analíticos (error < 1e-9); casos de libros en `verification/` corriendo en el CI | — | Nov 2026 – ene 2027 | 🚧 Casi completa: faltan ejemplos transcriptos de libros (#6) y el material didáctico (#10) |
| **Fase 2a · Pórtico espacial** | Barra 12×12, contrato v2, brazos rígidos, diafragma rígido | Ejemplos 3D publicados reproducidos; un pórtico 3D plano da lo mismo que el motor 2D | Fase 1 | Motor en nov 2026; verificación e interfaz 3D, 1.er semestre 2027 | 🧪 Hecha y preliminar, solo desde Python. Verificación (#15) en curso: parrilla con torsión y cercha espacial de McGuire, Gallagher y Ziemian reproducidas (diferencias de 0,24 % como máximo, del redondeo del libro) pórtico de un piso y edificio con diafragma contra soluciones a mano exactas, y edificios con diafragma y planta asimétrica de Chopra reproducidos en modos y espectro (0,27 % como máximo); falta la interfaz |
| **Fase 2b · Dinámica y sismo** | Masa, modal, espectro de respuesta, P-Δ | Frecuencias y cargas críticas contra soluciones cerradas; ejemplo espectral publicado reproducido | Fase 2a; norma sísmica (#20, ASCE 7) | Modal y espectro en nov 2026; P-Δ y espectros normativos, 1.er semestre 2027 | 🧪 Masa, modal y espectro hechos (preliminar), también en la interfaz del plano; P-Δ hecho en el motor (#19, preliminar); falta el espectro normativo |
| **Fase 3 · Diseño de hormigón armado** | Combinaciones y envolventes, vigas (flexión y cortante) y columnas según ACI 318 (hoy 318-19, pasar a la edición vigente) | Ejemplos resueltos de libros o manuales reproducidos con < 0.5 %; revisión de un ingeniero estructural | Esfuerzos 2D (ya) o 3D; decisión de norma (#20) | Vigas y columnas en nov 2026; revisión de ingeniero y norma regional, 1.er semestre 2027 | 🧪 Combinaciones, vigas y columnas hechas (experimental), con ACI 318-19 y CIRSOC 201-2005 en la capa de normas (#20), también para el edificio y en la ventana; falta la revisión de un ingeniero |
| **Fase 4 · IFC y documentos** | Importación IFC (analítica e idealizada), exportación de armaduras y de un IFC estructural, memoria PDF | Ida y vuelta IFC con un modelo real abierto en Revit o Tekla | Fase 2a para 3D, Fase 3 para armaduras, Fase 7 para el IFC estructural | Memoria PDF en nov 2026; IFC, 2028 | 🚧 En curso: la memoria PDF ya existe; IFC sin empezar. Los planos DXF pasaron a la Fase 12 |
| **Fase 5 · Interfaz gráfica** | Visor 3D y edición de modelos | Un usuario modela y calcula un edificio de 3 pisos sin escribir código | Fase 2a | Ventana y visor 3D en marcha desde nov 2026; edición gráfica en 2027 | 🚧 En marcha: ventana por etapas, visor 3D, panel del asistente de IA y dibujo con el mouse en la planta del edificio y en el pórtico plano (#31); falta probar el edificio de 3 pisos de punta a punta como criterio de salida |
| **Fase 6 · Láminas** | Elemento de lámina, mallado de losas y muros unido al pórtico, cargas de superficie | Placas de referencia (Timoshenko) dentro de la tolerancia | Fase 2a | 2.º semestre 2027 | ⬜ Sin empezar (objetivo firme desde el 24/11/2026) |
| **Fase 7 · Del plano de arquitectura al modelo** | Modelo físico (pisos, ejes, vigas, columnas, losas, muros), modelo de cálculo generado desde él, reconocimiento del DXF de arquitectura, revisiones del plano | Un edificio de 3 pisos sale de un DXF de arquitectura y da los mismos esfuerzos que armado a mano | Fase 2a, Fase 5 (#31); Fase 6 para losas y muros | Modelo físico, 1.er semestre 2027; reconocimiento del plano, 2.º semestre 2027 | 🚧 En curso: modelo físico (#73), dibujo en planta y modelo de cálculo generado desde el edificio (#74) hechos (preliminar); importar DXF lee líneas por capa, falta reconocer el plano de arquitectura |
| **Fase 8 · Cargas y predimensionado** | Cargas por uso, viento y sismo según norma; predimensionado de losas, vigas, columnas y perfiles | Ejemplos resueltos publicados reproducidos con < 0.5 % | Fase 7; norma regional (#20) | Predimensionado y uso, 1.er semestre 2027; viento y sismo, 2.º semestre 2027 | 🧪 Cargas por uso con destinos (ASCE 7-16 y CIRSOC 101-2005) y predimensionado hechos (#79, #82, experimental); faltan viento y sismo según norma |
| **Fase 9 · Estructuras de acero** | Catálogo de perfiles, barras según AISC 360-22, uniones apernadas y soldadas y placas base | Ejemplos resueltos publicados reproducidos con < 0.5 %; revisión de un ingeniero estructural | Fase 2a, P-Δ (#19), combinaciones (#21) | Barras, 1.er semestre 2027; uniones, 2.º semestre 2027 | 🚧 En curso: barras de perfiles I según AISC 360-22 en el motor (#84, experimental); faltan el catálogo de perfiles, la interfaz, las uniones y las placas base |
| **Fase 10 · Losas, muros, fundaciones y elementos especiales** | Diseño de losas y muros, fundaciones con datos del suelo, escaleras, tanques y contención, derivas y vibraciones | Ejemplos resueltos publicados reproducidos con < 0.5 %; revisión de un ingeniero estructural | Fases 3 y 6 | 2028 | ⬜ Sin empezar |
| **Fase 11 · Estructuras mixtas** | Vigas y columnas mixtas (AISC 360-22 cap. I), losa colaborante | Ejemplos resueltos publicados reproducidos con < 0.5 %; revisión de un ingeniero estructural | Fases 3, 9 y 10 | 2028 | ⬜ Sin empezar |
| **Fase 12 · Documentación de obra** | Modelo de armado, planillas de armaduras y doblado, planos de detalle de hormigón y de taller de acero, láminas con rótulo en DXF y PDF, cómputos y presupuesto, control de versiones de la entrega | Un edificio de prueba sale con planos, planillas y cómputos que un ingeniero da por válidos para obra | Fase 3 (vigas y columnas), Fase 7; Fases 9 y 10 para acero, losas y fundaciones | Armado y planillas de vigas y columnas, 1.er semestre 2027; láminas y planos, 2.º semestre 2027 – 2028 | ⬜ Sin empezar (ya existe el detalle de armaduras de vigas, experimental) |

Los horizontes son **tentativos**: dependen de cuántas personas se sumen y siguen el calendario académico (semestres de marzo a julio y de agosto a diciembre). Se revisan al cerrar cada hito.

No hace falta terminar una fase para empezar la siguiente. El diseño según norma (Fase 3), la memoria de cálculo, la importación IFC analítica y el visor se pueden empezar ya sobre el motor 2D, porque solo consumen esfuerzos y geometría.

```mermaid
flowchart LR
    F1["Fase 1<br/>pórtico plano"] --> F2a["Fase 2a<br/>pórtico espacial"]
    F2a --> F2b["Fase 2b<br/>dinámica y sismo"]
    F1 --> F3["Fase 3<br/>diseño"]
    F2a --> F4["Fase 4<br/>IFC y documentos"]
    F3 --> F4
    F2a --> F5["Fase 5<br/>interfaz"]
    F2a --> F6["Fase 6<br/>láminas"]
    F5 --> F7["Fase 7<br/>plano → modelo"]
    F6 --> F7
    F7 --> F8["Fase 8<br/>cargas y predim."]
    F2b --> F9["Fase 9<br/>acero"]
    F3 --> F10["Fase 10<br/>losas, muros, fundaciones"]
    F6 --> F10
    F9 --> F11["Fase 11<br/>mixtas"]
    F10 --> F11
    F3 --> F12["Fase 12<br/>documentación de obra"]
    F7 --> F12
    F9 --> F12
    F10 --> F12
    N["#20 norma<br/>ACI, AISC, ASCE 7"] --> F2b
    N --> F3
    N --> F8
```

## Versión 0.0.1 · primera versión usable

_Alcance aprobado por el responsable el 22/12/2026, entrada [2026-12-22-10](bitacora/2026-12-22-10-hito-0-0-1.md)._

**Qué es.** La primera versión publicada de Nervi, preliminar y con el diseño marcado como experimental. Es usable cuando una persona dibuja un edificio de hormigón armado de pocos pisos, lo carga, lo calcula, lo dimensiona y se lleva la memoria en PDF, todo desde la ventana y sin escribir código. El motor ya llega a eso (C4, C5 y C6); lo que falta es sobre todo la interfaz y la entrega. No reemplaza a la v0.1.0 (U14), que sigue siendo la primera versión con instaladores firmados.

**Imprescindible para la 0.0.1**

| # | Qué falta | Tarea | Estado |
|---|---|---|---|
| 1 | Memoria del edificio en PDF: geometría, cargas, combinaciones, esfuerzos y dimensionamiento, marcada como experimental, con la etapa *Memoria* activada | U10 (adelantada, sin esperar a C7) | ⬜ Con muestra visual antes |
| 2 | Combinaciones, vínculos con la fundación y articulaciones del edificio editables en la ventana | U5 | ✅ Hecho el 22/12/2026 (entrada [2026-12-22-08](bitacora/2026-12-22-08-vinculos-y-combinaciones-del-edificio.md)) |
| 3 | Resultados del edificio completos: `My` y `Vz` (segundo plano local de cada barra) y *Frente* y *Lateral* de un pórtico | U6 (parte) | ⬜ Con muestra visual antes |
| 4 | Instaladores probados en un Windows real: error E1, barra de título propia y que el `.exe` arranque, calcule y dimensione | U1 | ⬜ |
| 5 | Formato `.nrv`: no se congela con la 0.0.1 sino con la 1.0.0. Hasta entonces cada cambio de un módulo sigue subiendo su versión con su migración y su archivo de referencia ([`formato-nrv.md`](formato-nrv.md) §6.3), así los archivos guardados con la 0.0.1 se siguen abriendo | — | ✅ Decidido el 22/12/2026 |
| 6 | Cierre: cerrar #5 y #9 en GitHub y confirmar el correo de contacto de `SECURITY.md` y `CODE_OF_CONDUCT.md` | C1 (parte) | 🚧 El PR 179 (`δs` en vigas, #177) ya está unido |

**Muy recomendable, pero puede salir sin esto:** cargas puntuales y lineales sobre la losa (U19), P-Δ y estabilidad de piso en la ventana (C6 en la interfaz), reducción de la sobrecarga (#164) y diámetros permitidos por tipo de armadura de vigas (#155).

**Puede esperar a después de la 0.0.1:** sismo normativo y viento según ASCE 7 (C11), acero (C9), láminas y losas sin vigas (C12, #149), armado y planillas (C10), reconocimiento del DXF (C13), cotas (Idea 1), ventana de deformada (Idea 13), firma de los instaladores, ACI 318-25 y CIRSOC. La revisión de un ingeniero (C7) no la bloquea porque el diseño sale como experimental, como ya avisa la ventana.

## Etapas propuestas

Ordenadas por dependencias. Las fechas son una propuesta (24/11/2026) y se revisan al cerrar cada etapa. El orden fino, tarea por tarea, está en el [cronograma de tareas encadenadas](#cronograma-de-tareas-encadenadas) (01/12/2026).

| Etapa | Qué entra | Horizonte |
|---|---|---|
| **1 · Base sólida** | Cerrar la Fase 1 (#6, #10), verificación 3D (#15), P-Δ (#19), norma (#20, decidida: ACI 318, AISC 360 y ASCE 7), revisión de ingeniería de la Fase 3, edición gráfica (#31) | Hasta marzo 2027 |
| **2 · Modelo físico y primeras entregas** | Modelo físico y modelo de cálculo (#73, #74), cargas por uso (#79), predimensionado (#82), perfiles y barras de acero (#83, #84), modelo de armado y planilla de vigas y columnas (#93, #29) | 1.er semestre 2027 |
| **3 · Del plano a la lámina** | Reconocer el DXF y sus revisiones (#75, #76), láminas (#32, #77, #78), viento y sismo (#80, #81), uniones de acero (#85), láminas de entrega (#95), cómputos (#96) | 2.º semestre 2027 |
| **4 · Edificio completo** | Losas, muros, fundaciones y especiales (#86 a #89), servicio (#90), mixtas (#91, #92), planos de taller (#94), control de entregas (#97), IFC (#25 a #27, #98) | 2028 |

## Cronograma de tareas encadenadas

_Aprobado el 2026-12-01, entrada [2026-12-01-02](bitacora/2026-12-01-02-cronograma.md). Baja las etapas de arriba a tareas en orden, en dos líneas: **Motor (C)** e **Interfaz (U)**. Los códigos C y U no tienen relación con las herramientas M1 a M37 de la Idea 5._

**Por qué.** Entre el 24/11 y el 01/12/2026 entraron 31 aportes. Solo 2 tocaron el motor de cálculo (reparto de losas y modelo de cálculo generado) y ninguno tocó el dimensionamiento de hormigón o acero, que no avanza desde el 19/11/2026. La etapa *Dimensionamiento* del edificio todavía no calcula: el diseño de vigas y columnas existe solo para el pórtico plano. El cronograma vuelve a poner al frente las tareas originales de esta hoja de ruta.

**Regla de ritmo.** La línea Motor manda el orden. Por cada aporte de interfaz entra al menos uno de la línea Motor, y ninguna tarea U que dependa de una C empieza antes que esa C. Las ideas de la bitácora de ideas van en paralelo o encajadas según su relevancia y cuánto código piden.

**Camino crítico:** C3 → C4 → C5 → U7 (dimensionamiento real del edificio, meta marzo–abril de 2027), con C7 para que deje de ser experimental.

### Línea Motor (C)

Todo el cálculo va en Rust con la misma API de Python y se mide con el banco de tiempos (`AGENTS.md` §2).

| Código | Tarea | Issues | Depende de | Horizonte |
|---|---|---|---|---|
| C1 | Cerrar la Fase 1: ejemplos de libros, pruebas de propiedades, `mypy`, material didáctico; cerrar #5 y #9 en GitHub | #6, #7, #8, #10 | — | dic 2026 – feb 2027, en paralelo (apto cátedras) |
| C2 | ✅ Norma decidida el 01/12/2026: normas americanas en su edición vigente, ACI 318 para hormigón, AISC 360 para acero y ASCE 7 para cargas, sismo y viento. Capa de normas intercambiable hecha el mismo día ([`normas.md`](normas.md)); siguen el selector en la interfaz y las combinaciones del edificio desde la norma de cargas | #20 | — | dic 2026 |
| C3 | 🚧 Verificación 3D contra ejemplos publicados, con un edificio con diafragma. Hechos (02/12/2026): 6 casos en `verification/espacial/`: dos ejemplos de McGuire, Gallagher y Ziemian (parrilla y cercha), dos de Chopra con diafragma rígido (edificio de dos pisos y sistema de un piso, con modos y espectro) y dos con solución a mano exacta (pórtico de un piso y edificio de tres pisos). Se cierra al aprobarse el PR | #15 | — | dic 2026 – ene 2027 |
| C4 | ✅ Modelo generado completo: apoyos y liberaciones, combinaciones propias del edificio (#21 en 3D), modal del edificio, módulo `.nrv` propio. Hecho el 04/12/2026 en el motor y la API: vínculo con la fundación (empotrado, articulado o elástico) y articulaciones en `fisico.json` 3, combinaciones resueltas en Rust junto con el modelo, análisis modal del edificio y módulo `edificio` 1. Lo muestran U5 y U6 | #74, #21 | C3 | ene 2027 |
| C5 | 🧪 **Dimensionamiento del edificio**: vigas continuas por elemento físico (flexión y cortante) y columnas biaxiales por tramo sobre esfuerzos 3D, con envolventes 3D. Por tandas: 1 envolventes 3D por elemento físico en Rust (hecha el 10/12/2026, entrada 2026-12-10-01); 2a cortante de vigas en Rust (hecha el 10/12/2026, entrada 2026-12-10-02); 2b vigas continuas por elemento físico (hecha el 14/12/2026, entrada 2026-12-14-01); 3 columnas biaxiales por tramo (hecha el 14/12/2026, entrada 2026-12-14-05). Ya se ve en la etapa *Dimensionamiento* (U7, 22/12/2026). Cierre con `δs` de los pisos desplazables en las columnas (22/12/2026, entrada 2026-12-22-05) y en las vigas (#177, entrada 2026-12-22-06). Experimental hasta C7 | #22, #23, #24 | C4 | ene – mar 2027 |
| C6 | 🧪 P-Δ con matriz geométrica y `δs` de columnas. Hecho en el motor y la API de Python del pórtico espacial, con carga crítica e índice de estabilidad por piso (22/12/2026, entrada 2026-12-22-03); `δs` ya entra al dimensionamiento de las columnas y las vigas del edificio (entradas 2026-12-22-05 y 06) | #19 | C3 | feb – mar 2027 |
| C7 | Revisión de ingeniería y ejemplos publicados de vigas y columnas (< 0,5 %) | #21 a #24 | C5, C2 | mar – abr 2027 |
| C8 | 🧪 **Cargas por uso y predimensionado**. Motor y API de Python hechos el 28/12/2026 (entrada 2026-12-28-04): destinos de uso con la tabla de la norma citada y los valores que carga quien proyecta (`fisico` 9), reducción de la sobrecarga por área, alturas mínimas de losas y vigas y columnas por área de influencia, en Rust. La ventana (U11) entró en el mismo aporte el 29/12/2026. Faltan los perfiles de acero (con C9). Experimental hasta C7 | #79, #82 | C2, C4 | mar – may 2027 |
| C9 | Acero: catálogo de perfiles y barras según AISC 360-22 | #83, #84 | C4, C6 | mar – jun 2027 |
| C10 | Modelo de armado, planilla de armaduras y doblado | #93, #29 | C5 (C7 para dejar de ser experimental) | abr – jul 2027 |
| C11 | Sismo normativo (espectro, `R`, escalado) y viento | #81, #80 | C2, C4, C6 | 2.º sem 2027 |
| C12 | Láminas: elemento, mallado y cargas de superficie completas | #32, #77, #78 | C3 | 2.º sem 2027 |
| C13 | Reconocer el DXF de arquitectura y sus revisiones (lectura en Rust) | #75, #76, #115 | — | 2.º sem 2027 |
| C14 | Uniones de acero y conformados en frío | #85, #100 | C9 | 2.º sem 2027 |
| C15 | Losas, muros, fundaciones, especiales y servicio | #86 a #90, #101, #102 | C12, C7 | 2028 |
| C16 | Estructuras mixtas | #91, #92 | C9, C15 | 2028 |
| C17 | Entregables: láminas con rótulo, cómputos, IFC, planos de taller, control de entregas | #94 a #98, #25 a #27 | C10, C9 | 2.º sem 2027 – 2028 |

### Línea Interfaz (U)

La interfaz sigue al motor: cada etapa (*Modelo › Cargas › Cálculo › Dimensionamiento › Memoria*) se llena cuando existe el cálculo que muestra.

| Código | Tarea | Etapa | Depende del motor | Horizonte |
|---|---|---|---|---|
| U1 | Error E1 (ventana recortada al achicarla en Windows; corregido en el código en la entrada 2026-12-01-06, falta confirmarlo en Windows real) y prueba de la barra de título en Windows real | Transversal | — | dic 2026 |
| U2 | ✓ Idea 3: Guardar, Abrir, Deshacer y Rehacer junto al logo (hecha el 02/12/2026) | Transversal | — | dic 2026 |
| U3 | ✓ Idea 2: enganches que ya calcula el motor (perpendicular, sobre, polar, cruce de guías) en una lista desplegable con ícono propio (hecha el 02/12/2026; centro, paralelo y rastreo siguen en M22) | Modelo | — (ya en Rust) | dic 2026 – ene 2027 |
| U4 | ✓ Idea 6, parte hormigón: columna de varios tramos con sección por planta, vínculo en la base, pandeo y recubrimiento, en el modelo físico y el `.nrv` (`fisico` 4) y en la ventana *Columna* de la etapa Modelo (hecha el 08/12/2026, adelantada; quedan anclaje, alinear tramos, empotramiento y rigidez axil, desnivel de apoyo y sección libre) | Modelo | Es la entrada de C5 | ene – feb 2027 |
| U5 | ✅ Combinaciones del edificio editables, con los vínculos con la fundación y las articulaciones. Hecho el 22/12/2026 (entrada 2026-12-22-08): ventana *Combinaciones del edificio* en Cargas; vínculo y extremos en Propiedades, tablas y ventana *Columna*, y herramienta *Articulación* en Modelo | Cargas, Modelo | C4 | feb 2027 |
| U6 | 🚧 *Frente* y *Lateral* de un pórtico del edificio, `My` y `Vz` (hechos el 22/12/2026, entrada 2026-12-22-09: plano local x-y o x-z y desplegable *Pórtico*), modal del edificio, visor con `Modelo3D` (#30) | Cálculo | C4 | feb – mar 2027 |
| U7 | 🧪 **Etapa Dimensionamiento del edificio**: vigas y columnas, cumple o no cumple, armaduras. Hecha en cinco pasos (16 y 22/12/2026, entradas 2026-12-16-03 y 2026-12-22-01): Dimensionar (F6), tabla por elemento, colores de estado en planta, 3D y árbol, Propiedades y ventana *Resolver no cumplimientos*; editor de armado de vigas (Idea 12, entrada 2026-12-22-04); experimental hasta C7 | Dimensionamiento | C5, U4 | mar – abr 2027 |
| U8 | 🚧 Idea 5, *Modelo esencial* (decidido el 03/12/2026: M1 a M5, M14 a M16, M26, M32, M33, M36 y M37; M30 va con U15 y su calco está hecho desde el 08/12/2026), en tandas chicas. Muestra aprobada el 04/12/2026. Hechas: grilla de ejes, vigas y losas automáticas (M14 a M16) en el motor (`nervi.generacion`) y en la ventana; revisión de geometría y fusionar nudos cercanos (M32, M33, `nervi.revision_geometria`); elegir con ventana y cruce, por filtro, y editar, mover y copiar varios a la vez (M1 a M5, `nervi.seleccion`) | Modelo | — | en paralelo, desde dic 2026 |
| U9 | Idea 1: cotas y medición rápida que quedan en el dibujo | Modelo | — | feb – mar 2027 |
| U10 | 🧪 **Activar la etapa *Memoria* con los capítulos del edificio** y cerrar la revisión de formato (#28). Etapa y ocho capítulos hechos el 22/12/2026 (entrada 2026-12-22-07), adelantada, con el dimensionamiento experimental hasta C7; falta la revisión de formato | Memoria | C7, U7 | abr – may 2027 |
| U11 | Cargas por uso y predimensionado en la ventana | Modelo, Cargas | C8 | may 2027 |
| U12 | Idea 6, parte acero: selector de sección por material con perfiles del catálogo | Modelo, Dimensionamiento | C9 | jun 2027 |
| U13 | Armado y planillas en *Dimensionamiento* | Dimensionamiento | C10 | jul 2027 |
| U14 | Versión `v0.1.0`: instaladores probados en equipos reales y firmados (antes sale la 0.0.1, sin firma: ver §Versión 0.0.1) | Transversal | U7 | jul 2027 |
| U15 | 🚧 DXF de arquitectura de fondo con enganche (M30) y reconocimiento de ejes, columnas y muros. Hecho el 08/12/2026: el calco (*Importar DXF* en un edificio, módulo `calco` del `.nrv`, enganche a sus líneas y lista *Calco*), sin esperar a C13 porque no reconoce nada. Falta el reconocimiento: la ventana ya lista *Ejes*, *Columnas*, *Vigas* y *Muros* apagados, y `importar.dxf.importar_edificio` devuelve `fisico` para que C13 lo llene | Modelo | C13 (solo el reconocimiento) | calco: dic 2026; reconocimiento: 2.º sem 2027 |
| U16 | Sismo y viento según norma en la ventana | Cargas | C11 | 2.º sem 2027 |
| U17 | IA: complementos y conexión con la IA de cada uno, con opción local gratuita (etapas 7 y 8 de la línea transversal) | Transversal | — | 2.º sem 2027 |
| U18 | Idea 6, partes madera y mixta | Modelo | C16 (mixta); la madera no está en esta hoja de ruta | 2028 o a decidir |
| U19 | 🚧 Cargas puntuales, repartidas y lineales en losa del edificio, en la etapa Cargas y en la planta que se ve, nivel por nivel (pedido del 03/12/2026, registrado en la [guía de interfaz](interfaz.md) §2). Hecho el 23/12/2026 (entrada 2026-12-23-12): cargas puntuales, lineales y en zonas dibujadas en la planta, en el modelo físico y el `.nrv` (`fisico` 8), repartidas a vigas y muros en Rust y llevadas al modelo generado; faltan las cargas sobre columnas | Cargas | Cargas sobre elementos del modelo físico, en el `.nrv` y en el modelo generado (Rust); con C4 | feb – mar 2027 |

### Ideas de la bitácora de ideas

La bitácora de ideas es la lista de mejoras que propone el responsable del proyecto; cada idea queda descrita en su tarea U.

| Idea | Código que pide | Relevancia | Ubicación |
|---|---|---|---|
| E1 · Ventana recortada en Windows | Poco | Alta: es un error | En paralelo ya (U1) |
| 3 · Botones rápidos en la barra de título | Poco: las acciones ya existen | Media | Hecha (U2) |
| 2 · Más enganches con ícono y desplegable | Poco a medio: cuatro ya están en Rust | Media | Hecha (U3) |
| 6 · Columnas completas, hormigón | Mucho: modelo físico, `.nrv`, ventana nueva | Alta: alimenta el dimensionamiento de columnas | Hecha el 08/12/2026 (U4) |
| 6 · Columnas de acero, madera y mixtas | Mucho | Depende del motor | Detrás de C9 y C16 (U12, U18) |
| 1 · Cotas y medición | Medio | Media | Después de U4, feb – mar (U9) |
| 5 · Modelo robusto, M1 a M37 | Mucho en total | Variable | Por tandas chicas en paralelo, según lo que se elija (U8) |
| 4 · Pantalla de carga | Poco a medio | Baja hasta que el arranque sea lento | Hecha el 03/12/2026, adelantada a pedido del responsable (`gui.pantalla_carga`) |
| 8 · Brújula como cubo de vistas | Medio | Media | Hecha el 03/12/2026 (`gui.brujula`) |
| 11 · Propiedades debajo del árbol | Poco | Media | Hecha el 03/12/2026 (distribución de fábrica 2) |
| E2 · Ctrl+P no exportaba la memoria | Poco | Alta: es un error | Corregido el 03/12/2026 |
| 10 · Separar Edificio y Estructura de barras | Poco a medio: el tipo sale de los módulos del `.nrv`, sin migraciones | Alta: ordena las dos formas de trabajar | Hecha el 08/12/2026; Importar DXF en el edificio reformulado el mismo día como calco (U15, primera parte) |

### Dependencias

```mermaid
flowchart LR
    subgraph Motor
        C2["C2 norma ✅ ACI, AISC, ASCE 7"]
        C3["C3 verificación 3D"] --> C4["C4 modelo generado completo"]
        C4 --> C5["C5 dimensionamiento del edificio"]
        C3 --> C6["C6 P-Δ"]
        C5 --> C7["C7 revisión de ingeniería"]
        C2 --> C7
        C2 --> C8["C8 uso y predimensionado"]
        C4 --> C8
        C4 --> C9["C9 acero"]
        C6 --> C9
        C5 --> C10["C10 armado y planillas"]
        C2 --> C11["C11 sismo y viento"]
        C6 --> C11
        C3 --> C12["C12 láminas"]
        C9 --> C14["C14 uniones y conformados"]
        C12 --> C15["C15 losas, muros, fundaciones"]
        C7 --> C15
        C9 --> C16["C16 mixtas"]
        C15 --> C16
        C13["C13 reconocer DXF"]
    end
    subgraph Interfaz
        U4["U4 columnas de hormigón"] --> U7["U7 etapa Dimensionamiento"]
        U7 --> U10["U10 etapa Memoria"]
        U7 --> U14["U14 v0.1.0"]
    end
    C4 --> U5["U5 combinaciones"]
    C4 --> U6["U6 vistas de cálculo"]
    C5 --> U7
    C7 --> U10
    C8 --> U11["U11 uso y predim."]
    C9 --> U12["U12 secciones de acero"]
    C10 --> U13["U13 armado"]
    C13 --> U15["U15 DXF de fondo"]
    C11 --> U16["U16 sismo y viento"]
```

Las tareas U1, U2, U3, U8, U9 y U17 no dependen del motor y van en paralelo, respetando la regla de ritmo. Se revisa al cerrar cada tarea del camino crítico.

### Decisiones que lo destraban

- ~~Norma (#20)~~: resuelta el 01/12/2026, normas americanas vigentes (ACI 318, AISC 360 y ASCE 7). Como la edición vigente de ACI 318 puede ser posterior a la 318-19 que hoy implementa `nervi.design`, C7 incluye revisar los cambios de edición.
- Herramientas de la Idea 5 que entran (M1 a M37): arman las tandas de U8.
- Si la madera entra en la hoja de ruta (la pide la Idea 6 y hoy no está).

## Tareas por hito

Etiquetas de tamaño: **BPA** = `buen-primer-aporte`, **PA** = `proyecto-academico`, **T** = `tesis-posible`.

### Fase 1 · Cierre del pórtico plano

| Estado | Issue | Tarea | Tamaño | Área |
|:-:|---|---|---|---|
| ✅  [#2](https://github.com/jeronimobareiro/nervi/issues/2) | Cargas trapezoidales y parciales en barras (hecho) | PA | motor |
| ✅  [#3](https://github.com/jeronimobareiro/nervi/issues/3) | Momentos puntuales en el tramo (hecho) | BPA | motor |
| ✅  [#4](https://github.com/jeronimobareiro/nervi/issues/4) | Cargas térmicas (uniforme y gradiente) (hecho) | PA | motor |
| ✅  [#5](https://github.com/jeronimobareiro/nervi/issues/5) | Biblioteca `verification/` ejecutada en el CI (hecho) | PA | verificación |
| 🚧  [#6](https://github.com/jeronimobareiro/nervi/issues/6) | Ejemplos resueltos de libros como casos de verificación (en curso) | BPA | verificación |
| ⬜  [#7](https://github.com/jeronimobareiro/nervi/issues/7) | Pruebas de propiedades (equilibrio en modelos aleatorios) | BPA | verificación |
| ⬜  [#8](https://github.com/jeronimobareiro/nervi/issues/8) | `mypy` en el CI | BPA | — |
| ✅  [#9](https://github.com/jeronimobareiro/nervi/issues/9) | Indicar qué nudo o GDL hace inestable un modelo (hecho) | PA | motor |
| ⬜  [#10](https://github.com/jeronimobareiro/nervi/issues/10) | Cuadernos didácticos de análisis matricial | BPA | documentación |

### Fase 2a · Pórtico espacial

| Estado | Issue | Tarea | Tamaño | Área |
|:-:|---|---|---|---|
| 🧪  [#11](https://github.com/jeronimobareiro/nervi/issues/11) | Barra 3D 12×12 con ejes locales (hecho, preliminar) | T | motor |
| 🧪  [#12](https://github.com/jeronimobareiro/nervi/issues/12) | Contrato de datos v2 y API Python 3D (hecho, preliminar) | PA | motor |
| 🧪  [#13](https://github.com/jeronimobareiro/nervi/issues/13) | Brazos rígidos (hecho, preliminar) | PA | motor |
| 🧪  [#14](https://github.com/jeronimobareiro/nervi/issues/14) | Diafragma rígido por piso (hecho, preliminar) | PA | motor |
| 🚧  [#15](https://github.com/jeronimobareiro/nervi/issues/15) | Verificación 3D contra ejemplos publicados | BPA | verificación |

### Fase 2b · Dinámica y sismo

| Estado | Issue | Tarea | Tamaño | Área |
|:-:|---|---|---|---|
| 🧪  [#16](https://github.com/jeronimobareiro/nervi/issues/16) | Matrices de masa concentrada y consistente (hecho, preliminar) | PA | motor |
| 🧪  [#17](https://github.com/jeronimobareiro/nervi/issues/17) | Análisis modal con participación de masa (hecho, preliminar) | T | motor |
| 🧪  [#18](https://github.com/jeronimobareiro/nervi/issues/18) | Espectro de respuesta (CQC y SRSS) (hecho, preliminar; falta el espectro normativo) | T | motor, normas |
| 🧪  [#19](https://github.com/jeronimobareiro/nervi/issues/19) | P-Δ con matriz geométrica (hecho en el pórtico espacial, preliminar) | T | motor |

### Fase 3 · Diseño de hormigón armado

| Estado | Issue | Tarea | Tamaño | Área |
|:-:|---|---|---|---|
| ✅  [#20](https://github.com/jeronimobareiro/nervi/issues/20) | Decidir las normas de hormigón y sismo para Paraguay (normas americanas vigentes: ACI 318, AISC 360 y ASCE 7, decidido el 01/12/2026) | decisión | normas |
| 🧪  [#21](https://github.com/jeronimobareiro/nervi/issues/21) | Combinaciones de carga y envolventes (hecho, experimental) | PA | normas |
| 🧪  [#22](https://github.com/jeronimobareiro/nervi/issues/22) | Flexión de vigas según ACI 318-19 (hecho, experimental; cálculo en Rust) | PA | normas |
| 🧪  [#23](https://github.com/jeronimobareiro/nervi/issues/23) | Cortante de vigas según ACI 318-19 (hecho, experimental) | PA | normas |
| 🧪  [#24](https://github.com/jeronimobareiro/nervi/issues/24) | Columnas: interacción biaxial y esbeltez (hecho, experimental; cálculo en Rust) | T | normas |
| 🧪  — | Flechas, fisuración y detalle de armaduras de vigas (hecho, experimental; falta llevarlo a la etapa Diseño) | PA | normas |

La norma de referencia es la americana vigente (#20, 01/12/2026). Después siguen, como alternativas, CIRSOC 201, NBR 6118, NCh 430/433 y EN 1992-1-1 (especificación §5). El acero (AISC 360-22) tiene su propia Fase 9. Se abren como issues cuando haya un grupo interesado en cada una.

### Fase 4 · IFC y documentos

| Estado | Issue | Tarea | Tamaño | Área |
|:-:|---|---|---|---|
| ⬜  [#25](https://github.com/jeronimobareiro/nervi/issues/25) | Importar modelos analíticos IFC | PA | ifc |
| ⬜  [#26](https://github.com/jeronimobareiro/nervi/issues/26) | Idealizar el modelo analítico desde elementos físicos | T | ifc |
| ⬜  [#27](https://github.com/jeronimobareiro/nervi/issues/27) | Exportar armaduras (`IfcReinforcingBar`) | PA | ifc |
| 🚧  [#28](https://github.com/jeronimobareiro/nervi/issues/28) | Memoria de cálculo en PDF (en curso: falta la revisión de formato) | PA | documentación |
| ⬜  [#98](https://github.com/jeronimobareiro/nervi/issues/98) | Exportar un IFC estructural para coordinar con el arquitecto | PA | ifc |

### Fase 5 · Interfaz gráfica

Desde noviembre de 2026 la interfaz es una **vía paralela**: `nervi.gui` (PySide6) ya cubre el pórtico plano de la Fase 1 en una sola ventana y crece junto con cada fase del motor, con instaladores preliminares para Windows y Linux. Ya tiene la etapa Diseño, la pestaña Dinámica, el visor 3D opcional, un sistema de diseño propio con tema claro y oscuro ([`diseno-interfaz.md`](diseno-interfaz.md)), la barra lateral de menús, las ventanas de Preferencias y Configuración del proyecto y el panel *Estructura* con el árbol del modelo en secciones plegables. Sus próximos apartados (unidades con conversión, normas, análisis, memoria, empresa y firma, IA y complementos) entran a medida que exista lo que ajustan. Esta fase queda para lo que necesita la Fase 2a: llevar el pórtico espacial a la interfaz y al `.nrv`, y la edición gráfica de modelos. Regla: la interfaz no calcula ni guarda nada por su cuenta, solo usa `nervi` y `nervi.formato`.

| Estado | Issue | Tarea | Tamaño | Área |
|:-:|---|---|---|---|
| 🚧  [#30](https://github.com/jeronimobareiro/nervi/issues/30) | Prototipo de visor 3D (en curso: visor único de frente y 3D con giro tipo plato y brújula desde el 28/11/2026, cubo de vistas desde el 03/12/2026, estilo técnico lineal de la Idea 9 desde el 04/12/2026; falta mostrar `Modelo3D` y el estilo sólido de las barras dimensionadas) | PA | interfaz |
| ⬜  [#31](https://github.com/jeronimobareiro/nervi/issues/31) | Edición gráfica de modelos | T | interfaz |

### Fase 6 · Láminas

| Estado | Issue | Tarea | Tamaño | Área |
|:-:|---|---|---|---|
| ⬜  [#32](https://github.com/jeronimobareiro/nervi/issues/32) | Elemento de lámina para losas y muros | T | motor |
| ⬜  [#77](https://github.com/jeronimobareiro/nervi/issues/77) | Mallado de losas y muros y unión con el pórtico espacial | T | motor |
| 🚧  [#78](https://github.com/jeronimobareiro/nervi/issues/78) | Cargas de superficie en losas y su reparto (cargas por planta y reparto a vigas y muros por áreas tributarias hechos, en Rust y en la interfaz; cargas puntuales, lineales y en zonas sobre la losa hechas el 23/12/2026 con U19; falta el camino con losas malladas) | PA | motor |

### Fase 7 · Del plano de arquitectura al modelo

| Estado | Issue | Tarea | Tamaño | Área |
|:-:|---|---|---|---|
| 🚧  [#73](https://github.com/jeronimobareiro/nervi/issues/73) | Modelo físico: pisos, ejes, vigas, columnas, losas y muros (datos, `.nrv`, API Python y edición con tablas, gestor de plantas y dibujo con el mouse hechos) | T | interfaz |
| 🚧  [#74](https://github.com/jeronimobareiro/nervi/issues/74) | Generar el modelo de cálculo desde el modelo físico (motor, API de Python e interfaz hechos: un solo modelo, cálculo del edificio en 3D y resultados por elemento; apoyos, liberaciones, combinaciones propias y modal del edificio hechos en el motor (C4); su edición en la interfaz hecha (U5, 22/12/2026); faltan los modos en la interfaz (U6) y las losas y muros como láminas) | T | motor |
| ⬜  [#75](https://github.com/jeronimobareiro/nervi/issues/75) | Reconocer ejes, columnas, muros y losas en un DXF de arquitectura | T | planos |
| ⬜  [#76](https://github.com/jeronimobareiro/nervi/issues/76) | Comparar revisiones del plano de arquitectura y actualizar el modelo | PA | planos |

### Fase 8 · Cargas y predimensionado

| Estado | Issue | Tarea | Tamaño | Área |
|:-:|---|---|---|---|
| 🚧  [#79](https://github.com/jeronimobareiro/nervi/issues/79) | Cargas por uso del local según norma | PA | normas |
| ⬜  [#80](https://github.com/jeronimobareiro/nervi/issues/80) | Cargas de viento según norma | PA | normas |
| ⬜  [#81](https://github.com/jeronimobareiro/nervi/issues/81) | Fuerzas sísmicas estáticas y espectro normativo | PA | normas |
| 🚧  [#82](https://github.com/jeronimobareiro/nervi/issues/82) | Predimensionado de losas, vigas, columnas y perfiles | PA | normas |

### Fase 9 · Estructuras de acero

| Estado | Issue | Tarea | Tamaño | Área |
|:-:|---|---|---|---|
| ⬜  [#83](https://github.com/jeronimobareiro/nervi/issues/83) | Catálogo de perfiles de acero | BPA | normas |
| ⬜  [#84](https://github.com/jeronimobareiro/nervi/issues/84) | Verificación de barras de acero según AISC 360-22 | T | normas |
| ⬜  [#85](https://github.com/jeronimobareiro/nervi/issues/85) | Uniones de acero apernadas y soldadas y placas base | T | normas |
| ⬜  [#100](https://github.com/jeronimobareiro/nervi/issues/100) | Perfiles conformados en frío según AISI S100 (después de los laminados) | T | normas |

Los perfiles conformados en frío entran en esta fase después de los laminados (decisión del 25/11/2026, #100).

### Fase 10 · Losas, muros, fundaciones y elementos especiales

Después de las losas macizas entran las nervadas (#101), las pretensadas (#102) y las mixtas con chapa colaborante (steel deck, #92, Fase 11), decisión del 25/11/2026.

| Estado | Issue | Tarea | Tamaño | Área |
|:-:|---|---|---|---|
| ⬜  [#86](https://github.com/jeronimobareiro/nervi/issues/86) | Diseño de losas de hormigón armado (primero macizas) | PA | normas |
| ⬜  [#101](https://github.com/jeronimobareiro/nervi/issues/101) | Losas nervadas de hormigón armado | PA | normas |
| ⬜  [#102](https://github.com/jeronimobareiro/nervi/issues/102) | Losas pretensadas (postesadas y prefabricadas pretensadas) | T | normas |
| ⬜  [#87](https://github.com/jeronimobareiro/nervi/issues/87) | Diseño de muros de hormigón armado | PA | normas |
| ⬜  [#88](https://github.com/jeronimobareiro/nervi/issues/88) | Fundaciones con los datos del estudio de suelos | T | normas |
| ⬜  [#89](https://github.com/jeronimobareiro/nervi/issues/89) | Escaleras, tanques y muros de contención | PA | normas |
| ⬜  [#90](https://github.com/jeronimobareiro/nervi/issues/90) | Derivas de piso, flechas de losas y vibraciones de entrepisos | PA | normas |

### Fase 11 · Estructuras mixtas

| Estado | Issue | Tarea | Tamaño | Área |
|:-:|---|---|---|---|
| ⬜  [#91](https://github.com/jeronimobareiro/nervi/issues/91) | Vigas y columnas mixtas según AISC 360-22 cap. I | T | normas |
| ⬜  [#92](https://github.com/jeronimobareiro/nervi/issues/92) | Losa colaborante con chapa (steel deck) | PA | normas |

### Fase 12 · Documentación de obra

| Estado | Issue | Tarea | Tamaño | Área |
|:-:|---|---|---|---|
| ⬜  [#93](https://github.com/jeronimobareiro/nervi/issues/93) | Modelo de armado: posiciones, ganchos, empalmes y anclajes | PA | normas |
| ⬜  [#29](https://github.com/jeronimobareiro/nervi/issues/29) | Planos DXF de armado y planilla de doblado | PA | planos |
| ⬜  [#94](https://github.com/jeronimobareiro/nervi/issues/94) | Planos de taller de estructuras de acero con detalles de soldadura | T | planos |
| ⬜  [#95](https://github.com/jeronimobareiro/nervi/issues/95) | Láminas de entrega con rótulo en DXF y PDF | PA | planos |
| ⬜  [#96](https://github.com/jeronimobareiro/nervi/issues/96) | Cómputos métricos y presupuesto | PA | documentacion |
| ⬜  [#97](https://github.com/jeronimobareiro/nervi/issues/97) | Control de versiones de la entrega | PA | documentacion |

### Línea transversal · Integración con agentes de IA, API y complementos

Abierta el 24/11/2026, en paralelo a las fases y sin frenarlas. Objetivo: que la persona conecte el agente de IA que ya usa (Claude, ChatGPT, Gemini u otro) para cargar datos e interpretar resultados del programa abierto, y que la comunidad pueda escribir complementos, **sin que ninguno toque el motor**: la IA nunca produce un número de resultado, solo consulta a Nervi y propone cambios que la persona confirma. Etapas, cada una en su propio aporte:

1. ✅ Capa de proyecto sin Qt, `nervi.proyecto` (hecha): la comparten la interfaz, los scripts y las integraciones.
2. ✅ Resultados a precisión completa en JSON, `nervi.resultados` (hecha, [`formato-resultados.md`](formato-resultados.md)).
3. ✅ Deshacer, rehacer y propuestas de cambio con su origen (hecha: `Proyecto.proponer`, `aplicar`, `deshacer`, Ctrl+Z y Ctrl+Y en la interfaz, y módulo `historial` del `.nrv` para auditar los cambios que no hizo la persona).
4. ✅ Servidor MCP `nervi-mcp`, primero de solo lectura (hecha: `nervi.ia`, 10 herramientas de consulta, [`agentes-ia.md`](agentes-ia.md)).
5. ✅ Canal local con la ventana abierta, botón "Conectar con mi IA" y panel del asistente (hecha: canal local, selección, propuestas y panel del asistente sin chat en la barra lateral). La persona conversa en su propia app de IA, que no necesita clave de API.
6. ✅ Importar DXF con vista previa (hecha: `nervi.importar.dxf`, sin IA ni bibliotecas externas, y *Archivo › Importar DXF* con capas, unidad, tolerancia y vista previa; el agente también puede proponerlo con `proponer_dxf`).
6b. ✅ El agente edita, calcula y dimensiona (hecha el 14/12/2026): `editar_edificio` y `editar_barras` arman o cambian el edificio o la estructura de barras con lotes de operaciones, `reemplazar_datos` cambia diseño, combinaciones y dinámica, y `calcular`, `esfuerzos_edificio`, `leer_elemento_edificio`, `modos_edificio` y `disenar_edificio` dan los resultados del motor. Con la ventana abierta todo llega como propuesta; con `nervi-mcp --editar` el agente trabaja directo en su propio proyecto, con deshacer, historial y `.bak` al guardar. Desde el 28/12/2026 también lee reacciones y derivas del edificio, el reparto de las losas, las normas y opciones del proyecto, propone y aplica secciones para lo que no cumple, y publica cuatro recetas (*prompts*) para las tareas de siempre.
7. ⬜ Complementos con *entry points*, permisos y camino a oficial, con su regla de licencia en `GOVERNANCE.md`.
8. 🚧 Conectar la IA de cada uno, con opción local gratuita (reemplaza al chat dentro de Nervi con clave de API, decisión del 14/12/2026: con el MCP la persona usa la app de IA que ya tiene, sin pagar tokens aparte). Hecho el 14/12/2026: ventana *Configurar en mi IA* en el panel del asistente, que registra `nervi-mcp` en Claude Desktop, Claude Code, Gemini CLI, Cursor, VS Code o LM Studio (modelos locales y gratuitos, sin que los datos salgan de la computadora), o copia la configuración para otra app MCP. Falta sumar otros clientes locales a medida que acepten servidores MCP.

## Colaboración con universidades

### Qué etiqueta mirar según el perfil

| Perfil | Etiqueta | Ejemplos |
|---|---|---|
| Estudiante de grado, primer aporte | `buen-primer-aporte` | Un caso de verificación de un libro, un momento puntual en el tramo |
| Trabajo práctico, final de materia o práctica profesional supervisada | `proyecto-academico` | Cargas térmicas, combinaciones, memoria PDF, visor |
| Tesis de grado o posgrado | `tesis-posible` | Barra 3D, análisis modal, columnas por fibras, láminas |
| Docente o ingeniero con experiencia en una norma | `revision-ingenieria` | Revisar y aprobar un módulo de diseño |

Las etiquetas de área (`motor`, `normas`, `ifc`, `interfaz`, `planos`, `verificacion`, `documentacion`) ayudan a cada cátedra a encontrar lo suyo: Análisis Estructural y Métodos Numéricos en `motor` y `verificacion`, Hormigón Armado en `normas`, Estructuras Metálicas también en `normas`, Dibujo y Representación Gráfica en `planos`, BIM e Informática en `ifc` e `interfaz`.

### Cómo se toma una tarea

1. Comentá en el issue quién sos, desde qué institución y en qué plazo pensás entregarlo. Un mantenedor te lo asigna para que nadie duplique el trabajo.
2. Si es un trabajo académico, indicá quién lo dirige o evalúa. El docente puede actuar como revisor técnico (ver [`GOVERNANCE.md`](../GOVERNANCE.md)).
3. Antes de un cambio grande, proponé el diseño en el issue. Para tesis conviene abrir además un issue de seguimiento con hitos intermedios.
4. Trabajá en PR chicos que lleguen con su prueba de verificación, su fuente citada y su entrada en la bitácora. Se puede abrir el PR como borrador y pedir ayuda.
5. Un issue asignado sin actividad durante 60 días vuelve a quedar libre, salvo que se acuerde otro plazo.

### Reglas que importan en trabajos académicos

- Los aportes se firman con el certificado de origen (DCO). Confirmá que el reglamento de tu universidad te permite publicar el código bajo GPL-3.0-or-later; el derecho de autor sigue siendo tuyo.
- Se citan las normas por artículo; no se transcriben textos ni tablas. Los datos numéricos de un ejemplo resuelto se pueden usar citando la fuente.
- Un módulo de diseño queda marcado como experimental hasta que lo apruebe un revisor técnico.
- Si la institución quiere un acuerdo formal (convenio, uso en clase), ver [`GOVERNANCE.md`](../GOVERNANCE.md) §Instituciones.

## Cómo se mantiene este plan

- Los hitos y etiquetas se definen en [`.github/hoja-de-ruta.json`](../.github/hoja-de-ruta.json). El flujo **Organizar hoja de ruta** (`.github/workflows/hoja-de-ruta.yml`) los crea o actualiza en GitHub y asigna cada issue a su hito según su etiqueta `fase-*`. Corre cuando cambia ese archivo en `main`, cuando se abre o se etiqueta un issue con una etiqueta `fase-*`, y también se puede lanzar a mano desde la pestaña Actions.
- Para sumar una tarea, abrí un issue con su etiqueta `fase-*`, una de tamaño y una de área, y agregala a la tabla de su hito en este documento.
- Al cerrar un hito, se actualiza esta tabla, [`ESTADO.md`](ESTADO.md) y la §7 de la especificación si cambió el alcance. Cambiar el orden de las fases es una decisión de alto impacto (ver `GOVERNANCE.md`).

## Decisiones abiertas

- **Herramientas de la etapa Modelo** (Idea 5, M1 a M37) y si la **madera** entra en la hoja de ruta (Idea 6): ver el [cronograma](#cronograma-de-tareas-encadenadas).

- **Biblioteca de autovalores** para el análisis modal: propia sobre `faer` o un binding con licencia compatible (se decide en [#17](https://github.com/jeronimobareiro/nervi/issues/17)).
- **Formulación de láminas**: MITC4 o DKT (se decide en [#32](https://github.com/jeronimobareiro/nervi/issues/32)).
