# Talavera hoy

Una página, un día. Lo que hace falta saber hoy en Talavera de la Reina:

- **Farmacias de guardia** del día, con turno de día y de noche, dirección y teléfono.
- **El tiempo** de hoy y de mañana, y lo que está cayendo ahora.
- **La gasolina más barata** en 15 km a la redonda, gasolina 95 y diésel.
- **Qué pasa hoy**: avisos del Ayuntamiento y titulares del Ayuntamiento y de La Tribuna.
- **Agenda** municipal de la semana.

En vivo: <https://javiergonzalezmartinez.github.io/talavera-hoy/>

## De dónde sale cada dato

| Tarjeta | Fuente | Se actualiza |
| --- | --- | --- |
| Farmacias de guardia | [Colegio de Farmacéuticos de Castilla-La Mancha](https://farmaciasdeguardia.cofcam.es/) (API pública) | Cada mañana |
| Tiempo | [Open-Meteo](https://open-meteo.com/) | Cada mañana |
| Gasolina | [Geoportal de carburantes del MITECO](https://geoportalgasolineras.es/) | Cada hora en origen; aquí, cada mañana |
| Noticias y avisos | [talavera.es](https://talavera.es/noticias/) (API de WordPress) | Cada mañana |
| Titulares | [La Tribuna de Talavera](https://www.latribunadetalavera.es/seccion/-/Talavera) | Cada mañana |
| Agenda | [talavera.es/agenda](https://talavera.es/agenda/) (calendario municipal) | Cada mañana |

Cada tarjeta lleva su propia hora. Si una fuente no responde, la tarjeta lo dice: no se
rellena un hueco con una estimación.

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
generar.py          # descarga las fuentes, las ordena y monta la página
docs/index.html     # la página publicada (GitHub Pages, rama main, carpeta /docs)
docs/datos.json     # los mismos datos, en crudo, por si sirven
```

## Aviso

Web independiente, no oficial. Los datos son públicos y de las fuentes citadas; las
farmacias, los precios y la agenda pueden cambiar después de publicarse. Para una urgencia,
llama a la farmacia o consulta la fuente original.
