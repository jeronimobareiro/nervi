# Glosario · Glossary · Glossário · Глоссарий

El código, los comentarios y la documentación técnica de Nervi están en español. Este glosario traduce los términos estructurales y los nombres que aparecen en el código para que cualquiera pueda leerlo y aportar.

*Nervi's code, comments and technical docs are in Spanish. This glossary translates the structural terms and code names so anyone can read the code and contribute.*
*O código, os comentários e a documentação técnica do Nervi estão em espanhol. Este glossário traduz os termos estruturais e os nomes usados no código.*
*Код, комментарии и техническая документация Nervi написаны на испанском. Этот глоссарий переводит строительные термины и имена из кода.*

Si falta un término o una traducción se puede mejorar, abrí un PR: es un buen primer aporte.

## Modelo y geometría · Model and geometry

| Español (código) | English | Português | Русский |
|---|---|---|---|
| modelo (`Modelo`) | model | modelo | модель |
| nudo (`nudo`, `agregar_nudo`) | node, joint | nó | узел |
| barra (`Barra`, `agregar_barra`) | member, bar element | barra | стержень |
| pórtico plano | plane frame | pórtico plano | плоская рама |
| pórtico espacial (`Modelo3D`, `espacial`) | space frame, 3D frame | pórtico espacial | пространственная рама |
| emparrillado | grid, grillage | grelha | ростверк, балочная клетка |
| viga | beam | viga | балка |
| columna | column | pilar | колонна |
| cercha | truss | treliça | ферма |
| biela (`biarticulada`) | two-force member, pin-ended bar | biela | стержень с шарнирами по концам |
| voladizo | cantilever | balanço | консоль |
| viga biapoyada | simply supported beam | viga biapoiada | шарнирно опёртая балка |
| viga biempotrada | fixed-end beam | viga biengastada | балка с защемлёнными концами |
| viga continua | continuous beam | viga contínua | неразрезная балка |
| viga Gerber | Gerber beam, hinged continuous beam | viga Gerber | шарнирно-консольная балка |
| tramo | span, segment | vão, trecho | пролёт, участок |
| luz de una viga (`luces_vigas`) | span length | vão livre | пролёт балки |
| cota (`cotas`, `FamiliaEjes`) | dimension (line) | cota | размер (размерная линия) |
| luz (`L`) | span length | vão | длина пролёта |
| sección (`Seccion`) | cross-section | seção | сечение |
| módulo de elasticidad (`E`) | modulus of elasticity | módulo de elasticidade | модуль упругости |
| área (`A`) | area | área | площадь |
| momento de inercia (`I`) | moment of inertia | momento de inércia | момент инерции |
| canto (`h`) | section depth | altura da seção | высота сечения |
| ejes locales / globales (`Ejes.Local`, `Ejes.Global`) | local / global axes | eixos locais / globais | местные / глобальные оси |
| vector de referencia (`referencia`) | reference vector, orientation vector | vetor de referência | вектор ориентации |
| módulo de elasticidad transversal (`G`) | shear modulus | módulo de elasticidade transversal | модуль сдвига |
| constante de torsión (`J`) | torsion constant | constante de torção | момент инерции при кручении |
| secciones (`secciones`, `rectangular`, `circular`, `tubo_circular`) | cross-sections | seções | сечения |
| grado de libertad, GDL (`gdl`) | degree of freedom, DOF | grau de liberdade, GL | степень свободы |
| brazo rígido (`brazo_i`, `brazo_j`) | rigid end offset, rigid end zone | trecho rígido, braço rígido | жёсткая вставка |
| cara de la unión | joint face | face do nó | грань узла |
| diafragma rígido (`diafragma`, `Diafragma`) | rigid diaphragm | diafragma rígido | жёсткий диск перекрытия |
| nudo maestro / esclavo (`maestro`, `esclavos`) | master / slave node | nó mestre / escravo | главный / подчинённый узел |
| piso | story, floor | pavimento, andar | этаж |
| modelo físico (`ModeloFisico`, `fisico`) | physical model | modelo físico | физическая модель |
| modelo analítico, modelo de cálculo (`ModeloCalculo`) | analytical model | modelo analítico | расчётная модель |
| idealización, generar el modelo de cálculo (`idealizacion`, `generar`, `modelo_calculo`) | analytical model generation, idealization | idealização, geração do modelo analítico | идеализация, построение расчётной модели |
| esfuerzos por elemento (`ModeloCalculo.resumen`, *Por elemento*) | member forces mapped to each physical element | esforços por elemento | усилия по элементам |
| el edificio manda; proyecto con edificio (`Proyecto.es_edificio`, `calcular_edificio`, `resultado_edificio`) | building-driven project | projeto com edifício | проект со зданием |
| cálculo del edificio: combinaciones propias y modal (`edificio.json`, `editar_edificio`, `combinaciones_edificio`, `masa_edificio`, `calcular_modal_edificio`) | building analysis settings: own load combinations and modal analysis | cálculo do edifício: combinações próprias e análise modal | настройки расчёта здания: собственные сочетания и модальный анализ |
| combinación resuelta junto con el modelo (`resolver(combinaciones=)`, `diagrama_combinado`) | load combination solved with the model (exact diagrams) | combinação resolvida com o modelo | сочетание, решаемое вместе с моделью |
| masa del análisis modal (`masa_por_defecto`, `FACTORES_MASA`) | seismic mass source (effective seismic weight) | massa da análise modal | источник масс для модального анализа |
| mostrar edificio, cálculo o ambos (`Vista3D.mostrar`, `escena3d.MOSTRAR`) | show building, analysis model or both | mostrar edifício, cálculo ou ambos | показать здание, расчётную модель или обе |
| columna ancha equivalente | equivalent wide column, wall-column | pilar-parede equivalente | эквивалентная широкая колонна |
| nivel (`nivel`) | elevation, level | cota, nível | отметка |
| planta (`PlantaEdificio`, gestor de plantas) | floor plan; story (in the floor manager) | planta; pavimento | план этажа; этаж |
| altura de entrepiso, entrepiso | story height, floor-to-floor height | pé-direito estrutural, altura entre pisos | высота этажа |
| eje de replanteo (`ejes`) | grid line | eixo (de locação) | разбивочная ось |
| grilla de ejes (`agregar_grilla`) | grid (of grid lines) | malha de eixos | сетка осей |
| generación automática (`generacion`) | automatic generation | geração automática | автоматическая генерация |
| paño (`panos`) | bay, panel enclosed by beams | painel, vão fechado | ячейка, замкнутый пролёт |
| revisión de geometría (`revision_geometria`, `revisar_geometria`) | geometry check | verificação de geometria | проверка геометрии |
| nudos cercanos, fusionar nudos (`fusionar_nudos`) | near-coincident nodes, merge nodes | nós próximos, fundir nós | близкие узлы, объединение узлов |
| tolerancia (`tolerancia`) | tolerance | tolerância | допуск |
| elegir con ventana, con cruce (`en_rectangulo`, `cruce`) | window selection, crossing selection | seleção por janela, por cruzamento | выбор рамкой, секущей рамкой |
| (varios) (`VARIOS`) | (varies), multiple values | (vários) | (разные) |
| elegir por filtro (`filtrar`) | select by filter | selecionar por filtro | выбор по фильтру |
| mover, copiar, punto base (`mover`, `copiar`) | move, copy, base point | mover, copiar, ponto base | переместить, копировать, базовая точка |
| punto fijo de la columna (`fijo`, `centro_columna`) | column insertion point (center, face, corner) | ponto de inserção do pilar | точка привязки колонны |
| excentricidad de la columna (`excentricidad`) | column eccentricity (offset from insertion point to axis) | excentricidade do pilar | эксцентриситет колонны |
| losa (`losas`, `maciza`) | slab (solid) | laje (maciça) | плита (сплошная) |
| hueco (`huecos`, `agregar_hueco`) | slab opening | abertura (furo) na laje | проём в плите |
| muro (`muros`) | wall | parede, pilar-parede | стена |
| contorno (`contorno`) | outline, boundary | contorno | контур |
| espesor (`espesor`) | thickness | espessura | толщина |

