// SPDX-License-Identifier: GPL-3.0-or-later
// Portada del sitio: el patrón de isotipos de la pantalla de carga de Nervi y el
// carrusel del visor. Sin bibliotecas externas.
(function () {
  "use strict";

  var SVG = "http://www.w3.org/2000/svg";

  // Caras del isotipo (docs/marca/nervi-isotipo.svg y nervi.memoria.marca.ISOTIPO):
  // puntos y tono (0 = sombra, 1 = luz, 2 = frente).
  var CARAS = [
    ["30.53,23.23 30.53,43.03 21.71,48.12 21.71,28.32", 0],
    ["21.71,4.00 30.53,9.09 21.71,14.18 12.89,9.09", 1],
    ["30.53,9.09 42.29,35.68 33.47,40.77 21.71,14.18", 1],
    ["51.11,20.97 51.11,54.91 42.29,60.00 42.29,26.06", 0],
    ["42.29,15.88 51.11,20.97 42.29,26.06 33.47,20.97", 1],
    [
      "12.89,43.03 12.89,9.09 21.71,14.18 33.47,40.77 33.47,20.97 42.29,26.06 " +
        "42.29,60.00 33.47,54.91 21.71,28.32 21.71,48.12",
      2,
    ],
  ];
  // Caja del isotipo en unidades del SVG (x0, y0, ancho, alto).
  var CAJA = [10.9, 2.0, 42.2, 60.0];
  // Medidas de la pantalla de carga (nervi.gui.pantalla_carga), en px.
  var FILAS = 6;
  var PASO_X = 48;
  var PASO_Y = 56;
  var ALTO = 30;
  var OPACIDAD = [0.95, 0.45];
  // Tiempos de la aparición, en segundos.
  var INICIO = 0.35;
  var INTERVALO = 0.11;

  // (fila, columna) de los 21 isotipos en el orden en que aparecen: por diagonales
  // desde la esquina superior izquierda, como en la pantalla de carga.
  function posiciones() {
    var celdas = [];
    for (var f = 0; f < FILAS; f++) {
      for (var c = 0; c < FILAS - f; c++) celdas.push([f, c]);
    }
    return celdas.sort(function (a, b) {
      return a[0] + a[1] - (b[0] + b[1]) || a[1] - b[1];
    });
  }

  function poligono(puntos, clase) {
    var p = document.createElementNS(SVG, "polygon");
    p.setAttribute("points", puntos);
    p.setAttribute("class", clase);
    p.setAttribute("pathLength", "1");
    return p;
  }

  function patron(contenedor) {
    var escala = ALTO / CAJA[3];
    var ancho = (FILAS - 1) * PASO_X + CAJA[2] * escala;
    var alto = (FILAS - 1) * PASO_Y + ALTO;
    var svg = document.createElementNS(SVG, "svg");
    svg.setAttribute("viewBox", "0 0 " + ancho.toFixed(2) + " " + alto);
    svg.setAttribute("aria-hidden", "true");
    svg.setAttribute("focusable", "false");
    var celdas = posiciones();
    var diagonal = 2 * (FILAS - 1);
    celdas.forEach(function (fc, i) {
      var f = fc[0];
      var c = fc[1];
      var g = document.createElementNS(SVG, "g");
      var x = c * PASO_X - CAJA[0] * escala;
      var y = f * PASO_Y - CAJA[1] * escala;
      g.setAttribute("transform", "translate(" + x.toFixed(2) + " " + y.toFixed(2) + ") scale(" + escala + ")");
      // Cada isotipo va como grupo con su opacidad, para que no se vean las caras
      // superpuestas; baja al alejarse de la esquina.
      var opacidad = OPACIDAD[0] - (OPACIDAD[0] - OPACIDAD[1]) * ((f + c) / diagonal);
      g.style.setProperty("--nv-opacidad", opacidad.toFixed(3));
      g.style.setProperty("--nv-demora", (INICIO + i * INTERVALO).toFixed(2) + "s");
      g.setAttribute("class", "nv-isotipo");
      var contorno = document.createElementNS(SVG, "g");
      contorno.setAttribute("class", "nv-isotipo-contorno");
      var lleno = document.createElementNS(SVG, "g");
      lleno.setAttribute("class", "nv-isotipo-lleno");
      CARAS.forEach(function (cara) {
        contorno.appendChild(poligono(cara[0], "nv-cara"));
        lleno.appendChild(poligono(cara[0], "nv-cara nv-tono-" + cara[1]));
      });
      g.appendChild(contorno);
      g.appendChild(lleno);
      svg.appendChild(g);
    });
    contenedor.appendChild(svg);
  }

  // --- Carrusel del visor ------------------------------------------------------------
  function carrusel(visor) {
    var pista = visor.querySelector(".nv-visor-pista");
    var laminas = Array.prototype.slice.call(visor.querySelectorAll(".nv-visor-lamina"));
    var etapas = Array.prototype.slice.call(visor.querySelectorAll(".nv-visor-etapas button"));
    var anterior = visor.querySelector(".nv-visor-anterior");
    var siguiente = visor.querySelector(".nv-visor-siguiente");
    var contador = visor.querySelector(".nv-visor-contador");
    if (!pista || !laminas.length) return;
    var actual = 0;
    var total = laminas.length;
    var plantilla = contador ? contador.getAttribute("data-plantilla") || "{n} / {total}" : "";

    function marcar(k) {
      actual = k;
      laminas.forEach(function (l, i) {
        l.setAttribute("aria-hidden", i === k ? "false" : "true");
        l.classList.toggle("nv-activa", i === k);
      });
      var etapa = laminas[k].getAttribute("data-etapa");
      etapas.forEach(function (b) {
        var activa = b.getAttribute("data-etapa") === etapa;
        b.setAttribute("aria-pressed", activa ? "true" : "false");
      });
      if (contador) {
        contador.textContent = plantilla.replace("{n}", k + 1).replace("{total}", total);
      }
      if (anterior) anterior.disabled = k === 0;
      if (siguiente) siguiente.disabled = k === total - 1;
    }

    function ir(k) {
      k = Math.max(0, Math.min(total - 1, k));
      var reducido = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
      pista.scrollTo({ left: laminas[k].offsetLeft - pista.offsetLeft, behavior: reducido ? "auto" : "smooth" });
      marcar(k);
    }

    // La lámina que se ve es la más cercana al borde izquierdo de la pista (también al
    // deslizar con el dedo o con la barra de desplazamiento).
    var espera = null;
    pista.addEventListener("scroll", function () {
      if (espera) window.clearTimeout(espera);
      espera = window.setTimeout(function () {
        var x = pista.scrollLeft;
        var mejor = 0;
        laminas.forEach(function (l, i) {
          if (Math.abs(l.offsetLeft - pista.offsetLeft - x) < Math.abs(laminas[mejor].offsetLeft - pista.offsetLeft - x)) {
            mejor = i;
          }
        });
        if (mejor !== actual) marcar(mejor);
      }, 80);
    });
    if (anterior) anterior.addEventListener("click", function () { ir(actual - 1); });
    if (siguiente) siguiente.addEventListener("click", function () { ir(actual + 1); });
    etapas.forEach(function (b) {
      b.addEventListener("click", function () {
        var etapa = b.getAttribute("data-etapa");
        for (var i = 0; i < total; i++) {
          if (laminas[i].getAttribute("data-etapa") === etapa) return ir(i);
        }
      });
    });
    visor.addEventListener("keydown", function (e) {
      if (e.key === "ArrowRight") { ir(actual + 1); e.preventDefault(); }
      else if (e.key === "ArrowLeft") { ir(actual - 1); e.preventDefault(); }
      else if (e.key === "Home") { ir(0); e.preventDefault(); }
      else if (e.key === "End") { ir(total - 1); e.preventDefault(); }
    });
    visor.classList.add("nv-visor-listo");
    marcar(0);
  }

  function iniciar() {
    Array.prototype.forEach.call(document.querySelectorAll(".nv-patron"), function (c) {
      if (!c.firstChild) patron(c);
    });
    Array.prototype.forEach.call(document.querySelectorAll(".nv-visor"), carrusel);
  }

  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", iniciar);
  else iniciar();
})();
