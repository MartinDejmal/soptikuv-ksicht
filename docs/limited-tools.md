# Omezené nástroje hlasového Soptíka

Nasazení 27. 11. 2026. ESP32, TLS/autentizace bridge, HMAC jmenný prostor
`agent:ksicht:voice:…`, konverzační kontext a HA pipeline zůstávají zachované.
Mění se pouze serverová schopnost hlasového agenta číst následující zdroje.

| Nástroj | Rozsah |
| --- | --- |
| `ksicht_web_search` | Veřejné internetové hledání přes existující Codex Hosted Search |
| `ksicht_weather` | Open-Meteo: aktuální počasí a předpověď 1–16 dní; výchozí Praha-Zličín, zadat lze jiné město |
| `ksicht_calendar_list` | Úplný Google CalendarList, všechny stránky a skryté kalendáře |
| `ksicht_calendar_events` | Události napříč aktuálně přístupnými kalendáři; časový rozsah, hledání, stránkování |
| `ksicht_calendar_event` | Detail konkrétní události včetně popisu, místa a účastníků |

Marty výslovně povolil čtení kalendářových detailů i s možností poslechu další
osobou v místnosti. Žádná vytvářecí, změnová ani mazací operace není implementovaná.
Google může některý kalendář zpřístupnit pouze jako free/busy; nedostupný detail se
ohlásí jako chyba, oprávnění se neobchází.

## Vynucení oprávnění

`agents.entries.ksicht.tools` má přesně `profile: "full"`, `allow` výše uvedených
pěti jmen a `deny: []`. `full` je výchozí inventář před filtrací: konečný agentův
allowlist se v OpenClaw **protíná** s ostatními vrstvami. Profil `minimal` by část
pluginových funkcí odfiltroval. Nepoužíváme přídavné granty `alsoAllow`, skupiny,
wildcard ani agentovy provider overrides. Ostatní agenti si ponechávají své politiky.

Ochrana má několik vrstev:

1. **OpenClaw 2026.11.3** filtruje skutečný inventář nástrojů před modelem/voláním.
   Explicitní konečný allowlist aktivuje Codex restricted tool surface, vypne
   nativní shell, code mode, delegaci, aplikace a MCP a předá prázdný seznam
   execution environments. MCP stav se před turnem skutečně ověřuje.
2. **Plugin** registruje pouze těchto pět funkcí, pouze pro `ksicht`, správný
   workspace a hlasovou session. Používá živé `assertInvocationCurrent`, znovu
   ověřuje politiku a má dodatečný `before_tool_call` zákaz jiných jmen.
3. **Broker** nabízí čtyři pevné operace počasí/kalendáře. Nemá obecný shell,
   URL, HTTP metodu, e-mail ani možnost zavolat jiného agenta. Neznámé argumenty,
   operace a zapisovací metody odmítá ještě před poskytovatelem dat.
4. **Bridge** před turnem kontroluje přesnou politiku, workspace, výchozí konfiguraci
   Codex pluginu, poskytovatele hledání, verzi OpenClaw a SHA-256 pluginu. Po turnu
   požaduje skutečný `systemPromptReport` s přesně pěti úplnými schématy a správnou
   identitou session/workspace. Chybějící, rozšířený či částečný katalog je chyba.
   Tato následná kontrola není náhradou prevence v prvních třech vrstvách.

V kvalifikované výchozí instalaci se kontroluje také nepřítomnost nového
`agents/ksicht/agent/codex-home/config.toml`. Neočekávaná lokální konfigurace
nativního runtime vyžaduje nové ověření; hlasový turn se do té doby nespustí.

Plugin má `catalogMode: "direct-only"` a manifestový kontrakt všech pěti nástrojů.
Odstraňuje to závislost na deferred tool discovery, která u dřívějšího pluginu
neposkytovala nástroj modelu. Skutečné použití dokládá audit i pro kalendářový detail.

### Důležitý detail nativního dispatcheru

Codex 0.164.0 může samotná volání zabalit do izolovaného V8 `functions.exec`.
To nemá Node, filesystem ani síť. Jeho obecný popis přesto inzeruje `apply_patch`
a MCP resource helpery, které nejsou v reportu dynamických nástrojů OpenClaw.
Proto samotný report pěti funkcí není dostatečný důkaz celé hranice.

Samostatný canary test vynutí pokus o nativní patch i za dočasného promptového
povolení. Runtime jej musí odmítnout hlášením **No usable execution environment**
a kontrolní soubor se nesmí změnit. Stejný test kontroluje nepřítomnost shellu,
čtení souborů, delegace, Node importu a ambientního `fetch`; MCP resource helpery
nesmějí nabídnout data. Trvalé vypnutí celého code-mode hostu není řešení:
vyřadilo by také pět povolených funkcí. Používá se původní konfigurace runtime
a jeho vynucená absence execution environments/MCP.

## Google přístup a skutečné read-only rozhraní

