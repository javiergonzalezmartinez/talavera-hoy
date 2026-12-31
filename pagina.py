# -*- coding: utf-8 -*-
"""
Monta la página de «Talavera hoy» a partir de los datos ya recogidos.

Aquí no se descarga nada ni se mira el reloj: con los mismos datos sale siempre el
mismo HTML. Lo que depende de la hora en que alguien abre la página (qué farmacia está
abierta, qué temperatura toca, si los datos son de ayer) lo resuelve plantilla/pagina.js.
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

# código WMO -> (descripción, dibujo)
WMO = {
    0: ("Despejado", "sol"), 1: ("Poco nuboso", "claros"), 2: ("Nubes y claros", "claros"),
    3: ("Cubierto", "nube"), 45: ("Niebla", "niebla"), 48: ("Niebla helada", "niebla"),
    51: ("Llovizna débil", "lluvia"), 53: ("Llovizna", "lluvia"), 55: ("Llovizna fuerte", "lluvia"),
    56: ("Llovizna helada", "lluvia"), 57: ("Llovizna helada", "lluvia"),
    61: ("Lluvia débil", "lluvia"), 63: ("Lluvia", "lluvia"), 65: ("Lluvia fuerte", "lluvia"),
    66: ("Lluvia helada", "lluvia"), 67: ("Lluvia helada", "lluvia"),
    71: ("Nieve débil", "nieve"), 73: ("Nieve", "nieve"), 75: ("Nieve fuerte", "nieve"),
    77: ("Nieve granulada", "nieve"),
    80: ("Chubascos", "lluvia"), 81: ("Chubascos", "lluvia"), 82: ("Chubascos fuertes", "lluvia"),
    85: ("Chubascos de nieve", "nieve"), 86: ("Chubascos de nieve", "nieve"),
    95: ("Tormenta", "tormenta"), 96: ("Tormenta con granizo", "tormenta"),
    99: ("Tormenta fuerte", "tormenta"),
}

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
    return (f'<section id="{ident}" class="panel"><header><h2>{escape(titulo)}</h2>'
            f'<p class="fuente">{fuente}</p></header>{cuerpo}</section>')


def vacio(texto):
    return f'<p class="vacio">{texto}</p>'


def frase_del_dia(datos, fijos):
    """Lo del día en un par de frases, solo con lo que dicen los datos."""
    frases = []
    dias = (datos.get("tiempo") or {}).get("dias") or []
    if dias and dias[0]["fecha"] == datos["fecha"]:
        d = dias[0]
        tono = ("Día de mucho frío" if d["max"] < 7 else "Día frío" if d["max"] < 13 else
                "Día fresco" if d["max"] < 19 else "Temperatura suave" if d["max"] < 27 else
                "Día de calor" if d["max"] < 35 else "Día de mucho calor")
        p = d.get("lluvia")
        lluvia = ("" if p is None else ", sin lluvia a la vista" if p < 15 else
                  ", con alguna opción de lluvia" if p < 50 else ", con lluvia probable")
        frases.append(f'{tono}, entre {d["min"]}° y {d["max"]}°{lluvia}.')
        if d["min"] <= 0:
            frases.append("Ojo con el hielo a primera hora.")
        elif (d.get("racha") or 0) >= 60:
            frases.append(f'Rachas de viento de hasta {d["racha"]} km/h.')
        elif (d.get("uv") or 0) >= 8:
            frases.append("El sol pega fuerte: crema y sombra a mediodía.")
    hoy = date.fromisoformat(datos["fecha"])
    for f in fijos["festivos"]:
        falta = (date.fromisoformat(f["fecha"]) - hoy).days
        if falta in (0, 1):
            frases.append(f'{"Hoy" if falta == 0 else "Mañana"} es festivo'
                          f'{" local" if f.get("local") else ""}: {f["nombre"]}.')
    return " ".join(frases)


def cifras(datos):
    """Tres datos de un vistazo. Farmacia y temperatura los ajusta la página a la hora real."""
    celdas = []
    guardias = datos.get("farmacias") or []
    if guardias:
        celdas.append(("farmacias", "Farmacia de guardia", f"{len(guardias)} turnos",
                       "mira abajo el horario", "c-farmacia"))
    else:
        celdas.append(("farmacias", "Farmacia de guardia", "Sin datos", "consulta el Colegio", ""))
    dias = (datos.get("tiempo") or {}).get("dias") or []
    if dias:
        cielo = WMO.get(dias[0]["codigo"], ("", ""))[0]
        celdas.append(("tiempo", "Tiempo hoy", f'{dias[0]["max"]}° / {dias[0]["min"]}°', cielo, "c-tiempo"))
    else:
        celdas.append(("tiempo", "Tiempo", "Sin datos", "", ""))
    g95 = (datos.get("gasolina") or {}).get("g95") or []
    if g95:
        e = g95[0]
        celdas.append(("gasolina", "Gasolina 95 desde", f'{euros(e["g95"])} €',
                       f'{capitalizar(e["rotulo"])}, a {euros(e["km"], 1)} km', "c-gasolina"))
    else:
        celdas.append(("gasolina", "Gasolina 95", "Sin datos", "", ""))
    return '<div class="cifras">' + "".join(
        f'<a href="#{a}"{f" id={i}" if i else ""}><span class="k">{escape(k)}</span>'
        f'<strong>{escape(v)}</strong><span class="s">{escape(s)}</span></a>'
        for a, k, v, s, i in celdas) + "</div>"


def farmacias(datos):
    lista = datos.get("farmacias") or []
    fuente = "Colegio de Farmacéuticos de Castilla-La Mancha · " + fecha_corta(date.fromisoformat(datos["fecha"]))
    enlace = '<a href="https://farmaciasdeguardia.cofcam.es/">farmaciasdeguardia.cofcam.es</a>'
    if not lista:
        return seccion("farmacias", "Farmacias de guardia", fuente,
                       vacio(f"No hay guardias publicadas para Talavera. Compruébalo en {enlace}."))
    filas = []
    for f in sorted(lista, key=lambda f: (f.get("inicio") or "", f["hora_inicio"])):
        # «ENRIQUE MARTIN AMAGO (FARMACIA CAPITAN)»: manda la calle, que es lo que se busca
        nombre = capitalizar(f["nombre"]).replace("(Farmacia", "(farmacia")
        calle = direccion(f["direccion"])
        tel = f.get("telefono") or f.get("telefono2") or ""
        noche = f["turno"] == "noche"
        horas = ""
        if f.get("inicio") and f.get("fin"):
            horas = f' data-ini="{escape(f["inicio"])}" data-fin="{escape(f["fin"])}"'
        localizada = ('<p class="ojo">Guardia localizada: llama antes de ir.</p>'
                      if f.get("localizada") else "")
        filas.append(
            f'<li class="farmacia"{horas} data-calle="{escape(calle)}">'
            f'<div><h3>{escape(calle)}</h3><p class="meta">{escape(nombre)}</p>'
            f'<p class="turno">{dibujo("luna" if noche else "sol")}'
            f'<span>{"Noche" if noche else "Día"}, de {escape(f["hora_inicio"])} a {escape(f["hora_fin"])}</span>'
            f'<span class="estado" hidden></span></p>{localizada}</div>'
            '<p class="botones">'
            + (f'<a class="boton lleno" href="tel:{escape(re.sub(r"[^0-9+]", "", tel))}">Llamar'
               f'<small>{escape(telefono(tel))}</small></a>' if tel else "")
            + f'<a class="boton" href="{escape(mapa("Farmacia, " + calle + ", Talavera de la Reina"))}">Cómo ir</a>'
            '</p></li>')
    return seccion("farmacias", "Farmacias de guardia", fuente,
                   f'<p id="sin-guardia" class="ojo" hidden>Estos turnos ya han terminado. Mira la guardia actual en {enlace}.</p>'
                   f'<ul class="lista">{"".join(filas)}</ul>')


def el_tiempo(datos):
    t = datos.get("tiempo") or {}
    if not t.get("dias"):
        return seccion("tiempo", "El tiempo", "Open-Meteo",
                       vacio("No se pudo consultar la predicción esta mañana."))
    filas = []
    dias = t["dias"]
    suelo, techo = min(d["min"] for d in dias), max(d["max"] for d in dias)
    ancho = max(1, techo - suelo)
    for i, d in enumerate(dias):
        f = date.fromisoformat(d["fecha"])
        nombre = "Hoy" if i == 0 else "Mañana" if i == 1 else DIAS[f.weekday()].capitalize()
        cielo, ic = WMO.get(d["codigo"], ("Sin descripción", "nube"))
        izq, der = (d["min"] - suelo) / ancho * 100, (techo - d["max"]) / ancho * 100
        lluvia = f'{d["lluvia"]}%' if d.get("lluvia") is not None else "–"
        filas.append(
            f'<li data-fecha="{d["fecha"]}" data-dia="{DIAS[f.weekday()].capitalize()}"><span class="dia">{nombre}</span>'
            f'{dibujo(ic)}<span class="cielo">{escape(cielo)}</span>'
            f'<span class="llu" title="Probabilidad de lluvia">{dibujo("gota")}{lluvia}</span>'
            f'<span class="rango"><b class="min">{d["min"]}°</b><i><u style="left:{izq:.0f}%;right:{der:.0f}%"></u></i>'
            f'<b>{d["max"]}°</b></span></li>')
    extras = []
    if dias[0].get("sale"):
        extras.append(f'Sale el sol a las {dias[0]["sale"]} y se pone a las {dias[0]["pone"]}')
    if dias[0].get("racha") is not None:
        extras.append(f'rachas de hasta {dias[0]["racha"]} km/h')
    if dias[0].get("uv") is not None:
        extras.append(f'índice UV máximo {dias[0]["uv"]}')
    pie = f'<p class="nota">Hoy: {", ".join(extras)[0].lower() + ", ".join(extras)[1:]}.</p>' if extras else ""
    horas = ""
    if t.get("horas"):
        horas = ('<div id="horas" hidden><h3 class="sub">Próximas 24 horas</h3>'
                 '<div class="grafica" id="g-temp"></div><p class="nota" id="t-lluvia"></p>'
                 '<div class="grafica" id="g-lluvia"></div>'
                 '<details><summary>Ver hora a hora</summary><div class="tabla"><table><thead><tr>'
                 '<th>Hora</th><th>Cielo</th><th>Temp.</th><th>Lluvia</th><th>Viento</th></tr></thead>'
                 '<tbody></tbody></table></div></details></div>')
    return seccion("tiempo", "El tiempo",
                   f'Open-Meteo · predicción de las {datetime.fromisoformat(datos["generado"]):%H:%M}',
                   f'{horas}<ul class="dias">{"".join(filas)}</ul>{pie}')


def hace(texto, hoy):
    """'28/12/2026 12:53' -> 'precio de hace 3 días'"""
    m = re.match(r"(\d{1,2})/(\d{1,2})/(\d{4})(?:\s+(\d{1,2}:\d{2}))?", texto or "")
    if not m:
        return ""
    n = (hoy - date(int(m[3]), int(m[2]), int(m[1]))).days
    return ("precio de hoy" if n <= 0 else "precio de ayer" if n == 1 else f"precio de hace {n} días")


def gasolina(datos, historico):
    g = datos.get("gasolina") or {}
    if not g.get("g95") and not g.get("gasoleo"):
        return seccion("gasolina", "Gasolina más barata", "Ministerio (MITECO)",
                       vacio('La fuente oficial de precios no respondió esta mañana. Consúltala en '
                             '<a href="https://geoportalgasolineras.es/">geoportalgasolineras.es</a>.'))
    hoy = date.fromisoformat(datos["fecha"])
    previos = [k for k in sorted(historico) if k < datos["fecha"]]
    paneles, pestanas = [], []
    for clave, campo, titulo in (("g95", "g95", "Gasolina 95"), ("gasoleo", "ga", "Diésel")):
        lista = g.get(clave) or []
        if not lista:
            continue
        media = (g.get("medias") or {}).get(clave)
        filas = []
        for e in lista:
            pueblo = ("" if "TALAVERA" in sin_tildes(e["localidad"].upper())
                      else ", " + capitalizar(e["localidad"]))
            detalle = " · ".join(x for x in (f'a {euros(e["km"], 1)} km', hace(e.get("hora"), hoy)) if x)
            filas.append(
                f'<li><a href="{escape(mapa(str(e["lat"]) + "," + str(e["lon"])))}">'
                f'<span><b>{escape(capitalizar(e["rotulo"]))}</b>'
                f'<span class="meta">{escape(direccion(e["direccion"]))}{escape(pueblo)}</span>'
                f'<span class="meta">{escape(detalle)}</span></span>'
                f'<span class="precio">{euros(e[campo])}<small> €/l</small></span></a></li>')
        cambio = ""
        if previos and (historico[previos[-1]].get(clave) or {}).get("min"):
            antes = date.fromisoformat(previos[-1])
            dif = round((lista[0][campo] - historico[previos[-1]][clave]["min"]) * 100, 1)
            cuando = "ayer" if (hoy - antes).days == 1 else f"el {fecha_corta(antes)}"
            cambio = (f"La más barata cuesta lo mismo que {cuando}." if dif == 0 else
                      f'La más barata {"sube" if dif > 0 else "baja"} {euros(abs(dif), 1)} céntimos respecto a {cuando}.')
        serie = [{"f": k, "v": v[clave]["min"]} for k, v in sorted(historico.items())
                 if (v.get(clave) or {}).get("min")][-60:]
        evolucion = ""
        if len(serie) >= 5:
            evolucion = ('<h3 class="sub">El mínimo, día a día (€/l)</h3>'
                         f'<div class="grafica historico" data-serie="{escape(json.dumps(serie))}"></div>')
        deposito = ""
        if media and media > lista[0][campo]:
            deposito = (f'<p class="deposito" data-min="{lista[0][campo]}" data-media="{media}">'
                        f'Llenar <output>50</output> litros en la más barata cuesta <b class="total">{euros(50 * lista[0][campo], 2)} €</b>, '
                        f'<b class="ahorro">{euros(50 * (media - lista[0][campo]), 2)} €</b> menos que en una de precio medio ({euros(media)} €/l).'
                        '<input type="range" min="10" max="90" step="5" value="50" aria-label="Litros del depósito"></p>')
        pestanas.append(f'<button type="button" aria-pressed="false" data-ver="{clave}">{titulo}</button>')
        paneles.append(f'<div class="carburante" data-carburante="{clave}"><h3 class="sub">{titulo}</h3>'
                       f'<ol class="precios">{"".join(filas)}</ol>{deposito}'
                       + (f'<p class="nota">{cambio}</p>' if cambio else "") + evolucion + '</div>')
    m = re.search(r"(\d{1,2})/(\d{1,2})/\d{4}\s+(\d{1,2}:\d{2})", g.get("actualizado") or "")
    sello = "Ministerio (MITECO)" + (f" · informe del {int(m[1])} {MESES[int(m[2]) - 1][:3]}, {m[3]}" if m else "")
    selector = f'<div class="selector" hidden>{"".join(pestanas)}</div>' if len(pestanas) > 1 else ""
    return seccion("gasolina", "Gasolina más barata", sello,
                   selector + "".join(paneles) +
                   f'<p class="nota">Entre {g.get("total", 0)} estaciones a menos de 15 km del centro. '
                   'A igual precio, primero la más cercana. El precio lo declara cada estación.</p>')


STOP = {"para", "con", "los", "las", "del", "por", "una", "unos", "unas", "que", "como",
        "sus", "este", "esta", "entre", "sobre", "desde", "hasta", "tras", "mas", "pero",
        "talavera", "ayuntamiento"}


def _clave(t):
    """Palabras con peso del titular, para no repetir la misma noticia dos veces."""
    limpio = re.sub(r"[^a-z0-9 ]", " ", sin_tildes(t).lower()).split()
    return {p for p in limpio if len(p) > 3 and p not in STOP}


def _repetida(clave, vistas):
    return any(len(clave & v) >= 3 and len(clave & v) / max(1, min(len(clave), len(v))) >= 0.6
               for v in vistas)


def noticias(datos):
    vistas, avisos, filas = [], [], []
    for a in datos.get("avisos") or []:
        vistas.append(_clave(a["titulo"]))
        avisos.append(f'<li><a href="{escape(a["url"])}">{escape(a["titulo"])}</a>'
                      f'<span class="meta">Ayuntamiento · {fecha_corta(date.fromisoformat(a["fecha"]))}</span></li>')

    def anadir(lista, medio, tope):
        for n in lista or []:
            if tope <= 0:
                return
            k = _clave(n["titulo"])
            if _repetida(k, vistas):
                continue
            vistas.append(k)
            tope -= 1
            cuando = f' · {fecha_corta(date.fromisoformat(n["fecha"]))}' if n.get("fecha") else ""
            filas.append(f'<li><a href="{escape(n["url"])}">{escape(n["titulo"])}</a>'
                         f'<span class="meta">{medio}{cuando}</span></li>')
    anadir(datos.get("prensa"), "La Tribuna de Talavera", 4)
    anadir(datos.get("noticias_ayto"), "Ayuntamiento", 3)
    cuerpo = ""
    if avisos:
        cuerpo += f'<div class="avisos"><h3>Avisos</h3><ul>{"".join(avisos)}</ul></div>'
    if filas:
        cuerpo += f'<ul class="lista titulares">{"".join(filas)}</ul>'
    return seccion("noticias", "Qué se cuenta", "La Tribuna y el Ayuntamiento",
                   cuerpo or vacio("Esta mañana no se han podido leer los titulares."))


def agenda(datos):
    nota = ('<p class="nota">La agenda municipal no recoge todos los actos de la ciudad. '
            '<a href="https://talavera.es/agenda/">Ver la agenda completa</a>.</p>')
    hoy = date.fromisoformat(datos["fecha"])
    filas = []
    for e in (datos.get("agenda") or [])[:8]:
        try:
            ini, fin = datetime.fromisoformat(e["inicio"]), datetime.fromisoformat(e["fin"])
        except ValueError:
            continue
        varios = fin.date() > ini.date()
        # algo de varios días que ya empezó se enseña con el día de hoy
        d = max(ini.date(), hoy) if varios else ini.date()
        cuando = [] if e["todo_el_dia"] or d != ini.date() else [f"{ini:%H:%M} h"]
        if varios:
            cuando.append(f"hasta el {fin.day} de {MESES[fin.month - 1]}")
        elif e["todo_el_dia"]:
            cuando.append("todo el día")
        if e.get("lugar"):
            cuando.append(e["lugar"])
        res = (e.get("resumen") or "").strip(' "«»')
        # solo la primera frase: el resto suele ser el horario del cartel
        res = res.split(". ")[0].strip().rstrip(".")
        if len(res) < 24 or len(res) > 90 or _clave(res) <= _clave(e["titulo"]):
            res = ""
        filas.append(
            f'<li><time datetime="{d.isoformat()}"><b>{d.day}</b>{MESES[d.month - 1][:3]}</time>'
            f'<div><h3>{escape(e["titulo"])}</h3>'
            f'<p class="meta"><span data-fecha="{d.isoformat()}">{DIAS[d.weekday()].capitalize()}</span>'
            f'{"".join(" · " + escape(c) for c in cuando)}</p>'
            + (f'<p class="meta">{escape(res)}</p>' if res else "") + '</div></li>')
    cuerpo = (f'<ul class="lista agenda">{"".join(filas)}</ul>' if filas
              else vacio("No hay actos publicados para esta semana."))
    return seccion("agenda", "Agenda de la semana", "Ayuntamiento de Talavera", cuerpo + nota)


def festivos(datos, fijos):
    hoy = datos["fecha"]
    filas = [f'<li data-festivo="{f["fecha"]}"><b>{escape(f["nombre"])}</b>'
             f'<span class="meta">{DIAS[d.weekday()].capitalize()} {d.day} de {MESES[d.month - 1]}'
             f'{" · fiesta local" if f.get("local") else ""}</span><span class="falta"></span></li>'
             for f in fijos["festivos"] if f["fecha"] >= hoy
             for d in [date.fromisoformat(f["fecha"])]][:4]
    if not filas:
        return ""
    return seccion("festivos", "Próximos festivos", "Calendario laboral de Castilla-La Mancha y fiestas locales",
                   f'<ul class="lista festivos">{"".join(filas)}</ul>')


def telefonos(fijos):
    filas = "".join(
        f'<li><a href="tel:{t["numero"]}"><span>{escape(t["nombre"])}</span><b>{escape(telefono(t["numero"]))}</b></a></li>'
        for t in fijos["telefonos"])
    return ('<section id="telefonos" class="telefonos"><h2>Teléfonos a mano</h2>'
            f'<ul>{filas}</ul></section>')


# ---------------------------------------------------------------- página

def render(datos, historico=None):
    fijos = json.loads((RAIZ / "datos_fijos.json").read_text(encoding="utf-8"))
    css = (RAIZ / "plantilla" / "estilos.css").read_text(encoding="utf-8")
    js = (RAIZ / "plantilla" / "pagina.js").read_text(encoding="utf-8")
    hoy = date.fromisoformat(datos["fecha"])
    generado = datetime.fromisoformat(datos["generado"])

    fallos = datos.get("fallos") or {}
    aviso = ""
    if fallos:
        nombres = {"noticias_ayto": "las noticias del Ayuntamiento", "prensa": "la prensa local",
                   "farmacias": "las farmacias de guardia", "gasolina": "los precios de carburante",
                   "agenda": "la agenda municipal", "tiempo": "la predicción del tiempo"}
        aviso = (f'<p class="ojo">Esta mañana no se pudo leer {", ".join(nombres.get(k, k) for k in fallos)}. '
                 'Lo que falta, falta: no se rellena con estimaciones.</p>')

    para_js = {
        "fecha": datos["fecha"],
        "horas": (datos.get("tiempo") or {}).get("horas") or [],
        "cielos": {str(k): v for k, v in WMO.items()},
        "url": URL,
    }
    incrustado = json.dumps(para_js, ensure_ascii=False, separators=(",", ":")).replace("<", "\\u003c")
    simbolos = "".join(f'<symbol id="i-{k}" viewBox="0 0 24 24">{v}</symbol>' for k, v in SIMBOLOS.items())
    simbolos += '<symbol id="i-gota" viewBox="0 0 24 24"><path class="g" d="M12 3.5s6 6.4 6 10.6a6 6 0 0 1-12 0C6 9.9 12 3.5 12 3.5Z"/></symbol>'
    frase = frase_del_dia(datos, fijos)
    descripcion = ("Farmacias de guardia, gasolina más barata, tiempo, agenda y titulares de "
                   "Talavera de la Reina, actualizado cada mañana.")

    return f"""<!DOCTYPE html>
