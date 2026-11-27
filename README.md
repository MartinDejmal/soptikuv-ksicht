# Soptíkův ksicht

Voice interface for OpenClaw assistant "Soptík"

ESPHome firmware pro kulatý hlasový terminál ESP32-S3 N16R8. Projekt vzniká podle
[zadání v BookStacku](http://192.168.0.245:6875/books/backlog-infrastruktury/page/soptikuv-ksicht-hlasovy-esp32-terminal-analyza-a-zadani),
revize 2. Žádné přístupy ani zálohy flash nepatří do Gitu.

[Původní zadání v Markdownu](docs/zadani.md) · [Výsledky ověření](docs/verification.md)

## Webová konfigurace

Na zařízení běží české webové rozhraní: **[http://192.168.0.144/](http://192.168.0.144/)**.
Nastavuje displej, zvuk, PTT, síť, přístupové údaje a hlasové integrace; nabízí
diagnostiku, restart a import/export konfigurace. Web nemá autentikaci, dle zadání.
Funguje bez CDN a ukládá nastavení do NVS v zařízení. Podrobnosti v
[návodu k webové konfiguraci](docs/web-configuration.md).

## Ovládání

- Krátký stisk BOOT: začít nahrávání; další stisk ukončí promluvu.
- HA může konec promluvy rozpoznat také automaticky po odmlce.
- Při čekání nebo přehrávání krátký stisk požadavek přeruší.
- Podržení BOOT alespoň 1 s: zapnout/vypnout soukromí (softwarové umlčení).
- Mikrofon se otevírá jen explicitním PTT. Automatické pokračování asistenta
  bez nového PTT je umlčeno a zastaveno. Wake word se nepoužívá.
- Červený indikátor znamená poslech. Oranžová znamená čekání, modrá přehrávání.
- Bez HA hlasového klienta se zobrazuje „Bez spojení“. Zařízení se snaží připojit
  znovu; kvůli nedostupnému HA ani Wi-Fi se pravidelně nerestartuje.
- V HA jsou jas, noční jas, soukromí, hlasitost, restart a diagnostická tlačítka.
  „Test PTT“ dovoluje stejný postup spustit z důvěryhodného šifrovaného klienta.
  Test mikrofonu zaznamená pouze špičkovou úroveň, audio neukládá.

## Vývoj a sestavení

Ověřovaná verze je ESPHome **2026.6.5**, ESP-IDF **5.5.4**, Python **3.11**. Přesné závislosti
jsou v `requirements.txt`. Zvolená verze odpovídá dostupnému balíčku při sestavení;
novější dokumentace nemusí přesně odpovídat jejímu C++ API.

```powershell
python -m venv .venv
.venv/Scripts/python.exe -m pip install -r requirements.txt
Copy-Item secrets.example.yaml secrets.yaml
# Doplnit síť; API klíč = base64 náhodných 32 bajtů, OTA heslo náhodné.
.venv/Scripts/python.exe -m esphome config soptik.yaml
.venv/Scripts/python.exe -m esphome compile soptik.yaml
```

Firmware používá dvě nezávislá I2S rozhraní. Mikrofon čte levý 32bit slot při
16 kHz, hlasový zdroj jej převádí na PCM16 se zesílením 4. Přehrávač žádá WAV,
16 kHz mono. Displej má BGR, inverzi a zrcadlení podle svislé osy (`mirror_x`);
SPI prozatím 40 MHz.
Výchozí hlasitost přehrávače je 75 %, výstupní maximum je omezeno na 90 %.
Ovladač používá logaritmickou regulaci; procenta nejsou lineární zesílení vzorků.

## Záloha a USB obnova

Pracovní deska: COM3, MAC `98:3d:ae:61:a7:b4`. ROM hlásí ESP32-S3 rev. v0.2,
Winbond `ef:4018`, 16 MB flash a 8 MB embedded PSRAM. Původní demo potvrzuje
8192 KB PSRAM, GC9A01 ready, mic OK a speaker OK. To jsou výsledky inicializace,
nikoli důkaz srozumitelné řeči nebo subjektivně správných barev.

Záloha je lokálně v `backups/2026-11-27-COM3/`. Celých 16 MB bylo přečteno
dvakrát v 256KB blocích a porovnáno. SHA-256 spojeného obrazu:

`059ac3b12f3fc2490ed55e4ad331dd82e5a6f2749aa476dba8bfe2fd298118c4`

esptool 5.3.0 zde při čtení opakovaně ztrácel spojení, i s menšími bloky.
Pro zálohu byl úspěšný esptool **4.11.0** při 921600 baud:

```powershell
python -m venv .esptool4
.esptool4/Scripts/python.exe -m pip install -r tools/requirements-backup.txt
.esptool4/Scripts/python.exe tools/backup_flash.py --port COM3 --output backups/new-backup
```

Před obnovou zkontrolovat SHA-256 souboru proti manifestu. Příkaz pro návrat
na původní demo (přepíše současný firmware a konfiguraci desky):

```powershell
.esptool4/Scripts/python.exe -m esptool --chip esp32s3 --port COM3 --baud 921600 write_flash 0 backups/2026-11-27-COM3/original-flash-16MB.bin
```

Při nefunkčním bootu držet BOOT, stisknout RESET a BOOT uvolnit. Obnova se
nepovažuje za prakticky ověřenou pouze existencí dumpu; skutečný test návratu
se zapisuje do `docs/verification.md`.

## Diagnostika

```powershell
.venv/Scripts/python.exe tools/device.py soptikuv-ksicht.local info
.venv/Scripts/python.exe tools/device.py soptikuv-ksicht.local speaker
.venv/Scripts/python.exe tools/device.py soptikuv-ksicht.local microphone
.venv/Scripts/python.exe tools/device.py soptikuv-ksicht.local ptt
```

Klient čte API klíč pouze z lokálního `secrets.yaml`; po jeho změně ve webu je nutné
aktualizovat i tento soubor. Běžný hlasový provoz používá šifrované ESPHome API.
Pro správu integrací lze do zařízení uložit HA token a účelový token bridge;
web je zpět nevydává. OpenClaw Gateway token zůstává na serveru.
Přepisy a obsah řeči se do firmware logů nevypisují.

## Provoz

Terminál je na `grisu-iot`, aktuálně `192.168.0.144`. V HA používá českou pipeline
**Soptík**: lokální Whisper a Piper, skutečný OpenClaw agent `ksicht` se stejným
cloudovým modelem jako hlavní Soptík. Hlas má vlastní navazující kontext, bez
historie Telegramu a osobní paměti. V této verzi nemá nástroje pro provádění akcí.
Podrobnosti nasazení, retence a návratu jsou v [server/README.md](server/README.md).

Při fyzickém testu syntetické otázky prošly reproduktorem a mikrofonem terminálu,
rozpoznáním, agentem a hlasovým výstupem. Odpovědi byly „pět“ a v návazném dotazu
„deset“; prodleva od konce promluvy k běžícímu reproduktoru byla v opakovaných
testech přibližně 16–31 s.
Nejde o poslechové hodnocení člověkem na stolní vzdálenost.

**Ukládání obsahu:** firmware audio neukládá; HA má diskovou TTS cache a oddělená
hlasová historie OpenClaw/Codex přetrvává. MVP nemá automatické časové mazání.

## Reference

- [Ověřený pinout dodavatele](https://github.com/Pajenicko/xiaozhi-esp32s3-128-demo/blob/main/docs/HARDWARE.md), commit `3446ce27827b23ccc4a9226c4eb7c1dc510f0fef`.
- [ESPHome Voice Assistant](https://esphome.io/components/voice_assistant/).
- [OpenClaw HTTP API](https://docs.openclaw.ai/gateway/openai-http-api).

Pinout nezaměňovat s dotykovou deskou Spotpear ESP32-S3-1.28-BOX s ES8311.