## Apoyos y vínculos · Supports and releases

| Español (código) | English | Português | Русский |
|---|---|---|---|
| apoyo, apoyar (`apoyar`) | support, to restrain | apoio, apoiar | опора, закрепить |
| restricción (`restricciones`) | restraint | restrição | связь |
| empotramiento, empotrado | fixed support, fixed | engaste, engastado | жёсткая заделка |
| articulado fijo | pinned support | apoio fixo (articulado) | шарнирно-неподвижная опора |
| carrito | roller support | apoio móvel | шарнирно-подвижная опора |
| resorte, apoyo elástico (`resorte`) | spring, elastic support | mola, apoio elástico | упругая опора, пружина |
| articulación | hinge, pin | articulação, rótula | шарнир |
| liberación (`liberaciones`) | end release | liberação | освобождение связи |
| asentamiento, desplazamiento impuesto (`desplazamiento_impuesto`) | settlement, prescribed displacement | recalque, deslocamento imposto | осадка, заданное перемещение |
| mecanismo (`Mecanismo`) | mechanism (unstable structure) | mecanismo (hipostático) | механизм (изменяемая система) |
| vínculo con la fundación (`apoyo`: `empotrado`, `articulado`, `elastico`; `resortes`) | foundation support condition (fixed, pinned, springs) | vínculo com a fundação (engastado, articulado, elástico) | условие опирания на фундамент (заделка, шарнир, пружины) |
| articulada en la base / en la cabeza / en p1 / en p2 (`articulada_base`, `articulada_cabeza`, `articulada_p1`, `articulada_p2`) | pinned at the base / top / end 1 / end 2 (moment release) | articulada na base / no topo / na extremidade 1 / 2 | шарнир в основании / наверху / в начале / в конце |