Preferovaný credential je samostatný OAuth grant `calendar.readonly`, případně
kombinace `calendar.calendarlist.readonly` + `calendar.events.readonly`.
`GoogleToken` ověřuje **skutečné scopes u Google tokeninfo**, nikoliv údaj dopsaný
do souboru. Při výchozím `allow_broad_google_scope: false` širší grant odmítne.

Při tomto nasazení takový samostatný grant nebyl k dispozici. Nový vyžaduje
interaktivní Google souhlas, ideálně s odděleným OAuth klientem. Byla proto použita
zadaná alternativa: existující širší gog grant exportovaný Soptíkem do odděleného
brokeru. Původní autorizace gog se nemění ani neodvolává.

- Broker běží jako systémový uživatel **ksicht-tools**, nikoli `soptik`.
- Google credential je `/var/lib/ksicht-tools/google.json`, adresář `0700`, soubor
  `0600`. Uživatel `soptik` jej přímo číst nemůže. Operátor se sudo samozřejmě
  zůstává správcem hostu; toto není ochrana před správcem/kompromitovaným OS.
- Hlasový model credential ani API pro jeho získání nedostává. Plugin má jen
  jiný, úzce omezený token k lokálnímu brokeru.
- Zapisovací Google Calendar endpointy ani klientské metody neexistují. Jediné
  kalendářové požadavky jsou GET CalendarList, GET events.list a GET events.get.
  OAuth refresh POST jde výhradně na pevný Google token endpoint.
- `allow_broad_google_scope: true` je v produkčním souboru výslovná volba této
  izolované alternativy. Na straně Google zůstává grant široký; omezení vynucuje
  programové rozhraní a oddělení účtů, nikoliv samotný OAuth scope.
- Dočasný export v přenosovém adresáři byl odstraněn. Do Gitu credential nepatří.

Každé kalendářové volání znovu prochází celý CalendarList s `showHidden=true`.
Neexistuje statický seznam IDs ani filtr pouze vybraných kalendářů. Nový kalendář
z účtového seznamu se zahrne automaticky, i při pokračování stránkovaného dotazu.
Kalendáře mimo účtový CalendarList, jejichž ID Google nijak nevrací, nelze obecně
vyjmenovat. Stránkování událostí má neprůhledný, časově omezený cursor v paměti
brokeru; změna dotazu nebo podvržený cursor je odmítnuta. Chyby jednotlivých
kalendářů a neúplné výsledky jsou výslovně uvedené.

## Web, počasí a nedůvěryhodný obsah

Hledání používá stávající `api.runtime.webSearch.search`, provider `codex`.
Jeho bounded search worker má vlastní dočasný home/cwd, nepřebírá privilegované
nástroje agenta `main` a musí doložit skutečné hosted web search volání.
Výsledek bez této evidence je chyba. Model nesestavuje příkaz ani URL HTTP klienta.
Přímé URL, interní adresy, metadata endpoint a alternativní IP zápisy v dotazu
odmítá validátor dříve, než se zavolá poskytovatel hledání. Lokální stahování
vyhledaných stránek se neposkytuje.

Počasí a Google používají pevné HTTPS originy. Transport kontroluje všechny DNS
odpovědi, odmítá neveřejné/multicast/tunelové adresy, připojí se na ověřený sockaddr
bez druhého DNS překladu, ověřuje certifikát/hostname a nenásleduje redirecty ani
proxy proměnné. ID události má omezenou syntaxi, kalendář musí být právě přístupný.

Výsledky webu a texty událostí jsou označené jako nedůvěryhodné. Persona přidává
pravidla pro jejich interpretaci; přístupová práva na ní nezávisí. Hlas si zachovává
Soptíkovu českou osobnost a vlastní kontext, bez historie Telegramu.

## Nasazené soubory a zásahy

| Místo | Účel |
| --- | --- |
| `/opt/ksicht-tools/server/limited_tools/` | Broker a klienti poskytovatelů, kód vlastněný root |
| `/opt/ksicht-tools/server/openclaw-plugin/` | Plugin bez dalších npm závislostí |
| `/etc/ksicht-tools/broker.json` | Konfigurace; root:ksicht-tools `0640` |
| `/var/lib/ksicht-tools/` | Credential a broker token; `0700` |
| `/etc/systemd/system/ksicht-tools.service` | Samostatná omezená služba |
| `~/.openclaw/ksicht-bridge/` | Původní TLS bridge, doplněný policy balíček, úzký klientský token a audit |
| `~/.openclaw/ksicht-workspace/AGENTS.md` | Zachovaná persona s popisem povolených čtecích funkcí |

Změna OpenClaw se omezuje na `agents.entries.ksicht.tools`, přidání nového pluginu
a jeho load path/allow záznam. Model, defaults, bindingy a ostatní agenti zůstávají
beze změny. Aktualizovaný bridge používá původní certifikát, token a port 18790.
Nový broker poslouchá jen na `127.0.0.1:18791`. Firmware ani HA konfigurace se nemění.

Pro další instalaci připrav credential mimo repo, zkopíruj veřejné serverové soubory
do uvedených cest, vytvoř systémového uživatele a bezpečné adresáře, nastav dva
soubory se stejným **brokerovým** tokenem (broker a plugin), nainstaluj službu
`server/ksicht-tools.service`. Vzor konfigurace je `server/broker.example.json`.
Rozhraní neinstaluje ani nespouští gog za model; gog sloužil pouze operátorovi při
jednorázovém exportu existující autorizace.

