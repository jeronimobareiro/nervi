# SPDX-License-Identifier: GPL-3.0-or-later
# Receta del paquete .rpm (Fedora y derivadas). No compila nada: empaqueta la carpeta que
# arma PyInstaller (packaging/pyinstaller/nervi.spec), que ya trae Python, Qt y el visor 3D.
# Se usa desde construir_rpm.sh, que pasa la versión y las carpetas con --define.
%global debug_package %{nil}
%global __os_install_post %{nil}
%global __brp_check_rpaths %{nil}
%global _build_id_links none

Name:           nervi
Version:        %{version}
Release:        %{release}
Summary:        Análisis y dimensionamiento estructural de código abierto
License:        GPL-3.0-or-later
URL:            https://github.com/jeronimobareiro/nervi
ExclusiveArch:  x86_64
# Las bibliotecas van dentro del paquete; no se generan dependencias automáticas de ellas.
AutoReqProv:    no
# Lo que la carpeta de PyInstaller toma del sistema (gráficos, teclado, fuentes).
Requires:       mesa-libGL mesa-libEGL libX11-xcb libxkbcommon-x11 fontconfig dbus-libs
Requires:       xcb-util-cursor xcb-util-image xcb-util-keysyms xcb-util-renderutil xcb-util-wm
Requires:       hicolor-icon-theme shared-mime-info desktop-file-utils

%description
Nervi analiza pórticos y edificios por el método de rigidez, combina cargas y dimensiona
según norma. Incluye la interfaz de escritorio, el visor 3D y el servidor MCP (nervi-mcp)
para usarlo desde una app de IA.

%install
mkdir -p %{buildroot}/opt/nervi %{buildroot}%{_bindir} %{buildroot}%{_datadir}/applications \
         %{buildroot}%{_datadir}/mime/packages %{buildroot}%{_datadir}/icons/hicolor/256x256/apps
cp -a %{origen}/. %{buildroot}/opt/nervi/
ln -s /opt/nervi/Nervi %{buildroot}%{_bindir}/nervi
ln -s /opt/nervi/nervi-mcp %{buildroot}%{_bindir}/nervi-mcp
install -m 644 %{linux}/nervi.desktop %{buildroot}%{_datadir}/applications/nervi.desktop
install -m 644 %{linux}/nervi.xml %{buildroot}%{_datadir}/mime/packages/nervi.xml
install -m 644 %{iconos}/nervi.png %{buildroot}%{_datadir}/icons/hicolor/256x256/apps/nervi.png

%post
update-mime-database %{_datadir}/mime &>/dev/null || :
update-desktop-database %{_datadir}/applications &>/dev/null || :
touch --no-create %{_datadir}/icons/hicolor &>/dev/null || :

%postun
update-mime-database %{_datadir}/mime &>/dev/null || :
update-desktop-database %{_datadir}/applications &>/dev/null || :

%files
/opt/nervi
%{_bindir}/nervi
%{_bindir}/nervi-mcp
%{_datadir}/applications/nervi.desktop
%{_datadir}/mime/packages/nervi.xml
%{_datadir}/icons/hicolor/256x256/apps/nervi.png