## Cargas · Loads

| Español (código) | English | Português | Русский |
|---|---|---|---|
| carga | load | carga | нагрузка |
| carga nodal (`carga_nodal`) | nodal load | carga nodal | узловая нагрузка |
| carga uniforme (`carga_uniforme`) | uniformly distributed load | carga uniformemente distribuída | равномерно распределённая нагрузка |
| carga puntual (`carga_puntual`) | point load | carga concentrada | сосредоточенная сила |
| carga trapezoidal (`carga_trapezoidal`) | trapezoidal load | carga trapezoidal | трапециевидная нагрузка |
| carga parcial (`carga_parcial`) | partial load | carga parcial | нагрузка на части пролёта |
| momento concentrado (`carga_momento`) | concentrated moment | momento concentrado | сосредоточенный момент |
| carga térmica (`carga_termica`) | thermal load | ação térmica | температурное воздействие |
| caso de carga (`caso`, `CasoCarga`) | load case | caso de carga | загружение |
| combinación (`combinar`, `Combinacion`) | load combination | combinação de ações | сочетание нагрузок |
| factor de mayoración (`factores`) | load factor | coeficiente de ponderação | коэффициент надёжности по нагрузке |
| cargas equivalentes | equivalent (fixed-end) loads | cargas nodais equivalentes | эквивалентные узловые нагрузки |
| peso propio (`peso_propio`) | self-weight | peso próprio | собственный вес |
| carga permanente (`permanente`) | superimposed dead load | carga permanente | постоянная нагрузка |
| sobrecarga de uso (`sobrecarga`) | live load | sobrecarga de utilização | полезная (временная) нагрузка |
| sobrecarga de techo o de cubierta (`techo`, caso `Lr`) | roof live load | sobrecarga de cobertura | временная нагрузка на покрытие |
| nieve (`nieve`, caso `S`) | snow load | neve | снеговая нагрузка |
| viento (`viento`, casos `Wx` y `Wy`) | wind load | vento | ветровая нагрузка |
| empuje de suelo (`empuje`, caso `H`) | lateral earth pressure | empuxo de terra | боковое давление грунта |
| lado del suelo (`lado_suelo`) | retained soil side | lado do solo | сторона грунта |
| peso específico (`peso`) | unit weight | peso específico | удельный вес |
| cargas por planta | floor loads | cargas por pavimento | нагрузки на этаж |
| carga en planta (`cargas` de `fisico.json`): puntual, lineal, en zona (U19) | plan load: point, line, area (patch) load | carga em planta: pontual, linear, em área | нагрузка в плане: сосредоточенная, линейная, на участке |
| tabique (carga lineal sobre la losa) | partition wall (line load on the slab) | parede divisória (carga linear na laje) | перегородка (линейная нагрузка на плиту) |
| área tributaria, zona tributaria (`area_tributaria`, `ZonaTributaria`) | tributary area | área de influência | грузовая площадь |
| reparto de cargas (`repartir_cargas`, `nervi.reparto`) | load distribution, load takedown | distribuição de cargas | распределение нагрузок |
| destino, uso del local (`destinos` de `fisico.json`, `nervi.usos`) | occupancy, use | uso, destinação | назначение помещения |
| reducción de la sobrecarga por área de influencia (`KLL`, `factor_reduccion_sobrecarga`) | live load reduction | redução da sobrecarga | снижение полезной нагрузки |
| área de influencia de una columna | influence area, tributary area of a column | área de influência | грузовая площадь колонны |
| predimensionado (`nervi.predimensionado`) | preliminary design, member sizing | pré-dimensionamento | предварительный подбор сечений |
| altura mínima (losas y vigas) | minimum thickness (depth) | altura mínima | минимальная высота |
| borde apoyado, borde libre | supported edge, free edge | borda apoiada, borda livre | опёртый край, свободный край |

## Análisis y resultados · Analysis and results

