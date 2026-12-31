# Talavera hoy

Una página, un día. Lo que hace falta saber hoy en Talavera de la Reina:

- **Farmacias de guardia**: cuál está abierta en el momento de mirar, con teléfono y cómo llegar.
- **El tiempo** de las próximas 24 horas, hora a hora, y de los próximos días.
- **La gasolina más barata** en 15 km a la redonda, 95 y diésel: cuánto se ahorra al llenar
  el depósito y cómo cambia el precio de un día a otro.
- **Qué pasa hoy**: avisos del Ayuntamiento y titulares del Ayuntamiento y de La Tribuna.
- **Agenda** municipal de la semana, **próximos festivos** y **teléfonos** a mano.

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
| Festivos | Decreto 34/2026 de Castilla-La Mancha y fiestas locales del DOCM | A mano, cada año, en `datos_fijos.json` |
| Teléfonos | [talavera.es](https://talavera.es/telefonos-municipales/); el del hospital, [Redacción Médica](https://www.redaccionmedica.com/recursos-salud/hospitales-espana/hospital-general-nuestra-senora-del-prado) | A mano, en `datos_fijos.json` |

Los festivos están cargados hasta diciembre de 2027. Cuando se acaban, la tarjeta desaparece.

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
generar.py                 # descarga las fuentes y las ordena
pagina.py                  # monta el HTML con esos datos
plantilla/                 # estilos y el JavaScript de «ahora mismo» (van dentro del HTML)
datos_fijos.json           # festivos y teléfonos, a mano
docs/index.html            # la página publicada (GitHub Pages, rama main, carpeta /docs)
docs/datos.json            # los mismos datos, en crudo, por si sirven
docs/historico.json        # precio mínimo y medio del carburante, un registro por día
docs/fuentes/              # tipografía Alegreya (licencia OFL)
```

## Aviso

Web independiente, no oficial. Los datos son públicos y de las fuentes citadas; las
farmacias, los precios y la agenda pueden cambiar después de publicarse. Para una urgencia,
llama a la farmacia o consulta la fuente original.
