# -*- coding: utf-8 -*-
"""
Monta la página de «Talavera hoy» a partir de los datos ya recogidos.

Aquí no se descarga nada ni se mira el reloj: con los mismos datos sale siempre el
mismo HTML. Lo que depende de la hora en que alguien abre la página (qué farmacia está
abierta, qué tren sale ahora, si los datos son de ayer) lo resuelve plantilla/pagina.js.
"""

import json
import re
import unicodedata
from datetime import date, datetime, timedelta
from html import escape
from pathlib import Path
from urllib.parse import quote

RAIZ = Path(__file__).resolve().parent
URL = "https://javiergonzalezmartinez.github.io/talavera-hoy/"

MESES = ["enero", "febrero", "marzo", "abril", "mayo", "junio", "julio",
         "agosto", "septiembre", "octubre", "noviembre", "diciembre"]
DIAS = ["lunes", "martes", "miércoles", "jueves", "viernes", "sábado", "domingo"]

NUBE = '<path d="M7 18h10.5a4 4 0 0 0 .6-7.95A6 6 0 0 0 6.6 9.6 4.25 4.25 0 0 0 7 18Z"/>'
NUBE_ALTA = '<path d="M7 14.5h10.5a3.7 3.7 0 0 0 .5-7.36A5.7 5.7 0 0 0 7 6.8a3.9 3.9 0 0 0 0 7.7Z"/>'
SIMBOLOS = {
    "sol": '<g class="s"><circle cx="12" cy="12" r="4.3"/><path d="M12 2.5v2.4M12 19.1v2.4M2.5 12h2.4M19.1 12h2.4M5.3 5.3 7 7M17 17l1.7 1.7M5.3 18.7 7 17M17 7l1.7-1.7"/></g>',
    "luna": '<path class="s" d="M19.5 14.2A8 8 0 0 1 9.8 4.5a8 8 0 1 0 9.7 9.7Z"/>',
    "claros": '<g class="s"><circle cx="16" cy="8" r="3.2"/><path d="M16 1.8v1.6M22.2 8h-1.6M20.4 3.6l-1.1 1.1M11.6 3.6l1.1 1.1"/></g><path class="tapa" d="M6.5 20h9a3.6 3.6 0 0 0 .5-7.15A5.3 5.3 0 0 0 6 12.6 3.75 3.75 0 0 0 6.5 20Z"/>',
    "nube": NUBE,
    "niebla": '<path d="M4 8h13M7 12h13M4 16h12"/>',
    "lluvia": NUBE_ALTA + '<path class="g" d="m8.5 17.5-1 3M12.7 17.5l-1 3M16.9 17.5l-1 3"/>',
    "nieve": NUBE_ALTA + '<path class="g" d="M8 18.2v.1M12 18.2v.1M16 18.2v.1M10 21.2v.1M14 21.2v.1"/>',
    "tormenta": NUBE_ALTA + '<path class="s" d="m13 15.5-2.6 3.6h3L11 22.5"/>',
}


# ---------------------------------------------------------------- texto

def sin_tildes(t):
    return "".join(c for c in unicodedata.normalize("NFD", t)
                   if unicodedata.category(c) != "Mn")


def recortar(t, n):
    t = (t or "").strip()
    if len(t) <= n:
        return t
    return t[:n].rsplit(" ", 1)[0].rstrip(",.;: -") + "…"


def fecha_larga(d):
    return f"{DIAS[d.weekday()]}, {d.day} de {MESES[d.month - 1]} de {d.year}"


def fecha_corta(d):
    return f"{d.day} {MESES[d.month - 1][:3]}"


def euros(v, decimales=3):
    return f"{v:.{decimales}f}".replace(".", ",")


def telefono(t):
    """'925805553' -> '925 80 55 53'"""
    n = re.sub(r"\D", "", t or "")
    return f"{n[:3]} {n[3:5]} {n[5:7]} {n[7:]}" if len(n) == 9 else (t or "")


MINUSCULAS = {"A", "De", "Del", "La", "Las", "Los", "El", "Y", "En"}
ABREV = [(r"\bAVDA\b\.?", "Avda."), (r"\bCTRA\b\.?", "Ctra."), (r"\bPOLIGONO\b", "Polígono"),
         (r"\bPRINCIPE\b", "Príncipe"), (r"\bKM\b\.?\s*", "km "), (r",?\s*\bS/?N\b", ", s/n"),
         (r"\bN-?V\b", "N-V")]