| Español (código) | English | Português | Русский |
|---|---|---|---|
| analizar, resolver (`resolver`) | analyze, solve | analisar, resolver | рассчитать, решить |
| matriz de rigidez (`rigidez_local`) | stiffness matrix | matriz de rigidez | матрица жёсткости |
| rigidez | stiffness | rigidez | жёсткость |
| ensamblaje | assembly | montagem | сборка (ансамблирование) |
| número de condición (`condicion`) | condition number | número de condição | число обусловленности |
| mal condicionada (`MalCondicionada`, `CondicionamientoError`) | ill-conditioned | mal condicionada | плохо обусловленная |
| refinamiento iterativo (`Refinamiento`) | iterative refinement | refinamento iterativo | итерационное уточнение |
| resultados (`Resultados`) | results | resultados | результаты |
| desplazamiento (`desplazamientos`) | displacement | deslocamento | перемещение |
| giro (`rz`) | rotation | rotação | угол поворота |
| reacción (`reacciones`) | reaction | reação de apoio | опорная реакция |
| fuerzas de extremo (`fuerzas_extremo`) | member end forces | esforços nas extremidades | концевые усилия |
| esfuerzo axil (`N`) | axial force | esforço normal | продольная сила |
| esfuerzo cortante (`V`) | shear force | esforço cortante | поперечная сила |
| momento flector (`M`) | bending moment | momento fletor | изгибающий момент |
| momento torsor, torsor (`T`) | torque, twisting moment | momento torçor | крутящий момент |
| diagrama (`diagrama`) | diagram | diagrama | эпюра |
| deformada | deflected shape | deformada | деформированная схема |
| deformada muestreada (`Deformada3D`, `deformada_3d`) | sampled deflected shape | deformada amostrada | деформированная схема по точкам |
| tramo de barra (`n_tramos`) | member segment | trecho de barra | участок стержня |
| emular (la deformada) | animate (the deflected shape) | animar (a deformada) | анимировать (деформированную схему) |
| fase (de la emulación) | phase (of the animation) | fase (da animação) | фаза (анимации) |
| flecha | deflection | flecha | прогиб |
| envolvente (`envolvente`) | envelope | envoltória | огибающая |
| masa (`masa_nodal`, `masa_lineal`) | mass | massa | масса |
| masa concentrada / consistente (`TipoMasa`) | lumped / consistent mass | massa concentrada / consistente | сосредоточенная / согласованная масса |
| análisis modal (`modal`) | modal analysis | análise modal | модальный анализ |
| modo, forma modal (`modos`) | mode, mode shape | modo, forma modal | форма колебаний |
| periodo (`periodos`) | period | período | период |
| frecuencia circular (`omegas`) | circular frequency | frequência angular | круговая частота |
| factor de participación (`factores_participacion`) | participation factor | fator de participação | коэффициент участия |
| masa modal efectiva (`masas_efectivas`) | effective modal mass | massa modal efetiva | эффективная модальная масса |
| espectro de respuesta (`espectro`) | response spectrum | espectro de resposta | спектр ответа |
| espectro de diseño (`EspectroAsce7_16`) | design response spectrum | espectro de projeto | расчётный спектр |
| coeficiente sísmico (`cs`) | seismic response coefficient | coeficiente sísmico | сейсмический коэффициент |
| escalado del cortante basal (`escalado`) | base shear scaling | escalonamento do cortante basal | масштабирование базовой сдвигающей силы |
| combinación direccional (`CombinacionDireccional`) | directional combination (100-30 rule) | combinação direcional | комбинирование направлений |
| sismo de diseño (`Sismo3d`, `ResultadoSismo3D`) | design earthquake response | sismo de projeto | расчётное сейсмическое воздействие |
| aceleración espectral (`Sa`, `aceleraciones`) | spectral acceleration | aceleração espectral | спектральное ускорение |
| amortiguamiento (`amortiguamiento`) | damping ratio | amortecimento | демпфирование |
| combinación modal SRSS / CQC (`combinacion`) | SRSS / CQC modal combination | combinação modal SRSS / CQC | сочетание форм SRSS / CQC |
| cortante basal (`cortante_basal`) | base shear | cortante basal | сдвигающая сила в основании |
| inercias (`inercias`, `M φ`) | modal inertia forces | forças de inércia modais | инерционные силы формы |
| centro de masa (`centro_masa`) | center of mass | centro de massa | центр масс |
| centro de rigidez | center of rigidity, center of stiffness | centro de rigidez | центр жёсткости |
| deriva de piso (`derivas`, `deriva_x`) | story drift ratio | deslocamento relativo entre pavimentos (drift) | относительный межэтажный перекос |
| masa participante (`masa_participante`) | mass participation ratio | massa participante | доля участвующей массы |
| dinámica del pórtico plano (`dinamica_plana`) | plane frame dynamics | dinâmica do pórtico plano | динамика плоской рамы |
| memoria de cálculo (`memoria`, `memoria_de_calculo`) | calculation report, design report | memória de cálculo | расчётная записка |
| plantilla (`plantilla.toml`) | template | modelo, template | шаблон |
| capítulo de la memoria (`Capitulo`) | report chapter, section | capítulo | раздел, глава |
| ordenadas del diagrama (`ordenadas`, `signo_ordenadas`) | diagram ordinates (hatching) | ordenadas do diagrama | ординаты эпюры (штриховка) |
| trazo discontinuo (`trazos`) | dashed line | linha tracejada | штриховая линия |
| eje de proyecto (`ejes_proyecto`) con su burbuja | grid line with its bubble | eixo de projeto com seu balão | разбивочная ось с маркой |

