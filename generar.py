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

import csv
import io
import json
import math
import re
import sys
import time
import zipfile
import unicodedata
from datetime import datetime, timedelta, date
from html import unescape
from pathlib import Path
from xml.etree import ElementTree
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen
from zoneinfo import ZoneInfo

from pagina import render

RAIZ = Path(__file__).resolve().parent
SALIDA = RAIZ / "docs"

TZ = ZoneInfo("Europe/Madrid")
UA = ("Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) "
      "Chrome/131.0 Safari/537.36 TalaveraHoy/1.0")

TALAVERA = {"lat": 39.9635, "lon": -4.8308}   # Plaza del Prado, centro
RADIO_GASOLINERA_KM = 15

DIAS_HISTORICO = 400          # algo más de un año de precios

FALLOS = {}


# ---------------------------------------------------------------- utilidades

def ahora():
    return datetime.now(TZ)


def fetch(url, timeout=30, datos=None, cabeceras=None, intentos=2):
    """Descarga una URL y devuelve bytes. Espera un poco y reintenta antes de rendirse."""
    cab = {"User-Agent": UA, "Accept-Language": "es-ES,es;q=0.9"}
    if cabeceras:
        cab.update(cabeceras)
    ultimo = None
    for i in range(intentos):
        if i:
            time.sleep(5)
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
    t = unescape(t)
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


# lo que obliga a cambiar de planes; se busca a principio de palabra
CLAVES_AVISO = ("aviso", "alerta", "corte ", "cortes ", "trafico", "suministro", "cierre", "cerrad",
                "precaucion", "emergencia", "aparcamiento", "desvio", "obras")

# notas de gabinete: actos, felicitaciones y declaraciones que no cuentan nada útil
DE_GABINETE = re.compile(r"\b(gregorio|alcalde|edil|concejal|garcia-barroso|delgado|felicita|destaca|"
                         r"reconoce|agradece|reivindica|respalda|exito de|invita|recalca|lamenta)\b")


def es_de_gabinete(titulo):
    return bool(DE_GABINETE.search(sin_tildes(titulo.lower())))


def avisos_municipales(noticias, dias=5):
    """Avisos de servicio dentro de las noticias municipales recientes."""
    limite = ahora().date() - timedelta(days=dias)
    salida = []
    for n in noticias:
        if date.fromisoformat(n["fecha"]) < limite:
            continue
        texto = sin_tildes(n["titulo"].lower())
        if es_de_gabinete(texto):
            continue
        # al principio de palabra: «agua» no debe saltar con «paraguas»
        if any(re.search(r"\b" + c, texto) for c in CLAVES_AVISO):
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


def horas_turno(r):
    """Inicio y fin del turno, con zona horaria (admite los que cruzan medianoche)."""
    try:
        ini = datetime.fromisoformat(f"{r['fecha_inicio']}T{r['hora_inicio']}:00").replace(tzinfo=TZ)
        fin = datetime.fromisoformat(f"{r['fecha_fin']}T{r['hora_fin']}:00").replace(tzinfo=TZ)
    except (KeyError, ValueError):
        return None, None
    if fin <= ini:
        fin = fin + timedelta(days=1)
    return ini, fin


def turno_vigente(r, momento):
    """¿Sigue vigente el turno a esta hora (aunque aún no haya empezado)?"""
    _, fin = horas_turno(r)
    return fin is None or fin > momento


def iso(dt):
    return dt.isoformat() if dt else None


def turno_de(r):
    try:
        h = int(str(r.get("hora_inicio", ""))[:2])
    except ValueError:
        h = 9
    return "noche" if h >= 21 or h < 6 else "día"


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


def resumen_gasolina(actualizado, estaciones):
    """Las más baratas de cada carburante (a igual precio, la más cercana) y la media."""
    res = {"actualizado": actualizado, "total": len(estaciones), "medias": {}}
    for clave, campo in (("g95", "g95"), ("gasoleo", "ga")):
        con_precio = [e for e in estaciones if e.get(campo)]
        orden = sorted(con_precio, key=lambda e: (e[campo], e["km"]))
        res[clave] = orden[:5]
        # cuántas estaciones hay en total a cada uno de los precios que se enseñan
        res.setdefault("empates", {})[clave] = {
            str(p): sum(e[campo] == p for e in con_precio) for p in {e[campo] for e in orden[:5]}}
        if con_precio:
            res["medias"][clave] = round(sum(e[campo] for e in con_precio) / len(con_precio), 3)
    return res