def capitalizar(t):
    """'MARIA PAZ FERNANDEZ-LAHERA' -> 'Maria Paz Fernandez-Lahera' (sin inventar tildes)."""
    t = re.sub(r"\s+", " ", (t or "").strip())
    if not t.isupper():
        return t
    palabras = t.title().split(" ")
    return " ".join(p.lower() if i and p in MINUSCULAS else p for i, p in enumerate(palabras))


def direccion(txt):
    """'AVDA. DEL PRINCIPE, 41' -> 'Avda. del Príncipe, 41'"""
    t = capitalizar(txt)
    t = re.sub(r"^C/\s*", "C/ ", t, flags=re.I)
    for patron, bien in ABREV:
        t = re.sub(patron, bien, t, flags=re.I)
    # el Ministerio repite a veces el punto kilométrico al final
    t = re.sub(r"(km ([\d.,]*\d).*?)[\s,]+km \2$", r"\1", t)
    return recortar(t, 64)


def mapa(consulta):
    return "https://www.google.com/maps/search/?api=1&query=" + quote(consulta)


def dibujo(nombre, clase=""):
    return f'<svg class="ic {clase}" viewBox="0 0 24 24" aria-hidden="true"><use href="#i-{nombre}"/></svg>'


# ---------------------------------------------------------------- piezas

def seccion(ident, titulo, fuente, cuerpo):
    return (f'<section id="{ident}"><header><h2>{escape(titulo)}</h2>'
            f'<p class="fuente">{fuente}</p></header>{cuerpo}</section>')


def vacio(texto):
    return f'<p class="vacio">{texto}</p>'


def farmacias(datos):
    """La primera pantalla: la farmacia abierta. Los turnos que vienen después, en pequeño."""
    lista = datos.get("farmacias") or []
    enlace = '<a href="https://farmaciasdeguardia.cofcam.es/">farmaciasdeguardia.cofcam.es</a>'
    if not lista:
        return ('<section id="farmacias"><h2>Farmacia de guardia</h2>'
                + vacio(f"No hay guardias publicadas para Talavera. Compruébalo en {enlace}.") + "</section>")
    filas = []
    for f in sorted(lista, key=lambda f: (f.get("inicio") or "", f["hora_inicio"])):
        calle = direccion(f["direccion"])
        nombre = capitalizar(f["nombre"])
        # «Enrique Martin Amago (Farmacia Capitan)»: el nombre del local ayuda más que el del titular
        local = re.search(r"\((Farmacia [^)]+)\)", nombre)
        nombre = local[1] if local else "Farmacia " + nombre
        tel = f.get("telefono") or f.get("telefono2") or ""
        horas = ""
        if f.get("inicio") and f.get("fin"):
            horas = f' data-ini="{escape(f["inicio"])}" data-fin="{escape(f["fin"])}"'
        filas.append(
            f'<li{horas} data-calle="{escape(calle)}"><div><h3>{escape(calle)}</h3>'
            f'<p><span class="cuando">De {escape(f["hora_inicio"])} a {escape(f["hora_fin"])}</span>'
            f'<span class="local"> · {escape(nombre)}</span></p>'
            + ("<p><b>Guardia localizada: llama antes de ir.</b></p>" if f.get("localizada") else "")
            + '</div><p class="botones">'
            + (f'<a class="boton lleno" href="tel:{escape(re.sub(r"[^0-9+]", "", tel))}">Llamar'
               f'<span class="numero"> {escape(telefono(tel))}</span></a>' if tel else "")
            + f'<a class="boton" href="{escape(mapa("Farmacia, " + calle + ", Talavera de la Reina"))}">Cómo ir</a>'
            '</p></li>')
    return ('<section id="farmacias"><h2>Farmacia de guardia</h2>'
            f'<p id="sin-guardia" hidden>Los turnos que tenemos ya han terminado. Mira la guardia actual en {enlace}.</p>'
            f'<ul>{"".join(filas)}</ul></section>')


