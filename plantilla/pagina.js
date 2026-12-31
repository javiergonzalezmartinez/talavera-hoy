/* Todo lo que depende del momento en que se mira la página. Sin esto, la página
   sigue enseñando los horarios y los precios; solo pierde el «ahora». */
(function () {
  "use strict";
  var D = JSON.parse(document.getElementById("datos").textContent);
  var $ = function (s, r) { return (r || document).querySelector(s); };
  var $$ = function (s, r) { return Array.prototype.slice.call((r || document).querySelectorAll(s)); };
  var TREN_VISIBLES = 4, verTodos = false;

  function reloj(d) {
    return d.toLocaleTimeString("es-ES", { timeZone: "Europe/Madrid", hour: "2-digit", minute: "2-digit", hourCycle: "h23" });
  }
  // "2026-12-31" en Madrid, esté donde esté quien mira
  function fechaMadrid(d) { return d.toLocaleDateString("sv-SE", { timeZone: "Europe/Madrid" }); }
  function diasEntre(a, b) { return Math.round((Date.parse(b + "T12:00Z") - Date.parse(a + "T12:00Z")) / 864e5); }
  // la predicción viene en hora de Madrid sin zona: se compara como texto con esta clave
  function claveHora(d) { return fechaMadrid(d) + "T" + reloj(d); }
  function euros(n, dec) { return n.toFixed(dec).replace(".", ","); }
  function guardar(k, v) { try { localStorage.setItem(k, v); } catch (e) { /* sin almacenamiento */ } }
  function leer(k) { try { return localStorage.getItem(k); } catch (e) { return null; } }

  // ------------------------------------------------ farmacias
  function farmacias(ahora) {
    var filas = $$("#farmacias li[data-ini]"), quedan = 0, abiertas = 0;
    if (!filas.length) return;
    filas.forEach(function (li) {
      var ini = new Date(li.dataset.ini), fin = new Date(li.dataset.fin);
      var abierta = ini <= ahora && ahora < fin;
      li.hidden = fin <= ahora;
      li.className = abierta ? "abierta" : "luego";
      li.orden = abierta ? 0 : 1;
      if (!li.hidden) quedan++;
      if (abierta) abiertas++;
      $(".cuando", li).textContent = abierta ? "Abierta hasta las " + reloj(fin) : "Desde las " + reloj(ini);
    });
    filas.sort(function (a, b) { return a.orden - b.orden || (a.dataset.ini < b.dataset.ini ? -1 : 1); })
      .forEach(function (li, i) { if (li.parentNode.children[i] !== li) li.parentNode.insertBefore(li, li.parentNode.children[i]); });
    $("#farmacias h2").textContent = !abiertas ? "Farmacia de guardia" : abiertas > 1 ? "Farmacias abiertas ahora" : "Farmacia abierta ahora";
    $("#sin-guardia").hidden = quedan > 0;
  }

  // ------------------------------------------------ fechas
  function fechas(ahora) {
    var hoy = fechaMadrid(ahora), pasados = diasEntre(D.fecha, hoy), c = $("#caducado");
    c.hidden = pasados < 1;
    if (pasados >= 1) c.textContent = "Datos de " + (pasados === 1 ? "ayer" : "hace " + pasados + " días") + (pasados === 1 ? ". Los de hoy llegan por la mañana." : ". La actualización va con retraso.");
    $$(".dias li, .jornada").forEach(function (e) {
      var n = diasEntre(hoy, e.dataset.fecha), dia = $(".dia", e);
      e.hidden = n < 0;
      if (!dia.dataset.dia) dia.dataset.dia = e.dataset.dia || dia.textContent;
      dia.textContent = n === 0 ? "Hoy" : n === 1 ? "Mañana" : dia.dataset.dia;
    });
    // un acto se retira tres horas después de empezar
    $$("[data-inicio]").forEach(function (li) {
      var limite = claveHora(new Date(ahora - 3 * 36e5));
      li.hidden = li.dataset.inicio.length > 11 && li.dataset.inicio < limite;
    });
    $$(".jornada").forEach(function (j) {
      if (!$(".festivo", j) && $$("li", j).every(function (li) { return li.hidden; })) j.hidden = true;
    });
    $$(".alertas li").forEach(function (li) { li.hidden = new Date(li.dataset.hasta) <= ahora; });
    var luz = $("#luz");
    if (luz) luz.hidden = pasados >= 1;
  }

  // ------------------------------------------------ gráficas
  var NS = "http://www.w3.org/2000/svg";
  function el(padre, tipo, at, texto) {
    var n = document.createElementNS(NS, tipo);
    for (var k in at) n.setAttribute(k, at[k]);
    if (texto !== undefined) n.textContent = texto;
    padre.appendChild(n);
    return n;
  }
  /* puntos: [{v, eje, globo}]. tipo: "linea" (escala ajustada) o "barras" (desde 0) */
  function grafica(caja, puntos, o) {
    var W = caja.clientWidth, H = o.alto, arr = o.tipo === "barras" ? 28 : 24, aba = 24, lado = 14;
    if (!W) return;
    caja.textContent = "";
    var svg = el(caja, "svg", { viewBox: "0 0 " + W + " " + H, height: H, role: "img", "aria-label": o.titulo });
    var vs = puntos.map(function (p) { return p.v; });
    var min = o.tipo === "barras" ? Math.min(0, Math.min.apply(null, vs)) : Math.min.apply(null, vs), max = Math.max.apply(null, vs);
    var paso = (W - 2 * lado) / Math.max(1, puntos.length - 1), base = H - aba;
    var x = function (i) { return lado + i * paso; };
    var y = function (v) { return max === min ? (arr + base) / 2 : base - 8 * (o.tipo !== "barras") - (v - min) / (max - min) * (base - arr - 8 * (o.tipo !== "barras")); };
    el(svg, "path", { d: "M0 " + base + "H" + W, stroke: "var(--linea)" });
    puntos.forEach(function (p, i) {
      if (p.eje) el(svg, "text", { x: Math.min(Math.max(x(i), 14), W - 16), y: H - 5, "text-anchor": "middle" }, p.eje);
    });
    if (o.tipo === "barras") {
      var an = Math.min(14, paso - 2);
      puntos.forEach(function (p, i) {
        if (p.v <= 0) return;
        var t = y(p.v), r = Math.min(4, an / 2, base - t);
        el(svg, "path", { fill: "var(--serie)", opacity: p.fuerte === false ? ".38" : "1", d: "M" + (x(i) - an / 2) + " " + base + "V" + (t + r) + "q0 " + -r + " " + r + " " + -r +
          "h" + (an - 2 * r) + "q" + r + " 0 " + r + " " + r + "V" + base + "Z" });
      });
    } else {
      var d = puntos.map(function (p, i) { return (i ? "L" : "M") + x(i).toFixed(1) + " " + y(p.v).toFixed(1); }).join("");
      el(svg, "path", { d: d + "L" + x(puntos.length - 1) + " " + base + "L" + x(0) + " " + base + "Z", fill: "var(--serie)", opacity: ".1" });
      el(svg, "path", { d: d, fill: "none", stroke: "var(--serie)", "stroke-width": 2, "stroke-linejoin": "round", "stroke-linecap": "round" });
      var marcas = max === min ? [vs.length - 1] : [vs.indexOf(max), vs.indexOf(min)];
      marcas.forEach(function (i) {
        el(svg, "circle", { cx: x(i), cy: y(vs[i]), r: 5, fill: "var(--serie)", stroke: "var(--esmalte)", "stroke-width": 2 });
        el(svg, "text", { x: Math.min(Math.max(x(i), 18), W - 18), y: y(vs[i]) - 10, "text-anchor": "middle", "class": "fuerte" }, o.formato(vs[i]));
      });
    }
    var guia = el(svg, "path", { stroke: "var(--suave)", visibility: "hidden" });
    var globo = document.createElement("div");
    globo.className = "globo"; globo.hidden = true;
    caja.appendChild(globo);
    caja.onpointermove = caja.onpointerdown = function (e) {
      var i = Math.round((e.clientX - caja.getBoundingClientRect().left - lado) / paso);
      i = Math.max(0, Math.min(puntos.length - 1, i));
      guia.setAttribute("d", "M" + x(i) + " " + arr + "V" + base);
      guia.setAttribute("visibility", "visible");
      globo.hidden = false;
      globo.textContent = puntos[i].globo;
      var m = globo.offsetWidth / 2;
      globo.style.left = Math.min(Math.max(x(i), m), W - m) + "px";
    };
    caja.onpointerleave = function () { globo.hidden = true; guia.setAttribute("visibility", "hidden"); };
  }

  // ------------------------------------------------ tiempo
  function tiempo(ahora) {
    var clave = claveHora(ahora), hora = clave.slice(0, 13) + ":00";
    var prox = D.horas.filter(function (h) { return h.hora >= hora; }).slice(0, 24), caja = $("#ahora-tiempo");
    if (!caja) return;
    caja.hidden = prox.length < 6 || prox[0].hora !== hora;
    if (caja.hidden) return;
    $("#t-ico").innerHTML = '<svg class="ic" viewBox="0 0 24 24" aria-hidden="true"><use href="#i-' + prox[0].icono + '"/></svg>';
    $("#t-temp").textContent = prox[0].temp + "°";
    $("#t-cielo").textContent = prox[0].cielo;
    $("#t-hora").textContent = "Previsto a las " + +hora.slice(11, 13) + " h";
    var fin = prox[prox.length - 1].hora;
    var tramos = D.lluvias.filter(function (l) { return l.fin > clave && l.ini <= fin; });
    var pico = tramos.reduce(function (a, l) { return !a || l.p > a.p ? l : a; }, null);
    $("#t-lluvia").textContent = !pico ? "" : pico.p < 10 ? "Sin lluvia en las próximas horas."
      : "Lluvia: " + pico.p + "% de probabilidad " + (pico.ini <= clave ? "ahora" : (pico.ini.slice(0, 10) === clave.slice(0, 10) ? "hoy" : "mañana") +
        " a partir de las " + pico.ini.slice(11)) + ".";
    grafica($("#g-temp"), prox.map(function (h) {
      var n = +h.hora.slice(11, 13);
      return { v: h.temp, eje: n % 6 === 0 ? n + " h" : "", globo: h.hora.slice(11) + ", " + h.temp + "°, " + h.cielo.toLowerCase() };
    }), { tipo: "linea", alto: 118, titulo: "Temperatura en las próximas horas", formato: function (v) { return v + "°"; } });
  }

  // ------------------------------------------------ trenes
  function trenes(ahora) {
    var hoy = fechaMadrid(ahora), hayMas = false;
    $$("#trenes [data-panel]").forEach(function (p) {
      $$(".corte", p).forEach(function (c) { c.remove(); });
      var vistos = 0, cortado = false;
      $$("li", p).forEach(function (li) {
        var sale = new Date(li.dataset.sale), futuro = sale > ahora;
        li.hidden = !futuro || (!verTodos && vistos >= TREN_VISIBLES);
        if (futuro && li.hidden && !p.hidden) hayMas = true;
        if (li.hidden) return;
        vistos++;
        if (!cortado && fechaMadrid(sale) !== hoy) {
          cortado = true;
          var c = document.createElement("li");
          c.className = "corte"; c.textContent = "Mañana";
          li.parentNode.insertBefore(c, li);
        }
      });
      var f = $(".fin", p);
      f.hidden = vistos > 0;
      f.textContent = "No quedan trenes en los horarios que tenemos.";
    });
    var mas = $("#mas-trenes");
    if (mas) mas.hidden = verTodos || !hayMas;
  }
  if ($("#mas-trenes")) $("#mas-trenes").addEventListener("click", function () { verTodos = true; trenes(new Date()); });

  // ------------------------------------------------ luz
  function luz(ahora) {
    var caja = $("#g-luz");
    if (!caja || $("#luz").hidden) return;
    var hora = claveHora(ahora).slice(0, 13), serie = JSON.parse(caja.dataset.serie);
    var ahoraMismo = serie.filter(function (p) { return p[0].slice(0, 13) === hora; })[0];
    grafica(caja, serie.map(function (p) {
      var n = +p[0].slice(11, 13);
      return { v: p[1], fuerte: p === ahoraMismo, eje: n % 6 === 0 ? n + " h" : "", globo: "De " + n + " a " + (n + 1) + " h, " + euros(p[1], 1) + " cént/kWh" };
    }), { tipo: "barras", alto: 138, titulo: "Precio de la luz en cada hora de hoy" });
    if (ahoraMismo) {
      var nota = document.createElementNS("http://www.w3.org/2000/svg", "text"), svg = $("svg", caja);
      nota.setAttribute("x", 0); nota.setAttribute("y", 15); nota.setAttribute("class", "fuerte");
      nota.textContent = "Ahora, " + euros(ahoraMismo[1], 1) + " cént/kWh";
      svg.appendChild(nota);
    }
  }

  // ------------------------------------------------ gasolina
  function historicos() {
    $$(".historico").forEach(function (c) {
      var s = JSON.parse(c.dataset.serie), cada = Math.ceil(s.length / 4);
      grafica(c, s.map(function (p, i) {
        var f = +p.f.slice(8) + "/" + +p.f.slice(5, 7);
        return { v: p.v, eje: i % cada === 0 ? f : "", globo: f + ", " + euros(p.v, 3) + " €" };
      }), { tipo: "linea", alto: 116, titulo: "Precio más bajo de cada día", formato: function (v) { return euros(v, 3); } });
    });
  }

  // ------------------------------------------------ pestañas (recuerdan lo último que elegiste)
  $$(".selector").forEach(function (sel) {
    var seccion = sel.parentNode, claves = $$("button", sel).map(function (b) { return b.dataset.ver; });
    if (claves.length < 2) return;
    function ver(cual) {
      $$("[data-panel]", seccion).forEach(function (p) { p.hidden = p.dataset.panel !== cual; });
      $$("button", sel).forEach(function (b) { b.setAttribute("aria-pressed", String(b.dataset.ver === cual)); });
    }
    sel.hidden = false;
    seccion.classList.add("con-selector");
    sel.addEventListener("click", function (e) {
      if (!e.target.dataset.ver) return;
      guardar(sel.dataset.guardar, e.target.dataset.ver);
      ver(e.target.dataset.ver);
      if (seccion.id === "trenes") trenes(new Date()); else historicos();
    });
    var elegido = leer(sel.dataset.guardar);
    ver(claves.indexOf(elegido) >= 0 ? elegido : claves[0]);
  });

  // ------------------------------------------------ compartir
  $("#compartir").hidden = false;
  $("#compartir").addEventListener("click", function () {
    var lineas = ["Talavera hoy"], f = $("#farmacias .abierta"), p = $("#gasolina .precio b"), t = $("#ahora-tiempo");
    if (f) lineas.push("Farmacia de guardia: " + f.dataset.calle + " (" + $(".cuando", f).textContent.toLowerCase() + ")");
    if (t && !t.hidden) lineas.push("Tiempo: " + $("#t-temp").textContent + ", " + $("#t-cielo").textContent.toLowerCase());
    if (p) lineas.push("Gasolina 95 desde " + p.textContent + " €");
    var texto = lineas.join("\n");
    if (navigator.share) navigator.share({ text: texto, url: D.url }).catch(function () { /* cancelado */ });
    else window.open("https://wa.me/?text=" + encodeURIComponent(texto + "\n" + D.url), "_blank", "noopener");
  });

  // ------------------------------------------------ en marcha
  function todo() {
    var ahora = new Date();
    fechas(ahora); farmacias(ahora); tiempo(ahora); trenes(ahora); luz(ahora);
  }
  todo();
  historicos();
  setInterval(function () { if (!document.hidden) todo(); }, 60000);
  document.addEventListener("visibilitychange", function () { if (!document.hidden) todo(); });
  var ancho = innerWidth;
  addEventListener("resize", function () {
    if (innerWidth !== ancho) { ancho = innerWidth; todo(); historicos(); }
  });
})();
