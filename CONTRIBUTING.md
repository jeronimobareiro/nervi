# Cómo contribuir a Nervi

Gracias por querer aportar. Nervi es software libre (GPL-3.0-or-later) y está pensado para que estudiantes, docentes, investigadores e ingenieros lo mejoren entre todos. Este documento explica cómo.

Al participar aceptás el [Código de conducta](CODE_OF_CONDUCT.md). Las reglas de decisión están en [`GOVERNANCE.md`](GOVERNANCE.md).

## Formas de aportar

- **Reportar un error, un faltante o una idea.** Hay tres plantillas de issue: *Algo falla* (un resultado incorrecto o un error, con los pasos para reproducirlo y el valor esperado con su fuente), *Le falta a Nervi* (algo que un proyecto concreto pidió y Nervi no permite, con el caso de ejemplo, el recurso provisorio que usaste y la norma) e *Idea* (una propuesta concreta). Las ideas que todavía están verdes se conversan en [Discussions](https://github.com/jeronimobareiro/nervi/discussions). Si el error puede afectar una estructura real, seguí [`SECURITY.md`](SECURITY.md).
- **Agregar un caso de verificación.** Un ejemplo resuelto de un libro o una solución analítica es un aporte valioso aunque no toques el motor: es un archivo de texto en [`verification/`](verification/README.md).
- **Implementar una funcionalidad.** Mirá los issues marcados `buen-primer-aporte` (tareas acotadas), `proyecto-academico` (del tamaño de un trabajo práctico, final o práctica profesional) o `tesis-posible` (temas para una tesis de grado o posgrado). El plan con hitos y tareas está en [`docs/hoja-de-ruta.md`](docs/hoja-de-ruta.md), y el orden en que conviene tomarlas, en su [cronograma de tareas encadenadas](docs/hoja-de-ruta.md#cronograma-de-tareas-encadenadas).
- **Mejorar la documentación o el material didáctico.** Ejemplos, notebooks y traducciones son bienvenidos.
- **Revisar un módulo normativo.** Si sos ingeniero estructural o docente, tu revisión es la condición para que un módulo de diseño deje de ser experimental.

Antes de un cambio grande, abrí un issue para conversarlo; así evitamos trabajo duplicado.

## Preparar el entorno

Requisitos: Rust estable y Python ≥ 3.10.

```bash
python -m venv .venv && source .venv/bin/activate
pip install maturin pytest ruff
maturin develop --release
pytest
cargo test -p nervi-core
```

## Reglas para el código

1. **Toda fórmula lleva su fuente** en un comentario: norma con edición y artículo, libro con página, o la derivación. Ejemplo: `// ACI 318-19 §9.6.1.2`.
2. **Toda funcionalidad llega con su prueba de verificación** en `verification/`, `crates/nervi-core/tests/` o `tests/`, comparada contra una solución cerrada o un ejemplo publicado.
3. **No se borran ni se desactivan pruebas** para que algo pase.
4. **No se cambia la convención de signos ni el contrato de datos** sin subir `VERSION_CONTRATO` y documentarlo ([`docs/convenciones.md`](docs/convenciones.md), [`docs/contrato-datos.md`](docs/contrato-datos.md)).
5. **Idioma:** español en código, comentarios y documentación técnica. Los issues, PR y conversaciones pueden escribirse en español, inglés, portugués o ruso, y se responde en el idioma de quien escribe. Si un aporte trae nombres en otro idioma, en la revisión se adaptan con ayuda del [glosario](docs/glosario.md).
6. **Encabezado de licencia** en cada archivo nuevo de código:
   - Rust: `// SPDX-License-Identifier: GPL-3.0-or-later`
   - Python: `# SPDX-License-Identifier: GPL-3.0-or-later`
7. **Rendimiento primero.** Todo cálculo que recorra barras, nudos, combinaciones, estaciones o puntos (análisis, diseño, envolventes, diagramas de interacción, búsqueda de armaduras) va en Rust (`nervi-core`) y se expone a Python por `nervi-py` con la misma API. Python queda para la interfaz, la memoria PDF, el formato `.nrv`, los ejemplos y los prototipos. Un prototipo en Python pasa a Rust antes de llegar a la interfaz o en cuanto se mide que pesa en un modelo grande. Toda migración u optimización se mide antes y después con el banco de tiempos (`python scripts/medir_diseno.py --guardar antes.json` en `main` y `--comparar antes.json` con tu cambio), informa los tiempos en el PR y pasa las mismas pruebas de verificación. El reparto de las losas a las vigas tiene su propio banco, `python scripts/medir_reparto.py`, el enganche del dibujo con el mouse el suyo, `python scripts/medir_enganche.py`, el modelo de cálculo generado desde el edificio, `python scripts/medir_modelo_calculo.py`, la verificación de barras de acero, `python scripts/medir_acero.py`, el predimensionado, `python scripts/medir_predimensionado.py`, el sismo modal espectral, `python scripts/medir_sismo.py`, y las zapatas, `python scripts/medir_zapatas.py`. **Exactitud intocable:** ninguna migración ni optimización baja tolerancias, iteraciones de convergencia ni exactitud. Tiene que dar exactamente los mismos resultados: la misma armadura y el mismo estado en cada elemento y los mismos números salvo el redondeo de la aritmética de doble precisión (`--comparar` con su tolerancia por defecto, 1e-12 relativa).
8. **Interfaz con un único sistema de diseño.** Todo control nuevo de `nervi.gui` toma su estilo de [`estilo.py`](python/nervi/gui/estilo.py), sin colores sueltos ni aspecto nativo antiguo, y sigue la [línea de diseño de la interfaz](docs/diseno-interfaz.md): tema claro por defecto y tema oscuro de la marca. Los íconos salen del [catálogo de íconos](docs/iconos.md) (`nervi/gui/iconos.py`), que ya reserva los de las fases futuras; si falta uno, se suma ahí. Para un cambio de diseño, mostrá antes una muestra visual (captura o maqueta) en el issue o el PR y acordala.
9. **Todo entra en una etapa.** Cada implementación nueva de la interfaz se incorpora a la lógica de etapas *Modelo › Cargas › Cálculo › Dimensionamiento* ([`nervi/gui/etapas.py`](python/nervi/gui/etapas.py)): se dice en qué etapa se ve y solo aparece ahí; Cálculo y Dimensionamiento no editan. Los botones de las barras llevan solo su ícono del catálogo, con el nombre en la ayuda emergente; la etapa activa muestra también su nombre. Ver [`docs/diseno-interfaz.md`](docs/diseno-interfaz.md) §Etapas de trabajo. La [guía de interfaz](docs/interfaz.md) dice en qué zona de la ventana va cada cosa, qué patrón de interacción usa y lleva el registro de herramientas e íconos; los PR que tocan la interfaz completan su lista de control (sección **Interfaz** de la plantilla de PR).
10. **Documentación al día.** Ver [§Documentación al día](#documentación-al-día).
11. **Rust y Python seguros e idiomáticos.** Ver [§Rust y Python seguros](#rust-y-python-seguros).

Antes de enviar, corré y dejá en verde:

```bash
cargo fmt --all -- --check
cargo clippy --workspace --all-targets -- -D warnings
cargo test -p nervi-core
maturin develop --release && pytest
ruff check python tests examples scripts && ruff format --check python tests examples scripts
mypy
```

## Rust y Python seguros

Regla del proyecto (14/12/2026): Rust y Python se usan de la forma que cada lenguaje propone para evitar errores, sin artificios que simplifiquen el código a costa de las garantías por las que se eligieron. Lo que se puede controlar solo, lo controla el CI.

**Rust** (lints del espacio de trabajo en [`Cargo.toml`](Cargo.toml) `[workspace.lints]`, que cada crate hereda con `[lints] workspace = true`; la CI corre `clippy -D warnings`):

- **Nada de `unsafe`** (`unsafe_code = "forbid"`). Si alguna vez hiciera falta, se discute antes en un issue.
- **Sin `unwrap`, `expect`, `panic!`, `todo!`, `unimplemented!` ni `dbg!` en el código de producción.** Un dato del usuario que no sirve se propaga con `Result` (`ErrorNervi` en `nervi-core`, `PyResult` en `nervi-py`) para que Python reciba una excepción con un mensaje claro y la ventana no se cierre. Lo que es imposible por construcción se escribe con `let … else` o `if let` y un comentario que diga por qué no pasa. En las pruebas sí se usan (un `unwrap` que falla es la prueba que falla): `clippy.toml` los habilita en `#[cfg(test)]` y cada archivo de `crates/nervi-core/tests/` lo dice en su encabezado.
- **Sin conversiones numéricas con `as` que puedan truncar, perder el signo o dar la vuelta en silencio** (`cast_possible_truncation`, `cast_sign_loss`, `cast_possible_wrap`). Entre enteros, `T::try_from(x)` y se propaga el error (en `nervi-py`, `indice_i64` y `nudo_de_barra`). De coma flotante a entero, los ayudantes de [`nervi_core::numeros`](crates/nervi-core/src/numeros.rs) (`piso_i64`, `piso_usize`), que dejan escrito y probado qué pasa en los extremos y dan exactamente lo mismo que el `as` de antes. De entero a coma flotante (`usize as f64`) se permite: es exacto hasta 2⁵³.
- **Sin clonar ni usar `Rc<RefCell<…>>` para esquivar el verificador de préstamos** sin necesidad: se reorganizan los préstamos (campos por separado, índices, alcances más cortos).

**Python** (reglas de `ruff` en [`pyproject.toml`](pyproject.toml) y `mypy` en la CI):

- **Sin excepciones atrapadas a ciegas ni tragadas**: nada de `except:` (E722), `except Exception`/`BaseException` (BLE) ni `try`-`except`-`pass`/`continue` (S110, S112). Se atrapa la excepción concreta (por ejemplo `PackageNotFoundError`) o, en un borde que tiene que mostrarle el error a la persona o al agente (consola, panel, canal de IA), se atrapa todo **y se muestra**, con `# noqa: BLE001` y el motivo en la misma línea.
- **Sin `eval` ni `exec`** (S307, S102), salvo la consola de Python de la interfaz, que existe para eso.
- **Sin estado global mutable** (`global`, PLW0603) ni monkeypatching u otros trucos dinámicos que oculten errores.
- **Tipado explícito**: argumentos y retornos anotados en `python/`, `scripts/` y `examples/` (ANN; las pruebas no, porque pytest inyecta por nombre) y `mypy` sin errores (`[tool.mypy]` en `pyproject.toml`, versión fija en la CI). Un `# type: ignore` o un `# noqa` dicen qué regla callan (PGH).

**Excepciones y deuda.** Un atajo que debilite estas garantías se justifica por escrito en el PR (y con `#[allow(...)]` o `# noqa: REGLA` en el sitio más chico posible, con el motivo al lado) o no entra. Lo que ya estaba antes de la regla quedó listado como deuda en [`docs/ESTADO.md`](docs/ESTADO.md) §Deuda de Rust y Python seguros y en las listas de `pyproject.toml` (archivos sin anotar para ANN y módulos con errores para mypy). Las listas solo se achican: quien toca un archivo de la lista lo deja en regla y lo saca; no se agregan archivos nuevos.

## Propiedad intelectual: lo que no se puede subir

- **Código de programas comerciales** ni de proyectos con licencias incompatibles con GPL-3.0. Tampoco código obtenido por ingeniería inversa de programas propietarios ni lectores de sus formatos cerrados; para intercambiar modelos usamos IFC.
- **Textos, tablas o figuras copiados de normas** (ACI, AISC, Eurocódigos, ABNT, CIRSOC, etc.). Se implementa el método y se cita el artículo; no se transcriben párrafos ni se suben PDFs de normas.
- **Íconos, capturas o elementos gráficos** de otros programas.
- **Datos de clientes o modelos de proyectos reales** sin permiso, ni credenciales.
- Las dependencias nuevas deben tener una licencia de la lista de [`deny.toml`](deny.toml); el CI lo controla con `cargo-deny`.

No digas que Nervi está "certificado" o "aprobado" por un organismo normativo: decí que "implementa disposiciones de" la norma.

## Certificado de origen (DCO)

Cada commit tiene que estar firmado con el [Developer Certificate of Origin](https://developercertificate.org/): con la firma declarás que escribiste el aporte o que tenés derecho a donarlo bajo la licencia del proyecto. Se agrega con `git commit -s`, que añade la línea:

```
Signed-off-by: Tu Nombre <tu@correo>
```

El CI rechaza los PR con commits sin firma. Si sos estudiante o trabajás en una empresa o universidad, confirmá que tu reglamento o contrato te permite donar el código.

## Documentación al día

Cada aporte actualiza **en el mismo PR** los archivos informativos que cambian con él, para que quien llegue después sepa dónde está el proyecto sin leer el historial:

| Si tu aporte… | Actualizá |
|---|---|
| cambia lo que Nervi hace (funciones, API, interfaz, instalación) | [`README.md`](README.md) y sus traducciones (`README.en.md`, `README.pt.md`, `README.ru.md`), y las páginas públicas de [`sitio/`](sitio/) en los cuatro idiomas |
| cambia el estado de una fase o de un issue | [`docs/ESTADO.md`](docs/ESTADO.md) y [`docs/hoja-de-ruta.md`](docs/hoja-de-ruta.md) |
| cambia cómo se trabaja (reglas, controles, herramientas) | este archivo, [`AGENTS.md`](AGENTS.md) y la plantilla de PR |
| toca convenciones, contratos o el formato `.nrv` | [`docs/convenciones.md`](docs/convenciones.md), [`docs/contrato-datos.md`](docs/contrato-datos.md) o [`docs/formato-nrv.md`](docs/formato-nrv.md) |
| agrega un término al código | [`docs/glosario.md`](docs/glosario.md) |
| cambia la interfaz | el registro de la [guía de interfaz](docs/interfaz.md) (y la guía, si cambia una zona o un patrón), [`docs/diseno-interfaz.md`](docs/diseno-interfaz.md) si cambia la línea de diseño, [`docs/iconos.md`](docs/iconos.md) si usa o agrega un ícono, las capturas o pasos de [Primeros pasos](sitio/primeros-pasos.md) y, si cambia lo que se ve en una vista, las capturas del visor de la portada (`python scripts/capturas_sitio.py`) |

La entrada de la bitácora tiene una sección **Documentación actualizada** donde se listan esos archivos (o se dice por qué no hizo falta tocar ninguno); el CI controla que esté. Si no traducís bien a otro idioma, actualizá el texto en español y pedí ayuda en el PR para las traducciones.

## Bitácora de aportes

Los cambios de código o configuración agregan una entrada en [`docs/bitacora/`](docs/bitacora/) (copiando `_plantilla.md`) y actualizan [`docs/ESTADO.md`](docs/ESTADO.md). El CI lo controla. Si es tu primer aporte y no sabés qué poner, abrí el PR igual y pedí ayuda: un mantenedor la completa con vos. Los agentes de IA siguen además [`AGENTS.md`](AGENTS.md).

## Usar IA para contribuir

Se puede. Quien envía el PR es responsable de lo que contiene: revisalo, entendelo y verificá que no reproduzca código o texto con derechos de terceros. Indicá en la bitácora qué agente usaste.

Lo que una IA detecta por su cuenta (errores, faltantes, ideas) va a un issue con la etiqueta `detectado-por-ia`, uno por cada cosa, y no a un PR: el PR llega cuando quien mantiene el proyecto prioriza ese issue. Lo mismo vale para la hoja de ruta y las prioridades de `docs/ESTADO.md`, que cambian solo con su visto bueno. Detalle en [`AGENTS.md`](AGENTS.md) §2.

## Licencia de tus aportes

Al enviar un aporte aceptás que se distribuya bajo GPL-3.0-or-later, la licencia del proyecto. Conservás el derecho de autor sobre lo que escribiste; el proyecto no pide cesión de derechos.

## Contributing from other countries

*English.* You do not need to speak Spanish to contribute. Write your issue or pull request in English, Portuguese or Russian and we will answer in your language. The code uses Spanish names: the [glossary](docs/glosario.md) translates every structural term and code name, and in review we help you adapt new names to that vocabulary. The rules above still apply: cite the source of every formula, keep heavy computations in Rust, add a verification test, update the README and related docs in the same pull request, sign your commits (`git commit -s`) and add an entry to `docs/bitacora/` (ask for help if you are not sure how). Good starting points are the issues labelled `buen-primer-aporte` (good first issue) and new verification cases in [`verification/`](verification/README.md), which need no Rust. See also [README.en.md](README.en.md).

*Português.* Não é preciso falar espanhol para contribuir. Escreva sua issue ou seu pull request em português, inglês ou russo e responderemos no seu idioma. O código usa nomes em espanhol: o [glossário](docs/glosario.md) traduz cada termo estrutural e cada nome do código, e na revisão ajudamos a adaptar os nomes novos. As regras acima continuam valendo: cite a fonte de cada fórmula, mantenha os cálculos pesados em Rust, inclua um teste de verificação, atualize o README e a documentação relacionada no mesmo pull request, assine seus commits (`git commit -s`) e adicione uma entrada em `docs/bitacora/` (peça ajuda se não souber como). Bons pontos de partida são as issues com a etiqueta `buen-primer-aporte` e novos casos de verificação em [`verification/`](verification/README.md), que não exigem Rust. Veja também o [README.pt.md](README.pt.md).

*Русский.* Чтобы участвовать, не нужно знать испанский. Пишите issue или pull request на русском, английском или португальском — мы ответим на вашем языке. В коде используются испанские имена: [глоссарий](docs/glosario.md) переводит все строительные термины и имена из кода, а при ревью мы поможем привести новые имена к этой терминологии. Правила выше остаются в силе: указывайте источник каждой формулы, пишите тяжёлые расчёты на Rust, добавляйте верификационный тест, обновляйте README и связанную документацию в том же pull request, подписывайте коммиты (`git commit -s`) и добавляйте запись в `docs/bitacora/` (если не знаете как — попросите помощи). Хорошее начало — задачи с меткой `buen-primer-aporte` и новые верификационные примеры в [`verification/`](verification/README.md), для которых не нужен Rust. См. также [README.ru.md](README.ru.md).
