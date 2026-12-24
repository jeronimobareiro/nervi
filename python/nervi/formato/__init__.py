# SPDX-License-Identifier: GPL-3.0-or-later
"""Lectura y escritura de proyectos ``.nrv`` (ver ``docs/formato-nrv.md``).

Un proyecto se maneja como un :class:`Documento`: el manifiesto, el diccionario
de ``modelo.json`` (módulo ``modelo``, versión 1), el de ``diseno.json`` si el
proyecto tiene datos de diseño (módulo ``diseno``, versión 3), el de
``dinamica.json`` si tiene datos de análisis modal y espectral (módulo ``dinamica``,
versión 1), el de ``proyecto.json`` si tiene datos para la carátula (módulo
``proyecto``, versión 1), el de ``fisico.json`` si tiene modelo físico (módulo
``fisico``, versión 3), el de ``edificio.json`` si tiene combinaciones o datos
modales propios del edificio (módulo ``edificio``, versión 1), el de ``calco.json``
si tiene calcos de un DXF (módulo ``calco``, versión 1), el de ``armados.json`` si
tiene armados de vigas editados a mano (módulo ``armados``, versión 1) y los miembros del
ZIP que este programa no interpreta, que se conservan al volver a guardar. Cada
módulo tiene su propia versión y sus migraciones (``docs/formato-nrv.md`` §3.1 y §6).

>>> from nervi import formato
>>> doc = formato.Documento.nuevo()
>>> doc.modelo["tipo"]
'portico_2d'
>>> doc.tipo, formato.Documento.nuevo("edificio").tipo
('barras', 'edificio')
"""

from . import armados, calco, dinamica, diseno, edificio, fisico, historial, proyecto
from .contenedor import (
    MIMETYPE,
    MODULOS,
    TIPOS,
    VERSION_ESQUEMA,
    Documento,
    FormatoError,
    abrir,
    guardar,
    tipo_de_archivo,
)
from .modelo import construir_modelo, desde_modelo, validar

__all__ = [
    "MIMETYPE",
    "MODULOS",
    "TIPOS",
    "VERSION_ESQUEMA",
    "Documento",
    "FormatoError",
    "abrir",
    "armados",
    "calco",
    "construir_modelo",
    "desde_modelo",
    "dinamica",
    "diseno",
    "edificio",
    "fisico",
    "guardar",
    "historial",
    "proyecto",
    "tipo_de_archivo",
    "validar",
]
