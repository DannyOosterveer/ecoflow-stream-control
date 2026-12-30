# EcoFlow STREAM Control

Modi voor een EcoFlow STREAM-thuisbatterij in Home Assistant: laden, huis volgen, ontladen naar het net, laden op zonne-overschot, nul op de meter en handelen op dynamische prijzen.

English: [README.md](README.md)

> Vroege versie. De officiële EcoFlow-integratie is nog jong, waardoor de mogelijkheden met een STREAM voorlopig beperkt zijn. Daarom brengen we dit uit. Het kan zijn dat bepaalde functies later ook in de officiële integratie komen. Wat je hiermee hoe dan ook krijgt: meer laadstrategieën en een mooi dashboard.

![Het dashboard: bediening, actuele waarden, totalen en de prijsplanning van vandaag](docs/dashboard.png)

## Hoe het werkt

Deze integratie praat niet zelf met de batterij. Ze bouwt op de [officiële EcoFlow-integratie](https://github.com/EcoFlow-oasis-official/ha-EcoFlow-official) (Modbus TCP) en schrijft naar vier entiteiten daarvan: regelpunt, batterij-doelvermogen en de laad- en ontlaadvermogenlimiet. De STREAM bedient één Modbus-client tegelijk, dus een tweede verbinding kan niet.

Elke 30 seconden, en zodra je een instelling wijzigt of een nieuw prijskwartier begint, bepaalt de integratie wat de batterij moet doen. Ze schrijft alleen de waarden die moeten veranderen.

## Vereisten

- Home Assistant 2025.1 of nieuwer.
- De officiële EcoFlow-integratie, **versie 1.3.1 of nieuwer**, met je STREAM toegevoegd. Versie 1.3.0 kan geen STREAM toevoegen. Versie 1.3.2 of nieuwer raden we aan: volgens de Modbus-handleiding van EcoFlow stopt de batterij met een opdracht als hij 60 seconden geen heartbeat krijgt, en 1.3.2 is de eerste versie die die stuurt. EcoFlow STREAM Control werkt met 1.3.2 vanaf versie 0.1.2.
- Voor de dynamische modi: een prijssensor die zijn prijzen in een attribuut heeft (zie hieronder).
- Voor de prijsgrafieken op het dashboard: [apexcharts-card](https://github.com/RomRider/apexcharts-card).

## Installatie

1. HACS > drie puntjes > Aangepaste repositories > voeg `https://github.com/DannyOosterveer/ecoflow-stream-control` toe als type Integratie.
2. Installeer EcoFlow STREAM Control en herstart Home Assistant.
3. Instellingen > Apparaten & diensten > Integratie toevoegen > EcoFlow STREAM Control.
4. Kies je STREAM-systeem. De entiteiten worden gevonden op hun Modbus-register, dus namen en taal maken niet uit. Wordt er geen systeem herkend, dan kies je de entiteiten zelf.
5. Kies eventueel een prijssensor.
6. Kies een modus en zet **Regeling actief** aan. Tot dat moment wordt er niets naar de batterij geschreven.

## Entiteiten

De entity-id's zijn vast, in elke taal.

| Entiteit | Wat het doet |
|---|---|
| `switch.ecoflow_stream_control_enabled` | Uit: de batterij houdt zijn laatste opdracht en er wordt niets meer geschreven. Staat uit na installatie. |
| `select.ecoflow_stream_control_mode` | De modus. |
| `number.ecoflow_stream_control_charge_power` | Laadvermogen, en het maximum bij laden op overschot. |
| `number.ecoflow_stream_control_discharge_power` | Ontlaadvermogen bij ontladen naar het net. |
| `number.ecoflow_stream_control_house_limit` | Maximaal ontlaadvermogen bij huis volgen. 0 is geen limiet. |
| `number.ecoflow_stream_control_cheap_quarters` | Aantal goedkoopste kwartieren per dag. |
| `number.ecoflow_stream_control_expensive_quarters` | Aantal duurste kwartieren per dag. |
| `sensor.ecoflow_stream_control_active_step` | Wat de batterij nu moet doen. |
| `sensor.ecoflow_stream_control_target_power` | Het gekozen doelvermogen (+ laden, - ontladen). |
| `sensor.ecoflow_stream_control_schedule` | Of dit kwartier normaal, goedkoop of duur is. Attributen: `price`, `next_cheap`, `next_expensive`, `today`, `tomorrow`. |
| `binary_sensor.ecoflow_stream_control_cheap_period` | Aan in een goedkoop kwartier. |
| `binary_sensor.ecoflow_stream_control_expensive_period` | Aan in een duur kwartier. |

## Modi

| Modus | Gedrag |
|---|---|
| EcoFlow zelf | Geeft de regie terug aan de EcoFlow-app. |
| Stil | De batterij doet niets. |
| Laden | Laadt op het laadvermogen. |
| Ontladen (huis volgen) | Dekt het huisverbruik zonder terug te leveren. |
| Ontladen naar net | Ontlaadt op het ontlaadvermogen en levert het overschot terug. |
| Zon-overschot laden | Laadt alleen wat anders het net op gaat. |
| Slim (nul op de meter) | Laadt op overschot en dekt verder het huis. |
| Dynamisch handelen | Laden in goedkope kwartieren, naar het net ontladen in dure, anders stil. |
| Dynamisch handelen + huis volgen | Idem, maar buiten die kwartieren het huis dekken. |
| Dynamisch + huis volgen | Laden in goedkope kwartieren, verder het huis dekken. |
| Dynamisch + huis in dure uren | Laden in goedkope kwartieren, het huis alleen in dure kwartieren dekken. |
| Dynamisch + zonoverschot laden | Laden in goedkope kwartieren, het huis voeden in dure kwartieren, en daartussen het zonoverschot laden in plaats van terugleveren. |

## Prijsplanning

De N goedkoopste kwartieren per dag worden goedkoop genoemd en, uit wat overblijft, de N duurste duur. De rangschikking gaat over alle bekende prijzen tegelijk: zodra de prijzen van morgen binnen zijn, moet een goedkoop ogende late avond het opnemen tegen de nacht na middernacht, en wacht het laden op de écht goedkoopste kwartieren. Uurprijzen worden in vier kwartieren gesplitst.

De prijssensor moet zijn prijzen in een attribuut hebben als lijst met per regel een starttijd (`start`, `from`, `time`, `datetime`, `t`) en een prijs (`value`, `price`, `total_price_eur_kwh`, `electricity_price`). Dat dekt de Nord Pool custom integratie (`raw_today`, `raw_tomorrow`), ENTSO-e, Frank Energie, Frank Quarter Prices, Zonneplan en epexprijzen.nl. Kies bij Zonneplan `sensor.zonneplan_current_electricity_tariff`; de prijzen staan daar in tienmiljoensten van een euro per kWh, wat alleen het getoonde prijsgetal raakt, niet de rangschikking. Frank Quarter Prices zet vandaag en morgen in twee sensoren; kies `sensor.frank_prices_today`, dan worden de kwartieren van morgen vanaf middernacht gepland. De Nord Pool-integratie die met Home Assistant wordt meegeleverd heeft zo'n attribuut niet en werkt niet rechtstreeks.

## Dashboard

`dashboards/dashboard.nl.yaml` en `dashboards/dashboard.en.yaml` bevatten één weergave. Maak een dashboard aan, open de ruwe configuratie-editor en plak het bestand. De entiteiten van de officiële integratie krijgen hun id uit de taal van Home Assistant op het moment van aanmaken; kies het bestand dat past, of pas de id's aan.

## Wat je over de STREAM moet weten

Gemeten op een STREAM AC 5000, tenzij anders vermeld:

- Stil zet de laad- en de ontlaadvermogenlimiet allebei op 0. EcoFlow heeft bevestigd dat dit "niets doen" betekent. Omdat ontladen geblokkeerd is, hoort een apparaat op de AC-uitgang dan stroom van het net te krijgen. Gemeten op een STREAM AC 5000 (firmware 1.1.7.34): in Stil bleef de batterij binnen 2 W, bij zowel ~1400 W teruglevering als ~2100 W afname op de meter. Van de vorige Stil, het regelpunt omvormer op 0 W, is gemeld dat hij een apparaat op de AC-uitgang uit de batterij voedde; dat geval is met de nieuwe Stil nog niet gemeten.
- Op het regelpunt batterij betekent elk negatief doelvermogen, hoe klein ook, "dek het huis": de batterij ontlaadt minstens dat vermogen en meer als het huis meer vraagt, en doet niets als de meter teruglevering ziet. Huis volgen is daarom een doel van -1 W. Een batterijdoel van 0 W is geen rust: bij teruglevering op de meter laadt de batterij op vol vermogen.
- Terugleveren is begrensd door de teruglevergrens in de EcoFlow-app.
- Een limiet die als 0 wordt geschreven blokkeert laden of ontladen. Buiten Stil laat de integratie een limiet nooit op 0 staan; "geen limiet" is het maximum van het apparaat.
- Andere batterijen of zonnepanelen achter dezelfde meter tellen als teruglevering. Zon-overschot laden en Slim kunnen die niet onderscheiden van overschot op de STREAM zelf.
- De batterij is traag: ongeveer 8 s tot hij reageert en 15 tot 20 s tot het doel bereikt is. Nul op de meter is daardoor bij benadering.
- De limiet bij huis volgen verlaagt de ontlaadvermogenlimiet van de STREAM, en Stil zet beide limieten op 0. Zet je **Regeling actief** uit, dan gaan ze allebei terug naar het maximum van het apparaat; doelvermogen en regelpunt blijven zoals ze zijn.

## Licentie

MIT. Niet verbonden aan EcoFlow.
