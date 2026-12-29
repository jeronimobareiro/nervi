---
hide:
  - navigation
  - toc
---

# Nervi { .nv-oculto }

<div class="nv-portada" markdown>

<div class="nv-patron" aria-hidden="true"></div>

<div class="nv-rotulo" markdown>

<p class="nv-sobretitulo">Structural analysis and design</p>

<img class="nv-logo nv-claro" src="marca/nervi-logotipo-claro.svg" alt="Nervi">
<img class="nv-logo nv-oscuro" src="marca/nervi-logotipo-oscuro.svg" alt="Nervi">

<p class="nv-lema">Free software for structural analysis.</p>

Nervi models buildings and frame structures, analyses them in 3D with the finite element method and designs the reinforced concrete, with the calculation report in PDF. It is free, open source, and every result is checked against a known solution.

[Download](descargar.md){ .md-button .md-button--primary }
[Getting started](primeros-pasos.md){ .md-button }

[Why is it called Nervi?](por-que-nervi.md){ .nv-porque }

</div>

</div>

<section class="nv-visor" aria-roledescription="carousel" aria-label="A tour of Nervi's views">
<div class="nv-visor-etapas">
<button type="button" data-etapa="Model" aria-pressed="true">Model</button><span class="nv-paso" aria-hidden="true">›</span>
<button type="button" data-etapa="Loads" aria-pressed="false">Loads</button><span class="nv-paso" aria-hidden="true">›</span>
<button type="button" data-etapa="Analysis" aria-pressed="false">Analysis</button><span class="nv-paso" aria-hidden="true">›</span>
<button type="button" data-etapa="Design" aria-pressed="false">Design</button><span class="nv-paso" aria-hidden="true">›</span>
<button type="button" data-etapa="Report" aria-pressed="false">Report</button>
</div>
<div class="nv-visor-pista" tabindex="0">
<figure class="nv-visor-lamina" data-etapa="Model" aria-roledescription="slide" aria-label="View 1 / 10">
<img class="nv-claro" src="img/visor/modelo-claro.webp" alt="Building floor plan" width="1440" height="900" loading="eager">
<img class="nv-oscuro" src="img/visor/modelo-oscuro.webp" alt="Building floor plan" width="1440" height="900" loading="eager">
<figcaption><span class="nv-visor-etapa">Model</span><strong>Building floor plan</strong>Storeys, grid lines, columns, beams, slabs and walls are drawn with the mouse on each floor, snapping to grid lines, endpoints and the grid, or entered in tables.</figcaption>
</figure>
<figure class="nv-visor-lamina" data-etapa="Model" aria-roledescription="slide" aria-label="View 2 / 10">
<img class="nv-claro" src="img/visor/modelo3d-claro.webp" alt="The building in 3D" width="1440" height="900" loading="lazy">
<img class="nv-oscuro" src="img/visor/modelo3d-oscuro.webp" alt="The building in 3D" width="1440" height="900" loading="lazy">
<figcaption><span class="nv-visor-etapa">Model</span><strong>The building in 3D</strong>The same model in the 3D viewer, which orbits around the point you look at, with a view cube to jump to any face, edge or corner.</figcaption>
</figure>
<figure class="nv-visor-lamina" data-etapa="Model" aria-roledescription="slide" aria-label="View 3 / 10">
<img class="nv-claro" src="img/visor/columna-claro.webp" alt="Multi-segment column" width="1440" height="900" loading="lazy">
<img class="nv-oscuro" src="img/visor/columna-oscuro.webp" alt="Multi-segment column" width="1440" height="900" loading="lazy">
<figcaption><span class="nv-visor-etapa">Model</span><strong>Multi-segment column</strong>A column from any storey to any other, with one section per segment, its foundation support, buckling factors and concrete cover.</figcaption>
</figure>
<figure class="nv-visor-lamina" data-etapa="Loads" aria-roledescription="slide" aria-label="View 4 / 10">
<img class="nv-claro" src="img/visor/cargas-claro.webp" alt="Slab load distribution" width="1440" height="900" loading="lazy">
<img class="nv-oscuro" src="img/visor/cargas-oscuro.webp" alt="Slab load distribution" width="1440" height="900" loading="lazy">
<figcaption><span class="nv-visor-etapa">Loads</span><strong>Slab load distribution</strong>Each floor's loads go from the slabs to the beams and walls by tributary areas, and you can see what each beam receives.</figcaption>
</figure>
<figure class="nv-visor-lamina" data-etapa="Analysis" aria-roledescription="slide" aria-label="View 5 / 10">
<img class="nv-claro" src="img/visor/calculo3d-claro.webp" alt="Building moments" width="1440" height="900" loading="lazy">
<img class="nv-oscuro" src="img/visor/calculo3d-oscuro.webp" alt="Building moments" width="1440" height="900" loading="lazy">
<figcaption><span class="nv-visor-etapa">Analysis</span><strong>Building moments</strong>Calculate builds the analysis model, solves the building in 3D with its load combinations and maps the forces back to each beam, column and wall.</figcaption>
</figure>
<figure class="nv-visor-lamina" data-etapa="Analysis" aria-roledescription="slide" aria-label="View 6 / 10">
<img class="nv-claro" src="img/visor/deformada3d-claro.webp" alt="Deflected shape" width="1440" height="900" loading="lazy">
<img class="nv-oscuro" src="img/visor/deformada3d-oscuro.webp" alt="Deflected shape" width="1440" height="900" loading="lazy">
<figcaption><span class="nv-visor-etapa">Analysis</span><strong>Deflected shape</strong>The building's deflected shape with a rigid diaphragm per floor, drawn over the undeformed structure.</figcaption>
</figure>
<figure class="nv-visor-lamina" data-etapa="Analysis" aria-roledescription="slide" aria-label="View 7 / 10">
<img class="nv-claro" src="img/visor/portico-claro.webp" alt="Plane frame" width="1440" height="900" loading="lazy">
<img class="nv-oscuro" src="img/visor/portico-oscuro.webp" alt="Plane frame" width="1440" height="900" loading="lazy">
<figcaption><span class="nv-visor-etapa">Analysis</span><strong>Plane frame</strong>Axial, shear and moment diagrams with their values, reactions and force readout under the cursor.</figcaption>
</figure>
<figure class="nv-visor-lamina" data-etapa="Analysis" aria-roledescription="slide" aria-label="View 8 / 10">
<img class="nv-claro" src="img/visor/dinamica-claro.webp" alt="Dynamic analysis" width="1440" height="900" loading="lazy">
<img class="nv-oscuro" src="img/visor/dinamica-oscuro.webp" alt="Dynamic analysis" width="1440" height="900" loading="lazy">
<figcaption><span class="nv-visor-etapa">Analysis</span><strong>Dynamic analysis</strong>Vibration modes, participating mass and response spectrum with CQC or SRSS (preliminary).</figcaption>
</figure>
<figure class="nv-visor-lamina" data-etapa="Design" aria-roledescription="slide" aria-label="View 9 / 10">
<img class="nv-claro" src="img/visor/dimensionamiento-claro.webp" alt="Reinforced concrete" width="1440" height="900" loading="lazy">
<img class="nv-oscuro" src="img/visor/dimensionamiento-oscuro.webp" alt="Reinforced concrete" width="1440" height="900" loading="lazy">
<figcaption><span class="nv-visor-etapa">Design</span><strong>Reinforced concrete</strong>Beams and columns to ACI 318-19 and CIRSOC 201-2005 (experimental): reinforcement, stirrups and every check with its section.</figcaption>
</figure>
<figure class="nv-visor-lamina" data-etapa="Report" aria-roledescription="slide" aria-label="View 10 / 10">
<img class="nv-claro" src="img/visor/memoria-claro.webp" alt="Calculation report" width="1440" height="900" loading="lazy">
<img class="nv-oscuro" src="img/visor/memoria-oscuro.webp" alt="Calculation report" width="1440" height="900" loading="lazy">
<figcaption><span class="nv-visor-etapa">Report</span><strong>Calculation report</strong>The PDF report with geometry, loads, combinations, diagrams, design and dynamic analysis.</figcaption>
</figure>
</div>
<div class="nv-visor-controles"><button type="button" class="nv-visor-anterior" aria-label="Previous view" title="Previous view"><svg viewBox="0 0 24 24" aria-hidden="true"><path d="M15 6l-6 6 6 6" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="square"/></svg></button><span class="nv-visor-contador" aria-live="polite" data-plantilla="{n} of {total}"></span><button type="button" class="nv-visor-siguiente" aria-label="Next view" title="Next view"><svg viewBox="0 0 24 24" aria-hidden="true"><path d="M9 6l6 6-6 6" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="square"/></svg></button></div>
</section>

