---
hide:
  - navigation
  - toc
---

# Nervi { .nv-oculto }

<div class="nv-portada" markdown>

<div class="nv-patron" aria-hidden="true"></div>

<div class="nv-rotulo" markdown>

<p class="nv-sobretitulo">Расчёт и проектирование конструкций</p>

<img class="nv-logo nv-claro" src="marca/nervi-logotipo-claro.svg" alt="Nervi">
<img class="nv-logo nv-oscuro" src="marca/nervi-logotipo-oscuro.svg" alt="Nervi">

<p class="nv-lema">Свободная программа для расчёта конструкций.</p>

Nervi моделирует здания и стержневые конструкции, рассчитывает их в 3D методом конечных элементов и конструирует железобетон, с расчётной запиской в PDF. Программа бесплатная, с открытым кодом, а каждый результат сверяется с известным решением.

[Скачать](descargar.md){ .md-button .md-button--primary }
[Быстрый старт](primeros-pasos.md){ .md-button }

[Почему программа называется Nervi?](por-que-nervi.md){ .nv-porque }

</div>

</div>

<section class="nv-visor" aria-roledescription="carousel" aria-label="Обзор видов Nervi">
<div class="nv-visor-etapas">
<button type="button" data-etapa="Модель" aria-pressed="true">Модель</button><span class="nv-paso" aria-hidden="true">›</span>
<button type="button" data-etapa="Нагрузки" aria-pressed="false">Нагрузки</button><span class="nv-paso" aria-hidden="true">›</span>
<button type="button" data-etapa="Расчёт" aria-pressed="false">Расчёт</button><span class="nv-paso" aria-hidden="true">›</span>
<button type="button" data-etapa="Конструирование" aria-pressed="false">Конструирование</button><span class="nv-paso" aria-hidden="true">›</span>
<button type="button" data-etapa="Записка" aria-pressed="false">Записка</button>
</div>
<div class="nv-visor-pista" tabindex="0">
<figure class="nv-visor-lamina" data-etapa="Модель" aria-roledescription="slide" aria-label="Вид 1 / 10">
<img class="nv-claro" src="img/visor/modelo-claro.webp" alt="План здания" width="1440" height="900" loading="eager">
<img class="nv-oscuro" src="img/visor/modelo-oscuro.webp" alt="План здания" width="1440" height="900" loading="eager">
<figcaption><span class="nv-visor-etapa">Модель</span><strong>План здания</strong>Этажи, оси, колонны, балки, плиты и стены рисуются мышью на каждом этаже с привязкой к осям, концам и сетке или вводятся в таблицах.</figcaption>
</figure>
<figure class="nv-visor-lamina" data-etapa="Модель" aria-roledescription="slide" aria-label="Вид 2 / 10">
<img class="nv-claro" src="img/visor/modelo3d-claro.webp" alt="Здание в 3D" width="1440" height="900" loading="lazy">
<img class="nv-oscuro" src="img/visor/modelo3d-oscuro.webp" alt="Здание в 3D" width="1440" height="900" loading="lazy">
<figcaption><span class="nv-visor-etapa">Модель</span><strong>Здание в 3D</strong>Та же модель в 3D-виде, который вращается вокруг точки взгляда, с кубом видов для перехода к любой грани, ребру или углу.</figcaption>
</figure>
<figure class="nv-visor-lamina" data-etapa="Модель" aria-roledescription="slide" aria-label="Вид 3 / 10">
<img class="nv-claro" src="img/visor/columna-claro.webp" alt="Колонна из нескольких участков" width="1440" height="900" loading="lazy">
<img class="nv-oscuro" src="img/visor/columna-oscuro.webp" alt="Колонна из нескольких участков" width="1440" height="900" loading="lazy">
<figcaption><span class="nv-visor-etapa">Модель</span><strong>Колонна из нескольких участков</strong>Колонна с любого этажа на любой другой, с сечением для каждого участка, опиранием на фундамент, коэффициентами продольного изгиба и защитным слоем.</figcaption>
</figure>
<figure class="nv-visor-lamina" data-etapa="Нагрузки" aria-roledescription="slide" aria-label="Вид 4 / 10">
<img class="nv-claro" src="img/visor/cargas-claro.webp" alt="Распределение нагрузок с плит" width="1440" height="900" loading="lazy">
<img class="nv-oscuro" src="img/visor/cargas-oscuro.webp" alt="Распределение нагрузок с плит" width="1440" height="900" loading="lazy">
<figcaption><span class="nv-visor-etapa">Нагрузки</span><strong>Распределение нагрузок с плит</strong>Нагрузки каждого этажа передаются с плит на балки и стены по грузовым площадям, и видно, что получает каждая балка.</figcaption>
</figure>
<figure class="nv-visor-lamina" data-etapa="Расчёт" aria-roledescription="slide" aria-label="Вид 5 / 10">
<img class="nv-claro" src="img/visor/calculo3d-claro.webp" alt="Моменты в здании" width="1440" height="900" loading="lazy">
<img class="nv-oscuro" src="img/visor/calculo3d-oscuro.webp" alt="Моменты в здании" width="1440" height="900" loading="lazy">
<figcaption><span class="nv-visor-etapa">Расчёт</span><strong>Моменты в здании</strong>«Рассчитать» создаёт расчётную модель, решает здание в 3D с сочетаниями нагрузок и возвращает усилия каждой балке, колонне и стене.</figcaption>
</figure>
<figure class="nv-visor-lamina" data-etapa="Расчёт" aria-roledescription="slide" aria-label="Вид 6 / 10">
<img class="nv-claro" src="img/visor/deformada3d-claro.webp" alt="Деформированная схема" width="1440" height="900" loading="lazy">
<img class="nv-oscuro" src="img/visor/deformada3d-oscuro.webp" alt="Деформированная схема" width="1440" height="900" loading="lazy">
<figcaption><span class="nv-visor-etapa">Расчёт</span><strong>Деформированная схема</strong>Деформированная схема здания с жёстким диском перекрытия на каждом этаже поверх недеформированной конструкции.</figcaption>
</figure>
<figure class="nv-visor-lamina" data-etapa="Расчёт" aria-roledescription="slide" aria-label="Вид 7 / 10">
<img class="nv-claro" src="img/visor/portico-claro.webp" alt="Плоская рама" width="1440" height="900" loading="lazy">
<img class="nv-oscuro" src="img/visor/portico-oscuro.webp" alt="Плоская рама" width="1440" height="900" loading="lazy">
<figcaption><span class="nv-visor-etapa">Расчёт</span><strong>Плоская рама</strong>Эпюры продольных и поперечных сил и моментов со значениями, реакции и чтение усилий под курсором.</figcaption>
</figure>
<figure class="nv-visor-lamina" data-etapa="Расчёт" aria-roledescription="slide" aria-label="Вид 8 / 10">
<img class="nv-claro" src="img/visor/dinamica-claro.webp" alt="Динамический расчёт" width="1440" height="900" loading="lazy">
<img class="nv-oscuro" src="img/visor/dinamica-oscuro.webp" alt="Динамический расчёт" width="1440" height="900" loading="lazy">
<figcaption><span class="nv-visor-etapa">Расчёт</span><strong>Динамический расчёт</strong>Формы колебаний, участвующая масса и спектр отклика с CQC или SRSS (предварительно).</figcaption>
</figure>
<figure class="nv-visor-lamina" data-etapa="Конструирование" aria-roledescription="slide" aria-label="Вид 9 / 10">
<img class="nv-claro" src="img/visor/dimensionamiento-claro.webp" alt="Железобетон" width="1440" height="900" loading="lazy">
<img class="nv-oscuro" src="img/visor/dimensionamiento-oscuro.webp" alt="Железобетон" width="1440" height="900" loading="lazy">
<figcaption><span class="nv-visor-etapa">Конструирование</span><strong>Железобетон</strong>Балки и колонны по ACI 318-19 и CIRSOC 201-2005 (экспериментально): армирование, хомуты и каждая проверка со ссылкой на пункт.</figcaption>
</figure>
<figure class="nv-visor-lamina" data-etapa="Записка" aria-roledescription="slide" aria-label="Вид 10 / 10">
<img class="nv-claro" src="img/visor/memoria-claro.webp" alt="Расчётная записка" width="1440" height="900" loading="lazy">
<img class="nv-oscuro" src="img/visor/memoria-oscuro.webp" alt="Расчётная записка" width="1440" height="900" loading="lazy">
<figcaption><span class="nv-visor-etapa">Записка</span><strong>Расчётная записка</strong>Записка в PDF с геометрией, нагрузками, сочетаниями, эпюрами, конструированием и динамическим расчётом.</figcaption>
</figure>
</div>
<div class="nv-visor-controles"><button type="button" class="nv-visor-anterior" aria-label="Предыдущий вид" title="Предыдущий вид"><svg viewBox="0 0 24 24" aria-hidden="true"><path d="M15 6l-6 6 6 6" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="square"/></svg></button><span class="nv-visor-contador" aria-live="polite" data-plantilla="{n} из {total}"></span><button type="button" class="nv-visor-siguiente" aria-label="Следующий вид" title="Следующий вид"><svg viewBox="0 0 24 24" aria-hidden="true"><path d="M9 6l6 6-6 6" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="square"/></svg></button></div>
</section>

