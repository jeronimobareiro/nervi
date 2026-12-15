# Casos de modelado

Un **caso** es un edificio real o de curso que alguien intentó cargar y calcular entero en Nervi, con el registro de lo que no se pudo. Sirve para decidir qué falta con datos y no de memoria, y para saber cuándo un caso se puede volver a cargar porque Nervi ganó lo que le faltaba.

No es un caso de verificación: esos están en [`verification/`](../../verification/) y comparan números contra una solución conocida. Acá lo que se compara es lo que pedía el proyecto contra lo que Nervi permite cargar.

## Qué lleva cada caso

Una carpeta `docs/casos/<nombre>/` con:

- `informe.md`: el informe completo, escrito a mano. Qué pedía el caso (sin copiar enunciados, planos ni normas), cómo se cargó, cada brecha con su impacto y qué haría falta, y un plan ordenado para cargarlo entero.
- `brechas.json`: el catálogo de brechas. Una entrada por requisito con `id`, `area`, `requisito`, `como_se_cargo`, `estado` (`completo`, `aproximado`, `no_cargado` o `no_aplica`), `impacto` (`alto`, `medio` o `bajo`), `que_falta`, `issues` y `sonda`.
- `estado.md`: **generado**, no se edita a mano. Lo arma `python scripts/informe_brechas.py --escribir`.

No se suben el `.nrv`, los planos ni el enunciado del caso (ver [`CONTRIBUTING.md`](../../CONTRIBUTING.md) §Propiedad intelectual).

## Sondas

Una sonda es una pregunta chica al código de hoy, sin calcular nada, para saber si una capacidad ya existe. Están en [`scripts/informe_brechas.py`](../../scripts/informe_brechas.py) (`SONDAS`):

| Tipo | Argumentos | Pregunta |
|---|---|---|
| `clave` | `lista`, `clave` | ¿El validador de `fisico.json` acepta esa clave en esa lista? |
| `lista_fisico` | `nombre` | ¿Existe esa lista en el modelo físico? |
| `tipo_losa` | `valores` | ¿Alguno de esos tipos de losa es válido? |
| `caso_edificio` | `nombre` | ¿El modelo generado desde el edificio tiene ese caso de carga? |
| `norma` | `familia`, `prefijo` | ¿Hay una norma registrada de esa familia cuyo id empieza así? |
| `material_peso_cero` | — | ¿Un material puede pesar cero? |
| `diametro_estribo` | `valor` | ¿Ese diámetro de estribo es válido? |
| `criterio_diseno` | `clave` | ¿Los criterios de diseño aceptan esa clave? |
| `herramienta_mcp` | `nombre` | ¿`nervi-mcp` tiene esa herramienta? |

Una brecha sin sonda (`"sonda": null`) se revisa a mano. Si una sonda nueva hace falta, se suma a `SONDAS` con su descripción en `describir_sonda` y una prueba en `tests/test_informe_brechas.py`.

## Cómo avisa

`tests/test_informe_brechas.py` falla si el `estado.md` de algún caso no es lo que daría el código actual. Eso pasa cuando alguien agrega una capacidad que una sonda pregunta. Quien vea la prueba en rojo:

1. Corre `python scripts/informe_brechas.py --escribir`.
2. Mira la sección **Para volver a cargar** de `estado.md`.
3. Si puede, vuelve a cargar esa parte del caso sin el recurso provisorio y pasa la brecha a `completo` en `brechas.json` (o a `aproximado`, si todavía queda algo); si no, lo deja anotado en la bitácora.

Si la capacidad llega con otro nombre del que pregunta la sonda, quien la implementa actualiza la sonda en el mismo PR.

## Casos

| Caso | Qué es | Estado |
|---|---|---|
| [`hotel-aci-318`](hotel-aci-318/informe.md) | Hotel de tres niveles con losas sin vigas, muros de sótano y rampa; ACI 318 y CIRSOC 101/102 | [estado](hotel-aci-318/estado.md) |
