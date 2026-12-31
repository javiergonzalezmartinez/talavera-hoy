#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Genera la portada de «Talavera hoy»: una sola página con lo que hace falta
saber cada día en Talavera de la Reina (farmacias de guardia, gasolina,
tiempo, agenda, titulares y avisos del Ayuntamiento).

Cada tarjeta se construye con la fuente oficial o pública que la sostiene y
lleva su propia marca de tiempo. Si una fuente falla, la tarjeta lo dice: la
página nunca rellena un hueco con una suposición.

Uso:  python3 generar.py            # escribe docs/index.html y docs/datos.json
"""

import json
import math
import re
import sys
import unicodedata
from datetime import datetime, timedelta, date
from html import escape
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen
from zoneinfo import ZoneInfo

RAIZ = Path(__file__).resolve().parent
SALIDA = RAIZ / "docs"

TZ = ZoneInfo("Europe/Madrid")
UA = ("Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) "
      "Chrome/131.0 Safari/537.36 TalaveraHoy/1.0")

TALAVERA = {"lat": 39.9635, "lon": -4.8308}   # Plaza del Prado, centro
RADIO_GASOLINERA_KM = 15

MESES = ["enero", "febrero", "marzo", "abril", "mayo", "junio", "julio",
         "agosto", "septiembre", "octubre", "noviembre", "diciembre"]
DIAS = ["lunes", "martes", "miércoles", "jueves", "viernes", "sábado", "domingo"]

FALLOS = {}


# ---------------------------------------------------------------- utilidades

def ahora():
    return datetime.now(TZ)


def fetch(url, timeout=30, datos=None, cabeceras=None, intentos=2):
    """Descarga una URL y devuelve bytes. Reintenta una vez antes de rendirse."""
    cab = {"User-Agent": UA, "Accept-Language": "es-ES,es;q=0.9"}
    if cabeceras:
        cab.update(cabeceras)
    ultimo = None
    for _ in range(intentos):
        try:
            req = Request(url, data=datos, headers=cab)
            with urlopen(req, timeout=timeout) as r:
                return r.read()
        except (HTTPError, URLError, TimeoutError, OSError) as e:
            ultimo = e
    raise ultimo


def fetch_json(url, **kw):
    return json.loads(fetch(url, **kw).decode("utf-8", "replace"))


def fetch_text(url, **kw):
    crudo = fetch(url, **kw)
    for cod in ("utf-8", "latin-1"):
        try:
            return crudo.decode(cod)
        except UnicodeDecodeError:
            continue
    return crudo.decode("utf-8", "replace")


def sin_tildes(t):
    return "".join(c for c in unicodedata.normalize("NFD", t)
                   if unicodedata.category(c) != "Mn")


def limpiar_html(t):
    t = re.sub(r"<[^>]+>", " ", t or "")
    t = (t.replace("&nbsp;", " ").replace("&amp;", "&").replace("&#8217;", "’")
         .replace("&#8220;", "«").replace("&#8221;", "»").replace("&#8230;", "…")
         .replace("&quot;", '"').replace("&lt;", "<").replace("&gt;", ">"))
    return re.sub(r"\s+", " ", t).strip()


def recortar(t, n=150):
    t = (t or "").strip()
    if len(t) <= n:
        return t
    corte = t[:n].rsplit(" ", 1)[0]
    return corte.rstrip(",.;:") + "…"


def precio(txt):
    """'1,359' -> 1.359"""
    try:
        return float(str(txt).replace(".", "").replace(",", "."))
    except (TypeError, ValueError):
        return None


def km(a_lat, a_lon, b_lat, b_lon):
    r = 6371.0
    p1, p2 = math.radians(a_lat), math.radians(b_lat)
    dp = math.radians(b_lat - a_lat)
    dl = math.radians(b_lon - a_lon)
    h = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * r * math.asin(math.sqrt(h))


def fecha_larga(d):
    return f"{DIAS[d.weekday()]}, {d.day} de {MESES[d.month - 1]} de {d.year}"


def fecha_corta(d):
    return f"{d.day} {MESES[d.month - 1][:3]}"


def hhmm(dt):
    return dt.strftime("%H:%M")


# ---------------------------------------------------------------- fuentes

def noticias_ayuntamiento(dias=10):
    """Noticias del Ayuntamiento (WordPress). Devuelve lista de dicts."""
    url = ("https://talavera.es/wp-json/wp/v2/noticias?per_page=40"
           "&_fields=id,date,link,title,excerpt")
    datos = fetch_json(url)
    limite = ahora().date() - timedelta(days=dias)
    salida = []
    for n in datos:
        try:
            f = datetime.fromisoformat(n["date"]).date()
        except (KeyError, ValueError):
            continue
        if f < limite:
            continue
        salida.append({
            "titulo": limpiar_html(n["title"]["rendered"]),
            "url": n["link"],
            "fecha": f.isoformat(),
            "resumen": recortar(limpiar_html(n.get("excerpt", {}).get("rendered", "")), 140),
        })
    return salida


def titulares_prensa(maximo=6):
    """Titulares locales de La Tribuna de Talavera (sección Talavera)."""
    html = fetch_text("https://www.latribunadetalavera.es/seccion/-/Talavera")
    vistos, salida = set(), []
    for m in re.finditer(r'<a[^>]+href="(/noticia/[^"]+)"[^>]*>(.*?)</a>', html, re.S):
        url, texto = m.group(1), limpiar_html(m.group(2))
        if not texto or len(texto) < 12 or url in vistos:
            continue
        vistos.add(url)
        salida.append({"titulo": texto,
                       "url": "https://www.latribunadetalavera.es" + url})
        if len(salida) >= maximo:
            break
    return salida


CLAVES_AVISO = ("aviso", "alerta", "corte", "obras", "trafico", "trafico", "basura",
                "limpieza", "suministro", "agua", "carretera", "cierre", "precaucion",
                "emergencia", "meteorolog", "viento", "lluvia", "nieve", "transporte",
                "autobus", "aparcamiento", "limpia", "acera", "jardin", "poda")


def avisos_municipales(noticias, dias=5):
    """Avisos de servicio dentro de las noticias municipales recientes."""
    limite = ahora().date() - timedelta(days=dias)
    salida = []
    for n in noticias:
        if date.fromisoformat(n["fecha"]) < limite:
            continue
        texto = sin_tildes(n["titulo"].lower())
        if any(c in texto for c in CLAVES_AVISO):
            salida.append(n)
        if len(salida) >= 3:
            break
    return salida


def farmacias(f):
    """Farmacias de guardia del Colegio de Farmacéuticos de Castilla-La Mancha."""
    url = ("https://farmaciasdeguardia.cofcam.es/api.php?action=list&fecha="
           + f.isoformat())
    datos = fetch_json(url, timeout=35)
    filas = []
    for r in datos.get("data", []):
        if "TALAVERA" not in sin_tildes(r.get("localidad", "").upper()):
            continue
        if "TOLEDO" not in sin_tildes(r.get("provincia", "").upper()):
            continue
        # los turnos que ya han terminado (la noche de ayer) no son la guardia de hoy
        if not turno_vigente(r, ahora()):
            continue
        filas.append(r)
    return filas


def turno_vigente(r, momento):
    """¿Sigue vigente el turno a esta hora (aunque aún no haya empezado)?"""
    try:
        fin = datetime.fromisoformat(f"{r['fecha_fin']}T{r['hora_fin']}:00").replace(tzinfo=TZ)
        ini = datetime.fromisoformat(f"{r['fecha_inicio']}T{r['hora_inicio']}:00").replace(tzinfo=TZ)
    except (KeyError, ValueError):
        return True
    if fin <= ini:
        fin = fin + timedelta(days=1)
    return fin > momento


def turno_de(r):
    try:
        h = int(str(r.get("hora_inicio", ""))[:2])
    except ValueError:
        h = 9
    return "noche" if h >= 21 or h < 6 else "día"


def esta_abierta(r, momento):
    """¿Cubre este turno el momento dado? (admite turnos que cruzan medianoche)"""
    try:
        ini = datetime.fromisoformat(f"{r['fecha_inicio']}T{r['hora_inicio']}:00").replace(tzinfo=TZ)
        fin = datetime.fromisoformat(f"{r['fecha_fin']}T{r['hora_fin']}:00").replace(tzinfo=TZ)
    except (KeyError, ValueError):
        return False
    if fin <= ini:            # turno nocturno que termina al día siguiente
        fin = fin + timedelta(days=1)
    return ini <= momento < fin


def gasolina_geoportal():
    """
    Precios oficiales (MITECO). Primero la API REST; si no responde, el informe
    horario en Excel del Geoportal. Devuelve (actualizado, estaciones).
    """
    estaciones, actualizado = [], None

    try:
        d = fetch_json("https://sedeaplicaciones.minetur.gob.es/ServiciosRESTCarburantes/"
                       "PreciosCarburantes/EstacionesTerrestres/FiltroProvincia/45",
                       timeout=20, intentos=1)
        actualizado = d.get("Fecha")
        for e in d.get("ListaEESSPrecio", []):
            estaciones.append({
                "rotulo": (e.get("Rótulo") or "").strip(),
                "direccion": (e.get("Dirección") or "").strip(),
                "localidad": (e.get("Localidad") or "").strip(),
                "lat": precio(e.get("Latitud")),
                "lon": precio(e.get("Longitud (WGS84)")),
                "g95": precio(e.get("Precio Gasolina 95 E5")),
                "ga": precio(e.get("Precio Gasóleo A")),
                "hora": (e.get("Toma de datos") or "").strip(),
            })
    except Exception:
        estaciones = []

    if not estaciones:
        xls = fetch("https://geoportalgasolineras.es/resources/files/preciosEESS_es.xls",
                    timeout=90)
        tmp = RAIZ / ".precios.xls"
        tmp.write_bytes(xls)
        try:
            import xlrd
        except ImportError:
            import subprocess
            subprocess.run([sys.executable, "-m", "pip", "install", "--quiet", "xlrd"],
                           check=False)
            import xlrd
        libro = xlrd.open_workbook(str(tmp))
        hoja = libro.sheet_by_index(0)
        cabecera = [str(hoja.cell_value(3, c)).strip() for c in range(hoja.ncols)]
        idx = {n: i for i, n in enumerate(cabecera)}
        for fila in range(4, hoja.nrows):
            def val(nombre):
                i = idx.get(nombre)
                return hoja.cell_value(fila, i) if i is not None else ""
            if str(val("Provincia")).strip().upper() != "TOLEDO":
                continue
            estaciones.append({
                "rotulo": str(val("Rótulo")).strip(),
                "direccion": str(val("Dirección")).strip(),
                "localidad": str(val("Localidad")).strip(),
                "lat": precio(val("Latitud")),
                "lon": precio(val("Longitud")),
                "g95": precio(val("Precio gasolina 95 E5")),
                "ga": precio(val("Precio gasóleo A")),
                "hora": str(val("Toma de datos")).strip(),
            })
        actualizado = str(hoja.cell_value(0, 1)).strip()
        tmp.unlink(missing_ok=True)

    # nos quedamos con Talavera y su entorno
    cerca = []
    for e in estaciones:
        if not e.get("lat") or not e.get("lon"):
            continue
        d = km(TALAVERA["lat"], TALAVERA["lon"], e["lat"], e["lon"])
        if d <= RADIO_GASOLINERA_KM:
            e["km"] = round(d, 1)
            cerca.append(e)
    return actualizado, cerca


def agenda(dias=8):
    """Agenda municipal (calendario Stachethemes del Ayuntamiento)."""
    hoy = ahora().date()
    desde, hasta = hoy.isoformat(), (hoy + timedelta(days=dias)).isoformat()
    url = f"https://talavera.es/wp-json/stec/v2/get/calendars/17510/events/{desde}/{hasta}"
    datos = fetch_json(url, timeout=30)
    eventos = []
    for e in datos.get("data", {}).get("events", []):
        inicio = e.get("start_date", "")
        fin = e.get("end_date", "")
        todo_el_dia = bool(e.get("all_day"))
        lugar = ""
        loc = e.get("location")
        if isinstance(loc, list) and loc:
            primero = loc[0]
            if isinstance(primero, dict):
                lugar = primero.get("address") or primero.get("name") or ""
            elif isinstance(primero, str):
                lugar = primero
        eventos.append({
            "titulo": limpiar_html(e.get("title", "")),
            "inicio": inicio,
            "fin": fin,
            "todo_el_dia": todo_el_dia,
            "lugar": limpiar_html(lugar),
            "resumen": recortar(limpiar_html(e.get("description_short") or e.get("description", "")), 130),
            "url": f"https://talavera.es/agenda/",
        })
    eventos.sort(key=lambda x: x["inicio"])
    # la agenda repite los eventos de varios días: se muestran una sola vez, con el rango
    unicos, por_titulo = [], {}
    for e in eventos:
        clave = e["titulo"]
        if clave in por_titulo:
            por_titulo[clave]["fin"] = max(por_titulo[clave]["fin"], e["fin"])
            continue
        por_titulo[clave] = e
        unicos.append(e)
    return unicos


WMO = {
    0: ("Despejado", "☀️"), 1: ("Poco nuboso", "🌤️"), 2: ("Nubes y claros", "⛅"),
    3: ("Cubierto", "☁️"), 45: ("Niebla", "🌫️"), 48: ("Niebla helada", "🌫️"),
    51: ("Llovizna débil", "🌦️"), 53: ("Llovizna", "🌦️"), 55: ("Llovizna fuerte", "🌧️"),
    61: ("Lluvia débil", "🌦️"), 63: ("Lluvia", "🌧️"), 65: ("Lluvia fuerte", "🌧️"),
    71: ("Nieve débil", "🌨️"), 73: ("Nieve", "🌨️"), 75: ("Nieve fuerte", "🌨️"),
    80: ("Chubascos", "🌦️"), 81: ("Chubascos", "🌧️"), 82: ("Chubascos fuertes", "⛈️"),
    95: ("Tormenta", "⛈️"), 96: ("Tormenta con granizo", "⛈️"), 99: ("Tormenta fuerte", "⛈️"),
}


def tiempo():
    url = ("https://api.open-meteo.com/v1/forecast?latitude=39.9635&longitude=-4.8308"
           "&current=temperature_2m,weather_code,wind_speed_10m"
           "&daily=weather_code,temperature_2m_max,temperature_2m_min,"
           "precipitation_probability_max&timezone=Europe%2FMadrid&forecast_days=3")
    d = fetch_json(url, timeout=25)
    act, dia = d["current"], d["daily"]
    dias = []
    for i in range(min(2, len(dia["time"]))):
        cod = dia["weather_code"][i]
        dias.append({
            "fecha": dia["time"][i],
            "codigo": cod,
            "cielo": WMO.get(cod, ("—", "•"))[0],
            "icono": WMO.get(cod, ("—", "•"))[1],
            "max": round(dia["temperature_2m_max"][i]),
            "min": round(dia["temperature_2m_min"][i]),
            "lluvia": dia["precipitation_probability_max"][i],
        })
    return {
        "ahora": {"temp": round(act["temperature_2m"]),
                  "cielo": WMO.get(act["weather_code"], ("—", "•"))[0],
                  "icono": WMO.get(act["weather_code"], ("—", "•"))[1],
                  "viento": round(act["wind_speed_10m"])},
        "dias": dias,
        "fuente": "Open-Meteo",
    }


# ---------------------------------------------------------------- montaje

def recolectar():
    hoy = ahora().date()
    datos = {"generado": ahora().isoformat(timespec="seconds"), "fecha": hoy.isoformat()}

    try:
        noticias = noticias_ayuntamiento()
        datos["noticias_ayto"] = noticias[:6]
        datos["avisos"] = avisos_municipales(noticias)
    except Exception as e:
        FALLOS["noticias_ayto"] = str(e)
        datos["noticias_ayto"], datos["avisos"] = [], []

    try:
        datos["prensa"] = titulares_prensa()
    except Exception as e:
        FALLOS["prensa"] = str(e)
        datos["prensa"] = []

    try:
        filas = farmacias(hoy)
        datos["farmacias"] = [{
            "nombre": r.get("nombre", "").strip(),
            "direccion": r.get("domicilio", ""),
            "telefono": r.get("telefono", ""),
            "telefono2": r.get("telefono2", ""),
            "turno": turno_de(r),
            "hora_inicio": r.get("hora_inicio", ""),
            "hora_fin": r.get("hora_fin", ""),
            "abierta": esta_abierta(r, ahora()),
            "localizada": bool(r.get("guardia_localizada")),
        } for r in filas]
    except Exception as e:
        FALLOS["farmacias"] = str(e)
        datos["farmacias"] = []

    try:
        act, estaciones = gasolina_geoportal()
        datos["gasolina"] = {
            "actualizado": act,
            "g95": sorted([e for e in estaciones if e.get("g95")],
                          key=lambda e: e["g95"])[:3],
            "gasoleo": sorted([e for e in estaciones if e.get("ga")],
                              key=lambda e: e["ga"])[:3],
            "total": len(estaciones),
        }
    except Exception as e:
        FALLOS["gasolina"] = str(e)
        datos["gasolina"] = {}

    try:
        datos["agenda"] = agenda()
    except Exception as e:
        FALLOS["agenda"] = str(e)
        datos["agenda"] = []

    try:
        datos["tiempo"] = tiempo()
    except Exception as e:
        FALLOS["tiempo"] = str(e)
        datos["tiempo"] = {}

    datos["fallos"] = FALLOS
    return datos


# ---------------------------------------------------------------- HTML

CSS = """
:root{
  --tinta:#1a1a1f; --suave:#5d5d67; --papel:#f3f1ec; --blanco:#fff;
  --azul:#17427a; --azul-claro:#e8eef7; --ocre:#a85f12; --linea:#e2ddd3;
  --verde:#1c6b46;
}
*{box-sizing:border-box}
html{-webkit-text-size-adjust:100%}
body{margin:0;background:var(--papel);color:var(--tinta);
  font:16px/1.5 -apple-system,BlinkMacSystemFont,"Segoe UI",Roboto,"Helvetica Neue",Arial,sans-serif;
  font-variant-numeric:tabular-nums}
