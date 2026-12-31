/* Todo lo que depende del momento en que se mira la página. Sin esto, la página
   sigue enseñando los horarios y los precios; solo pierde el «ahora». */
(function () {
  "use strict";
  var D = JSON.parse(document.getElementById("datos").textContent);
  var $ = function (s, r) { return (r || document).querySelector(s); };
  var $$ = function (s, r) { return Array.prototype.slice.call((r || document).querySelectorAll(s)); };
  var MADRID = { timeZone: "Europe/Madrid" };

  function reloj(d) {
    return d.toLocaleTimeString("es-ES", { timeZone: "Europe/Madrid", hour: "2-digit", minute: "2-digit", hourCycle: "h23" });
  }
  // "2026-12-31" en Madrid, esté donde esté quien mira
  function fechaMadrid(d) {
    return d.toLocaleDateString("sv-SE", MADRID);
  }
  function diasEntre(a, b) {
    return Math.round((Date.parse(b + "T12:00Z") - Date.parse(a + "T12:00Z")) / 864e5);
  }
  function euros(n, dec) { return n.toFixed(dec).replace(".", ","); }
  function guardar(k, v) { try { localStorage.setItem(k, v); } catch (e) { /* sin almacenamiento */ } }
  function leer(k) { try { return localStorage.getItem(k); } catch (e) { return null; } }
  function poner(id, k, v, s) {
    var c = document.getElementById(id);
    if (!c) return;
    $(".k", c).textContent = k; $("strong", c).textContent = v; $(".s", c).textContent = s;
  }

  // ------------------------------------------------ farmacias
  function farmacias(ahora) {
    var filas = $$(".farmacia[data-ini]");
    if (!filas.length) return;
    var abiertas = [], futuras = [];
    filas.forEach(function (li) {
      var ini = new Date(li.dataset.ini), fin = new Date(li.dataset.fin), e = $(".estado", li);
      var abierta = ini <= ahora && ahora < fin, pasada = fin <= ahora;
      li.classList.toggle("abierta", abierta);
      li.classList.toggle("pasada", pasada);
      li.orden = abierta ? 0 : pasada ? 2 : 1;
      e.hidden = false;
      e.textContent = abierta ? "Abierta ahora" : pasada ? "Turno terminado" : "Abre a las " + reloj(ini);
      if (abierta) abiertas.push(li); else if (!pasada) futuras.push(li);
    });
    filas.sort(function (a, b) { return a.orden - b.orden; })
      .forEach(function (li, i) { if (li.parentNode.children[i] !== li) li.parentNode.insertBefore(li, li.parentNode.children[i]); });
    $("#sin-guardia").hidden = abiertas.length + futuras.length > 0;
    if (abiertas.length) {
      poner("c-farmacia", "Farmacia abierta ahora", abiertas[0].dataset.calle,
        "hasta las " + reloj(new Date(abiertas[0].dataset.fin)) +
        (abiertas.length > 1 ? " · y " + (abiertas.length - 1) + " más" : ""));
    } else if (futuras.length) {
      poner("c-farmacia", "Próxima farmacia de guardia", futuras[0].dataset.calle, "desde las " + reloj(new Date(futuras[0].dataset.ini)));
    } else {
      poner("c-farmacia", "Farmacia de guardia", "Turnos terminados", "consulta el Colegio");
    }
  }

  // ------------------------------------------------ fechas
  function fechas(ahora) {
    var hoy = fechaMadrid(ahora), pasados = diasEntre(D.fecha, hoy), c = $("#caducado");
    c.hidden = pasados < 1;
    if (pasados >= 1) {
      c.textContent = "Estos datos son " + (pasados === 1 ? "de ayer" : "de hace " + pasados + " días") +
        ". Los de hoy se publican por la mañana.";
    }
    $$(".frase").forEach(function (f) { f.hidden = pasados >= 1; });
    $$(".dias li").forEach(function (li) {
      var n = diasEntre(hoy, li.dataset.fecha);
      li.hidden = n < 0;
      $(".dia", li).textContent = n === 0 ? "Hoy" : n === 1 ? "Mañana" : li.dataset.dia;
    });
    $$(".agenda [data-fecha]").forEach(function (s) {
      var n = diasEntre(hoy, s.dataset.fecha);
      if (n === 0) s.textContent = "Hoy"; else if (n === 1) s.textContent = "Mañana";
    });
    $$("[data-festivo]").forEach(function (li) {
      var n = diasEntre(hoy, li.dataset.festivo);
      li.hidden = n < 0;
      $(".falta", li).textContent = n === 0 ? "Hoy" : n === 1 ? "Mañana" : "en " + n + " días";
    });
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
  /* puntos: [{v, eje, globo}]. tipo: "linea" (escala ajustada) o "barras" (0 a 100) */
  function grafica(caja, puntos, o) {
    var W = caja.clientWidth, H = o.alto, arr = o.tipo === "barras" ? 6 : 24, aba = 24, lado = 14;
    if (!W) return;
    caja.textContent = "";
    var svg = el(caja, "svg", { viewBox: "0 0 " + W + " " + H, height: H, role: "img", "aria-label": o.titulo });
    var vs = puntos.map(function (p) { return p.v; });
    var min = o.tipo === "barras" ? 0 : Math.min.apply(null, vs), max = o.tipo === "barras" ? 100 : Math.max.apply(null, vs);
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
        if (!p.v) return;
        var t = y(p.v), r = Math.min(4, an / 2, base - t);
        el(svg, "path", { fill: "var(--serie)", d: "M" + (x(i) - an / 2) + " " + base + "V" + (t + r) + "q0 " + -r + " " + r + " " + -r +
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

  // ------------------------------------------------ tiempo por horas
  function horas(ahora) {
    // las horas de la predicción vienen en hora de Madrid: se comparan como texto
    var clave = fechaMadrid(ahora) + "T" + reloj(ahora).slice(0, 2) + ":00";
    var prox = D.horas.filter(function (h) { return h.hora >= clave; }).slice(0, 24);
    var caja = $("#horas");
    if (!caja) return;
    caja.hidden = prox.length < 6;
    if (!prox.length || prox[0].hora !== clave) return;
    var cielo = function (h) { return (D.cielos[h.codigo] || ["Sin descripción"])[0]; };
    poner("c-tiempo", "Previsto a esta hora", prox[0].temp + "°", cielo(prox[0]));
    if (caja.hidden) return;
    var eje = function (h) { var n = +h.hora.slice(11, 13); return n % 6 === 0 ? n + " h" : ""; };
    grafica($("#g-temp"), prox.map(function (h) {
      return { v: h.temp, eje: eje(h), globo: h.hora.slice(11, 16) + " · " + h.temp + "° · " + cielo(h) };
    }), { tipo: "linea", alto: 132, titulo: "Temperatura prevista en las próximas horas", formato: function (v) { return v + "°"; } });
    var conDato = prox.filter(function (h) { return h.lluvia !== null; });
    var pico = conDato.reduce(function (a, h) { return !a || h.lluvia > a.lluvia ? h : a; }, null);
    var llueve = pico && pico.lluvia >= 10;
    $("#t-lluvia").textContent = !pico ? "" : llueve
      ? "Probabilidad de lluvia: hasta un " + pico.lluvia + "%, a las " + pico.hora.slice(11, 16) + "."
      : "Sin lluvia prevista en estas horas.";
    $("#g-lluvia").hidden = !llueve;
    if (llueve) {
      grafica($("#g-lluvia"), prox.map(function (h) {
        return { v: h.lluvia || 0, eje: eje(h), globo: h.hora.slice(11, 16) + " · lluvia " + (h.lluvia === null ? "sin dato" : h.lluvia + "%") };
      }), { tipo: "barras", alto: 92, titulo: "Probabilidad de lluvia por horas" });
    }
    var cuerpo = $("#horas tbody");
    cuerpo.textContent = "";
    prox.forEach(function (h) {
      var tr = document.createElement("tr");
      [h.hora.slice(11, 16), cielo(h), h.temp + "°", h.lluvia === null ? "–" : h.lluvia + "%", h.viento === null ? "–" : h.viento + " km/h"]
        .forEach(function (t) { tr.appendChild(document.createElement("td")).textContent = t; });
      cuerpo.appendChild(tr);
    });
  }

  // ------------------------------------------------ gasolina
  function historicos() {
    $$(".historico").forEach(function (c) {
      var s = JSON.parse(c.dataset.serie), cada = Math.ceil(s.length / 4);
      grafica(c, s.map(function (p, i) {
        var f = +p.f.slice(8) + "/" + +p.f.slice(5, 7);
        return { v: p.v, eje: i % cada === 0 ? f : "", globo: f + " · " + euros(p.v, 3) + " €" };
      }), { tipo: "linea", alto: 120, titulo: "Precio mínimo de cada día", formato: function (v) { return euros(v, 3); } });
    });
  }
  function carburante(cual) {
    $$("[data-carburante]").forEach(function (p) { p.hidden = p.dataset.carburante !== cual; });
    $$("[data-ver]").forEach(function (b) { b.setAttribute("aria-pressed", String(b.dataset.ver === cual)); });
    historicos();
  }
  function litros(n) {
    $$(".deposito").forEach(function (p) {
      var min = +p.dataset.min, media = +p.dataset.media;
      $("output", p).textContent = n;
      $("input", p).value = n;
      $(".total", p).textContent = euros(n * min, 2) + " €";
      $(".ahorro", p).textContent = euros(n * (media - min), 2) + " €";
    });
  }
  var selector = $(".selector");
  if (selector) {
    selector.hidden = false;
    $("#gasolina").classList.add("con-selector");
    selector.addEventListener("click", function (e) {
      var v = e.target.dataset.ver;
      if (v) { guardar("carburante", v); carburante(v); }
    });
    carburante(leer("carburante") === "gasoleo" ? "gasoleo" : "g95");
  } else { historicos(); }
  $$(".deposito input").forEach(function (i) {
    i.addEventListener("input", function () { guardar("litros", i.value); litros(+i.value); });
  });
  var l = +leer("litros");
  if (l >= 10 && l <= 90) litros(l);

  // ------------------------------------------------ compartir
  var boton = $("#compartir");
  boton.hidden = false;
  boton.addEventListener("click", function () {
    var lineas = ["Talavera hoy"], c = $("#c-farmacia"), g = $("#c-gasolina"), f = $(".frase");
    if (f && !f.hidden) lineas.push(f.textContent);
    if (c) lineas.push($(".k", c).textContent + ": " + $("strong", c).textContent + ", " + $(".s", c).textContent);
    if (g) lineas.push($(".k", g).textContent + " " + $("strong", g).textContent + " (" + $(".s", g).textContent + ")");
    var texto = lineas.join("\n");
    if (navigator.share) navigator.share({ text: texto, url: D.url }).catch(function () { /* cancelado */ });
    else window.open("https://wa.me/?text=" + encodeURIComponent(texto + "\n" + D.url), "_blank", "noopener");
  });

  // ------------------------------------------------ en marcha
  function todo() {
    var ahora = new Date();
    fechas(ahora); farmacias(ahora); horas(ahora);
  }
  todo();
  setInterval(function () { if (!document.hidden) todo(); }, 60000);
  document.addEventListener("visibilitychange", function () { if (!document.hidden) todo(); });
  var ancho = innerWidth;
  addEventListener("resize", function () {
    if (innerWidth !== ancho) { ancho = innerWidth; horas(new Date()); historicos(); }
  });
})();
