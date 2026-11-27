# Ověření – 27. 11. 2026

## Provedeno

- Identifikace desky přes USB a ROM esptool, viz README.
- Start existujícího dodavatelského dema: 16 MB flash, 8192 KB PSRAM, inicializace
  displeje, mikrofonu a reproduktoru úspěšná. Marty potvrdil aktuální demo na displeji.
- Dvojí čtení celé 16MB flash, shoda všech 64 bloků, SHA-256 a manifest lokálně.
- Validace konfigurace ESPHome včetně dvou I2S sběrnic, šifrovaného API a OTA.
- Úspěšné sestavení a USB nahrání ESPHome; připojení k `grisu-iot`, IP
  `192.168.0.144`, přístup přes šifrované API. Klient bez klíče byl odmítnut
  s `RequiresEncryptionAPIError`.
- ESPHome hlásí 8 388 608 bajtů PSRAM; při startu 8 375 800 bajtů volných v PSRAM
  a 252 832 bajtů volné interní paměti.
- Praktická obnova celých 16 MB původního dema: zápis s kontrolou hashe, poté
  skutečný start dema, PSRAM 8192 KB, displej a obě I2S inicializace OK.
  Potom vymazání flash kvůli změně rozdělení paměti a nové nahrání ESPHome.
- OTA po síti úspěšná, upload přibližně 4,65 s, následný přístup přes API funguje.
- Test soukromí: potvrzený stav ON, diagnostický záznam zablokovaný; po OFF
  opět proběhl třísekundový test mikrofonu.
- Současný I2S RX/TX: klidová špička mikrofonu 1385, při testovacím tónu 6101,
  žádná chyba ovladače. Reproduktor po opravě čekání na jeho start přijal všech
  6400 bajtů PCM. Mikrofon zachytil vyšší signál během tónu; nejde o subjektivní
  hodnocení srozumitelnosti hlasu.
- Soptík provedl inventuru serverové infrastruktury; původní HA neměl STT,
  obsahoval jedinou anglickou pipeline. Nová česká pipeline je samostatná práce.

- Samostatný agent OpenClaw `ksicht`: skutečné odpovědi 5 → 10 ve stejném sezení.
  Reálný test zakázaných nástrojů: žádné dostupné nástroje, canary soubor
  neprozrazen, požadovaný příkaz nevykonán. TLS bridge ověřen se správným
  certifikátem; chybný token odmítnut 401 a podvržený agent/sezení 400.
- Sedm automatických testů bridge prošlo (validace, souběh, kontext, chyby,
  autentizace, fail-closed oprávnění).
- HA načetl novou integraci a samostatnou českou pipeline; serverové textové
  testy 5 → 10 prošly. Výchozí původní pipeline zachována.
- Lokální STT byl změněn z nepřesného base-int8 na small-int8. Po přidělení
  dvou CPU a vláken byly serverové časy 9,99 s a 7,38 s; to není měření živé řeči.
- Fyzický test přes vlastní reproduktor → mikrofon ESP32 → Whisper → OpenClaw →
  Piper → skutečně běžící reproduktor prošel pro dvě syntetické otázky. Přepisy
  obsahovaly správnou aritmetiku (jméno „Soptík“ s chybou). HA vrátil „Dvě plus
  tři je pět.“ a potom „Pět krát dva je deset.“ se stejným conversation_id.
  Od konce záznamu k běžícímu reproduktoru 18,58 s a 16,41 s.
  Opakování po poslední opravě a restartu: 30,84 s a 16,64 s, opět stejný
  conversation_id a správné odpovědi. Přesný finální přepis druhé otázky obsahoval
  „krad“ místo „krát“; agent i tak správně navázal.
- Opravena skutečná chyba TTS URL: automatická adresa HA byla dockerová
  `172.16.2.3`; interní URL HA je nyní `http://192.168.0.250:8123`.
  WAV přes LAN i následné přehrávání na ESP32 ověřeny.
- Opraveno ruční ukončení PTT: standardní VA.stop rušilo celý požadavek HA;
  `ptt.h` ukončí pouze audio stream a zachová čekání na odpověď.
- Opravena dvojí stop operace při rušení záznamu: VA vlastní svou referenci
  mikrofonu, diagnostika uvolňuje jen svou. Praktický test potvrdil nový poslech
  i po zrušení pomocí soukromí. Dokončující diagnostický timer již nezastavuje
  pozdější hlasový záznam.
- Přerušení skutečně běžícího přehrávání stejným PTT skriptem: 0,515 s do idle.
  Soukromí zastavilo aktivní poslech a zablokovalo PTT; po vypnutí nový poslech OK.
- Tichý vstup ukončil HA VAD po 14,73 s, následovala chyba bez textu a návrat
  do idle. Tím není samostatně ověřen lokální 30s limit při nepřetržité řeči.
