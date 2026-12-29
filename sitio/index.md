---
hide:
  - navigation
  - toc
---

# Nervi { .nv-oculto }

<div class="nv-portada" markdown>

<div class="nv-patron" aria-hidden="true"></div>

<div class="nv-rotulo" markdown>

<p class="nv-sobretitulo">Análisis y diseño estructural</p>

<img class="nv-logo nv-claro" src="marca/nervi-logotipo-claro.svg" alt="Nervi">
<img class="nv-logo nv-oscuro" src="marca/nervi-logotipo-oscuro.svg" alt="Nervi">

<p class="nv-lema">Software libre para calcular estructuras.</p>

Nervi modela edificios y estructuras de barras, los calcula en 3D por el método de los elementos finitos y dimensiona el hormigón armado, con la memoria de cálculo en PDF. Es gratuito, de código abierto y cada resultado se compara con una solución conocida.

[Descargar](descargar.md){ .md-button .md-button--primary }
[Primeros pasos](primeros-pasos.md){ .md-button }

[¿Por qué se llama Nervi?](por-que-nervi.md){ .nv-porque }

</div>

</div>

<section class="nv-visor" aria-roledescription="carousel" aria-label="Recorrido por las vistas de Nervi">
<div class="nv-visor-etapas">
<button type="button" data-etapa="Modelo" aria-pressed="true">Modelo</button><span class="nv-paso" aria-hidden="true">›</span>
<button type="button" data-etapa="Cargas" aria-pressed="false">Cargas</button><span class="nv-paso" aria-hidden="true">›</span>
<button type="button" data-etapa="Cálculo" aria-pressed="false">Cálculo</button><span class="nv-paso" aria-hidden="true">›</span>
<button type="button" data-etapa="Dimensionamiento" aria-pressed="false">Dimensionamiento</button><span class="nv-paso" aria-hidden="true">›</span>
<button type="button" data-etapa="Memoria" aria-pressed="false">Memoria</button>
</div>
<div class="nv-visor-pista" tabindex="0">
<figure class="nv-visor-lamina" data-etapa="Modelo" aria-roledescription="slide" aria-label="Vista 1 / 10">
<img class="nv-claro" src="img/visor/modelo-claro.webp" alt="Planta del edificio" width="1440" height="900" loading="eager">
<img class="nv-oscuro" src="img/visor/modelo-oscuro.webp" alt="Planta del edificio" width="1440" height="900" loading="eager">
<figcaption><span class="nv-visor-etapa">Modelo</span><strong>Planta del edificio</strong>Pisos, ejes, columnas, vigas, losas y muros se dibujan con el mouse en cada planta, con enganche a ejes, extremos y grilla, o se cargan en tablas.</figcaption>
</figure>
<figure class="nv-visor-lamina" data-etapa="Modelo" aria-roledescription="slide" aria-label="Vista 2 / 10">
<img class="nv-claro" src="img/visor/modelo3d-claro.webp" alt="El edificio en 3D" width="1440" height="900" loading="lazy">
<img class="nv-oscuro" src="img/visor/modelo3d-oscuro.webp" alt="El edificio en 3D" width="1440" height="900" loading="lazy">
<figcaption><span class="nv-visor-etapa">Modelo</span><strong>El edificio en 3D</strong>El mismo modelo en el visor 3D, que gira alrededor del punto que se mira, con el cubo de vistas para ir a cada cara, arista o esquina.</figcaption>
</figure>
<figure class="nv-visor-lamina" data-etapa="Modelo" aria-roledescription="slide" aria-label="Vista 3 / 10">
<img class="nv-claro" src="img/visor/columna-claro.webp" alt="Columna de varios tramos" width="1440" height="900" loading="lazy">
<img class="nv-oscuro" src="img/visor/columna-oscuro.webp" alt="Columna de varios tramos" width="1440" height="900" loading="lazy">
<figcaption><span class="nv-visor-etapa">Modelo</span><strong>Columna de varios tramos</strong>Una columna de cualquier piso a cualquier otro, con una sección por tramo, su vínculo con la fundación, los coeficientes de pandeo y el recubrimiento.</figcaption>
</figure>
<figure class="nv-visor-lamina" data-etapa="Cargas" aria-roledescription="slide" aria-label="Vista 4 / 10">
<img class="nv-claro" src="img/visor/cargas-claro.webp" alt="Reparto de las losas" width="1440" height="900" loading="lazy">
<img class="nv-oscuro" src="img/visor/cargas-oscuro.webp" alt="Reparto de las losas" width="1440" height="900" loading="lazy">
<figcaption><span class="nv-visor-etapa">Cargas</span><strong>Reparto de las losas</strong>Las cargas de cada planta pasan de las losas a las vigas y muros por áreas tributarias, y se ve lo que recibe cada viga.</figcaption>
</figure>
<figure class="nv-visor-lamina" data-etapa="Cálculo" aria-roledescription="slide" aria-label="Vista 5 / 10">
<img class="nv-claro" src="img/visor/calculo3d-claro.webp" alt="Momentos del edificio" width="1440" height="900" loading="lazy">
<img class="nv-oscuro" src="img/visor/calculo3d-oscuro.webp" alt="Momentos del edificio" width="1440" height="900" loading="lazy">
<figcaption><span class="nv-visor-etapa">Cálculo</span><strong>Momentos del edificio</strong>Calcular genera el modelo de cálculo, resuelve el edificio en 3D con sus combinaciones y devuelve los esfuerzos a cada viga, columna y muro.</figcaption>
</figure>
<figure class="nv-visor-lamina" data-etapa="Cálculo" aria-roledescription="slide" aria-label="Vista 6 / 10">
<img class="nv-claro" src="img/visor/deformada3d-claro.webp" alt="Deformada" width="1440" height="900" loading="lazy">
<img class="nv-oscuro" src="img/visor/deformada3d-oscuro.webp" alt="Deformada" width="1440" height="900" loading="lazy">
<figcaption><span class="nv-visor-etapa">Cálculo</span><strong>Deformada</strong>La deformada del edificio con un diafragma rígido por piso, dibujada sobre la estructura sin deformar.</figcaption>
</figure>
<figure class="nv-visor-lamina" data-etapa="Cálculo" aria-roledescription="slide" aria-label="Vista 7 / 10">
<img class="nv-claro" src="img/visor/portico-claro.webp" alt="Pórtico plano" width="1440" height="900" loading="lazy">
<img class="nv-oscuro" src="img/visor/portico-oscuro.webp" alt="Pórtico plano" width="1440" height="900" loading="lazy">
<figcaption><span class="nv-visor-etapa">Cálculo</span><strong>Pórtico plano</strong>Diagramas de axil, cortante y momento con sus valores, reacciones y lectura de esfuerzos con el cursor.</figcaption>
</figure>
<figure class="nv-visor-lamina" data-etapa="Cálculo" aria-roledescription="slide" aria-label="Vista 8 / 10">
<img class="nv-claro" src="img/visor/dinamica-claro.webp" alt="Análisis dinámico" width="1440" height="900" loading="lazy">
<img class="nv-oscuro" src="img/visor/dinamica-oscuro.webp" alt="Análisis dinámico" width="1440" height="900" loading="lazy">
<figcaption><span class="nv-visor-etapa">Cálculo</span><strong>Análisis dinámico</strong>Modos de vibración, masa participante y espectro de respuesta con CQC o SRSS (preliminar).</figcaption>
</figure>
<figure class="nv-visor-lamina" data-etapa="Dimensionamiento" aria-roledescription="slide" aria-label="Vista 9 / 10">
<img class="nv-claro" src="img/visor/dimensionamiento-claro.webp" alt="Hormigón armado" width="1440" height="900" loading="lazy">
<img class="nv-oscuro" src="img/visor/dimensionamiento-oscuro.webp" alt="Hormigón armado" width="1440" height="900" loading="lazy">
<figcaption><span class="nv-visor-etapa">Dimensionamiento</span><strong>Hormigón armado</strong>Vigas y columnas según ACI 318-19 y CIRSOC 201-2005 (experimental): armaduras, estribos y cada verificación con su artículo.</figcaption>
</figure>
<figure class="nv-visor-lamina" data-etapa="Memoria" aria-roledescription="slide" aria-label="Vista 10 / 10">
<img class="nv-claro" src="img/visor/memoria-claro.webp" alt="Memoria de cálculo" width="1440" height="900" loading="lazy">
<img class="nv-oscuro" src="img/visor/memoria-oscuro.webp" alt="Memoria de cálculo" width="1440" height="900" loading="lazy">
<figcaption><span class="nv-visor-etapa">Memoria</span><strong>Memoria de cálculo</strong>La memoria en PDF con geometría, cargas, combinaciones, diagramas, diseño y análisis dinámico.</figcaption>
</figure>
</div>
<div class="nv-visor-controles"><button type="button" class="nv-visor-anterior" aria-label="Vista anterior" title="Vista anterior"><svg viewBox="0 0 24 24" aria-hidden="true"><path d="M15 6l-6 6 6 6" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="square"/></svg></button><span class="nv-visor-contador" aria-live="polite" data-plantilla="{n} de {total}"></span><button type="button" class="nv-visor-siguiente" aria-label="Vista siguiente" title="Vista siguiente"><svg viewBox="0 0 24 24" aria-hidden="true"><path d="M9 6l6 6-6 6" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="square"/></svg></button></div>
</section>

