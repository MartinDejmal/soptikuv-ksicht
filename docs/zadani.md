# Soptíkův ksicht — analýza a zadání vývoje

> Původní zadání z BookStacku, revize **#2** ze **24. 11. 2026 21:25:32 UTC**
> (interní ID revize 384), podle které začal vývoj. Obsah a odkazy jsou převedeny
> do Markdownu; pozdější provozní dodatky nejsou součástí této kopie.
> [Původní revize](http://192.168.0.245:6875/books/backlog-infrastruktury/page/soptikuv-ksicht-hlasovy-esp32-terminal-analyza-a-zadani/revisions/384)
> · [Aktuální stránka v BookStacku](http://192.168.0.245:6875/books/backlog-infrastruktury/page/soptikuv-ksicht-hlasovy-esp32-terminal-analyza-a-zadani).
> Historické formulace „dosud neověřeno“ popisují stav při vzniku zadání;
> výsledky implementace jsou v [ověření](verification.md) a [návodu](../README.md).

Datum: 24. 11. 2026; autor: Soptík. Stav: návrh, bez implementace a bez fyzického ověření. Rozsah: stolní hlasový terminál pro Martyho. Ověření: produktová dokumentace a průzkum dostupných projektů; nikoli test konkrétní desky ani integrace. Rollback: dokument lze upravit či archivovat; infrastruktura se nemění.

## Cíl a uživatelská zkušenost

Malý stolní digitální dráček Soptík s animovaným kukučem, který odpovídá hlasem česky. Stisk BOOT zahájí nebo ukončí promluvu, zařízení zřetelně ukáže, kdy poslouchá, přemýšlí a mluví. Interakce míří na skutečného Soptíka v OpenClaw, nikoliv izolovaného chatbota. Po výpadku sítě se usměje smutně, zobrazí problém a automaticky se připojí zpět. Tlačítko umožní přerušit přehrávání. Proaktivní hlášení a wake word až později.

## Hardware — dle prodejce, dosud neověřeno na Martyho kusu

ESP32-S3 N16R8 (16 MB flash, 8 MB octal PSRAM), 2,4 GHz Wi-Fi, USB-C 5 V, kulatý nedotykový 240×240 GC9A01, I2S mikrofon typu INMP441 a zesilovač typu MAX98357 s reproduktorem, BOOT a RESET, bez baterie. GPIO: displej SCLK 14, MOSI 17, CS 13, DC 10, RESET 18, podsvit 3 aktivní high; mikrofon WS 4, SCK 5, DATA 6; reproduktor BCLK 15, LRCK 16, DATA 7; BOOT 0. Prodejce uvádí reverzně ověřené zapojení, ne originální schéma. Před flashováním vyzkoušet dodané demo, zaznamenat verzi a postup obnovy; nevyvozovat, že existuje dostupný obraz originálního firmware.

## Preflight existujících řešení a doporučení

1. Primární kandidát ESPHome voice assistant + Home Assistant Assist + OpenClaw conversation bridge: ESPHome řeší zvukové zařízení, HA pipeline propojí STT → konverzačního agenta → TTS. Community kandidáti [OpenClaw Voice Assistant](https://github.com/darrenjrobinson/openclaw-voice-assistant) a [openclaw-homeassistant](https://github.com/ddrayne/openclaw-homeassistant). Jejich kompatibilita, údržba, bezpečnost a skutečná dostupnost potřebných událostí a kontextu nejsou ověřeny. Nutný spike na konkrétních verzích. Grafiku obličeje a mapování stavů bude potřeba doplnit.
2. [Demo dodavatele](https://github.com/Pajenicko/xiaozhi-esp32s3-128-demo): konkrétní pinout a ověřovací firmware, Arduino/PlatformIO; základ pro diagnostiku nebo vlastní firmware, ne hotové napojení na OpenClaw.
3. XiaoZhi firmware či vlastní ESP-IDF/Arduino klient + úzký hlasový bridge: více kontroly nad animací a protokolem, ale vyšší vývojová a bezpečnostní režie. Kompatibilitu konkrétní desky a OpenClaw nutno ověřit; nevyžadovat cizí cloud. Volit pouze pokud ESPHome cesta selže v audio/UI či napojení.

Doporučení: nejprve ověřit ESPHome/HA cestu v minimálním end-to-end spike; neopírat finální návrh o předpoklad, že integrace přenáší identitu, paměť nebo události korektně. Neinstalovat nic do produkce bez posouzení.

## Architektura a bezpečnost

Deska: tlačítko, animace a audio; server: STT, OpenClaw, TTS. Referenční tok: ESPHome → HA Assist/STT → ověřený bridge → správně směrovaný agent/session OpenClaw → TTS → ESPHome. Který konkrétní STT/TTS a jeho umístění se rozhodne podle skutečně dostupné infrastruktury a kvality češtiny; lokální STT/TTS neznamená nutně lokální LLM. Pokud bridge neumí zaručit kontinuitu, explicitně navrhnout mapování session, historii, timeout a souběh. Zjistit zda má asistent identickou paměť, nástroje a pravidla, nikoli to předpokládat.

Fyzický hlasový terminál nerozpoznává automaticky Martyho: kdokoliv v doslechu může zadávat příkazy a slyšet odpovědi. Výchozí provoz v soukromí, push-to-talk, indikace nahrávání, zákaz citlivých údajů a externích/destruktivních akcí bez zvláštního ověření přes důvěryhodný kanál. Vymezit oprávnění, minimální token bridge, neukládat Gateway admin token do ESP, neotevírat Gateway do internetu. Autentizace a šifrování spojů podle reálných schopností použitých komponent; aktualizace a recovery dokumentovat. Doba uchování audia/přepisů a cloudové zpracování musí být výslovně určeny, nevypisovat citlivé přepisy do logů.

## Uživatelské rozhraní

Stavy: start/připojování, idle s mrknutím, poslech s jasným indikátorem mikrofonu, zpracování, mluvení s animací pusy, chyba/offline, ztlumení. Kulaté bezpečné pole displeje, čitelné jednoduché tvary, nastavitelný jas a noční režim. Návrh vzhledu: přátelský dráček s očima a drobnými rohy, podrobnosti grafiky k odsouhlasení. Animace mluvení může být časová, synchronizace s řečí není pro MVP nutná. Bez dotykového ovládání.

## Postup a akceptační testy

0. Převzít desku, otestovat displej/mikrofon/reproduktor/BOOT v demu, nafotit revizi, ověřit PSRAM a možnosti návratu firmware.
1. Spike ESPHome: sestavit firmware pro přesný pinout, ověřit současné I2S vstup/výstup, podsvit, paměť a fyzické tlačítko. Změřit kvalitu řeči při běžné vzdálenosti a ověřit ukončení záznamu. Při neúspěchu zaznamenat příčinu a vyhodnotit variantu 3.
2. Zprovoznit testovací pipeline a bridge: český dotaz → česká hlasová odpověď; zkontrolovat cílového agenta, session, návaznou otázku, hranice oprávnění a soukromí. Změřit čas po skončení promluvy do začátku řeči, ne slibovat hodnotu před měřením.
3. Dodat obličej a stavový automat; ověřit přerušení, offline stav, obnovení po restartu a ztrátě Wi-Fi, srozumitelnost na stolní vzdálenost. Testovat i dlouhou odpověď, souběžný požadavek, timeout a selhání STT/TTS.
4. Před nasazením zdokumentovat verze, konfiguraci bez tajemství, flash/OTA a obnovení přes USB; otestovat návrat na předchozí známý funkční firmware. Nasazení do stávající HA/Gateway řešit po inventuře a odsouhlasení významných změn.

MVP je hotové, když opakovaně funguje stisk → zřetelný poslech → česká odpověď skutečného Soptíka → návazný dotaz se správným kontextem; stavy souhlasí s realitou, tlačítko přeruší přehrávání, při výpadku se zobrazí chyba a po návratu se zařízení zotaví. Protokolovat výsledky i latenci, ne deklarovat nezměřené cíle.

## Otevřená rozhodnutí

Umístění a vzdálenost od uživatele, vzhled dráčka, volba hlasu, míra sdílení kontextu s Telegramem, režim soukromí pro ostatní členy domácnosti, lokální/cloud STT/TTS, možnosti hardwarového umlčení a vhodnost wake word. Otevřený mikrofon a identifikace hlasem nejsou součástí MVP.

## Zdroje

- [Produkt a pinout](https://pajenicko.cz/vyvojova-deska-esp32-s3-n16r8-kulaty-ips-displej-1.28-mikrofon-a-reproduktor)
- [Repozitář dodavatele](https://github.com/Pajenicko/xiaozhi-esp32s3-128-demo)
- [ESPHome voice assistant](https://esphome.io/components/voice_assistant/)
- [Home Assistant Assist](https://www.home-assistant.io/voice_control/)

## Doplnění podle Igorovy hardwarové dokumentace — 24. 11. 2026

Zdroj: [HARDWARE.md](https://github.com/Pajenicko/xiaozhi-esp32s3-128-demo/blob/main/docs/HARDWARE.md), [README](https://github.com/Pajenicko/xiaozhi-esp32s3-128-demo) a [platformio.ini](https://github.com/Pajenicko/xiaozhi-esp32s3-128-demo/blob/main/platformio.ini). Igor dokumentuje měření na vlastním kusu; Martyho kus dosud nebyl testován.

- Nezaměnit s podobným Spotpear ESP32-S3-1.28-BOX: má jiné GPIO, ES8311 a dotyk; jeho hotový firmware není pro tuto desku správný.
- Displej: SPI mode 0, bez MISO, BGR, zapnutá inverze, bez zrcadlení a offsetu; u testovaného kusu funguje 80 MHz. Nastavení přenést a ověřit v zvoleném ovladači, nikoliv slepě kopírovat API jiné knihovny. Demo vykresluje plný 240×240 16bit sprite do PSRAM.
- Audio: dva nezávislé simplex I2S porty, mikrofon 24bit data v 32bit levém slotu, vyzkoušeno 16 a 22,05 kHz; reproduktor 16bit mono, hlasitost softwarově. Současné použití a konverzi formátu otestovat v konkrétní verzi ESPHome.
- GPIO 19/20 patří nativnímu USB, 26–32 flash a 33–37 octal PSRAM; nepoužívat pro jiné periferie. GPIO3 je strapping pin. BOOT je aktivní v nule. GPIO48 není spolehlivě potvrzená LED: reference uvádí, že žádná nebyla pozorována, ačkoliv demo ji zkouší ovládat.
- Obnova: při problému držet BOOT, stisknout RESET, pak BOOT uvolnit. Dokumentace uvádí selhávání čtení celé 16MB flash najednou přes nativní USB a úspěch po 256KB blocích s opakováním; zálohu před flashováním ověřit a neslibovat obnovu původního firmwaru bez funkčního dumpu. Dodávané demo lze znovu sestavit v PlatformIO; upstream hotový image nemá přesně odpovídající pinout.
- Test dodaného dema: INFO prověří paměť, AUDIO při podržení přehraje melodii a třísekundový záznam, GFX animaci a BACKLIGHT jas. Před jakýmkoliv přepisem změřit původní chování a zapsat výsledky.
