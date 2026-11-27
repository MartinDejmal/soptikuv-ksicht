# Serverová cesta

ESP32 → šifrované ESPHome API → Home Assistant → lokální Whisper →
`conversation.soptik_hlas` → TLS bridge → samostatný OpenClaw agent `ksicht` →
lokální Piper → reproduktor ESP32.

## Nasazení 27. 11. 2026

- HA Core 2026.10.3: `http://192.168.0.250:8123`.
  Interní URL je explicitně nastavená na tuto LAN adresu; původní automatická
  dockerová adresa nebyla z terminálu dosažitelná. Pro rollback této jednotlivé
  změny nastavit HA internal_url zpět na null; neobnovovat celou starou konfiguraci.
- Pipeline **Soptík**, ID `01m8d6v4a0a1k08dewr9474p6j`, čeština. Vybraná pouze
  pro `select.soptikuv_ksicht_assistant`; původní výchozí pipeline zůstala zachována.
- RUBIK: `/mnt/appdata/containers/soptik-voice/compose.yaml`; interní síť
  `ix-home-assistant_default`, bez publikovaných Wyoming portů.
- `rhasspy/wyoming-whisper:3.9.1`, model `small-int8`, 2 CPU, 2 vlákna,
  beam size 1. Docker logging `none`, bez ukládání přepisů do stdout logů.
- `rhasspy/wyoming-piper:2.5.4`, hlas `cs_CZ-jirka-medium`.
- HA integrace: `/mnt/appdata/containers/homeassistant/config/custom_components/soptik_voice`.
  Zdroj je v tomto repozitáři; konfigurace přes UI vyžaduje URL bridge, jeho
  samostatný token a PEM certifikát. Certifikát se ověřuje včetně jména/IP;
  přesměrování jsou zakázaná.
  Verze **0.2.0** přidává přenastavení existující integrace bez odstranění entity
  a pipeline; prázdný token při přenastavení ponechá uložený údaj. Průvodce je
  dostupný i z [webu terminálu](../docs/web-configuration.md).
- SOPTIK: bridge `https://192.168.0.245:18790`, user service
  `soptik-voice-bridge.service`, soubory `~/.openclaw/ksicht-bridge/`.
- OpenClaw 2026.11.3, stávající model `openai/gpt-6.1-terra`; Gateway zůstává
  na loopbacku `127.0.0.1:18789`.

## Oprávnění a historie

Agent `ksicht` je skutečný oddělený agent OpenClaw s vlastní hlasovou personou
Soptíka, workspace `~/.openclaw/ksicht-workspace` a navazujícím kontextem.
Nemá osobní paměť ani historii Telegramu. Nastavení je v
`agents.entries.ksicht`. Nyní má konečný allowlist pěti nástrojů pro veřejné
hledání, počasí a čtení všech přístupných Google kalendářů včetně detailů.
Shell, filesystem, pošta, delegace a zápisy zůstávají zakázané runtime politikou.
Hlas není ověření identity; čtení kalendářových detailů zde Marty výslovně schválil.
Ostatní agenti a jejich oprávnění se nemění.

[Implementace, ověření oprávnění a cílený rollback](../docs/limited-tools.md).

Bridge připouští pouze text a ID konverzace, má pevně určeného agenta,
HMAC jmenný prostor sezení, jeden souběžný požadavek, limity velikosti a timeout.
Při změně oprávnění agenta selže bezpečně. Token Gateway se neposílá do HA
ani ESP32. Bridge neukládá těla požadavků; dočasný textový soubor odstraní.
Přepis dostává stávající cloudový model OpenClaw. STT a TTS běží lokálně.

Firmware nezapisuje přepisy ani audio do logu. Whisper používá dočasný WAV
při dekódování. **HA ukládá TTS cache na disk; pro tuto cache ani oddělenou
hlasovou historii OpenClaw/Codex není v MVP nastaveno automatické časové mazání.**
Nelze proto tvrdit, že se žádný obsah neukládá. Žádná cizí historie ani existující
HA cache nebyla při instalaci mazána. Výstupní WAV se doručuje přes HTTP v LAN;
celá zvuková cesta není koncově šifrovaná.

## Údržba a návrat

Bridge: `systemctl --user status soptik-voice-bridge.service`; log obsahuje pouze
stav a dobu požadavku. Jeho soukromý `bridge.json` odkazuje na token, certifikát,
klíč, OpenClaw konfiguraci a workspace. Tyto soubory nejsou v Gitu.
Bridge se spouští příkazem `python3 bridge.py /cesta/bridge.json`.

Pro vypnutí vybrat satelitu původní pipeline, zastavit bridge user service
a nové Wyoming kontejnery. Integraci lze poté odebrat v HA. Z OpenClaw odstranit
pouze položku `agents.entries.ksicht`; neobnovovat celou starou konfiguraci přes
pozdější změny ostatních agentů. Soukromá záloha a plán změny jsou na SOPTIKu v
`~/ksicht-transfer/backups/` a `voice-agent-plan.json`.

Testy bridge: `python -m unittest discover -s server/tests -v`.
`tools/ha_probe.mjs` je diagnostika určená ke spuštění na SOPTIKu; čte jeho
existující HA přístup lokálně a omezuje dotazy na tuto pipeline. Výstup může
obsahovat přepisy, proto se při testech ukládá jen do soukromého adresáře.

[Provozní deník a serverové výsledky](http://192.168.0.245:6875/books/provozni-denik/page/2026-11-27-soptikuv-hlas-lokalni-wyoming).