## Diseño y normas · Design and codes

| Español (código) | English | Português | Русский |
|---|---|---|---|
| diseño, dimensionamiento | design, member sizing | dimensionamento | конструирование, подбор сечений |
| norma (`normas`) | design code, standard | norma | нормы проектирования |
| familia de norma (`FAMILIAS`: cargas, hormigón, acero) | code family | família de normas | группа норм |
| norma activa (`activas`, `norma_hormigon`) | active code | norma ativa | действующие нормы проекта |
| registro de normas (`registrar`, `obtener`) | code registry | registro de normas | реестр норм |
| norma de hormigón (`NormaHormigon`, `Aci318_19`) | concrete design code (Rust trait) | norma de concreto | нормы по железобетону |
| verificación | verification | verificação | верификация |
| hormigón armado | reinforced concrete | concreto armado | железобетон |
| acero | steel | aço | сталь |
| perfil I de doble simetría, laminado, soldado (`aisc360.PerfilI`), acuerdo | doubly symmetric I-shape, rolled, welded (built-up), fillet | perfil I duplamente simétrico, laminado, soldado, raio de concordância | двутавр с двумя осями симметрии, прокатный, сварной, галтель |
| pandeo lateral-torsional (`Lb`, `Lp`, `Lr`, `Cb`) | lateral-torsional buckling | flambagem lateral com torção | изгибно-крутильная потеря устойчивости |
| pandeo local del ala, alma esbelta, ancho efectivo (`Ae`) | flange local buckling, slender web, effective width | flambagem local da mesa, alma esbelta, largura efetiva | местная потеря устойчивости полки, гибкая стенка, эффективная ширина |
| resistencia nominal, disponible; LRFD (`φ Rn`), ASD (`Rn/Ω`) | nominal, available strength; LRFD, ASD | resistência nominal, disponível; LRFD, ASD | номинальная, расчётная несущая способность; LRFD, ASD |
| armadura (`As`, `As_comp`) | reinforcement (tension / compression steel) | armadura | арматура |
| barra de armadura, diámetro (`diametros`) | reinforcing bar, bar size | barra, bitola | арматурный стержень, диаметр |
| estribo (`Estribos`, `elegir_estribos`) | stirrup | estribo | хомут |
| recubrimiento | concrete cover | cobrimento | защитный слой бетона |
| altura útil (`d`) | effective depth | altura útil | рабочая высота сечения |
| separación libre (`s_libre`) | clear spacing | espaçamento livre | расстояние в свету |
| capa de barras (`capas`) | bar layer | camada | ряд арматуры |
| flexión (`armadura_flexion`) | flexure, bending | flexão | изгиб |
| resistencia de diseño (`phiMn`) | design strength | resistência de cálculo | расчётная прочность |
| factor de reducción (`phi`) | strength reduction factor | coeficiente de minoração | коэффициент снижения прочности |
| sección crítica | critical section | seção crítica | расчётное сечение |
| flecha inmediata / diferida (`delta_D`, `delta_diferida`) | immediate / long-term deflection | flecha imediata / diferida | мгновенный / длительный прогиб |
| inercia efectiva / fisurada (`Ie`, `Icr`) | effective / cracked moment of inertia | inércia efetiva / fissurada | эффективный / трещинообразованный момент инерции |
| momento de fisuración (`Mcr`) | cracking moment | momento de fissuração | момент трещинообразования |
| carga sostenida (`fraccion_sostenida`) | sustained load | carga de longa duração | длительная нагрузка |
| control de fisuración (`verificar_fisuracion`) | crack control | controle de fissuração | контроль трещин |
| longitud de desarrollo / anclaje (`ld`) | development length | comprimento de ancoragem | длина анкеровки |
| gancho normal (`gancho_normal`, `ldh`) | standard hook | gancho padrão | стандартный крюк |
| empalme por yuxtaposición (`empalme_traccion`) | lap splice | emenda por traspasse | нахлёсточное соединение |
| armadura de piel | skin reinforcement | armadura de pele | поверхностная арматура |
| armado de una viga (`armados`, `editar_armado`): todas sus barras y estribos, barra por barra | reinforcement layout, bar detailing | detalhamento da armadura | армирование балки (раскладка стержней) |
| armadura positiva / negativa (`positiva`, `negativa`): inferior de los tramos / superior en los apoyos | bottom (positive) / top (negative) reinforcement | armadura positiva / negativa | нижняя (пролётная) / верхняя (опорная) арматура |
| armadura de montaje (`montaje`): barras de esquina que sostienen los estribos | hanger bars, top erection bars | armadura de montagem, porta-estribos | монтажная арматура |
| refuerzo (`refuerzo_inferior`, `refuerzo_superior`): barras que se suman en un tramo | additional bars | armadura de reforço | дополнительная арматура |
| marca de una barra (`marca`) | bar mark | posição (número da barra) | марка стержня |
| capa (`capa`) | layer | camada | ряд арматуры |
| envolvente desplazada (decalaje, §9.7.3.3) | shifted moment envelope (bar extension past cutoff) | decalagem do diagrama | сдвинутая огибающая моментов |
| corte de una barra / sección de control (`cortar`) | bar cutoff / section cut | corte da barra / seção de controle | обрыв стержня / контрольное сечение |
| flexocompresión biaxial | biaxial bending with axial load | flexo-compressão oblíqua | косое внецентренное сжатие |
| diagrama de interacción (`diagrama_interaccion`) | interaction diagram | diagrama de interação | диаграмма взаимодействия |
| cuantía (`cuantia`, `ρ`) | reinforcement ratio | taxa de armadura | коэффициент армирования |
| esbeltez (`esbeltez`, `k·lu/r`) | slenderness (ratio) | esbeltez | гибкость |
| segundo orden, P-Δ (`segundo_orden`, `pdelta`) | second-order, P-delta | segunda ordem, P-Δ | второй порядок, P-Δ |
| primer orden (`primer_orden`) | first-order (analysis) | primeira ordem | первый порядок |
| amplificación (`amplificacion`) | amplification (factor) | amplificação | коэффициент увеличения |
| matriz geométrica (`geometrica`, `Kg`) | geometric stiffness matrix | matriz de rigidez geométrica | геометрическая матрица жёсткости |
| pandeo, carga crítica (`pandeo`, `λ`) | buckling, critical load | flambagem, carga crítica | потеря устойчивости, критическая нагрузка |
| índice de estabilidad del piso (`estabilidad`, `Q`) | story stability index | índice de estabilidade do pavimento | показатель устойчивости этажа |
| pandeo `k` de una columna (`pandeo`, `[kx, ky]`) | effective length factor | coeficiente de flambagem, comprimento efetivo | коэффициент расчётной длины |
| tramo de columna (`tramos`, `tramos_columna`): parte de sección constante entre dos pisos | column segment (lift) | trecho do pilar | участок колонны |
| magnificación de momentos (`factor_magnificacion`, `δ`) | moment magnification | amplificação de momentos | увеличение моментов (учёт продольного изгиба) |
| longitud libre (`lu`) | unsupported length | comprimento livre | свободная длина |
| pórtico desplazable / no desplazable (`desplazable`) | sway / nonsway frame | pórtico deslocável / indeslocável | рама со смещаемыми / несмещаемыми узлами |
| razón demanda/capacidad (`razon`) | demand/capacity ratio | razão solicitação/resistência | коэффициент использования |
| zuncho (`zunchada`) | spiral reinforcement | cinta helicoidal, espiral | спиральная арматура |
| elemento (`Elemento`), viga, columna | member, beam, column | elemento, viga, pilar | элемент, балка, колонна |
| diseñador (`DISENADORES`) | designer (design function per member type) | dimensionador | функция расчёта элемента |
| relación solicitación / resistencia (`relacion`) | demand / capacity ratio | razão solicitação / resistência | коэффициент использования |
| cumple / no cumple (`cumple`) | passes / fails | atende / não atende | выполняется / не выполняется |
| sección equivalente (`seccion_equivalente`) | equivalent rectangular section | seção equivalente | эквивалентное сечение |
| huella del modelo (`modelo_sha256`) | model fingerprint (hash) | impressão digital do modelo | отпечаток модели |
| zapata aislada (`Zapata`, `nervi.design.zapatas`), base | isolated (spread) footing | sapata isolada | отдельный фундамент (столбчатый) |
| tensión admisible del suelo (`q_adm`), tensión de contacto | allowable soil (bearing) pressure, contact pressure | tensão admissível do solo, tensão de contato | допускаемое давление на грунт, контактное давление |
| despegue (`fraccion` de contacto) | uplift (partial contact), tensionless soil | descolamento (contato parcial) | отрыв подошвы (частичный контакт) |
| núcleo central | kern | núcleo central | ядро сечения |
| punzonado (`Punzonado`), perímetro crítico (`b0`) | punching (two-way) shear, critical perimeter | punção, perímetro crítico | продавливание, расчётный периметр |
| cortante en una dirección | one-way (beam) shear | cisalhamento unidirecional | поперечная сила (одностороннее действие) |
| banda central (`Banda`, `γs`) | central band (short-direction reinforcement) | faixa central | центральная полоса армирования |
| largo de anclaje recto / con gancho (`ld`, `ldh`) | development length, straight / hooked | comprimento de ancoragem reto / com gancho | длина анкеровки прямая / с крюком |

