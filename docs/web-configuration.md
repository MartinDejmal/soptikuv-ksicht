# Webová konfigurace

Otevři http://192.168.0.144/. Web je součástí firmwaru, používá vlastní HTTP server
ESP-IDF a všechny styly i skripty poskytuje zařízení. Dle zadání nemá přihlášení.
Autentikace ESPHome API, OTA, HA a bridge zůstává zachovaná.

## Co lze nastavit

| Oblast | Nastavení |
| --- | --- |
| Displej | Název v rozhraní, denní/noční jas, noční režim, zrcadlení X/Y, prohození os, BGR, inverze, FPS, animace, stavový popisek, perioda mrkání |
| Zvuk | Hlasitost, výstupní maximum, zesílení mikrofonu, potlačení šumu, automatické zesílení, násobič hlasitosti vstupu |
| Ovládání | Soukromí, limit záznamu, čekání na odpověď, platnost konverzačního kontextu, detekce odmlky, délka krátkého/dlouhého BOOT |
| Síť | SSID/heslo, skrytá síť, vysílací výkon, úsporný režim, DHCP/statická IPv4, brána, maska, DNS, záchranný AP a jeho prodleva |
| Připojení | Klíč a port šifrovaného ESPHome API, port webu, heslo a port ESPHome OTA |
| Integrace | Adresa/token/CA HA, satelit, pipeline, STT/TTS/jazyk/hlas, konverzační agent, napojení ESPHome/Wyoming/Soptík Voice, URL/token/certifikát bridge |
| Údržba | PTT, přerušení, testy zvuku, nový kontext, restart, záloha/obnova, výchozí konfigurace |

Piny a typ hardwaru zůstávají v `soptik.yaml`. Instalace STT/TTS/HA/bridge a modelu
na serverech není operací webu; jejich existující služby se nastavují pomocí
konfiguračních průvodců HA. Samostatná serverová konfigurace je v `server/README.md`.

## Ukládání a obnova

Změny jsou nejprve ve formuláři. Tlačítko **Uložit nastavení** validuje celý návrh
a zapíše jej do vlastní NVS oblasti. Při chybě se neuloží nic; souběžná změna z
jiného klienta vrátí konflikt. Běžné provozní hodnoty se použijí ihned. Síť, AP,
porty, API klíč a OTA heslo vyžadují restart, který web nabídne. Změny jasu,
hlasitosti, soukromí a nočního režimu z HA/BOOT se promítnou zpět do webu.

Prázdné heslo nebo token ponechá uloženou hodnotu. Jejich výslovné odstranění má
samostatné ovládání; klíč šifrovaného API a OTA heslo nelze vymazat. Změna adresy
HA/bridge bez nového tokenu smaže příslušný token. Hesla a tokeny se v běžném
čtení konfigurace nezobrazují.

Export JSON standardně vynechá všechna tajemství. Volba exportu s přístupy přidá
Wi-Fi/AP hesla, API klíč a OTA heslo. HA a bridge token se **nikdy neexportují**;
na dalším zařízení se zadávají znovu. Import nejprve načte soubor do formuláře,
teprve uložení změní zařízení. Export není záloha celého HA ani firmware.

Obnovení výchozí konfigurace odstraní pouze nastavení této komponenty a
restartuje terminál s výchozími hodnotami firmwaru, včetně původní sítě/API/OTA
ze sestavení. Nemění konfiguraci serverů ani nevrací původní demo.

Při neúspěšném připojení se standardně po 60 sekundách objeví otevřená síť
**Soptik-Nastaveni**. Připoj se a otevři **http://192.168.4.1/**. Název, heslo,
prodlevu AP a port webu lze změnit; při obnově pak použij tyto hodnoty. Automatické
přesměrování přes captive portal není zapnuté. Krajní obnova přes USB je v README.

## Nastavení hlasových integrací

1. V Hlasové integraci ulož URL HA a jeho dlouhodobý token s oprávněním spravovat
   integrace/pipeline. Pro privátní CA lze vložit PEM. Token slouží správě,
   běžný hlasový provoz jej nepotřebuje. Stiskni **Připojit Home Assistant**.
2. Pro Soptík Voice ulož URL bridge, účelový token a jeho PEM certifikát.
3. Přidej nebo přenastav ESPHome, Wyoming STT/TTS či Soptík Voice. Šifrovací klíč
   a uložený bridge token doplní zařízení; není nutné je vracet do prohlížeče.
   Pro přenastavení Soptík Voice je potřeba serverová integrace verze 0.2.0+.
4. Vyber/vytvoř pipeline, jejího konverzačního agenta, STT, TTS, jazyky a hlas.
5. Přiřaď pipeline satelitu tohoto terminálu. Globální výchozí pipeline se nemění.

Prohlížeč komunikuje jen se zařízením. Zařízení se autentikuje do HA přes REST
a nativní WebSocket. Povolené jsou hlasové pipeline, poskytovatelé STT/TTS,
konverzační agenti, tři uvedené integrace a výběr pipeline tohoto satelitu.
TLS ověřuje certifikát i hostname; přesměrování REST se nenásleduje. Serverové
průvodce nevracejí výchozí tajné údaje do prohlížeče. Současně běží jeden požadavek,
UI je řadí do fronty. Odpovědi nad 16 KiB jsou odmítnuty kvůli paměti ESP32.

## Vývoj a ověření

```powershell
python -m pip install -r requirements-test.txt
npm ci
npm run test:web
python tools/test_web_config.py 192.168.0.144 --restart
```

Hardwarový test dočasně mění nastavení a v `finally` vrací původní hodnoty.
Testuje také skutečný jas/hlasitost přes šifrované API a přežití restartu.
Pro ověření proxy bez zásahu do produkčního HA spusť `python tests/mock_ha.py`
a poté `python tools/test_web_integration.py 192.168.0.144 --mock-url http://IP_PC:18821`.
Tento test odmítne přepsat již uložené produkční integrační tokeny.
Výstupy patří do ignorovaného `.local/`. Testovací HA používá pouze syntetické údaje.