!!! warning "Предварительная версия, не пригодна для проектирования"
    Nervi находится в разработке. Программа рассчитывает здания, плоские и пространственные рамы линейным упругим расчётом; модель здания, пространственный и динамический расчёты предварительные, а проектирование железобетона по ACI 318-19 и CIRSOC 201-2005 остаётся экспериментальным, пока его не проверит инженер-конструктор. Она помогает инженеру, но не заменяет ни его суждение, ни его подпись.

<div class="grid cards nv-tarjetas" markdown>

-   **Проверяемая**

    Каждый вид расчёта сравнивается с известной формулой и ссылается на источник. Вы можете проверить, как получено каждое число, и посмотреть [проверочные примеры](casos-verificados.md).

-   **Свободная и бесплатная**

    Лицензия GPL-3.0. Её можно использовать, преподавать с её помощью, изучать и улучшать, не платя за лицензии.

-   **Создаётся вместе с университетами**

    Студенты, преподаватели и инженеры могут вносить практические работы, дипломы или рецензии. Узнайте, [как принять участие](participar/index.md).

</div>

## Что программа умеет сейчас

- **Плоские рамы** со стержнями, шарнирами, фермами, жёсткими и упругими опорами и осадками опор.
- **Пространственные (3D) рамы**, предварительная версия: стержни с 12 степенями свободы, жёсткие вставки и жёсткий диск перекрытия на каждом этаже.
- **Нагрузки** на узлы и стержни: равномерные, сосредоточенные, трапециевидные и частичные, сосредоточенные моменты и температурные.
- **Загружения и сочетания нагрузок**, например 1.2D + 1.6L.
- **Результаты**: реакции опор, эпюры продольной силы, поперечной силы и момента, деформированная схема, спереди или в 3D в едином просмотре, который вращается вокруг точки под курсором. Если навести курсор на стержень, видны значения в этой точке. Если модель — механизм, программа указывает, какой узел смещается без жёсткости.
- **Динамический расчёт**: формы колебаний, участие масс и спектр реакции (CQC и SRSS), предварительная версия.
- **Проектирование железобетона по ACI 318-19**, экспериментальное: балки (изгиб, сдвиг, прогибы и конструирование арматуры) и колонны (двухосное внецентренное сжатие и гибкость), каждая проверка со ссылкой на статью нормы. В здании уже конструируются **неразрезные балки** по 3D-огибающей всех сочетаний, с армированием у каждой опоры и в каждом пролёте и хомутами; также **колонны** — по каждому участку между этажами. Балки и колонны рам и зданий можно также проектировать по CIRSOC 201-2005 (нормы Аргентины).
- **Физическая модель здания**, предварительно: этажи, разбивочные оси, колонны, балки, сплошные плиты и стены которые рисуются мышью на плане каждого этажа, с привязкой к концам, осям и сетке, или вводятся в таблицах, с менеджером для добавления, перемещения и копирования этажей, генерацией сетки осей, автоматическими балками и плитами, проёмами в плитах (лестницы, лифты, шахты), проверкой геометрии и колоннами из нескольких участков с отдельным сечением на каждом. Нагрузки этажа передаются с плит на балки по грузовым площадям. Из неё автоматически строится расчётная модель с жёсткими вставками, жёстким диском перекрытия на каждом этаже и опиранием на фундамент: *Calcular* решает здание в 3D с сочетаниями нагрузок и возвращает усилия каждой балке, колонне и стене. Можно также **импортировать DXF** как подложку, чтобы рисовать поверх.
- **Расчётная записка в PDF** с геометрией, нагрузками, эпюрами, проектированием и динамическим расчётом.
- **Настольный интерфейс** в одном окне, разделённый на этапы *Модель › Нагрузки › Расчёт › Конструирование › Записка*, с панелью структуры, таблицами или рисованием мышью для ввода модели (узлы, стержни, опоры и нагрузки), закрепляемыми и открепляемыми панелями с сохранением раскладки, светлой и ночной темами, а также работа из Python для тех, кто программирует.
- **ИИ-помощник на ваших условиях**: вы подключаете ИИ, которым уже пользуетесь (по стандарту MCP), чтобы запрашивать, строить, рассчитывать и конструировать здание или стержневую систему. В вашем открытом проекте он может лишь предлагать изменения, которые вы принимаете или отклоняете, а каждое число считает расчётное ядро Nervi, но не ИИ.
- **Проекты** сохраняются в файлах `.nrv`; есть десятки проверочных примеров с известными решениями.
- **Быстро и надёжно**: всё, что перебирает стержни, узлы или сочетания, работает на Rust, без кода `unsafe` и с той же точностью после каждой оптимизации. Здание в 20 этажей со всеми сочетаниями рассчитывается меньше чем за полсекунды.

## Что дальше

Цель — чтобы инженер получал архитектурный чертёж в DXF и выдавал рассчитанную конструкцию с полной документацией: пояснительной запиской, ведомостями объёмов, спецификациями арматуры и чертежами узлов железобетонных и стальных конструкций. По пути: эффекты второго порядка (P-Δ), региональные нормы и спектры (CIRSOC, NBR, NCh, Еврокод), графическое редактирование модели, плиты и стены, ветровые и сейсмические нагрузки, предварительный подбор, стальные (AISC 360) и сталежелезобетонные конструкции, фундаменты, обмен данными с BIM-программами (IFC), дополнения от сообщества и чат внутри Nervi. Порядок и задачи описаны в [дорожной карте](hoja-de-ruta.md).

## Что почитать дальше

- [Скачать и установить](descargar.md)
- [Быстрый старт](primeros-pasos.md): ваша первая рама, через интерфейс или через Python
- [Техническая документация](tecnica/especificacion.md): как программа считает, правила знаков и формат файла
- [Как принять участие](participar/index.md)