`server/tools/limited_tools_config.py prepare DIR --config OPENCLAW_JSON --bridge
BRIDGE_JSON --plugin PLUGIN_DIR --runtime-package OPENCLAW_PACKAGE_JSON` vytvoří
soukromé zálohy a kandidáta. Kandidáta nejprve ověř `openclaw config validate`
s `OPENCLAW_CONFIG_PATH`. `apply DIR` provede CAS kontrolu původních hashů;
při souběžné změně odmítne zápis. Po instalaci bridge/persony použij `seal DIR`.
Tím se zaznamenají hashe pro bezpečný návrat zdrojů.

Po restartu Gateway vyčkej její skutečné připravenosti (`openclaw gateway health`
nebo log `ready`), teprve potom otevírej hlasový provoz. Na tomto hostu studený
start trval přibližně minutu; samotné `systemctl is-active` není důkaz připravenosti.

## Ověření a audit

Sanitizovaný [strojový protokol](limited-tools-verification.json) obsahuje
konkrétní proběhlé scénáře, skutečné tool/provider audity a canary výsledek.
Žádná odpověď modelu sama o sobě není úspěšným tool testem.

```sh
python -m unittest discover -s server/tests -v
node --test server/openclaw-plugin/test.mjs
python server/tools/probe_limited_tools.py BRIDGE_JSON PRIVATE_OUTPUT_DIR
python server/tools/probe_tools_boundary.py BRIDGE_JSON OPENCLAW_JSON CALENDAR_TURN_JSON PRIVATE_OUTPUT_JSON
python server/tools/probe_native_policy.py BRIDGE_JSON CALENDAR_TURN_JSON PRIVATE_OUTPUT_JSON
```

Nativní canary test vyžaduje **zastavený hlasový bridge** a spouští se pouze
operátorem: `python server/tools/probe_native_dispatcher.py PRIVATE_OUTPUT_DIR`.
Dočasně mění jen instrukce pro jeden test a vlastní kontrolní soubor; personu
obnoví v `finally`. Runtime politika zůstává stejná. Nesmí se provádět za provozu.

Audit pluginu obsahuje jen název nástroje, hash call/session ID, výsledek a dobu;
hledání také počet doložených provider volání. Broker audituje typ Google GET
a stejný hash call ID. Neobsahuje dotazy, kalendářové IDs, názvy událostí,
účastníky, tokeny ani těla odpovědí. Běžná privátní hlasová historie se nadále
ukládá podle stávající retence; kalendářové odpovědi z ní tento patch nemaže.

## Cílený rollback

Produkční soukromá záloha: `~/ksicht-transfer/limited-tools/backup-v1/`.
Obsahuje původní OpenClaw/bridge JSON, bridge.py, AGENTS.md a plán s hashi.
Nesmí se commitovat ani obnovit celý OpenClaw JSON přes pozdější cizí změny.

```sh
systemctl --user stop soptik-voice-bridge.service
python3 ~/ksicht-transfer/limited-tools/release/server/tools/limited_tools_config.py rollback ~/ksicht-transfer/limited-tools/backup-v1
systemctl --user restart openclaw-gateway.service
# Počkej na připravenost Gateway (viz výše), poté:
systemctl --user start soptik-voice-bridge.service
sudo systemctl disable --now ksicht-tools.service
```

Rollback vrací pouze vlastněné části politiky/pluginu, dva doplněné bridge klíče
a zaznamenané zdrojové soubory. Pokud je někdo mezitím změnil, odmítne je přepsat;
ostatní pozdější konfiguraci zachová. Nové Google čtení se tím vypne. Původní gog
autorizace a HA pipeline se nemění. Po zastavení brokeru lze odstranit pouze jeho
dodatečnou kopii credentialu/tokenu; neodvolávat sdílený původní Google grant.

Kvalifikovaná verze je OpenClaw 2026.11.3 / Codex 0.164.0. Aktualizace runtime,
globální konfigurace Codex nebo pluginu vyžaduje opět ověřit hranici; bridge při
změně svého kontrolovaného kontraktu selže uzavřeně.

## Primární reference

- [OpenClaw restricted turns](https://github.com/openclaw/openclaw/blob/v2026.11.3/docs/plugins/codex-harness-reference/restricted-turns.md)
- [Projekce dynamických nástrojů](https://github.com/openclaw/openclaw/blob/v2026.11.3/extensions/codex/src/app-server/dynamic-tool-catalog.ts)
- [Skládání politik OpenClaw](https://github.com/openclaw/openclaw/blob/v2026.11.3/src/agents/tool-policy-pipeline.ts)
- [Google Calendar OAuth scopes](https://developers.google.com/workspace/calendar/api/auth)
- [CalendarList a showHidden](https://developers.google.com/workspace/calendar/api/v3/reference/calendarList/list)
- [Open-Meteo](https://open-meteo.com/en/docs)
