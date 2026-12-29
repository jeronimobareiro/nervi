---
hide:
  - navigation
  - toc
---

# Nervi { .nv-oculto }

<div class="nv-portada" markdown>

<div class="nv-patron" aria-hidden="true"></div>

<div class="nv-rotulo" markdown>

<p class="nv-sobretitulo">Análise e dimensionamento estrutural</p>

<img class="nv-logo nv-claro" src="marca/nervi-logotipo-claro.svg" alt="Nervi">
<img class="nv-logo nv-oscuro" src="marca/nervi-logotipo-oscuro.svg" alt="Nervi">

<p class="nv-lema">Software livre para calcular estruturas.</p>

O Nervi modela edifícios e estruturas de barras, calcula-os em 3D pelo método dos elementos finitos e dimensiona o concreto armado, com o memorial de cálculo em PDF. É gratuito, de código aberto e cada resultado é comparado com uma solução conhecida.

[Baixar](descargar.md){ .md-button .md-button--primary }
[Primeiros passos](primeros-pasos.md){ .md-button }

[Por que se chama Nervi?](por-que-nervi.md){ .nv-porque }

</div>

</div>

<section class="nv-visor" aria-roledescription="carousel" aria-label="Um passeio pelas vistas do Nervi">
<div class="nv-visor-etapas">
<button type="button" data-etapa="Modelo" aria-pressed="true">Modelo</button><span class="nv-paso" aria-hidden="true">›</span>
<button type="button" data-etapa="Cargas" aria-pressed="false">Cargas</button><span class="nv-paso" aria-hidden="true">›</span>
<button type="button" data-etapa="Cálculo" aria-pressed="false">Cálculo</button><span class="nv-paso" aria-hidden="true">›</span>
<button type="button" data-etapa="Dimensionamento" aria-pressed="false">Dimensionamento</button><span class="nv-paso" aria-hidden="true">›</span>
<button type="button" data-etapa="Memorial" aria-pressed="false">Memorial</button>
</div>
<div class="nv-visor-pista" tabindex="0">
<figure class="nv-visor-lamina" data-etapa="Modelo" aria-roledescription="slide" aria-label="Vista 1 / 10">
<img class="nv-claro" src="img/visor/modelo-claro.webp" alt="Planta do edifício" width="1440" height="900" loading="eager">
<img class="nv-oscuro" src="img/visor/modelo-oscuro.webp" alt="Planta do edifício" width="1440" height="900" loading="eager">
<figcaption><span class="nv-visor-etapa">Modelo</span><strong>Planta do edifício</strong>Pavimentos, eixos, pilares, vigas, lajes e paredes são desenhados com o mouse em cada planta, com snap em eixos, extremidades e grade, ou inseridos em tabelas.</figcaption>
</figure>
<figure class="nv-visor-lamina" data-etapa="Modelo" aria-roledescription="slide" aria-label="Vista 2 / 10">
<img class="nv-claro" src="img/visor/modelo3d-claro.webp" alt="O edifício em 3D" width="1440" height="900" loading="lazy">
<img class="nv-oscuro" src="img/visor/modelo3d-oscuro.webp" alt="O edifício em 3D" width="1440" height="900" loading="lazy">
<figcaption><span class="nv-visor-etapa">Modelo</span><strong>O edifício em 3D</strong>O mesmo modelo no visualizador 3D, que gira em torno do ponto observado, com o cubo de vistas para ir a cada face, aresta ou canto.</figcaption>
</figure>
<figure class="nv-visor-lamina" data-etapa="Modelo" aria-roledescription="slide" aria-label="Vista 3 / 10">
<img class="nv-claro" src="img/visor/columna-claro.webp" alt="Pilar com vários trechos" width="1440" height="900" loading="lazy">
<img class="nv-oscuro" src="img/visor/columna-oscuro.webp" alt="Pilar com vários trechos" width="1440" height="900" loading="lazy">
<figcaption><span class="nv-visor-etapa">Modelo</span><strong>Pilar com vários trechos</strong>Um pilar de qualquer pavimento a qualquer outro, com uma seção por trecho, seu vínculo com a fundação, os coeficientes de flambagem e o cobrimento.</figcaption>
</figure>
<figure class="nv-visor-lamina" data-etapa="Cargas" aria-roledescription="slide" aria-label="Vista 4 / 10">
<img class="nv-claro" src="img/visor/cargas-claro.webp" alt="Distribuição das lajes" width="1440" height="900" loading="lazy">
<img class="nv-oscuro" src="img/visor/cargas-oscuro.webp" alt="Distribuição das lajes" width="1440" height="900" loading="lazy">
<figcaption><span class="nv-visor-etapa">Cargas</span><strong>Distribuição das lajes</strong>As cargas de cada planta passam das lajes às vigas e paredes por áreas de influência, e dá para ver o que cada viga recebe.</figcaption>
</figure>
<figure class="nv-visor-lamina" data-etapa="Cálculo" aria-roledescription="slide" aria-label="Vista 5 / 10">
<img class="nv-claro" src="img/visor/calculo3d-claro.webp" alt="Momentos do edifício" width="1440" height="900" loading="lazy">
<img class="nv-oscuro" src="img/visor/calculo3d-oscuro.webp" alt="Momentos do edifício" width="1440" height="900" loading="lazy">
<figcaption><span class="nv-visor-etapa">Cálculo</span><strong>Momentos do edifício</strong>Calcular gera o modelo de cálculo, resolve o edifício em 3D com suas combinações e devolve os esforços a cada viga, pilar e parede.</figcaption>
</figure>
<figure class="nv-visor-lamina" data-etapa="Cálculo" aria-roledescription="slide" aria-label="Vista 6 / 10">
<img class="nv-claro" src="img/visor/deformada3d-claro.webp" alt="Deformada" width="1440" height="900" loading="lazy">
<img class="nv-oscuro" src="img/visor/deformada3d-oscuro.webp" alt="Deformada" width="1440" height="900" loading="lazy">
<figcaption><span class="nv-visor-etapa">Cálculo</span><strong>Deformada</strong>A deformada do edifício com um diafragma rígido por pavimento, desenhada sobre a estrutura indeformada.</figcaption>
</figure>
<figure class="nv-visor-lamina" data-etapa="Cálculo" aria-roledescription="slide" aria-label="Vista 7 / 10">
<img class="nv-claro" src="img/visor/portico-claro.webp" alt="Pórtico plano" width="1440" height="900" loading="lazy">
<img class="nv-oscuro" src="img/visor/portico-oscuro.webp" alt="Pórtico plano" width="1440" height="900" loading="lazy">
<figcaption><span class="nv-visor-etapa">Cálculo</span><strong>Pórtico plano</strong>Diagramas de esforço normal, cortante e momento com seus valores, reações e leitura de esforços com o cursor.</figcaption>
</figure>
<figure class="nv-visor-lamina" data-etapa="Cálculo" aria-roledescription="slide" aria-label="Vista 8 / 10">
<img class="nv-claro" src="img/visor/dinamica-claro.webp" alt="Análise dinâmica" width="1440" height="900" loading="lazy">
<img class="nv-oscuro" src="img/visor/dinamica-oscuro.webp" alt="Análise dinâmica" width="1440" height="900" loading="lazy">
<figcaption><span class="nv-visor-etapa">Cálculo</span><strong>Análise dinâmica</strong>Modos de vibração, massa participante e espectro de resposta com CQC ou SRSS (preliminar).</figcaption>
</figure>
<figure class="nv-visor-lamina" data-etapa="Dimensionamento" aria-roledescription="slide" aria-label="Vista 9 / 10">
<img class="nv-claro" src="img/visor/dimensionamiento-claro.webp" alt="Concreto armado" width="1440" height="900" loading="lazy">
<img class="nv-oscuro" src="img/visor/dimensionamiento-oscuro.webp" alt="Concreto armado" width="1440" height="900" loading="lazy">
<figcaption><span class="nv-visor-etapa">Dimensionamento</span><strong>Concreto armado</strong>Vigas e pilares segundo a ACI 318-19 e a CIRSOC 201-2005 (experimental): armaduras, estribos e cada verificação com seu artigo.</figcaption>
</figure>
<figure class="nv-visor-lamina" data-etapa="Memorial" aria-roledescription="slide" aria-label="Vista 10 / 10">
<img class="nv-claro" src="img/visor/memoria-claro.webp" alt="Memorial de cálculo" width="1440" height="900" loading="lazy">
<img class="nv-oscuro" src="img/visor/memoria-oscuro.webp" alt="Memorial de cálculo" width="1440" height="900" loading="lazy">
<figcaption><span class="nv-visor-etapa">Memorial</span><strong>Memorial de cálculo</strong>O memorial em PDF com geometria, cargas, combinações, diagramas, dimensionamento e análise dinâmica.</figcaption>
</figure>
</div>
<div class="nv-visor-controles"><button type="button" class="nv-visor-anterior" aria-label="Vista anterior" title="Vista anterior"><svg viewBox="0 0 24 24" aria-hidden="true"><path d="M15 6l-6 6 6 6" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="square"/></svg></button><span class="nv-visor-contador" aria-live="polite" data-plantilla="{n} de {total}"></span><button type="button" class="nv-visor-siguiente" aria-label="Próxima vista" title="Próxima vista"><svg viewBox="0 0 24 24" aria-hidden="true"><path d="M9 6l6 6-6 6" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="square"/></svg></button></div>
</section>