def alertas(datos):
    """Avisos oficiales de AEMET. Si no hay, no ocupan sitio."""
    filas = []
    for a in datos.get("alertas") or []:
        ini, fin = datetime.fromisoformat(a["inicio"]), datetime.fromisoformat(a["fin"])
        filas.append(f'<li class="{escape(a["nivel"])}" data-hasta="{escape(a["fin"])}">'
                     f'<b>Aviso {escape(a["nivel"])} por {escape(a["que"].lower())}</b> '
                     f'{DIAS[ini.weekday()]} {ini.day}, de {ini:%H:%M} a {fin:%H:%M}'
                     f'{"" if fin.date() == ini.date() else f" del {DIAS[fin.weekday()]}"}. '
                     '<a href="https://www.aemet.es/es/eltiempo/prediccion/avisos?l=684502">AEMET</a></li>')
    return f'<ul class="alertas">{"".join(filas)}</ul>' if filas else ""


def el_tiempo(datos):
    t = datos.get("tiempo") or {}
    if not t.get("dias"):
        return seccion("tiempo", "El tiempo", "AEMET", vacio("No se pudo consultar la predicción esta mañana."))
    filas = []
    for i, d in enumerate(t["dias"]):
        f = date.fromisoformat(d["fecha"])
        dia = DIAS[f.weekday()].capitalize()
        nombre = "Hoy" if i == 0 else "Mañana" if i == 1 else dia
        extra = []
        if (d.get("lluvia") or 0) >= 10:
            extra.append(f'lluvia {d["lluvia"]}%')
        if (d.get("racha") or 0) >= 50:
            extra.append(f'rachas de {d["racha"]} km/h')
        if (d.get("uv") or 0) >= 8:
            extra.append(f'sol muy fuerte (UV {d["uv"]})')
        filas.append(
            f'<li data-fecha="{d["fecha"]}" data-dia="{dia}"><b class="dia">{nombre}</b>{dibujo(d["icono"])}'
            f'<span class="cielo">{escape(d["cielo"])}'
            + (f'<small>{", ".join(extra)}</small>' if extra else "")
            + f'</span><span class="temp"><b>{d["max"]}°</b> {d["min"]}°</span></li>')
    sol = t.get("sol") or {}
    pie = f'<p class="nota">El sol sale a las {sol["sale"]} y se pone a las {sol["pone"]}.</p>' if sol.get("sale") else ""
    return seccion("tiempo", "El tiempo", escape(t.get("fuente") or ""),
                   '<div id="ahora-tiempo" hidden><p class="grande"><span id="t-ico"></span><b id="t-temp"></b>'
                   '<span><span id="t-cielo"></span><small id="t-hora"></small></span></p><p id="t-lluvia"></p><div class="grafica" id="g-temp"></div></div>'
                   f'<ul class="dias">{"".join(filas)}</ul>{pie}')