def agenda(dias=30):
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
    unicos, por_titulo, veces = [], {}, {}
    for e in eventos:
        clave = e["titulo"]
        veces[clave] = veces.get(clave, 0) + 1
        if clave in por_titulo:
            por_titulo[clave]["fin"] = max(por_titulo[clave]["fin"], e["fin"])
            continue
        por_titulo[clave] = e
        unicos.append(e)
    # lo que se repite cada semana (una liga, unas clases) es rutina, no un plan
    return [e for e in unicos if veces[e["titulo"]] < 4]


def redondo(v):
    return None if v is None else round(v)


def tiempo():
    """AEMET, que es la fuente oficial. Si no responde, Open-Meteo."""
    try:
        return tiempo_aemet()
    except Exception as e:
        print(f"AEMET no responde ({e}); se usa Open-Meteo", file=sys.stderr)
        return tiempo_open_meteo()


def dibujo_aemet(codigo):
    """Código de cielo de AEMET ('11n', '43'…) -> nombre del dibujo."""
    n = int(re.sub(r"\D", "", codigo) or 0)
    if n in (11, 12):
        return "luna" if codigo.endswith("n") else "sol" if n == 11 else "claros"
    if n in (13, 14, 17):
        return "nube" if codigo.endswith("n") else "claros"
    for dibujo, codigos in (("lluvia", (23, 24, 25, 26, 43, 44, 45, 46)),
                            ("nieve", (33, 34, 35, 36, 71, 72, 73, 74)),
                            ("tormenta", (51, 52, 53, 54, 61, 62, 63, 64)),
                            ("niebla", (81, 82, 83))):
        if n in codigos:
            return dibujo
    return "nube"


def tiempo_aemet():
    base = "https://www.aemet.es/xml/"
    diario = ElementTree.fromstring(fetch(base + "municipios/localidad_45165.xml"))
    horario = ElementTree.fromstring(fetch(base + "municipios_h/localidad_h_45165.xml"))
    hoy = ahora().date().isoformat()

    def numero(nodo):
        try:
            return round(float(nodo.text))
        except (AttributeError, TypeError, ValueError):
            return None

    def del_dia(nodo, etiqueta):
        """El valor del día entero o, si ya no lo dan, el del tramo más largo que quede."""
        hijos = [h for h in nodo.findall(etiqueta) if (h.text or "").strip()]
        for tramo in ("00-24", None, "12-24", "00-12", "12-18", "18-24", "06-12", "00-06"):
            for h in hijos:
                if h.get("periodo") == tramo:
                    return h
        return None

    dias = []
    for d in diario.iter("dia"):
        cielo, maxima = del_dia(d, "estado_cielo"), numero(d.find("temperatura/maxima"))
        if d.get("fecha") < hoy or cielo is None or maxima is None:
            continue
        dias.append({"fecha": d.get("fecha"), "cielo": cielo.get("descripcion"),
                     "icono": dibujo_aemet(cielo.text.rstrip("n")),
                     "max": maxima, "min": numero(d.find("temperatura/minima")),
                     "lluvia": numero(del_dia(d, "prob_precipitacion")),
                     "racha": numero(del_dia(d, "racha_max")), "uv": numero(d.find("uv_max"))})

    horas, lluvias, sol = [], [], {}
    for d in horario.iter("dia"):
        fecha = d.get("fecha")
        if fecha == hoy:
            sol = {"sale": d.get("orto"), "pone": d.get("ocaso")}
        cielos = {c.get("periodo"): c for c in d.findall("estado_cielo") if (c.text or "").strip()}
        for t in d.findall("temperatura"):
            c = cielos.get(t.get("periodo"))
            if c is not None and numero(t) is not None:
                horas.append({"hora": f'{fecha}T{t.get("periodo")}:00', "temp": numero(t),
                              "cielo": c.get("descripcion"), "icono": dibujo_aemet(c.text)})
        for p in d.findall("prob_precipitacion"):
            tramo = p.get("periodo") or ""
            if numero(p) is None or len(tramo) != 4:
                continue
            ini = datetime.fromisoformat(f"{fecha}T{tramo[:2]}:00")
            fin = datetime.fromisoformat(f"{fecha}T{tramo[2:]}:00")
            lluvias.append(tramo_lluvia(ini, fin if fin > ini else fin + timedelta(days=1), numero(p)))
    if not dias or dias[0]["fecha"] != hoy:
        raise ValueError("la predicción no trae el día de hoy")
    return {"fuente": "AEMET", "dias": dias, "horas": horas[:60], "lluvias": lluvias, "sol": sol}