## Verbos y palabras frecuentes en el código · Common words in the code

| Español | English | Português | Русский |
|---|---|---|---|
| agregar | add | adicionar | добавить |
| abrir / guardar | open / save | abrir / salvar | открыть / сохранить |
| validar | validate | validar | проверить |
| generar | generate | gerar | сгенерировать |
| calcular | compute | calcular | вычислить |
| actualizar | update | atualizar | обновить |
| error | error | erro | ошибка |
| aviso | warning | aviso | предупреждение |
| ventana / vista / tabla | window / view / table | janela / vista / tabela | окно / вид / таблица |
| visor 3D (`vista3d`) / escena (`escena3d`) | 3D viewer / scene | visualizador 3D / cena | 3D-просмотрщик / сцена |
| flecha / relleno / etiqueta | arrow / fill / label | seta / preenchimento / rótulo | стрелка / заливка / подпись |
| visor único / vista de frente | single viewer / front view | visualizador único / vista de frente | единый просмотр / вид спереди |
| cámara (`camara3d`) / acimut / elevación | camera / azimuth / elevation | câmera / azimute / elevação | камера / азимут / угол возвышения |
| girar (giro tipo plato) / centro de giro | orbit (turntable) / orbit pivot | girar (giro tipo prato) / centro de giro | вращать (поворотный стол) / центр вращения |
| brújula de vistas (`brujula`) | view compass | bússola de vistas | компас видов |
| cubo de vistas / zona (cara, arista, esquina) / anillo | view cube / zone (face, edge, corner) / ring | cubo de vistas / zona (face, aresta, canto) / anel | куб видов / зона (грань, ребро, угол) / кольцо |
| vista inicial / girar en planta | home view / rotate in plan | vista inicial / girar em planta | исходный вид / поворот в плане |
| pantalla de carga (`pantalla_carga`) | splash screen | tela de carregamento | заставка при запуске |
| distribución de fábrica | default layout | distribuição padrão | раскладка по умолчанию |
| proyección paralela / perspectiva | parallel / perspective projection | projeção paralela / perspectiva | параллельная / перспективная проекция |
| encuadrar / capturar | fit the view / render to an image | enquadrar / capturar | вписать вид / сохранить снимок |
| prueba | test | teste | тест |