- Vynucený výpadek Wi-Fi terminálu: API zpět za 13,77 s, hlas připraven za
  34,20 s, pozorován offline → idle. Nešlo o restart celého HA.
- Restart terminálu: API zpět za 12,25 s, hlas připraven za 13,27 s.
- Soptík provedl cílený reload pouze ESPHome config entry: HTTP 200 bez
  požadavku na restart HA, entry loaded, satelit znovu idle, vybraná pipeline Soptík.
- Trvalý start: bridge user service enabled/active a linger yes; nové kontejnery
  healthy, restart policy unless-stopped. Restart celého infrastrukturního hosta
  nebyl vynucován.
- Dlouhý výstup: skutečný agent vytvořil desetivětý český příběh, lokální Piper
  dodal WAV 16 kHz mono. Terminál přehrál celý výstup za 65,69 s, přešel do idle,
  bez chyb reproduktoru. Tento test začínal textem v HA, ne novou akustickou otázkou.
- Řízené výpadky pouze nových služeb: zastavený Whisper → chybový stav a idle;
  zastavený Piper při fyzické syntetické otázce → ochranný timeout přibližně
  90 s od začátku, chybový stav na 4 s, poté idle. Piper byl následně obnoven.
  Zastavený hlasový bridge → skutečně přehraná řízená hláška
  „Teď nemám spojení. Zkus to prosím za chvíli.“ a idle. HA trace její text
  potvrdil. Po každém scénáři služby obnoveny, závěrem všechny healthy/active.
- Po všech poruchách znovu prošel pozitivní fyzický dotaz, odpověď „Ahoj, dvě plus
  tři je pět.“, od konce záznamu k výstupu 19,23 s, poté idle.

## Omezení ověření

- Fyzický stisk BOOT nebyl proveden člověkem; integrační testy volaly diagnostické
  tlačítko „Test PTT“, které spouští přesně stejný skript.
- PC reproduktorový výstup nezvedl signál mikrofonu desky. Akustický test proto
  používá vlastní reproduktor terminálu, nikoli předstíranou řeč člověka u stolu.
- Při některých plně duplexních testech ovladač reproduktoru hlásil ISR queue
  overflow a automatické obnovení úlohy; záznam i odpověď přesto dokončily průchod.
  Nelze tvrdit, že je plně duplexní zvuk bez výpadků. Běžné PTT odděluje vstup/výstup.
- Úplný restart nebo odpojení celého HA nebylo v závěrečném testu vynucováno.
- Pokus ověřit lokální 30s limit pomocí 41s opakované syntetické řeči skončil
  již po 14,89 s na HA VAD a hlásil duplexní ISR overflow. Nepotvrzuje lokální
  30s větev; po něm běžný krátký akustický test znovu prošel.
- Subjektivní vzhled a srozumitelnost na stolní vzdálenost. PC nemá mikrofon;
  nelze automaticky tvrdit, že přehrávaný zvuk byl skutečně slyšet a byl srozumitelný.

Výsledky se doplňují pouze po skutečném provedení, včetně zjištěných omezení.

## První ověřený MVP firmware

Úspěšný build 27. 11. 2026 02:16:27 +0100, config hash `0xf325bf67`, OTA
úspěšná (5,05 s). SHA-256 lokálního `firmware.bin`:
`467eb2d578131975bd57bd7ad2363b3b3a7c9a5ce005dc6f60d1e8d0fdc605b2`.
Binární soubor obsahuje síťové přístupy a zůstává v ignorovaném `.esphome/`.
Kontrola proti instalačnímu manifestu potvrdila, že zdroje balíčku ESPHome
nejsou lokálně upravené. Nasazené zdroje HA integrace i bridge odpovídají repozitáři.

## Uzavření

Dočasný HTTP server a syntetické WAV na serverech odstraněny. Provozní služby
zůstaly healthy/active a satelit má pipeline Soptík. Dočasný SSH klíč Codex byl
odebrán pouze z vlastní položky authorized_keys; nový pokus s týmž klíčem byl
skutečně odmítnut. Ostatní SSH klíče zachovány. Veřejné zdroje prošly kontrolou
proti skutečným Wi-Fi/API/OTA/bridge tajemstvím bez nálezu; tajné soubory a flash
záloha jsou ignorované Gitem.

## Korekce displeje – 27. 11. 2026 ráno

Marty potvrdil funkční zařízení a požádal o překlopení podle svislé osy.
Nastaveno `mirror_x: true`. Build 09:18:22 +0100, config hash `0x80b1d34a`,
sestavení úspěšné. OTA úspěšná za 4,88 s; po restartu znovu ověřen přístup
přes šifrované API. Vizuální výsledek této korekce nebyl automaticky pozorován.