!!! warning "Versão preliminar, não apta para projeto"
    O Nervi está em desenvolvimento. Calcula edifícios e pórticos planos e espaciais com análise linear elástica; o modelo do edifício, o espacial e a dinâmica são preliminares e o projeto de concreto armado segundo a ACI 318-19 e a CIRSOC 201-2005 é experimental até que um engenheiro estrutural o revise. Ele auxilia o engenheiro, não substitui seu critério nem sua assinatura.

<div class="grid cards nv-tarjetas" markdown>

-   **Verificável**

    Cada tipo de cálculo é comparado com uma fórmula conhecida e cita sua fonte. Você pode conferir como ele chega a cada número e ver os [casos verificados](casos-verificados.md).

-   **Livre e gratuito**

    Licença GPL-3.0. Você pode usá-lo, ensinar com ele, estudá-lo e melhorá-lo, sem pagar licenças.

-   **Feito com universidades**

    Estudantes, professores e engenheiros podem contribuir com trabalhos práticos, teses ou revisões. Veja [como participar](participar/index.md).

</div>

## O que faz hoje

- **Pórticos planos** com barras, rótulas, treliças, apoios fixos ou elásticos e recalques.
- **Pórticos espaciais (3D)**, em versão preliminar: barras de 12 graus de liberdade, trechos rígidos e diafragma rígido por pavimento.
- **Cargas** em nós e em barras: uniformes, pontuais, trapezoidais ou parciais, momentos concentrados e térmicas.
- **Casos e combinações** de carga, por exemplo 1.2D + 1.6L.
- **Resultados**: reações, diagramas de esforço normal, cortante e momento, e a deformada, de frente ou em 3D em um mesmo visualizador que gira em torno do ponto observado. Ao passar o cursor sobre uma barra, os valores naquele ponto aparecem. Se o modelo for um mecanismo, indica qual nó se move sem rigidez.
- **Análise dinâmica**: modos de vibração, participação de massa e espectro de resposta (CQC e SRSS), em versão preliminar.
- **Projeto de concreto armado segundo a ACI 318-19**, experimental: vigas (flexão, cisalhamento, flechas e detalhamento das armaduras) e pilares (flexão composta biaxial e esbeltez), cada verificação com seu artigo. No edifício já se dimensionam as **vigas contínuas** sobre a envoltória 3D de todas as combinações, com a armadura de cada apoio e de cada vão e os estribos; também os **pilares**, um dimensionamento por trecho entre pavimentos. Vigas e pilares do pórtico e do edifício também se dimensionam segundo a CIRSOC 201-2005 (norma argentina).
- **Modelo físico do edifício**, em versão preliminar: pavimentos, eixos, pilares, vigas, lajes maciças e paredes desenhados com o mouse em cada planta, com atração a extremos, eixos e grade, ou preenchidos em tabelas, com um gerenciador para adicionar, mover e copiar pavimentos, grade de eixos, vigas e lajes automáticas, aberturas nas lajes (escadas, elevadores, dutos), revisão de geometria e pilares com vários trechos, com uma seção por trecho. As cargas de cada pavimento são distribuídas das lajes às vigas por áreas de influência. Dele sai sozinho o modelo de cálculo, com trechos rígidos, diafragma rígido por pavimento e vínculos com a fundação: *Calcular* resolve o edifício em 3D com suas combinações e devolve os esforços a cada viga, pilar e parede. Também é possível **importar um DXF** como decalque para desenhar por cima.
- **Memorial de cálculo em PDF** com geometria, cargas, diagramas, projeto e análise dinâmica.
- **Interface de desktop** em uma única janela, organizada nas etapas *Modelo › Cargas › Cálculo › Dimensionamento › Memorial*, com painel da estrutura, tabelas ou desenho com o mouse para montar o modelo (nós, barras, apoios e cargas), painéis que se acoplam, se desacoplam e são lembrados, tema claro e noturno, e uso a partir do Python para quem programa.
- **Assistente de IA do seu jeito**: você conecta a IA que já usa (pelo padrão MCP) para consultar, montar, calcular e dimensionar o edifício ou a estrutura. No seu projeto aberto ela só propõe mudanças que você aplica ou descarta, e cada número é calculado pelo motor do Nervi, nunca pela IA.
- **Projetos** salvos em arquivos `.nrv` e dezenas de casos de verificação contra soluções conhecidas.
- **Rápido e seguro**: tudo o que percorre barras, nós ou combinações roda em Rust, sem código `unsafe` e com a mesma exatidão a cada otimização. Um edifício de 20 pavimentos com suas combinações é resolvido em menos de meio segundo.

## O que vem a seguir

A meta é que o engenheiro receba a planta de arquitetura em DXF e entregue a estrutura calculada com a documentação completa: memorial, quantitativos, tabelas de armaduras e desenhos de detalhe de concreto e de aço. No caminho vêm efeitos de segunda ordem (P-Δ), normas e espectros regionais (CIRSOC, NBR, NCh, Eurocódigo), edição gráfica do modelo, lajes e paredes, cargas de vento e sismo, pré-dimensionamento, estruturas de aço (AISC 360) e mistas, fundações, intercâmbio com programas BIM (IFC), complementos da comunidade e um chat dentro do Nervi. A ordem e as tarefas estão no [roteiro](hoja-de-ruta.md).

## Para continuar lendo

- [Baixar e instalar](descargar.md)
- [Primeiros passos](primeros-pasos.md): seu primeiro pórtico, com a interface ou com Python
- [Documentação técnica](tecnica/especificacion.md): como calcula, convenções de sinais e formato de arquivo
- [Como participar](participar/index.md)