## Proyecto · Project

| Español | English | Português | Русский |
|---|---|---|---|
| aporte | contribution | contribuição | вклад |
| bitácora (`docs/bitacora/`) | contribution log | diário de contribuições | журнал вкладов |
| estado (`docs/ESTADO.md`) | current status | estado atual | текущее состояние |
| hoja de ruta | roadmap | roteiro | дорожная карта |
| especificación técnica | technical specification | especificação técnica | техническое задание |
| buen primer aporte (`buen-primer-aporte`) | good first issue | boa primeira contribuição | хорошая первая задача |
| proyecto académico (`proyecto-academico`) | academic project | projeto acadêmico | учебный проект |
| tesis posible (`tesis-posible`) | possible thesis | tese possível | возможная тема диссертации |
| tema de la interfaz (`Tema`, `estilo.aplicar`), claro / oscuro | UI theme, light / dark | tema da interface, claro / escuro | тема интерфейса, светлая / тёмная |
| enganche (`nervi.enganche`, `IndiceEnganche`): extremo, medio, cruce, perpendicular, sobre el elemento, polar, prolongación, cruce de guías, grilla | object snap: endpoint, midpoint, intersection, perpendicular, nearest, polar, extension, extension intersection, grid | snap (captura de ponto): extremidade, ponto médio, interseção, perpendicular, mais próximo, polar, extensão, interseção de guias, grade | объектная привязка: конечная точка, середина, пересечение, перпендикуляр, ближайшая, полярная, продолжение, пересечение направляющих, сетка |
| botones rápidos (`ventana.botones_rapidos`): Guardar, Abrir, Deshacer y Rehacer junto al logo | quick access buttons | botões de acesso rápido | кнопки быстрого доступа |
| zoom, paneo, encuadrar (`nervi.gui.navegacion`, `Camara`) | zoom, pan, zoom to fit | zoom, deslocar, enquadrar | масштаб, панорамирование, показать всё |
| panel acoplable, acoplar, desacoplar (`nervi.gui.paneles`) | dock widget, dock, undock (float) | painel acoplável, acoplar, desacoplar | закрепляемая панель, закрепить, открепить |
| barra de título propia, botones de la ventana (`nervi.gui.marco`) | custom title bar, window controls | barra de título própria, botões da janela | собственный заголовок окна, кнопки окна |
| distribución (de los paneles) | layout (workspace) | disposição (dos painéis) | раскладка панелей |
| calco (`calco.json`, `Proyecto.editar_calco`, `importar_edificio`): capas de un DXF que se ven detrás de una planta para dibujar encima | underlay, xref background | calco, referência de fundo (xref) | подложка (внешняя ссылка) |
| tipo de proyecto (`Documento.tipo`, `formato.TIPOS`): edificio (`"edificio"`), estructura de barras (`"barras"`) | project type: building, frame structure | tipo de projeto: edifício, estrutura de barras | тип проекта: здание, стержневая система |
| modelo físico / modelo analítico (*Mostrar* Físico · Analítico · Ambos) | physical model / analytical model | modelo físico / modelo analítico | физическая модель / расчётная (аналитическая) модель |
| etapa (`nervi.gui.etapas`): Modelo, Cargas, Cálculo, Dimensionamiento, Memoria | (work) stage: model, loads, analysis, design, report | etapa: modelo, cargas, cálculo, dimensionamento, memorial | этап: модель, нагрузки, расчёт, армирование, пояснительная записка |
| preferencias (`ajustes.Preferencias`, `PREFERENCIAS`) | preferences (per user) | preferências | настройки пользователя |
| configuración del proyecto (`ConfiguracionProyecto`) | project settings | configuração do projeto | параметры проекта |
| apartado (de los ajustes) | settings section | seção (das configurações) | раздел настроек |
| barra lateral de menús (`riel`) | side menu bar (icon rail) | barra lateral de menus | боковая панель меню |
| proyectos recientes (`recientes`) | recent projects | projetos recentes | недавние проекты |
| diámetros permitidos para columnas (`diametros_columna`) | allowed column bar sizes | bitolas permitidas para pilares | допустимые диаметры для колонн |
| datos del proyecto, carátula (`proyecto.json`, `para_caratula`) | project data, cover page | dados do projeto, capa | данные проекта, титульный лист |
| banco de tiempos (`scripts/medir_diseno.py`), pórtico de referencia | benchmark, reference frame | benchmark, pórtico de referência | замер времени, эталонная рама |
| comparación cruzada (`test_columna_rust.py`) | cross-check test | comparação cruzada | перекрёстная проверка |
| armadura candidata (`elegir_armadura`) | candidate reinforcement layout | armadura candidata | вариант армирования |
| proyecto sin interfaz (`nervi.proyecto.Proyecto`), evento (`suscribir`) | headless project, event | projeto sem interface, evento | проект без интерфейса, событие |
| resultados a precisión completa (`nervi.resultados`), huella del modelo (`huella_modelo`) | full-precision results, model fingerprint | resultados com precisão completa, impressão digital do modelo | результаты с полной точностью, отпечаток модели |
| deshacer, rehacer (`Proyecto.deshacer`, `rehacer`), cambio (`Cambio`) | undo, redo, change | desfazer, refazer, alteração | отменить, повторить, изменение |
| propuesta (`Proyecto.proponer`, `aplicar`, `descartar`), origen | proposal (propose, apply, discard), source | proposta (propor, aplicar, descartar), origem | предложение (предложить, применить, отклонить), источник |
| historial (módulo `historial` del `.nrv`), resumen de cambios (`resumir_cambios`) | change log, change summary | histórico, resumo de alterações | журнал изменений, сводка изменений |
| agente de IA, servidor MCP (`nervi-mcp`), herramienta de consulta (`nervi.ia.herramientas`) | AI agent, MCP server, query tool | agente de IA, servidor MCP, ferramenta de consulta | ИИ-агент, MCP-сервер, инструмент запроса |
| lote de operaciones (`nervi.ia.operaciones`), proyecto propio del agente (`nervi-mcp --editar`, `FuenteTrabajo`) | batch of operations, agent's own project | lote de operações, projeto próprio do agente | пакет операций, собственный проект агента |
| receta del agente (*prompt* de MCP, `nervi.ia.recetas`) | prompt (MCP prompt template) | receita (*prompt* de MCP) | шаблон запроса (MCP prompt) |
| importar DXF (`nervi.importar.dxf`), capa, tolerancia | DXF import, layer, tolerance | importar DXF, camada, tolerância | импорт DXF, слой, допуск |
| canal local (`nervi.ia.canal`), conectar con mi IA, secreto | local channel, connect my AI, secret token | canal local, conectar minha IA, segredo | локальный канал, подключить мой ИИ, секретный токен |
| configurar en mi IA (`nervi.ia.clientes`, `DialogoConfigurarIA`), IA local gratuita | set up in my AI, free local AI | configurar na minha IA, IA local gratuita | настроить в моём ИИ, бесплатный локальный ИИ |
