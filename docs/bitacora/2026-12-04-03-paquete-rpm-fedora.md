# 2026-12-04-03 · Paquete .rpm para Fedora

- **Agente:** Claude (Opus 5.5)
- **Pedido por:** Jerónimo Bareiro
- **Rama / PR / commit:** `claude/project-thread-0j6uzj`
- **Fase de la hoja de ruta:** distribución (instaladores de escritorio)
- **Firma DCO:** Jerónimo Bareiro autorizó por escrito en el hilo del proyecto (04/12/2026, "Firmalo por mi") que el agente agregue su `Signed-off-by` a los commits de este aporte; se usa su correo `noreply` de GitHub.

## Qué se pidió

Un paquete de instalación de prueba de Nervi para Fedora.

## Qué se hizo

- `packaging/linux/nervi.rpm.spec` y `packaging/linux/construir_rpm.sh`: arman un `.rpm` a partir de la misma carpeta de PyInstaller que usa el AppImage, sin compilar nada. Instala en `/opt/nervi`, deja `nervi` y `nervi-mcp` en `/usr/bin`, el acceso del menú (`nervi.desktop`), el ícono y el tipo de archivo `.nrv` (`nervi.xml`), y actualiza las bases de MIME y de aplicaciones al instalar y al desinstalar. Las bibliotecas que trae PyInstaller no generan dependencias automáticas (`AutoReqProv: no`); se piden a mano las del sistema que la carpeta usa (Mesa, X11/xcb, xkbcommon, fontconfig, D-Bus).
- La versión de rpm no admite guiones: `0.1.0-dev` queda como versión `0.1.0` y entrega `0.dev`, que ordena antes de la `0.1.0` final.
- `.github/workflows/publicacion.yml`: el trabajo de Linux arma también el `.rpm` y lo sube junto al AppImage.
- Paquete de prueba armado desde `main` (b489a42) para la persona, fuera del repositorio.

## Cómo se verificó

- Carpeta de PyInstaller armada en Ubuntu 24.04 (glibc 2.39): la ventana arranca sin pantalla, `--comprobar-visor3d` renderiza y `packaging/probar_nervi_mcp.py` encuentra las 14 herramientas.
- En un contenedor de Fedora 43 (glibc 2.42): `rpm -i` instala, `nervi-mcp --help` corre desde `/usr/bin` y `rpm -e nervi` borra `/opt/nervi` y los enlaces. No se pudo probar la resolución de dependencias con `dnf` porque el contenedor no llegaba a los repositorios de Fedora; los nombres de los paquetes pedidos son los de Fedora.

## Decisiones tomadas

- Se reutiliza la salida de PyInstaller en vez de compilar dentro de `rpmbuild`: un solo armado para el AppImage y el `.rpm`, con el mismo Python, Qt y visor 3D que ya prueba el workflow.
- Se instala en `/opt/nervi` porque es una aplicación autocontenida, no un paquete de la distribución.
- El AppImage sigue siendo el formato general para Linux; el `.rpm` se suma para quien quiere instalar y desinstalar con `dnf`.

## Documentación actualizada

- `docs/ESTADO.md` (workflow de publicación e instaladores).
- `sitio/descargar.md` y sus traducciones (en, pt, ru): el `.rpm` y cómo instalarlo y quitarlo.
- `docs/agentes-ia.md`: `nervi-mcp` en `/usr/bin` con el `.rpm`.
- README, CONTRIBUTING y AGENTS.md no cambian: no hablan de los formatos de los instaladores.

## Pendiente y problemas conocidos

- Jerónimo Bareiro probó el paquete en su Fedora y funcionó bien (04/12/2026).
- Sin firma GPG del paquete, como el resto de los instaladores.

## Para quien siga

- Si se agrega un `.deb`, conviene seguir el mismo esquema: empaquetar `dist/Nervi` con `nervi.desktop` y `nervi.xml` de `packaging/linux/`.