def tramo_lluvia(ini, fin, p):
    return {"ini": ini.isoformat(timespec="minutes"), "fin": fin.isoformat(timespec="minutes"), "p": p}


# código WMO (Open-Meteo) -> descripción y dibujo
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


def tiempo_open_meteo():
    url = ("https://api.open-meteo.com/v1/forecast?latitude=39.9635&longitude=-4.8308"
           "&hourly=temperature_2m,weather_code,precipitation_probability"
           "&daily=weather_code,temperature_2m_max,temperature_2m_min,"
           "precipitation_probability_max,wind_gusts_10m_max,uv_index_max,sunrise,sunset"
           "&timezone=Europe%2FMadrid&forecast_days=7")
    d = fetch_json(url, timeout=25)
    h, dia = d["hourly"], d["daily"]
    dias, horas, lluvias = [], [], []
    for i, fecha in enumerate(dia["time"]):
        if dia["temperature_2m_max"][i] is None or dia["weather_code"][i] is None:
            continue
        cielo, icono = WMO.get(dia["weather_code"][i], ("Sin descripción", "nube"))
        dias.append({"fecha": fecha, "cielo": cielo, "icono": icono,
                     "max": round(dia["temperature_2m_max"][i]), "min": round(dia["temperature_2m_min"][i]),
                     "lluvia": dia["precipitation_probability_max"][i],
                     "racha": redondo(dia["wind_gusts_10m_max"][i]), "uv": redondo(dia["uv_index_max"][i])})
    for i, hora in enumerate(h["time"][:60]):
        if h["temperature_2m"][i] is not None and h["weather_code"][i] is not None:
            cielo, icono = WMO.get(h["weather_code"][i], ("Sin descripción", "nube"))
            horas.append({"hora": hora, "temp": round(h["temperature_2m"][i]), "cielo": cielo, "icono": icono})
        if h["precipitation_probability"][i] is not None:
            ini = datetime.fromisoformat(hora)
            lluvias.append(tramo_lluvia(ini, ini + timedelta(hours=1), h["precipitation_probability"][i]))
    sol = {"sale": dia["sunrise"][0][11:16], "pone": dia["sunset"][0][11:16]}
    return {"fuente": "Open-Meteo", "dias": dias, "horas": horas, "lluvias": lluvias, "sol": sol}


def alertas_aemet():
    """Avisos oficiales (amarillo, naranja, rojo) para la zona Valle del Tajo, donde está Talavera."""
    url = "https://www.aemet.es/documentos_d/eltiempo/prediccion/avisos/rss/CAP_AFAZ684502_RSS.xml"
    salida = []
    for item in ElementTree.fromstring(fetch(url)).iter("item"):
        # «Aviso. Nivel amarillo. Vientos. Valle del Tajo»
        partes = [p.strip() for p in (item.findtext("title") or "").split(".")]
        texto = item.findtext("description") or ""
        nivel = re.search(r"nivel (amarillo|naranja|rojo)", " ".join(partes), re.I)
        horas = re.findall(r"(\d{2}):(\d{2}) (\d{2})-(\d{2})-(\d{4})", texto)
        if partes[0] != "Aviso" or not nivel or len(horas) != 2 or len(partes) < 3:
            continue
        ini, fin = (datetime(int(a), int(m), int(d), int(h), int(mi), tzinfo=TZ).isoformat()
                    for h, mi, d, m, a in horas)
        salida.append({"nivel": nivel[1].lower(), "que": partes[2], "inicio": ini, "fin": fin})
    return sorted(salida, key=lambda a: a["inicio"])