def trenes(datos):
    t = datos.get("trenes") or {}
    if not any(t.values()):
        if "trenes" in (datos.get("fallos") or {}):
            return seccion("trenes", "Trenes", "Renfe", vacio(
                'Esta mañana no se pudieron leer los horarios. Míralos en <a href="https://www.renfe.com/">renfe.com</a>.'))
        return ""
    pestanas, paneles = [], []
    for clave, titulo in (("a_madrid", "A Madrid"), ("desde_madrid", "Desde Madrid"), ("a_extremadura", "A Extremadura")):
        filas = []
        for tren in t.get(clave) or []:
            sale = datetime.fromisoformat(tren["sale"])
            destinos = " y ".join(f'{escape(d["estacion"])} <span class="llega">{d["llega"][11:16]}</span>'
                                  if clave == "a_extremadura" else escape(d["estacion"]) for d in tren["destinos"])
            llega = datetime.fromisoformat(tren["destinos"][0]["llega"])
            minutos = int((llega - sale).total_seconds() // 60)
            if clave == "a_extremadura":
                medio = destinos
            else:
                medio = f'llega a las {llega:%H:%M}<span class="llega"> · {minutos // 60} h {minutos % 60:02d}</span>'
            lugar = "" if clave == "a_extremadura" else f'<span class="estacion">{destinos}</span>'
            filas.append(f'<li data-sale="{tren["sale"]}"><b>{sale:%H:%M}</b><span>{medio}</span>{lugar}</li>')
        if filas:
            pestanas.append(f'<button type="button" aria-pressed="false" data-ver="{clave}">{titulo}</button>')
            paneles.append(f'<div data-panel="{clave}"><h3 class="sub">{titulo}</h3><ol class="horario">{"".join(filas)}</ol>'
                           '<p class="nota fin" hidden></p></div>')
    return seccion("trenes", "Próximos trenes", "Renfe, horario previsto",
                   f'<div class="selector" data-guardar="tren" hidden>{"".join(pestanas)}</div>{"".join(paneles)}'
                   '<button type="button" class="mas" id="mas-trenes" hidden>Ver más trenes</button>')


def gasolina(datos, historico):
    g = datos.get("gasolina") or {}
    if not g.get("g95") and not g.get("gasoleo"):
        return seccion("gasolina", "Gasolina", "Ministerio",
                       vacio('El Ministerio no dio los precios esta mañana. Consúltalos en '
                             '<a href="https://geoportalgasolineras.es/">geoportalgasolineras.es</a>.'))
    previos = [k for k in sorted(historico) if k < datos["fecha"]]
    paneles, pestanas = [], []
    for clave, campo, titulo in (("g95", "g95", "Gasolina 95"), ("gasoleo", "ga", "Diésel")):
        lista = g.get(clave) or []
        if not lista:
            continue
        # mismo precio, un solo titular: repetirlo en cada estación no dice nada nuevo
        grupos = {}
        for e in lista:
            grupos.setdefault(e[campo], []).append(e)
        bloques = []
        for precio, estaciones in list(grupos.items())[:3]:
            total = max(((g.get("empates") or {}).get(clave) or {}).get(str(precio), 0), len(estaciones))
            en = "en una gasolinera" if total == 1 else f"en {total} gasolineras"
            if total > len(estaciones):
                en += ". Las más cercanas:"
            filas = "".join(
                f'<li><a href="{escape(mapa(str(e["lat"]) + "," + str(e["lon"])))}"><b>{escape(capitalizar(e["rotulo"]))}</b>'
                f'<span class="calle">{escape(direccion(e["direccion"]))}'
                + ("" if "TALAVERA" in sin_tildes(e["localidad"].upper()) else ", " + escape(capitalizar(e["localidad"])))
                + f'</span><span class="km">{euros(e["km"], 1)} km</span></a></li>' for e in estaciones[:4])
            bloques.append(f'<p class="precio"><b>{euros(precio)}</b> €/l <span>{en}</span></p><ul class="estaciones">{filas}</ul>')
        minimo, media = lista[0][campo], (g.get("medias") or {}).get(clave)
        frases = []
        if media and media > minimo:
            frases.append(f"Llenar 50 litros: {euros(50 * minimo, 2)} €, unos {euros(50 * (media - minimo), 2)} € "
                          "menos que en una de precio medio.")
        if previos and (historico[previos[-1]].get(clave) or {}).get("min"):
            antes = date.fromisoformat(previos[-1])
            dif = round((minimo - historico[previos[-1]][clave]["min"]) * 100, 1)
            cuando = ("ayer" if (date.fromisoformat(datos["fecha"]) - antes).days == 1 else f"el {fecha_corta(antes)}")
            frases.append(f"Igual que {cuando}." if dif == 0 else
                          f'{"Sube" if dif > 0 else "Baja"} {euros(abs(dif), 1)} céntimos desde {cuando}.')
        serie = [{"f": k, "v": v[clave]["min"]} for k, v in sorted(historico.items())
                 if (v.get(clave) or {}).get("min")][-60:]
        evolucion = (f'<h3 class="sub">El precio más bajo de cada día</h3><div class="grafica historico" '
                     f'data-serie="{escape(json.dumps(serie))}"></div>' if len(serie) >= 7 else "")
        pestanas.append(f'<button type="button" aria-pressed="false" data-ver="{clave}">{titulo}</button>')
        paneles.append(f'<div data-panel="{clave}"><h3 class="sub">{titulo}</h3>{"".join(bloques)}'
                       f'<p class="nota">{" ".join(frases)}</p>{evolucion}</div>')
    m = re.search(r"(\d{1,2})/(\d{1,2})/\d{4}\s+(\d{1,2}:\d{2})", g.get("actualizado") or "")
    return seccion("gasolina", "Gasolina", "Ministerio" + (f", {m[3]}" if m else ""),
                   f'<div class="selector" data-guardar="carburante" hidden>{"".join(pestanas)}</div>{"".join(paneles)}')


def horas_seguidas(precios, cuantas, mejor):
    """El tramo de horas seguidas más barato (min) o más caro (max)."""
    tramos = [(sum(p["c"] for p in precios[i:i + cuantas]) / cuantas, i) for i in range(len(precios) - cuantas + 1)]
    media, i = mejor(tramos)
    return media, int(precios[i]["hora"][11:13]), int(precios[i]["hora"][11:13]) + cuantas


def luz(datos):
    precios = datos.get("luz") or []
    if len(precios) < 23:          # 23 y 25 horas, los días de cambio de hora
        return ""
    barato, b1, b2 = horas_seguidas(precios, 2, min)
    caro, c1, c2 = horas_seguidas(precios, 3, max)
    serie = json.dumps([[p["hora"], p["c"]] for p in precios], separators=(",", ":"))
    return seccion("luz", "La luz", "Red Eléctrica, tarifa regulada",
                   f'<p>Lo más barato, <b>de {b1} a {b2} h</b> ({euros(barato, 1)} cént/kWh). '
                   f'Lo más caro, <b>de {c1} a {c2} h</b> ({euros(caro, 1)}).</p>'
                   f'<div class="grafica" id="g-luz" data-serie="{escape(serie)}"></div>')


STOP = {"para", "con", "los", "las", "del", "por", "una", "unos", "unas", "que", "como",
        "sus", "este", "esta", "entre", "sobre", "desde", "hasta", "tras", "mas", "pero",
        "talavera", "ayuntamiento"}


def _clave(t):
    """Palabras con peso del titular, para no repetir la misma noticia dos veces."""
    limpio = re.sub(r"[^a-z0-9 ]", " ", sin_tildes(t).lower()).split()
    return {p for p in limpio if len(p) > 3 and p not in STOP}


def _repetida(clave, vistas):
    return any(len(clave & v) >= 2 and len(clave & v) / max(1, min(len(clave), len(v))) >= 0.5
               for v in vistas)


def noticias(datos):
    vistas, filas = [], []

    def anadir(lista, medio, tope, clase=""):
        for n in lista or []:
            if tope <= 0:
                return
            k = _clave(n["titulo"])
            if _repetida(k, vistas):
                continue
            vistas.append(k)
            tope -= 1
            cuando = f', {fecha_corta(date.fromisoformat(n["fecha"]))}' if n.get("fecha") else ""
            filas.append(f'<li{clase}><a href="{escape(n["url"])}">{escape(n["titulo"])}</a> '
                         f'<span class="meta">{medio}{cuando}</span></li>')
    anadir(datos.get("avisos"), "Aviso del Ayuntamiento", 2, ' class="aviso"')
    anadir(datos.get("prensa"), "La Tribuna", 5)
    anadir(datos.get("noticias_ayto"), "Ayuntamiento", 6 - len(filas) if len(filas) < 5 else 2)
    if not filas:
        return ""
    return seccion("noticias", "Titulares", "", f'<ul class="titulares">{"".join(filas)}</ul>')


def planes(datos, fijos, dias=7):
    """Lo que hay para hacer en los próximos días: actos con hora, visitas y mercadillo."""
    hoy = date.fromisoformat(datos["fecha"])
    festivos = {f["fecha"]: f for f in fijos["festivos"]}
    sustituidos = [c["sustituye"] for c in fijos["citas"] if c.get("sustituye")]
    actos = []                     # (día, hora, título, detalle, enlace)
    for c in fijos["citas"]:
        ini = datetime.fromisoformat(c["inicio"])
        actos.append((ini.date(), f"{ini:%H:%M}", c["titulo"], c["detalle"], c["fuente"]))
    for e in datos.get("agenda") or []:
        try:
            ini, fin = datetime.fromisoformat(e["inicio"]), datetime.fromisoformat(e["fin"])
        except ValueError:
            continue
        if any(s in sin_tildes(e["titulo"]).upper() for s in sustituidos):
            continue
        hasta = f"Hasta el {fin.day} de {MESES[fin.month - 1]}. " if fin.date() > ini.date() else ""
        actos.append((max(ini.date(), hoy) if hasta else ini.date(), "" if e["todo_el_dia"] else f"{ini:%H:%M}",
                      e["titulo"], hasta + (e.get("lugar") or ""), e["url"]))
    por_dia = {}
    for d, hora, titulo, detalle, enlace in sorted(actos, key=lambda a: (a[0], a[1] or "99")):
        if hoy <= d < hoy + timedelta(days=dias):
            por_dia.setdefault(d, []).append(
                f'<li data-inicio="{d.isoformat()}T{hora}"><b class="hora">{hora}</b><div><a href="{escape(enlace)}">{escape(titulo)}</a>'
                + (f'<p>{escape(detalle)}</p>' if detalle else "") + '</div></li>')
    bloques = []
    for d in sorted(set(por_dia) | {date.fromisoformat(f) for f in festivos
                                    if hoy.isoformat() <= f < (hoy + timedelta(days=dias)).isoformat()}):
        nombre = f"{DIAS[d.weekday()].capitalize()} {d.day}"
        f = festivos.get(d.isoformat())
        fiesta = f' <span class="festivo">Festivo{" local" if f.get("local") else ""}: {escape(f["nombre"])}</span>' if f else ""
        actos_dia = "".join(por_dia.get(d, []))
        bloques.append(f'<div class="jornada" data-fecha="{d.isoformat()}"><h3><span class="dia">{nombre}</span>{fiesta}</h3>'
                       + (f'<ul>{actos_dia}</ul>' if actos_dia else "") + '</div>')
    # lo que abre varios días se cuenta una vez, y solo si abre alguno de los próximos
    semana = [hoy + timedelta(days=n) for n in range(dias)]
    visitas = [v for v in fijos["visitas"] if any(
        d.weekday() in v["dias"] and d.isoformat() <= v.get("hasta", "9999")
        and not (v.get("sin_festivos") and d.isoformat() in festivos) for d in semana)]
    if visitas:
        bloques.append('<div class="visitas"><h3>Esta semana también</h3><ul>' + "".join(
            f'<li><a href="{escape(v["fuente"])}">{escape(v["titulo"])}</a>'
            f'<p>{escape(". ".join(x for x in (v["detalle"], v["cuando"]) if x))}.</p></li>' for v in visitas) + '</ul></div>')
    siguiente = next((f for f in fijos["festivos"] if f["fecha"] >= (hoy + timedelta(days=dias)).isoformat()), None)
    pie = ""
    if siguiente:
        d = date.fromisoformat(siguiente["fecha"])
        pie = (f'{"Después, el siguiente" if any(f in festivos for f in [x.isoformat() for x in por_dia]) else "El próximo"} festivo es el '
               f'{d.day} de {MESES[d.month - 1]}: {siguiente["nombre"]}. ')
    return seccion("planes", "Planes", "", ("".join(bloques) or vacio("No hay actos apuntados para esta semana.")) +
                   f'<p class="nota">{escape(pie)}<a href="https://talavera.es/agenda/">Agenda municipal</a></p>')


def telefonos(fijos):
    filas = "".join(f'<li><a href="tel:{t["numero"]}">{escape(t["nombre"])}<b>{escape(telefono(t["numero"]))}</b></a></li>'
                    for t in fijos["telefonos"])
    return f'<section id="telefonos"><header><h2>Teléfonos</h2></header><ul>{filas}</ul></section>'


# ---------------------------------------------------------------- página

NOMBRES = {"noticias_ayto": "las noticias del Ayuntamiento", "prensa": "La Tribuna",
           "farmacias": "las farmacias de guardia", "gasolina": "los precios de la gasolina",
           "agenda": "la agenda municipal", "tiempo": "la predicción del tiempo",
           "alertas": "los avisos de AEMET", "trenes": "los trenes", "luz": "el precio de la luz"}


def render(datos, historico=None):
    fijos = json.loads((RAIZ / "datos_fijos.json").read_text(encoding="utf-8"))
    css = (RAIZ / "plantilla" / "estilos.css").read_text(encoding="utf-8")
    js = (RAIZ / "plantilla" / "pagina.js").read_text(encoding="utf-8")
    hoy = date.fromisoformat(datos["fecha"])
    generado = datetime.fromisoformat(datos["generado"])
    fallos = datos.get("fallos") or {}
    faltan = ""
    if fallos:
        faltan = (f'<p>Esta mañana no se pudo leer: {", ".join(NOMBRES.get(k, k) for k in fallos)}. '
                  'Lo que falta, falta: no se rellena con estimaciones.</p>')
    t = datos.get("tiempo") or {}
    para_js = {"fecha": datos["fecha"], "horas": t.get("horas") or [], "lluvias": t.get("lluvias") or [], "url": URL}
    incrustado = json.dumps(para_js, ensure_ascii=False, separators=(",", ":")).replace("<", "\\u003c")
    simbolos = "".join(f'<symbol id="i-{k}" viewBox="0 0 24 24">{v}</symbol>' for k, v in SIMBOLOS.items())
    descripcion = ("La farmacia de guardia abierta ahora, el tiempo, los próximos trenes, la gasolina más barata, "
                   "la luz y los planes en Talavera de la Reina.")

    return f"""<!DOCTYPE html>
<html lang="es">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">
<title>Talavera hoy, {escape(fecha_corta(hoy))}</title>
<meta name="description" content="{descripcion}">
<meta name="theme-color" content="#163a86" media="(prefers-color-scheme: light)">
<meta name="theme-color" content="#0f2558" media="(prefers-color-scheme: dark)">
<link rel="canonical" href="{URL}">
<meta property="og:title" content="Talavera hoy">
<meta property="og:description" content="{descripcion}">
<meta property="og:type" content="website">
<meta property="og:url" content="{URL}">
<meta property="og:locale" content="es_ES">
<meta property="og:image" content="{URL}portada.png">
<meta name="twitter:card" content="summary_large_image">
<link rel="icon" href="icono.svg" type="image/svg+xml">
<link rel="apple-touch-icon" href="icono-180.png">
<link rel="manifest" href="manifest.webmanifest">
<link rel="preload" href="fuentes/alegreya-latin-800-normal.woff2" as="font" type="font/woff2" crossorigin>
<style>
{css}</style>
</head>
<body>
<svg width="0" height="0" style="position:absolute" aria-hidden="true"><defs>{simbolos}</defs></svg>
<header class="cabecera"><div class="ancho">
<div class="titulo"><h1>Talavera hoy</h1><p>{escape(fecha_larga(hoy).rsplit(" de ", 1)[0].capitalize())}</p></div>
<p id="caducado" hidden></p>
{farmacias(datos)}
</div></header>
<div class="azulejos" aria-hidden="true"></div>
<main class="ancho">
{alertas(datos)}
<div class="columnas">
<div>
{el_tiempo(datos)}
{planes(datos, fijos)}
{noticias(datos)}
</div>
<div>
{trenes(datos)}
{gasolina(datos, historico or {})}
{luz(datos)}
{telefonos(fijos)}
</div>
</div>
</main>
<div class="azulejos" aria-hidden="true"></div>
<footer class="ancho">
<p><button type="button" id="compartir" class="boton lleno" hidden>Compartir lo de hoy</button></p>
{faltan}
<p>Actualizado el {hoy.day} de {MESES[hoy.month - 1]} a las {generado:%H:%M}. Los datos se recogen cada mañana de
<a href="https://farmaciasdeguardia.cofcam.es/">Colegio de Farmacéuticos</a>,
<a href="https://www.aemet.es/es/eltiempo/prediccion/municipios/talavera-de-la-reina-id45165">AEMET</a>{' y <a href="https://open-meteo.com/">Open-Meteo</a>' if t.get("fuente") == "Open-Meteo" else ""},
<a href="https://data.renfe.com/">Renfe</a>, <a href="https://geoportalgasolineras.es/">Ministerio</a>,
<a href="https://www.ree.es/es/datos">Red Eléctrica</a>, <a href="https://talavera.es/noticias/">Ayuntamiento</a> y
<a href="https://www.latribunadetalavera.es/seccion/-/Talavera">La Tribuna</a>, y pueden cambiar durante el día.</p>
<p>Web independiente, no oficial. Hecha por <a href="https://github.com/javiergonzalezmartinez">Javier González Martínez</a>
(<a href="https://github.com/javiergonzalezmartinez/talavera-hoy">código</a>).</p>
</footer>
<script type="application/json" id="datos">{incrustado}</script>
<script>
{js}</script>
</body>
</html>
"""