!!! warning "Preliminary version, not suitable for design work"
    Nervi is under development. It analyses buildings and plane and space frames with linear elastic analysis; the building model, the space frame and dynamics are preliminary, and reinforced concrete design to ACI 318-19 and CIRSOC 201-2005 is experimental until a structural engineer reviews it. It assists the engineer; it does not replace their judgment or their signature.

<div class="grid cards nv-tarjetas" markdown>

-   **Verifiable**

    Every type of calculation is compared with a known formula and cites its source. You can check how it reaches each number and see the [verified cases](casos-verificados.md).

-   **Free and open**

    GPL-3.0 license. You can use it, teach with it, study it and improve it, without paying for licenses.

-   **Built with universities**

    Students, teachers and engineers can contribute coursework, theses or reviews. See [how to take part](participar/index.md).

</div>

## What it does today

- **Plane frames** with members, hinges, trusses, fixed or elastic supports and support settlements.
- **Space (3D) frames**, preliminary: 12-degree-of-freedom members, rigid offsets and a rigid diaphragm per floor.
- **Loads** on nodes and members: uniform, point, trapezoidal or partial, concentrated moments and thermal loads.
- **Load cases and combinations**, for example 1.2D + 1.6L.
- **Results**: reactions, axial force, shear and moment diagrams and the deformed shape, from the front or in 3D in a single viewer that orbits around the point you are looking at. Hovering over a member shows the values at that point. If the model is a mechanism, it tells you which node moves without stiffness.
- **Dynamic analysis**: vibration modes, mass participation and response spectrum (CQC and SRSS), preliminary.
- **Reinforced concrete design to ACI 318-19**, experimental: beams (flexure, shear, deflections and reinforcement detailing) and columns (biaxial bending with axial load, and slenderness), each check with its code article. In the building, **continuous beams** are already designed on the 3D envelope of all combinations, with the reinforcement at each support and span and the stirrups; also the **columns**, one design per story segment. Beams and columns of frames and buildings can also be designed to CIRSOC 201-2005 (Argentine code).
- **Physical building model**, preliminary: stories, grid lines, columns, beams, solid slabs and walls drawn with the mouse on each floor, snapping to endpoints, grid lines and the grid, or entered in tables, with a manager to add, move and copy floors, grid generation, automatic beams and slabs, slab openings (stairs, elevators, shafts), geometry checks and multi-segment columns with one section per segment. Floor loads are distributed from the slabs to the beams by tributary areas. The analysis model is generated from it automatically, with rigid offsets, a rigid diaphragm per floor and foundation supports: *Calcular* solves the building in 3D with its combinations and maps the internal forces back to each beam, column and wall. You can also **import a DXF** as an underlay to draw on.
- **Calculation report in PDF** with geometry, loads, diagrams, design and dynamic analysis.
- **Desktop interface** in a single window, organised in the stages *Model › Loads › Analysis › Design › Report*, with a structure panel, tables or mouse drawing to enter the model (nodes, members, supports and loads), panels you can dock, undock and save as layouts, light and night themes, and use from Python for those who program.
- **An AI assistant on your terms**: you connect the AI you already use (through the MCP standard) to query, build, analyse and design the building or the frame. In your open project it can only propose changes that you apply or discard, and every number is computed by Nervi's engine, never by the AI.
- **Projects** saved as `.nrv` files and dozens of verification cases against known solutions.
- **Fast and safe**: everything that loops over members, nodes or combinations runs in Rust, with no `unsafe` code and the same accuracy after every optimisation. A 20-storey building with its combinations is solved in under half a second.

## What is coming

The goal is for the engineer to receive the architectural drawing as a DXF and deliver the designed structure with complete documentation: calculation report, quantity takeoffs, rebar schedules and concrete and steel detail drawings. On the way come second-order effects (P-Δ), regional codes and spectra (CIRSOC, NBR, NCh, Eurocode), graphical model editing, slabs and walls, wind and seismic loads, preliminary sizing, steel (AISC 360) and composite structures, foundations, exchange with BIM programs (IFC), community plug-ins and a chat inside Nervi. The order and the tasks are in the [roadmap](hoja-de-ruta.md).

## Keep reading

- [Download and install](descargar.md)
- [Getting started](primeros-pasos.md): your first frame, with the interface or with Python
- [Technical documentation](tecnica/especificacion.md): how it calculates, sign conventions and file format
- [How to take part](participar/index.md)