ESTACION = "35200"           # Talavera de la Reina


def trenes():
    """Trenes de hoy y mañana que paran en Talavera, según los horarios abiertos de Renfe (GTFS)."""
    crudo = fetch("https://ssl.renfe.com/gtransit/Fichero_AV_LD/google_transit.zip", timeout=60)
    with zipfile.ZipFile(io.BytesIO(crudo)) as z:
        def filas(nombre):
            # Renfe rellena las líneas con espacios hasta un ancho fijo
            with z.open(nombre) as f:
                lector = csv.reader(io.TextIOWrapper(f, "utf-8-sig"))
                cabecera = [c.strip() for c in next(lector)]
                for fila in lector:
                    yield dict(zip(cabecera, (c.strip() for c in fila)))

        paradas = {p["stop_id"]: p["stop_name"] for p in filas("stops.txt")}
        recorridos = {}
        for p in filas("stop_times.txt"):
            recorridos.setdefault(p["trip_id"], []).append(p)
        recorridos = {k: sorted(v, key=lambda p: int(p["stop_sequence"])) for k, v in recorridos.items()
                      if any(p["stop_id"] == ESTACION for p in v)}
        servicio = {t["trip_id"]: t["service_id"] for t in filas("trips.txt") if t["trip_id"] in recorridos}
        activos = set(servicio.values())
        calendario = {c["service_id"]: c for c in filas("calendar.txt") if c["service_id"] in activos}
        cambios = {(c["service_id"], c["date"]): c["exception_type"]
                   for c in filas("calendar_dates.txt") if c["service_id"] in activos}

    semana = ("monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday")
    salida = {"a_madrid": {}, "desde_madrid": {}, "a_extremadura": {}}
    for n in (0, 1):
        dia = ahora().date() + timedelta(days=n)
        clave = dia.strftime("%Y%m%d")
        for viaje, ruta in recorridos.items():
            s = servicio.get(viaje)
            c, cambio = calendario.get(s), cambios.get((s, clave))
            circula = cambio == "1" or (cambio != "2" and c is not None and c[semana[dia.weekday()]] == "1"
                                        and c["start_date"] <= clave <= c["end_date"])
            if not circula:
                continue
            i = next(i for i, p in enumerate(ruta) if p["stop_id"] == ESTACION)
            aqui, primera, ultima = ruta[i], ruta[0], ruta[-1]
            nombre = {id(p): paradas.get(p["stop_id"], "") for p in (primera, ultima)}
            if i < len(ruta) - 1 and aqui.get("pickup_type") != "1":
                if nombre[id(ultima)].startswith("Madrid"):
                    anotar_tren(salida["a_madrid"], dia, aqui["departure_time"], ultima["arrival_time"], nombre[id(ultima)])
                else:
                    anotar_tren(salida["a_extremadura"], dia, aqui["departure_time"], ultima["arrival_time"], nombre[id(ultima)])
            if i > 0 and nombre[id(primera)].startswith("Madrid") and aqui.get("drop_off_type") != "1":
                anotar_tren(salida["desde_madrid"], dia, primera["departure_time"], aqui["arrival_time"], nombre[id(primera)])
    return {k: sorted(v.values(), key=lambda t: t["sale"]) for k, v in salida.items()}