<html lang="es">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Talavera hoy · {escape(fecha_corta(hoy))}</title>
<meta name="description" content="{descripcion}">
<meta name="theme-color" content="#163a86" media="(prefers-color-scheme: light)">
<meta name="theme-color" content="#0f1a33" media="(prefers-color-scheme: dark)">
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
<header class="cabecera">
  <div class="ancho">
    <div>
      <h1>Talavera hoy</h1>
      <p class="fecha">{escape(fecha_larga(hoy).capitalize())}</p>
    </div>
    <p class="sello">Actualizado a las {generado:%H:%M}<button type="button" id="compartir" hidden>Compartir</button></p>
  </div>
</header>
<div class="azulejos" aria-hidden="true"></div>
<main class="ancho">
<p id="caducado" class="ojo" hidden></p>
{f'<p class="frase">{escape(frase)}</p>' if frase else ""}
{cifras(datos)}
<nav aria-label="Secciones"><a href="#farmacias">Farmacias</a><a href="#tiempo">Tiempo</a><a href="#gasolina">Gasolina</a><a href="#noticias">Noticias</a><a href="#agenda">Agenda</a><a href="#telefonos">Teléfonos</a></nav>
{aviso}
<div class="columnas">
<div>
{farmacias(datos)}
{gasolina(datos, historico or {})}
{agenda(datos)}
</div>
<div>
{el_tiempo(datos)}
{noticias(datos)}
{festivos(datos, fijos)}
</div>
</div>
{telefonos(fijos)}
</main>
<div class="azulejos" aria-hidden="true"></div>
<footer class="ancho">
  <p><b>De dónde sale cada dato.</b>
  <a href="https://farmaciasdeguardia.cofcam.es/">Colegio de Farmacéuticos de Castilla-La Mancha</a>,
  <a href="https://geoportalgasolineras.es/">Geoportal de carburantes del MITECO</a>,
  <a href="https://open-meteo.com/">Open-Meteo</a>,
  <a href="https://talavera.es/noticias/">noticias</a>, <a href="https://talavera.es/agenda/">agenda</a> y
  <a href="https://talavera.es/telefonos-municipales/">teléfonos</a> del Ayuntamiento y
  <a href="https://www.latribunadetalavera.es/seccion/-/Talavera">La Tribuna de Talavera</a>.
  Se recogen cada mañana y pueden cambiar durante el día.</p>
  <p>Web independiente, no oficial. Hecha por <a href="https://github.com/javiergonzalezmartinez">Javier González Martínez</a>
  (<a href="https://github.com/javiergonzalezmartinez/talavera-hoy">código</a>).</p>
</footer>
<script type="application/json" id="datos">{incrustado}</script>
<script>
{js}</script>
</body>
</html>
"""
