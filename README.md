# Talavera hoy

Una página, un día. Lo que hace falta saber hoy en Talavera de la Reina:

- **La farmacia abierta ahora**, con teléfono y cómo llegar, y la que viene después.
- **El tiempo** a esta hora, las próximas 24 horas y la semana. Si AEMET da un aviso, sale arriba.
- **Los próximos trenes** a Madrid, desde Madrid y a Extremadura.
- **La gasolina más barata** en 15 km a la redonda, 95 y diésel.
- **La luz**: el precio de cada hora y cuándo conviene gastar.
- **Planes** de los próximos siete días, festivos, titulares y teléfonos.

En vivo: <https://javiergonzalezmartinez.github.io/talavera-hoy/>

## De dónde sale cada dato

| Tarjeta | Fuente | Se actualiza |
| --- | --- | --- |
| Farmacias de guardia | [Colegio de Farmacéuticos de Castilla-La Mancha](https://farmaciasdeguardia.cofcam.es/) (API pública) | Cada mañana |
| Tiempo y avisos | [AEMET](https://www.aemet.es/es/eltiempo/prediccion/municipios/talavera-de-la-reina-id45165); si falla la predicción, [Open-Meteo](https://open-meteo.com/) | Cada mañana |
| Trenes | [Horarios abiertos de Renfe](https://data.renfe.com/) (GTFS, CC BY 4.0). Son los previstos: no dicen si hay retraso | Cada mañana |
| Luz | [Red Eléctrica](https://www.ree.es/es/datos), tarifa regulada (PVPC) | Cada mañana |
| Gasolina | [Geoportal de carburantes del MITECO](https://geoportalgasolineras.es/) | Cada hora en origen; aquí, cada mañana |
| Noticias y avisos | [talavera.es](https://talavera.es/noticias/) (API de WordPress) | Cada mañana |
| Titulares | [La Tribuna de Talavera](https://www.latribunadetalavera.es/seccion/-/Talavera) | Cada mañana |
| Agenda | [talavera.es/agenda](https://talavera.es/agenda/) (calendario municipal) | Cada mañana |
| Actos con fecha, visitas y mercadillo | La de cada uno, enlazada en la página | A mano, en `datos_fijos.json` |
| Festivos | Decreto 34/2026 de Castilla-La Mancha y fiestas locales del DOCM | A mano, cada año, en `datos_fijos.json` |
| Teléfonos | [talavera.es](https://talavera.es/telefonos-municipales/); el del hospital, [Redacción Médica](https://www.redaccionmedica.com/recursos-salud/hospitales-espana/hospital-general-nuestra-senora-del-prado) | A mano, en `datos_fijos.json` |

Los festivos están cargados hasta diciembre de 2027. Los actos se retiran solos al pasar.
De las noticias municipales se descartan las notas de gabinete (felicitaciones, declaraciones),
y de la agenda, lo que se repite cada semana.

Si una fuente no responde, la página lo dice: no se rellena un hueco con una estimación.

## Cómo se regenera

Todo lo hace `generar.py` (solo biblioteca estándar, más `xlrd` para leer el informe
horario del Geoportal cuando la API del Ministerio no responde):

```bash
python3 generar.py     # escribe docs/index.html y docs/datos.json
```

Cada mañana a las 07:15 (Madrid) se ejecuta `./publicar.sh`: genera la página, y solo
hace commit y push si los datos han cambiado de verdad. Si nada cambia, la página se queda
como está, con la hora de su última actualización real.

## Estructura

```
generar.py                 # descarga las fuentes y las ordena
pagina.py                  # monta el HTML con esos datos
plantilla/                 # estilos y el JavaScript de «ahora mismo» (van dentro del HTML)
datos_fijos.json           # actos, visitas, festivos y teléfonos, a mano
docs/index.html            # la página publicada (GitHub Pages, rama main, carpeta /docs)
docs/datos.json            # los mismos datos, en crudo, por si sirven
docs/historico.json        # precio mínimo y medio del carburante, un registro por día
docs/fuentes/              # tipografía Alegreya (licencia OFL)
```

## Aviso

Web independiente, no oficial. Los datos son públicos y de las fuentes citadas; las
farmacias, los precios y la agenda pueden cambiar después de publicarse. Para una urgencia,
llama a la farmacia o consulta la fuente original.
