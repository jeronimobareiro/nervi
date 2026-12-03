#!/bin/sh
# SPDX-License-Identifier: GPL-3.0-or-later
# Arma el paquete .rpm (Fedora y derivadas) a partir de la carpeta de PyInstaller.
# Uso: packaging/linux/construir_rpm.sh <dist/Nervi> <iconos> <versión> <carpeta de salida>
# La versión de rpm no admite guiones: "0.1.0-dev" queda como versión 0.1.0, entrega 0.dev.
set -eu
DIST="$(readlink -f "$1")"; ICONOS="$(readlink -f "$2")"; VERSION="$3"; SALIDA="$4"
AQUI="$(dirname "$(readlink -f "$0")")"
BASE="${VERSION%%-*}"
if [ "$BASE" = "$VERSION" ]; then ENTREGA=1; else ENTREGA="0.$(echo "${VERSION#*-}" | tr -c 'A-Za-z0-9.\n' '.')"; fi
TOPE="$(mktemp -d)"
rpmbuild -bb "$AQUI/nervi.rpm.spec" \
    --define "_topdir $TOPE" --define "version $BASE" --define "release $ENTREGA" \
    --define "origen $DIST" --define "iconos $ICONOS" --define "linux $AQUI"
mkdir -p "$SALIDA"
cp "$TOPE"/RPMS/x86_64/*.rpm "$SALIDA"/
rm -rf "$TOPE"