def anotar_tren(trenes_, dia, sale, llega, estacion):
    """Un mismo tren sale varias veces en el fichero (se parte o se vende por tramos): se junta."""
    def momento(hora):             # el GTFS admite horas de 24 en adelante
        h, m = (int(x) for x in hora.split(":")[:2])
        base = datetime(dia.year, dia.month, dia.day) + timedelta(days=h // 24, hours=h % 24, minutes=m)
        return base.replace(tzinfo=TZ).isoformat()
    corto = {"Madrid-Atocha Cercanías": "Atocha", "Madrid-Chamartín-Clara Campoamor": "Chamartín",
             "Sevilla-Santa Justa": "Sevilla"}.get(estacion, estacion)
    t = trenes_.setdefault(momento(sale), {"sale": momento(sale), "destinos": []})
    if corto not in [d["estacion"] for d in t["destinos"]]:
        t["destinos"].append({"estacion": corto, "llega": momento(llega)})
        t["destinos"].sort(key=lambda d: d["llega"])


def luz():
    """Precio de la luz de hoy, hora a hora, en la tarifa regulada (PVPC), en céntimos por kWh."""
    hoy = ahora().date().isoformat()
    d = fetch_json("https://apidatos.ree.es/es/datos/mercados/precios-mercados-tiempo-real"
                   f"?start_date={hoy}T00:00&end_date={hoy}T23:59&time_trunc=hour")
    for serie in d["included"]:
        if str(serie["id"]) == "1001":
            return [{"hora": v["datetime"], "c": round(v["value"] / 10, 1)} for v in serie["attributes"]["values"]
                    if v["datetime"].startswith(hoy)]
    raise ValueError("no viene la tarifa regulada")


# ---------------------------------------------------------------- montaje

def recolectar():
    hoy = ahora().date()
    datos = {"generado": ahora().isoformat(timespec="seconds"), "fecha": hoy.isoformat()}

    try:
        noticias = noticias_ayuntamiento()
        datos["noticias_ayto"] = [n for n in noticias if not es_de_gabinete(n["titulo"])][:6]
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
            # la página decide con estas horas, en el momento de mirarla, quién está abierta
            "inicio": iso(horas_turno(r)[0]),
            "fin": iso(horas_turno(r)[1]),
            "localizada": bool(r.get("guardia_localizada")),
        } for r in filas]
    except Exception as e:
        FALLOS["farmacias"] = str(e)
        datos["farmacias"] = []

    try:
        act, estaciones = gasolina_geoportal()
        datos["gasolina"] = resumen_gasolina(act, estaciones)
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

    for clave, fuente, nada in (("alertas", alertas_aemet, []), ("trenes", trenes, {}), ("luz", luz, [])):
        try:
            datos[clave] = fuente()
        except Exception as e:
            FALLOS[clave] = str(e)
            datos[clave] = nada

    datos["fallos"] = FALLOS
    return datos


# ---------------------------------------------------------------- histórico

def anotar_precios(datos):
    """Guarda el precio mínimo y la media del día. Sin datos de hoy, no se anota nada."""
    fichero = SALIDA / "historico.json"
    try:
        historico = json.loads(fichero.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        historico = {}
    g = datos.get("gasolina") or {}
    dia = {}
    for clave, campo in (("g95", "g95"), ("gasoleo", "ga")):
        if g.get(clave):
            dia[clave] = {"min": g[clave][0][campo], "media": (g.get("medias") or {}).get(clave)}
    if dia:
        historico[datos["fecha"]] = dia
    return dict(sorted(historico.items())[-DIAS_HISTORICO:])


def escribir(ruta, texto):
    ruta.write_text(texto, encoding="utf-8")


def main():
    datos = recolectar()
    SALIDA.mkdir(parents=True, exist_ok=True)

    previo = None
    if (SALIDA / "datos.json").exists():
        try:
            previo = json.loads((SALIDA / "datos.json").read_text(encoding="utf-8"))
        except ValueError:
            previo = None

    historico = anotar_precios(datos)
    html = render(datos, historico)
    previo_html = ""
    if (SALIDA / "index.html").exists():
        previo_html = (SALIDA / "index.html").read_text(encoding="utf-8")

    # si lo único distinto es la hora de generación, la página no se toca
    sin_cambios = (previo is not None and previo.get("generado")
                   and render({**datos, "generado": previo["generado"]}, historico) == previo_html)
    if sin_cambios:
        print(json.dumps({"resultado": "sin cambios", "fecha": datos["fecha"],
                          "generado": datos["generado"]}, ensure_ascii=False))
        return 0

    escribir(SALIDA / "datos.json", json.dumps(datos, ensure_ascii=False, indent=1))
    escribir(SALIDA / "historico.json", json.dumps(historico, ensure_ascii=False, indent=1))
    escribir(SALIDA / "index.html", html)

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
        "tiempo": (datos.get("tiempo") or {}).get("fuente"),
        "trenes": sum(len(v) for v in (datos.get("trenes") or {}).values()),
        "luz": len(datos.get("luz") or []),
        "fallos": list((datos.get("fallos") or {}).keys()),
    }
    print(json.dumps(resumen, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