a{color:var(--azul);text-decoration:none}
a:hover{text-decoration:underline}
.wrap{max-width:520px;margin:0 auto;padding:0 14px 40px}
header.topo{background:var(--azul);color:#fff;padding:18px 0 16px}
header.topo .wrap{padding-bottom:0}
.kicker{font-size:11px;letter-spacing:.18em;text-transform:uppercase;opacity:.75}
h1{font-family:Georgia,"Times New Roman",serif;font-size:31px;line-height:1.05;
  margin:6px 0 6px;letter-spacing:-.5px}
.fecha{font-size:14px;opacity:.9}
.sello{display:inline-flex;align-items:center;gap:6px;margin-top:12px;
  background:rgba(255,255,255,.14);border-radius:999px;padding:5px 11px;font-size:12px}
.punto{width:7px;height:7px;border-radius:50%;background:#7ee2a8;display:inline-block}
.resumen{display:grid;grid-template-columns:repeat(3,1fr);gap:8px;margin:16px 0 6px}
.resumen div{background:var(--blanco);border:1px solid var(--linea);border-radius:12px;
  padding:9px 10px}
.resumen dt{font-size:10px;letter-spacing:.08em;text-transform:uppercase;color:var(--suave);margin:0 0 3px}
.resumen dd{margin:0;font-size:14px;font-weight:650;line-height:1.25}
.resumen .peq{font-weight:400;font-size:12px;color:var(--suave);display:block;margin-top:2px}
section.tarjeta{background:var(--blanco);border:1px solid var(--linea);border-radius:14px;
  padding:15px 15px 13px;margin-top:14px}
section.tarjeta > h2{font-family:Georgia,"Times New Roman",serif;font-size:20px;
  margin:0;letter-spacing:-.2px}
.fuente{font-size:11.5px;color:var(--suave);margin:2px 0 0}
.nombre{font-size:14px;font-weight:650;line-height:1.3}
.etiquetas{margin-top:7px;display:flex;gap:6px;flex-wrap:wrap}
.subtitulo{font-size:11px;letter-spacing:.07em;text-transform:uppercase;color:var(--suave);
  margin:14px 0 0;font-weight:600}
.subtitulo.aviso{color:var(--ocre)}
.meta.fino{font-size:11px;opacity:.85}
.min{font-weight:400;color:var(--suave);font-size:15px}
.nota{font-size:12.5px;color:var(--suave);margin:8px 0 0}
.vacio{font-size:14px;color:var(--suave);margin:10px 0 2px}
ul.lista{list-style:none;margin:10px 0 0;padding:0}
ul.lista li{padding:10px 0;border-top:1px solid var(--linea)}
ul.lista li:first-child{border-top:0;padding-top:6px}
.fila{display:flex;justify-content:space-between;gap:12px;align-items:baseline}
.tit{font-weight:600;font-size:15px}
.meta{font-size:12px;color:var(--suave);margin-top:2px}
.precio{font-weight:700;font-size:16px;white-space:nowrap}
.etiq{display:inline-block;font-size:10px;letter-spacing:.07em;text-transform:uppercase;
  padding:2px 7px;border-radius:999px;background:var(--azul-claro);color:var(--azul);
  font-weight:600;vertical-align:1px}
.etiq.ahora{background:#e2f3ea;color:var(--verde)}
.etiq.noche{background:#ece7f7;color:#4a3a86}
.tel{display:inline-block;margin-top:6px;background:var(--azul);color:#fff;
  border-radius:9px;padding:6px 12px;font-size:13px;font-weight:600}
.tel:hover{text-decoration:none;background:#0f3260}
.tiempo{display:flex;gap:10px;margin-top:10px}
.tiempo div{flex:1;border:1px solid var(--linea);border-radius:12px;padding:10px}
.tiempo .dia{font-size:11px;text-transform:uppercase;letter-spacing:.07em;color:var(--suave)}
.tiempo .grande{font-size:23px;font-weight:700;margin:2px 0}
.tiempo .icono{font-size:20px}
.fuentes{font-size:12px;color:var(--suave);margin-top:22px;line-height:1.6}
.fuentes h2{font-size:12px;text-transform:uppercase;letter-spacing:.1em;color:var(--tinta);margin:0 0 6px}
.aviso-box{background:#fdf6e7;border:1px solid #efe0bd;border-radius:10px;padding:10px 12px;margin-top:10px}
.aviso-box strong{display:block;font-size:14px}
footer{text-align:center;font-size:11.5px;color:var(--suave);margin-top:26px;line-height:1.6}
"""


def cabeza(titulo, fuente):
    return f'<h2>{escape(titulo)}</h2><p class="fuente">{escape(fuente)}</p>'


ABREV = [(r"\bC/", "C/"), (r"\bAVDA\.?", "Avda."), (r"\bAVENIDA\b", "Avenida"),
         (r"\bCARRETERA\b", "Carretera"), (r"\bCALLE\b", "Calle"), (r"\bPOLIGONO\b", "Polígono"),
         (r"\bPARCELA\b", "Parcela"), (r"\bSECTOR\b", "Sector"), (r"\bKM\.?\b", "km"),
         (r"\bSN\b", "s/n"), (r"\bS/N\b", "s/n"), (r"\bN-V\b", "N-V"), (r"\bCTRA\.?\b", "Ctra.")]


def direccion(txt):
    """'CARRETERA N-V KM 114 PARQUE COMERCIAL EL GOLF' -> legible sin gritar."""
    t = (txt or "").strip()
    t = re.sub(r"\s+", " ", t)
    if t.isupper():
        t = t.title()
        t = re.sub(r"^C/(?=\S)", "C/ ", t)
        t = t.replace(" Sn", " s/n").replace(", Sn", ", s/n")
    for patron, bien in ABREV:
        t = re.sub(patron, bien, t, flags=re.I)
    t = t.replace(" Nv ", " N-V ").replace(" Km ", " km ").replace(", Nv,", ", N-V,")
    return recortar(t, 58)


def tarjeta_farmacias(datos):
    farmacias_hoy = datos.get("farmacias") or []
    fuente = ("Colegio de Farmacéuticos de Castilla-La Mancha · "
              + fecha_corta(date.fromisoformat(datos["fecha"])))
    if not farmacias_hoy:
        return ('<section class="tarjeta">' + cabeza("Farmacias de guardia", fuente) +
                '<p class="vacio">Hoy no hay datos publicados de guardia en Talavera. '
                'Puedes consultarlos en <a href="https://farmaciasdeguardia.cofcam.es/">'
                'farmaciasdeguardia.cofcam.es</a>.</p></section>')

    orden = {"noche": 0, "día": 1}
    farmacias_hoy.sort(key=lambda f: (0 if f["abierta"] else 1, orden.get(f["turno"], 9),
                                      f["hora_inicio"]))
    filas = []
    for f in farmacias_hoy:
        etiquetas = []
        if f["abierta"]:
            etiquetas.append('<span class="etiq ahora">Abierta ahora</span>')
        etiquetas.append(f'<span class="etiq{" noche" if f["turno"] == "noche" else ""}">'
                         f'{escape(f["turno"].capitalize())} · {escape(f["hora_inicio"])}–'
                         f'{escape(f["hora_fin"])}</span>')
        tel = f["telefono"] or f["telefono2"]
        boton = (f'<a class="tel" href="tel:{escape(tel)}">Llamar {escape(tel)}</a>'
                 if tel else "")
        filas.append(
            f'<li><div class="nombre">{escape(f["nombre"])}</div>'
            f'<div class="meta">{escape(direccion(f["direccion"]))}</div>'
            f'<div class="etiquetas">{"".join(etiquetas)}</div>'
            f'{boton}</li>')

    return ('<section class="tarjeta">' + cabeza("Farmacias de guardia", fuente) +
            f'<ul class="lista">{"".join(filas)}</ul>'
            '<p class="nota">Turnos tal como los publica el Colegio. La guardia de noche '
            'empieza a las 21:00 y termina a las 09:00 del día siguiente.</p></section>')


def tarjeta_tiempo(datos):
    t = datos.get("tiempo") or {}
    if not t.get("dias"):
        return ('<section class="tarjeta">' + cabeza("El tiempo", "hoy y mañana") +
                '<p class="vacio">No se pudo consultar la predicción ahora mismo.</p></section>')
    bloques = []
    for i, d in enumerate(t["dias"]):
        etiqueta = "Hoy" if i == 0 else "Mañana"
        bloques.append(
            f'<div><div class="dia">{etiqueta}</div>'
            f'<div class="grande">{d["max"]}° <span class="min">/ {d["min"]}°</span></div>'
            f'<div><span class="icono">{d["icono"]}</span> {escape(d["cielo"])}</div>'
            f'<div class="meta">Lluvia {d["lluvia"]}%</div></div>')
    ahora_txt = ""
    if t.get("ahora"):
        a = t["ahora"]
        ahora_txt = (f'<p class="nota">Ahora mismo: {a["temp"]}°, '
                     f'{escape(a["cielo"].lower())} y viento de {a["viento"]} km/h.</p>')
    return ('<section class="tarjeta">' +
            cabeza("El tiempo", f'Open-Meteo · {hhmm(ahora())}') +
            f'<div class="tiempo">{"".join(bloques)}</div>{ahora_txt}</section>')


def tarjeta_gasolina(datos):
    g = datos.get("gasolina") or {}
    if not g.get("g95") and not g.get("gasoleo"):
        return ('<section class="tarjeta">' + cabeza("Gasolina más barata", "MITECO") +
                '<p class="vacio">La fuente oficial de precios no respondió hoy. '
                'Puedes consultarla en <a href="https://geoportalgasolineras.es/">'
                'geoportalgasolineras.es</a>.</p></section>')

    def bloque(titulo, lista, campo):
        if not lista:
            return ""
        filas = []
        for e in lista:
            pueblo = ""
            if "TALAVERA" not in sin_tildes(e["localidad"].upper()):
                pueblo = f' · {escape(e["localidad"].title())}'
            declarado = f' · declarado {escape(e["hora"])}' if e.get("hora") else ""
            filas.append(
                f'<li><div class="fila"><div><div class="tit">'
                f'{escape(e["rotulo"].title())}</div>'
                f'<div class="meta">{escape(direccion(e["direccion"]))}'
                f' · a {str(e["km"]).replace(".", ",")} km{pueblo}</div>'
                f'<div class="meta fino">{declarado.lstrip(" ·")}</div></div>'
                f'<div class="precio">{("%.3f" % e[campo]).replace(".", ",")} €</div></div></li>')
        return (f'<p class="subtitulo">{titulo}</p>'
                f'<ul class="lista">{"".join(filas)}</ul>')

    actualizado = g.get("actualizado") or ""
    m = re.search(r"(\d{1,2})/(\d{1,2})/(\d{4})\s+(\d{1,2}:\d{2})", actualizado)
    sello = f'MITECO · informe del {m.group(1)}/{m.group(2)} a las {m.group(4)}' if m else "MITECO"
    return ('<section class="tarjeta">' + cabeza("Gasolina más barata", sello) +
            f'{bloque("Gasolina 95", g.get("g95", []), "g95")}'
            f'{bloque("Diésel (gasóleo A)", g.get("gasoleo", []), "ga")}'
            f'<p class="nota">Las tres más baratas en un radio de {RADIO_GASOLINERA_KM} km '
            f'desde el centro de Talavera, entre {g.get("total", 0)} estaciones. El precio lo '
            'declara cada estación al Ministerio: la hora de cada línea es la de su última '
            'declaración, que puede ser de ayer.</p></section>')


STOP = {"para", "con", "los", "las", "del", "por", "una", "unos", "unas", "que", "como",
        "sus", "este", "esta", "entre", "sobre", "desde", "hasta", "tras", "mas", "pero"}


def _clave(t):
    """Palabras con peso del titular, para no repetir la misma noticia dos veces."""
    limpio = sin_tildes(re.sub(r"[^A-Za-z0-9 ]", " ", t)).lower().split()
    return {p for p in limpio if len(p) > 3 and p not in STOP}


def _repetida(clave, vistas):
    for v in vistas:
        if len(clave & v) >= 3 and len(clave & v) / max(1, min(len(clave), len(v))) >= 0.6:
            return True
    return False


def tarjeta_hoy(datos):
    avisos = datos.get("avisos") or []
    partes = []
    if avisos:
        cajas = "".join(
            f'<div class="aviso-box"><strong>{escape(a["titulo"])}</strong>'
            f'<div class="meta">{escape(fecha_corta(date.fromisoformat(a["fecha"])))} · '
            f'<a href="{escape(a["url"])}">Ayuntamiento</a></div></div>'
            for a in avisos)
        partes.append(f'<p class="subtitulo aviso">Avisos del Ayuntamiento</p>{cajas}')

    vistas = [_clave(a["titulo"]) for a in avisos]
    filas = []
    for n in (datos.get("noticias_ayto") or []):
        k = _clave(n["titulo"])
        if _repetida(k, vistas):
            continue
        vistas.append(k)
        filas.append(
            f'<li><a href="{escape(n["url"])}"><span class="tit">{escape(n["titulo"])}</span></a>'
            f'<div class="meta">Ayuntamiento · {escape(fecha_corta(date.fromisoformat(n["fecha"])))}</div></li>')
        if len(filas) >= 3:
            break
    for n in (datos.get("prensa") or []):
        k = _clave(n["titulo"])
        if _repetida(k, vistas):
            continue
        vistas.append(k)
        filas.append(
            f'<li><a href="{escape(n["url"])}"><span class="tit">{escape(n["titulo"])}</span></a>'
            f'<div class="meta">La Tribuna de Talavera</div></li>')
        if len(filas) >= 7:
            break
    if filas:
        partes.append('<ul class="lista">' + "".join(filas) + '</ul>')

    if not partes:
        partes.append('<p class="vacio">Hoy no se han podido leer los titulares.</p>')
    return ('<section class="tarjeta">' +
            cabeza("Qué pasa hoy", "Lo último del Ayuntamiento y de La Tribuna") +
            "".join(partes) + '</section>')


def tarjeta_agenda(datos):
    eventos = datos.get("agenda") or []
    if not eventos:
        return ('<section class="tarjeta">' + cabeza("Agenda", "Ayuntamiento") +
                '<p class="vacio">No hay eventos publicados en la agenda municipal para '
                'esta semana.</p></section>')
    hoy = date.fromisoformat(datos["fecha"])
    filas = []
    for e in eventos[:7]:
        try:
            ini = datetime.fromisoformat(e["inicio"])
            fin = datetime.fromisoformat(e["fin"])
        except ValueError:
            continue
        if e["todo_el_dia"] and fin.date() > ini.date():
            cuando = f'Del {ini.day} al {fin.day} de {MESES[fin.month - 1]}'
            dia = "Hoy" if ini.date() == hoy else ""
        else:
            cuando = "Todo el día" if e["todo_el_dia"] else hhmm(ini)
            dia = ("Hoy" if ini.date() == hoy else
                   "Mañana" if ini.date() == hoy + timedelta(days=1) else
                   fecha_corta(ini.date()))
        res = (e["resumen"] or "").strip().strip('"').strip("«»").strip()
        if res and (len(res) < 24 or _clave(res) <= _clave(e["titulo"])):
            res = ""
        if res:
            # solo la primera frase: el resto suele ser el horario del cartel
            res = res.split(". ")[0].strip().rstrip(".")
            if len(res) > 90:
                res = ""
        resumen = f'<div class="meta">{escape(res)}</div>' if res else ""
        lugar = f' · {escape(e["lugar"])}' if e["lugar"] else ""
        prefijo = f'{dia} · ' if dia else ""
        filas.append(
            f'<li><div class="tit">{escape(e["titulo"])}</div>'
            f'<div class="meta">{prefijo}{cuando}{lugar}</div>{resumen}</li>')
    return ('<section class="tarjeta">' +
            cabeza("Agenda", "Agenda municipal · esta semana") +
            f'<ul class="lista">{"".join(filas)}</ul>'
            '<p class="nota">Eventos publicados por el Ayuntamiento en talavera.es/agenda. '
            'La agenda municipal no recoge todos los actos de la ciudad.</p></section>')


def resumen_cifras(datos):
    celdas = []

    farmacias_hoy = datos.get("farmacias") or []
    abiertas = [f for f in farmacias_hoy if f["abierta"]]
    if abiertas:
        f = abiertas[0]
        nombre = f["nombre"].split("(")[0].strip()
        celdas.append(("Guardia ahora", escape(direccion(f["direccion"])),
                       escape(recortar(nombre, 26))))
    elif farmacias_hoy:
        f = farmacias_hoy[0]
        celdas.append(("Próxima guardia", escape(direccion(f["direccion"])),
                       f'{escape(f["hora_inicio"])} · {escape(f["nombre"].split("(")[0].strip()[:24])}'))
    else:
        celdas.append(("Guardia", "Sin datos", "mira el Colegio"))

    t = datos.get("tiempo") or {}
    if t.get("ahora"):
        a = t["ahora"]
        celdas.append(("Ahora", f'{a["temp"]}° {a["icono"]}', escape(a["cielo"])))
    else:
        celdas.append(("Ahora", "—", "sin datos"))

    g = datos.get("gasolina") or {}
    if g.get("g95"):
        e = g["g95"][0]
        celdas.append(("Gasolina 95", f'{("%.3f" % e["g95"]).replace(".", ",")} €', escape(e["rotulo"].title())))
    else:
        celdas.append(("Gasolina 95", "—", "sin datos"))

    return ('<dl class="resumen">' + "".join(
        f'<div><dt>{k}</dt><dd>{v}<span class="peq">{s}</span></dd></div>'
        for k, v, s in celdas) + '</dl>')


def render(datos):
    hoy = date.fromisoformat(datos["fecha"])
    generado = datetime.fromisoformat(datos["generado"])
    fallos = datos.get("fallos") or {}

    bloques = [resumen_cifras(datos), tarjeta_farmacias(datos), tarjeta_tiempo(datos),
               tarjeta_gasolina(datos), tarjeta_hoy(datos), tarjeta_agenda(datos)]

    aviso_fallos = ""
    if fallos:
        nombres = {"noticias_ayto": "las noticias del Ayuntamiento",
                   "prensa": "la prensa local", "farmacias": "las farmacias de guardia",
                   "gasolina": "los precios de carburante", "agenda": "la agenda municipal",
                   "tiempo": "la predicción del tiempo"}
        lista = ", ".join(nombres.get(k, k) for k in fallos)
        aviso_fallos = (f'<p class="nota" style="margin-top:14px">Hoy no se pudo leer {lista}. '
                        'Lo que falta, falta: no se rellena con estimaciones.</p>')

    html = f"""<!DOCTYPE html>
<html lang="es">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Talavera hoy · {escape(fecha_corta(hoy))}</title>
<meta name="description" content="Lo que hace falta saber hoy en Talavera de la Reina: farmacias de guardia, gasolina más barata, tiempo, agenda y titulares. Actualizado cada mañana.">
<meta name="theme-color" content="#17427a">
<meta property="og:title" content="Talavera hoy">
<meta property="og:description" content="Farmacias de guardia, gasolina, tiempo, agenda y titulares de Talavera de la Reina, cada mañana.">
<meta property="og:type" content="website">
<link rel="icon" href="data:image/svg+xml,<svg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 100 100'><rect width='100' height='100' rx='18' fill='%2317427a'/><text x='50' y='70' font-size='58' text-anchor='middle' fill='white' font-family='Georgia'>T</text></svg>">
<style>{CSS}</style>
</head>
<body>
<header class="topo">
  <div class="wrap">
    <div class="kicker">Talavera de la Reina</div>
    <h1>Talavera hoy</h1>
    <div class="fecha">{escape(fecha_larga(hoy).capitalize())}</div>
    <div class="sello"><span class="punto"></span>Actualizado a las {escape(hhmm(generado))}</div>
  </div>
</header>
<main class="wrap">
{"".join(bloques)}
{aviso_fallos}
<div class="fuentes">
  <h2>De dónde sale cada dato</h2>
  <p><a href="https://talavera.es/noticias/">Noticias y avisos del Ayuntamiento</a> ·
  <a href="https://www.latribunadetalavera.es/seccion/-/Talavera">La Tribuna de Talavera</a> ·
  <a href="https://farmaciasdeguardia.cofcam.es/">Colegio de Farmacéuticos de Castilla-La Mancha</a> ·
  <a href="https://geoportalgasolineras.es/">Geoportal de carburantes del MITECO</a> ·
  <a href="https://talavera.es/agenda/">Agenda municipal</a> ·
  <a href="https://open-meteo.com/">Open-Meteo</a>.</p>
  <p>Los precios de carburante los declara cada estación al Ministerio y se actualizan cada hora;
  el resto se refresca cada mañana. Cada tarjeta lleva su hora.</p>
</div>
<footer>
  Web independiente, no oficial. Datos públicos citados arriba, sin inventar.<br>
  Hecha por <a href="https://github.com/javiergonzalezmartinez">Javier González Martínez</a> ·
  <a href="https://github.com/javiergonzalezmartinez/talavera-hoy">código</a>
</footer>
</main>
</body>
</html>
"""
    return html


def _sin_hora(html):
    """La página sin las horas de generación, para comparar dos versiones."""
    return re.sub(r"(Actualizado a las |Open-Meteo · )\d{2}:\d{2}", r"\1", html)


def _comparable(datos):
    """Los datos sin la hora de generación: si nada cambia, la página no se toca."""
    copia = dict(datos)
    copia.pop("generado", None)
    return copia


def main():
    datos = recolectar()
    SALIDA.mkdir(parents=True, exist_ok=True)

    previo = None
    if (SALIDA / "datos.json").exists():
        try:
            previo = json.loads((SALIDA / "datos.json").read_text(encoding="utf-8"))
        except ValueError:
            previo = None

    html = render(datos)
    previo_html = ""
    if (SALIDA / "index.html").exists():
        previo_html = (SALIDA / "index.html").read_text(encoding="utf-8")

    sin_cambios = (previo is not None
                   and _comparable(previo) == _comparable(datos)
                   and _sin_hora(previo_html) == _sin_hora(html))
    if sin_cambios:
        print(json.dumps({"resultado": "sin cambios", "fecha": datos["fecha"],
                          "generado": datos["generado"]}, ensure_ascii=False))
        return 0

    (SALIDA / "datos.json").write_text(json.dumps(datos, ensure_ascii=False, indent=1),
                                       encoding="utf-8")
    (SALIDA / "index.html").write_text(html, encoding="utf-8")

    resumen = {
        "resultado": "actualizado",
        "fecha": datos["fecha"],
        "generado": datos["generado"],
        "avisos": len(datos.get("avisos") or []),
        "noticias": len(datos.get("noticias_ayto") or []),
        "prensa": len(datos.get("prensa") or []),
        "farmacias": len(datos.get("farmacias") or []),
        "gasolina": len((datos.get("gasolina") or {}).get("g95") or []),
        "agenda": len(datos.get("agenda") or []),
        "tiempo": bool(datos.get("tiempo")),
        "fallos": list((datos.get("fallos") or {}).keys()),
    }
    print(json.dumps(resumen, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