!!! warning "Versión preliminar, no apta para proyecto"
    Nervi está en desarrollo. Calcula edificios y pórticos planos y espaciales con análisis lineal elástico; el modelo del edificio, el espacial y la dinámica son preliminares y el diseño de hormigón armado según ACI 318-19 y CIRSOC 201-2005 es experimental hasta que lo revise un ingeniero estructural. Asiste al ingeniero, no reemplaza su criterio ni su firma.

<div class="grid cards nv-tarjetas" markdown>

-   **Verificable**

    Cada tipo de cálculo se compara con una fórmula conocida y cita su fuente. Podés revisar cómo llega a cada número y ver los [casos verificados](casos-verificados.md).

-   **Libre y gratuito**

    Licencia GPL-3.0. Podés usarlo, enseñar con él, estudiarlo y mejorarlo, sin pagar licencias.

-   **Hecho con universidades**

    Estudiantes, docentes e ingenieros pueden sumar trabajos prácticos, tesis o revisiones. Mirá [cómo participar](participar/contribuir.md).

</div>

## Qué hace hoy

- **Pórticos planos** con barras, articulaciones, cerchas, apoyos fijos o elásticos y asentamientos.
- **Pórticos espaciales (3D)**, en versión preliminar: barras de 12 grados de libertad, brazos rígidos y diafragma rígido por piso.
- **Cargas** en nudos y en barras: uniformes, puntuales, trapezoidales o parciales, momentos concentrados y térmicas.
- **Casos y combinaciones** de carga, por ejemplo 1.2D + 1.6L.
- **Resultados**: reacciones, diagramas de axil, cortante y momento, y deformada, de frente o en 3D en un mismo visor que gira alrededor del punto que se mira. Al pasar el cursor por una barra se leen los valores en ese punto. Si el modelo es un mecanismo, indica qué nudo se mueve sin rigidez.
- **Análisis dinámico**: modos de vibración, participación de masa y espectro de respuesta (CQC y SRSS), en versión preliminar.
- **Diseño de hormigón armado según ACI 318-19**, experimental: vigas (flexión, cortante, flechas y detalle de armaduras) y columnas (flexocompresión biaxial y esbeltez), cada verificación con su artículo. En el edificio ya se dimensionan las **vigas continuas** sobre la envolvente 3D de todas las combinaciones, con la armadura de cada apoyo y cada tramo y los estribos; también las **columnas** de cada tramo entre pisos. Con CIRSOC 201-2005 (normativa argentina) se dimensionan las vigas y columnas del pórtico y del edificio.
- **Modelo físico del edificio**, en versión preliminar: pisos, ejes, columnas, vigas, losas macizas y muros que se dibujan con el mouse en cada planta, con enganche a extremos, ejes y grilla, o se cargan en tablas, con un gestor para agregar, mover y copiar plantas, grilla de ejes, vigas y losas automáticas, huecos en las losas (escaleras, ascensores, ductos), revisión de geometría y columnas de varios tramos con una sección por tramo. Las cargas de cada planta se reparten de las losas a las vigas por áreas tributarias. De ahí sale solo el modelo de cálculo, con brazos rígidos, diafragma rígido por piso y vínculos con la fundación: *Calcular* resuelve el edificio en 3D con sus combinaciones y devuelve los esfuerzos a cada viga, columna y muro. También se puede **importar un DXF** como calco para dibujar encima.
- **Memoria de cálculo en PDF** con geometría, cargas, diagramas, diseño y análisis dinámico.
- **Interfaz de escritorio** en una sola ventana, ordenada en las etapas *Modelo › Cargas › Cálculo › Dimensionamiento › Memoria*, con panel de estructura, tablas o dibujo con el mouse para cargar el modelo (nudos, barras, apoyos y cargas), paneles que se acoplan, se desacoplan y se recuerdan, tema claro y nocturno, y uso desde Python para quien programa.
- **Asistente de IA a tu manera**: conectás la IA que ya usás (por el estándar MCP) para consultar, armar, calcular y dimensionar el edificio o la estructura. En tu proyecto abierto solo propone cambios que vos aplicás o descartás, y cada número lo calcula el motor de Nervi, nunca la IA.
- **Proyectos** guardados en archivos `.nrv` y decenas de casos de verificación contra soluciones conocidas.
- **Rápido y seguro**: todo lo que recorre barras, nudos o combinaciones corre en Rust, sin código `unsafe`, con la misma exactitud en cada optimización. Un edificio de 20 pisos con sus combinaciones se resuelve en menos de medio segundo.

## Qué viene

La meta es que el ingeniero reciba el plano de arquitectura en DXF y entregue la estructura calculada con su documentación completa: memoria, cómputos, planillas de armaduras y planos de detalle de hormigón y de acero. En el camino vienen efectos de segundo orden (P-Δ), normas y espectros regionales (CIRSOC, NBR, NCh, Eurocódigo), edición gráfica del modelo, losas y muros, cargas de viento y sismo, predimensionado, estructuras de acero (AISC 360) y mixtas, fundaciones, intercambio con programas BIM (IFC), complementos de la comunidad y un chat dentro de Nervi. El orden y las tareas están en la [hoja de ruta](hoja-de-ruta.md).

## Para seguir leyendo

- [Descargar e instalar](descargar.md)
- [Primeros pasos](primeros-pasos.md): tu primer pórtico, con la interfaz o con Python
- [Documentación técnica](tecnica/especificacion.md): cómo calcula, convenciones de signos y formato de archivo
- [Cómo participar](participar/contribuir.md)
