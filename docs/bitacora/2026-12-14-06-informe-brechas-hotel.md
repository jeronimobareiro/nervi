# 2026-12-14-06 · Informe de brechas del hotel y casos de modelado

- **Agente:** Claude (Opus 5.5), desde una sesión con `nervi-mcp` conectado a la ventana
- **Pedido por:** quien mantiene el proyecto (sesión del 14/12/2026)
- **Rama / PR / commit:** `claude/informe-brechas-hotel-aci`
- **Fase de la hoja de ruta:** transversal. Alimenta #78 (cargas lineales), #21 y #79 (casos y combinaciones), #73 y #74 (modelo físico y generado), #101 (losas nervadas), #32 y #77 (láminas), #86 a #89 (losas, muros, contención), #80 (viento) y #75 (reconocer el DXF).

## Qué se pidió

Después de cargar y calcular con el agente de IA un hotel de tres niveles con losas sin vigas (examen práctico de un curso, ACI 318 y CIRSOC 101/102), un informe extenso de todo lo que faltó, lo que no se pudo cargar y lo necesario para cargarlo y calcularlo entero, y un mecanismo que lo mantenga.

## Qué se hizo

- `docs/casos/hotel-aci-318/informe.md` (nuevo): el informe. Resumen, datos mínimos del caso (sin copiar el enunciado ni los planos), cómo se cargó con seis propuestas, control global de reacciones (D ≈ 17 160 kN en Nervi contra ≈ 17 830 kN a mano), 42 brechas en seis áreas con impacto y qué falta, un plan de seis pasos para cargar el caso entero, cómo funciona el mecanismo y un anexo con los recursos provisorios usados (bandas sin peso, materiales con peso inflado para cargas lineales, franjas cargadas, pilares dentro de los muros).
- `docs/casos/hotel-aci-318/brechas.json` (nuevo): el catálogo de brechas, una por requisito, con estado (`completo`, `aproximado`, `no_cargado`, `no_aplica`), impacto, qué falta, issues y sonda.
- `scripts/informe_brechas.py` (nuevo): valida catálogos, corre las **sondas** (preguntas chicas al código de hoy por la API pública y los validadores del `.nrv`: claves aceptadas en `fisico.json`, listas del modelo físico, tipos de losa, casos del edificio, normas registradas, peso nulo, diámetros de estribo, criterios de diseño y herramientas MCP) y arma `estado.md` (`--escribir`) o comprueba que esté al día (`--verificar`).
- `docs/casos/hotel-aci-318/estado.md` (generado) y `docs/casos/README.md` (nuevo): qué es un caso, qué lleva, las sondas y cómo avisa.
- `tests/test_informe_brechas.py` (nuevo): valida los catálogos, que `estado.md` sea el que da el código de hoy, que las sondas digan que sí a lo que ya existe y que no a lo que no, y que `--verificar` falle con un `estado.md` viejo.

## Cómo se verificó

- `pytest tests/test_informe_brechas.py`: 6 pruebas en verde. Suite completa en verde (ver el PR).
- `ruff check`, `ruff format --check` y `mypy` limpios.
- Las cifras del informe salen del cálculo hecho en la sesión con `calcular` y `esfuerzos_edificio` (motor en Rust) y de cuentas a mano que el informe muestra.
- Rendimiento: no se tocó ningún cálculo.

## Decisiones tomadas

- **Carpeta `docs/casos/`** separada de `verification/`: un caso no compara números contra una solución, compara lo que pide un proyecto contra lo que Nervi permite cargar.
- **Sondas por la API pública y los validadores**, sin calcular: son rápidas, no dependen de cómo se resuelvan las cosas por dentro y corren en la CI. Usan nombres tentativos (`huecos`, `punto_fijo`, `factor_torsion`, lista `cargas`…); quien implemente la capacidad con otro nombre actualiza la sonda en el mismo PR.
- **La prueba falla cuando cambia una sonda** a propósito: es el aviso de que un caso se puede volver a cargar. El arreglo es regenerar `estado.md` y revisar *Para volver a cargar*.
- No se suben el `.nrv`, los planos ni el enunciado del caso (son de un curso, con derechos de autor): el informe da solo los datos mínimos para entender cada brecha.
- En el informe se recomienda, como paso intermedio antes de las láminas, el método del pórtico equivalente o el método directo de ACI 318 para losas en dos direcciones; no se implementa acá.

## Documentación actualizada

- `docs/ESTADO.md`: nueva línea en *Qué funciona* (casos de modelado) y nuevo paso sugerido con lo que más falta según el caso.
- `docs/glosario.md`: caso de modelado, brecha, sonda y recurso provisorio.
- `docs/casos/README.md` (nuevo).
- No cambia lo que Nervi hace para un usuario: README, sitio, hoja de ruta y `CONTRIBUTING.md` no hacen falta. La hoja de ruta no cambia de estado; el informe cita sus issues.

## Pendiente y problemas conocidos

- Los valores de sobrecarga de uso (5,0; 2,0 y 0,96 kN/m²) los eligió el agente y hay que revisarlos contra la norma; el informe lo dice.
- Las brechas sin sonda (L1, G4 y otras) se revisan a mano.
- Las sondas con nombres tentativos pueden no ver una capacidad que llegue con otro nombre.
- Firma DCO: el commit va sin `Signed-off-by`; lo firma quien mantiene el proyecto (`git rebase --signoff origin/main`).

## Para quien siga

- Leer el §5 del informe: el paso 1 (cargas lineales y casos `Lr`, `S`, `H`, `W` con sus combinaciones) es corto y elimina casi todos los recursos provisorios del caso.
- Para sumar otro caso: copiar la estructura de `docs/casos/hotel-aci-318/`, escribir su `informe.md` y su `brechas.json` y correr `python scripts/informe_brechas.py --escribir`.
