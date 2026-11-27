'use strict';
const $ = (selector, root = document) => root.querySelector(selector);
const $$ = (selector, root = document) => [...root.querySelectorAll(selector)];
const state = {saved: null, dirty: new Set(), clear: new Set(), imported: {}, busy: false, ha: null, haData: null, flow: null};
const fields = {
  display: [
    ['device_label', 'Název zařízení', 'text', 'Popisek v tomto webu. Identita ESPHome zůstává stejná.'],
    ['brightness_day', 'Denní jas (%)', 'number', '', 1, 100],
    ['brightness_night', 'Noční jas (%)', 'number', '', 1, 100],
    ['night_mode', 'Noční režim', 'checkbox', 'Použít noční jas.'],
    ['mirror_x', 'Zrcadlit podle svislé osy', 'checkbox', 'Překlopení zleva doprava.'],
    ['mirror_y', 'Zrcadlit podle vodorovné osy', 'checkbox', 'Překlopení shora dolů.'],
    ['swap_xy', 'Prohodit osy displeje', 'checkbox', 'Lze kombinovat se zrcadlením pro otočení obrazu.'],
    ['invert_colors', 'Inverze displeje', 'checkbox', 'Výchozí zapojení GC9A01 používá zapnutou inverzi.'],
    ['bgr', 'Pořadí barev BGR', 'checkbox', 'Při vypnutí se použije RGB.'],
    ['animations', 'Animovat obličej', 'checkbox', 'Mrkání a pohyb pusy. Indikace nahrávání zůstane viditelná.'],
    ['show_status', 'Zobrazovat text stavu', 'checkbox', 'Červený bod při poslechu zůstává vždy viditelný.'],
    ['fps', 'Obnovování obrazu (snímky/s)', 'number', '', 5, 25],
    ['blink_period', 'Interval mrkání (ms)', 'number', '', 1000, 20000],
  ],
  audio: [
    ['volume', 'Hlasitost (%)', 'number', 'Logaritmická regulace hlasitosti reproduktoru.', 0, 100],
    ['volume_limit', 'Maximální výstup (%)', 'number', 'Omezení výstupu i při nejvyšší hlasitosti.', 1, 100],
    ['mic_gain', 'Zesílení mikrofonu', 'number', 'Násobek 1–64. Příliš vysoká hodnota může zkreslit řeč.', 1, 64],
    ['noise_suppression', 'Potlačení šumu', 'number', 'Úroveň 0–4 předaná do HA. Nula vypíná potlačení.', 0, 4],
    ['auto_gain', 'Automatické zesílení (dBFS)', 'number', 'Cílová úroveň 0–31 předaná do HA. Nula vypíná automatiku.', 0, 31],
    ['volume_multiplier', 'Násobek vstupu v HA', 'number', 'Další úprava úrovně vstupní řeči v pipeline.', 0.1, 10, 0.1],
  ],
  controls: [
    ['privacy', 'Soukromí: vypnout mikrofon', 'checkbox', 'Zruší probíhající promluvu a zablokuje další spuštění.'],
    ['silence_detection', 'Požadovat automatické ukončení řeči', 'checkbox', 'HA může podle svého STT ukončovat řeč po odmlce i nezávisle na této volbě.'],
    ['record_limit', 'Maximální délka záznamu (s)', 'number', 'Po limitu se uzavře vstup a čeká na odpověď.', 3, 120],
    ['response_timeout', 'Limit čekání na odpověď (s)', 'number', 'Ochranný limit pro zpracování po skončení záznamu.', 5, 180],
    ['conversation_timeout', 'Platnost kontextu rozhovoru (s)', 'number', 'Po této době bez interakce vznikne nové sezení.', 0, 3600],
    ['button_long_ms', 'Dlouhý stisk BOOT (ms)', 'number', 'Po této době se přepne soukromí.', 500, 5000],
    ['button_min_ms', 'Nejkratší krátký stisk (ms)', 'number', 'Kratší impulzy se ignorují.', 20, 200],
  ],
  network: [
    ['wifi_ssid', 'Wi‑Fi SSID', 'text', 'Síť musí podporovat 2,4 GHz.'],
    ['wifi_password', 'Heslo Wi‑Fi', 'password', 'Prázdné pole ponechá uložené heslo.'],
    ['wifi_hidden', 'Skrytá Wi‑Fi síť', 'checkbox', 'Připojovat se i ke skrytému SSID.'],
    ['wifi_power', 'Vysílací výkon (dBm)', 'number', '', 8.5, 20.5, 0.5],
    ['wifi_power_save', 'Úsporný režim Wi‑Fi', 'select', 'Pro nejplynulejší zvuk použij none (bez úspor).', ['none', 'light', 'high']],
    ['dhcp', 'Získávat adresu přes DHCP', 'checkbox', 'Při vypnutí vyplň IP, bránu a masku.'],
    ['ip', 'Statická IP adresa', 'text', 'Například 192.168.0.144'],
    ['gateway', 'Výchozí brána', 'text', 'Například 192.168.0.1'],
    ['subnet', 'Maska sítě', 'text', 'Například 255.255.255.0'],
    ['dns1', 'DNS server 1', 'text', 'Volitelné.'],
    ['dns2', 'DNS server 2', 'text', 'Volitelné.'],
    ['ap_ssid', 'Název záložní Wi‑Fi', 'text', 'Síť pro obnovu při nedostupné hlavní Wi‑Fi.'],
    ['ap_password', 'Heslo záložní Wi‑Fi', 'password', 'Výchozí záložní síť je otevřená. Pro odstranění hesla zaškrtni volbu pod polem.'],
    ['ap_timeout', 'Spustit záložní Wi‑Fi po (s)', 'number', '', 10, 300],
    ['api_key', 'Šifrovací klíč ESPHome API', 'password', 'Base64 klíč o délce 32 bajtů. Stejný klíč musí mít integrace ESPHome v HA.'],
    ['api_port', 'Port ESPHome API', 'number', '', 1, 65535],
    ['web_port', 'Port tohoto webu', 'number', 'Po restartu otevři adresu zařízení s novým portem.', 1, 65535],
    ['ota_password', 'Heslo ESPHome OTA', 'password', 'Minimálně 8 znaků. Použije se při další aktualizaci firmwaru.'],
    ['ota_port', 'Port ESPHome OTA', 'number', '', 1, 65535],
  ],
  ha: [
    ['ha_url', 'Adresa Home Assistantu', 'url', 'Pouze základní adresa, například http://192.168.0.250:8123'],
    ['ha_token', 'Přístupový token HA', 'password', 'Uložený token se ve formuláři nezobrazuje.'],
    ['ha_ca', 'Důvěryhodný certifikát HA (PEM)', 'textarea', 'Pro vlastní HTTPS certifikát. Pro běžnou důvěryhodnou CA nebo HTTP ponech prázdné.'],
    ['ha_satellite_entity', 'Entita terminálu v HA', 'text', 'Výchozí: select.soptikuv_ksicht_assistant. Při kolizi názvu lze použít jeho příponu v HA.'],
  ],
  bridge: [
    ['bridge_url', 'HTTPS adresa hlasového bridge', 'url', 'Například https://192.168.0.245:18790'],
    ['bridge_token', 'Účelový token bridge', 'password', 'Nepoužívej administrátorský token OpenClaw Gateway.'],
    ['bridge_certificate', 'Certifikát bridge (PEM)', 'textarea', 'Důvěryhodný certifikát s platným jménem nebo IP serveru.'],
  ],
};
const allFields = Object.values(fields).flat();

function node(tag, attributes = {}, text = '') {
  const el = document.createElement(tag);
  for (const [key, value] of Object.entries(attributes)) {
    if (value !== undefined && value !== null) el.setAttribute(key, String(value));
  }
  if (text) el.textContent = text;
  return el;
}
function notice(message, error = false) {
  const box = $('#notice'); box.textContent = message; box.classList.toggle('error', error); box.hidden = false;
}
function problem(error) {
  const messages = {revision_conflict: 'Nastavení se mezitím změnilo v jiném okně nebo v HA. Načti aktuální hodnoty tlačítkem Zahodit změny a úpravu zopakuj.',
    storage_failed: 'Nastavení se nepodařilo uložit do paměti zařízení.', ha_not_configured: 'Nejdřív ulož adresu a token Home Assistantu.',
    busy: 'Právě probíhá jiný požadavek. Zkus to za chvíli.', invalid_json: 'Soubor nebo odpověď nemá platný formát JSON.'};
  let message = error.message || String(error);
  if (message.startsWith('invalid_field:')) {
    const key = message.split(':')[1]; const label = allFields.find(f => f[0] === key)?.[1] || key;
    message = `Zkontroluj hodnotu pole „${label}“. Změny nebyly uloženy.`;
  }
  notice(messages[message] || message, true);
}
async function api(path, body) {
  const response = await fetch(path, body === undefined ? {cache: 'no-store'} : {
    method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify(body), cache: 'no-store'});
  let data;
  try { data = await response.json(); } catch { throw new Error(`Zařízení nevrátilo platnou odpověď (${response.status}).`); }
  if (!response.ok) throw new Error(data.error || `HTTP ${response.status}`);
  return data;
}
function formField(definition, parent) {
  const [key, title, type, help, min, max, step] = definition;
  const wrap = node('div', {class: `field${type === 'textarea' ? ' wide' : ''}`});
  const id = `setting-${key}`;
  wrap.append(node('label', {for: id}, title));
  const input = node(type === 'textarea' ? 'textarea' : type === 'select' ? 'select' : 'input', {id, name: key, 'data-key': key});
  if (type !== 'textarea' && type !== 'select') input.type = type;
  if (type === 'select') for (const option of min) input.append(node('option', {value: option}, option));
  else if (min !== undefined) input.min = min;
  if (max !== undefined) input.max = max;
  if (type === 'number') input.step = step || 1;
  if (type === 'password') input.autocomplete = 'new-password';
  if (key === 'wifi_ssid') input.maxLength = 32;
  if (key === 'api_key') input.maxLength = 44;
  if (key === 'device_label') input.maxLength = 64;
  if (help) { input.setAttribute('aria-describedby', `${id}-hint`); }
  input.addEventListener('input', () => { state.dirty.add(key); markDirty(); });
  wrap.append(input);
  if (help) wrap.append(node('p', {class: 'hint', id: `${id}-hint`}, help));
  if (['wifi_password', 'ap_password', 'ha_token', 'bridge_token'].includes(key)) {
    const label = node('label', {class: 'secret-clear'});
    const clear = node('input', {type: 'checkbox', 'data-clear': key});
    clear.addEventListener('change', () => { clear.checked ? state.clear.add(key) : state.clear.delete(key); markDirty(); });
    label.append(clear, document.createTextNode(key === 'wifi_password' || key === 'ap_password' ? 'Použít síť bez hesla' : 'Odstranit uložený token'));
    wrap.append(label);
  }
  parent.append(wrap);
}
for (const [group, definitions] of Object.entries(fields)) for (const def of definitions) formField(def, $(`#${group}-fields`));

function markDirty() {
  const dirty = state.dirty.size > 0 || state.clear.size > 0;
  $('#save-settings').disabled = !dirty || state.busy; $('#discard-changes').disabled = !dirty || state.busy;
  $('.savebar').classList.toggle('dirty', dirty);
  $('#save-state').textContent = dirty ? 'Neuložené změny' : 'Nastavení je uložené';
  $('#save-detail').textContent = dirty ? 'Ulož změny do zařízení, aby se použily.' : 'Změny se projeví po uložení.';
}
function fillForm(data) {
  state.saved = data; state.dirty.clear(); state.clear.clear(); state.imported = {};
  for (const input of $$('[data-key]')) {
    const value = data.config[input.dataset.key];
    if (input.type === 'checkbox') input.checked = Boolean(value);
    else input.value = value ?? '';
    if (input.type === 'password') input.placeholder = data.configured[input.dataset.key] ? 'Uloženo · ponechat beze změny' : 'Zatím nenastaveno';
  }
  $$('[data-clear]').forEach(el => { el.checked = false; });
  $('#reboot-banner').hidden = !data.reboot_required;
  $('#device-title').textContent = data.config.device_label;
  $('#recovery-network').textContent = data.config.ap_ssid;
  $('#recovery-address').textContent = `http://192.168.4.1${data.config.web_port === 80 ? '' : ':' + data.config.web_port}`;
  $('#recovery-delay').textContent = `${data.config.ap_timeout} sekundách`;
  $('#recovery-access').textContent = data.configured.ap_password ? 'zaheslovaná' : 'otevřená';
  markDirty();
}
async function loadConfig() { fillForm(await api('/api/config')); }
async function save(extra = null, quiet = false) {
  if (state.busy) throw new Error('busy');
  const config = {...state.imported};
  for (const key of state.dirty) {
    const input = $(`[data-key="${key}"]`);
    if (input) config[key] = input.type === 'checkbox' ? input.checked : input.type === 'number' ? Number(input.value) : input.value;
  }
  if (extra) Object.assign(config, extra);
  if (!Object.keys(config).length && !state.clear.size) return;
  state.busy = true; markDirty();
  try {
    await api('/api/config', {revision: state.saved.revision, config, clear_secrets: [...state.clear]});
    await loadConfig();
    if (!quiet) notice('Nastavení je uložené v zařízení.');
  } finally { state.busy = false; markDirty(); }
}
$('#settings-form').addEventListener('submit', event => { event.preventDefault(); save().catch(problem); });
$('#discard-changes').addEventListener('click', () => loadConfig().then(() => notice('Načteno aktuální nastavení zařízení.')).catch(problem));
$('#privacy-toggle').addEventListener('click', () => save({privacy: !state.saved.config.privacy}).catch(problem));

const titles = {overview: 'Přehled', display: 'Displej', audio: 'Zvuk', controls: 'Ovládání', network: 'Síť a připojení', integration: 'Hlasová integrace', maintenance: 'Údržba'};
function route() {
  const page = location.hash.slice(1) in titles ? location.hash.slice(1) : 'overview';
  $$('[data-page]').forEach(el => { el.hidden = el.dataset.page !== page; });
  $$('[data-nav]').forEach(el => el.classList.toggle('active', el.dataset.nav === page));
  $('#page-title').textContent = titles[page];
}
window.addEventListener('hashchange', route); route();
for (const button of $$('[data-action]')) button.addEventListener('click', async () => {
  try {
    const action = button.dataset.action;
    if (action === 'reset_config' && !confirm('Obnovit všechna nastavení zařízení na výchozí hodnoty firmwaru? Konfigurace HA zůstane zachovaná.')) return;
    if (action === 'restart' && state.dirty.size && !confirm('Restartovat bez uložení změn formuláře?')) return;
    await api('/api/action', {action});
    notice(action === 'restart' || action === 'reset_config' ? 'Zařízení se restartuje. Při změně IP adresy otevři novou adresu.' : 'Příkaz byl předán zařízení.');
  } catch (error) { problem(error); }
});
$('#export-config').addEventListener('click', async () => {
  try {
    const data = await api('/api/export', {include_secrets: $('#export-secrets').checked});
    const blob = new Blob([JSON.stringify(data, null, 2) + '\n'], {type: 'application/json'});
    const url = URL.createObjectURL(blob); const link = node('a', {href: url, download: 'soptikuv-ksicht-config.json'});
    link.click(); setTimeout(() => URL.revokeObjectURL(url), 1000);
    notice($('#export-secrets').checked ? 'Stažena konfigurace včetně Wi‑Fi, API a OTA údajů. Tokeny HA a bridge se neexportují.' : 'Stažena konfigurace bez přístupových údajů.');
  } catch (error) { problem(error); }
});
$('#import-config').addEventListener('change', async event => {
  try {
    const file = event.target.files[0]; if (!file) return;
    if (file.size > 20000) throw new Error('Soubor konfigurace je příliš velký.');
    const data = JSON.parse(await file.text());
    if (data.version !== 1 || !data.config || typeof data.config !== 'object' || Array.isArray(data.config)) throw new Error('Neplatný formát konfigurace.');
    for (const [key, value] of Object.entries(data.config)) {
      const input = $(`[data-key="${CSS.escape(key)}"]`);
      if (!input) {
        if (key in state.saved.config) { state.imported[key] = value; state.dirty.add(key); }
        continue;
      }
      if (input.type === 'password' && value === '') continue;
      if ((input.type === 'checkbox' && typeof value !== 'boolean') || (input.type === 'number' && (typeof value !== 'number' || !Number.isFinite(value)))) throw new Error(`Neplatná hodnota: ${key}`);
      input.type === 'checkbox' ? input.checked = value : input.value = value;
      state.dirty.add(key);
    }
    $('#import-result').textContent = 'Konfigurace je načtená do formuláře. Pro použití stiskni Uložit nastavení.'; markDirty();
  } catch (error) { problem(error); }
});

async function pollStatus() {
  try {
    const status = await api('/api/status');
    $('#live-status').textContent = status.state || 'Připojeno';
    $('#connection-label').textContent = 'Zařízení je dostupné'; $('#connection-dot').classList.add('online');
    $('#stat-ip').textContent = status.ip || '—'; $('#stat-ssid').textContent = status.ssid || 'Nepřipojeno k Wi‑Fi';
    $('#stat-voice').textContent = status.voice_connected ? 'Připojeno' : 'Bez spojení';
    $('#stat-rssi').textContent = status.rssi == null ? '—' : `${status.rssi} dBm`;
    const minutes = Math.floor((status.uptime || 0) / 60);
    $('#stat-uptime').textContent = `Běží ${Math.floor(minutes / 60)} h ${minutes % 60} min`;
    $('#stat-heap').textContent = `${Math.round((status.heap || 0) / 1024)} kB`;
    $('#stat-version').textContent = `ESPHome ${status.version || ''}`;
    $('#privacy-toggle').textContent = status.privacy ? 'Vypnout soukromí' : 'Zapnout soukromí';
    if (status.mic_peak != null) $('#mic-result').textContent = `Poslední špička mikrofonu: ${status.mic_peak}. Audio se neukládá.`;
    const details = $('#firmware-details'); details.replaceChildren();
    for (const [label, value] of [['Název ESPHome', status.name], ['MAC adresa', status.mac], ['ESPHome', status.version], ['Sestavení', status.build], ['Volná PSRAM', `${Math.round((status.psram || 0) / 1024)} kB`]]) {
      details.append(node('dt', {}, label), node('dd', {}, value || '—'));
    }
    if (state.saved && !state.dirty.size && !state.busy && status.revision !== undefined && status.revision !== state.saved.revision) await loadConfig();
  } catch {
    $('#connection-label').textContent = 'Zařízení není dostupné'; $('#connection-dot').classList.remove('online');
    $('#live-status').textContent = 'Bez spojení';
  } finally { setTimeout(pollStatus, document.hidden ? 8000 : 2000); }
}

class HAConnection {
  async connect() { await this.call('assist_pipeline/pipeline/list'); }
  call(type, data = {}) {
    return haJob('/api/ha/ws', {type, ...data});
  }
  close() {}
}
async function haRequest(method, path, data = {}) { return haJob('/api/ha/request', {method, path, data}); }
let haQueue = Promise.resolve();
function haJob(endpoint, payload) {
  const result = haQueue.then(() => runHAJob(endpoint, payload));
  haQueue = result.catch(() => {});
  return result;
}
async function runHAJob(endpoint, payload) {
  const job = await api(endpoint, payload);
  const deadline = Date.now() + 25000;
  while (Date.now() < deadline) {
    await new Promise(resolve => setTimeout(resolve, 300));
    const result = await api('/api/ha/job');
    if (result.id !== job.id) throw new Error('Požadavek mezitím nahradilo jiné okno.');
    if (result.busy) continue;
    let payload;
    try { payload = JSON.parse(result.body); } catch { throw new Error(`HA vrátil neplatnou odpověď (${result.status}).`); }
    if (result.status < 200 || result.status >= 300) throw new Error(payload.message || payload.error || `HA HTTP ${result.status}`);
    return payload;
  }
  throw new Error('Home Assistant neodpověděl včas.');
}
$('#ha-connect').addEventListener('click', async () => {
  $('#ha-connect').disabled = true;
  try {
    await save(null, true); state.ha?.close();
    if (!state.saved.configured.ha_token) throw new Error('Vyplň přístupový token Home Assistantu.');
    state.ha = new HAConnection();
    $('#ha-status').textContent = 'Připojuji se…'; await state.ha.connect(); await refreshHA();
    $('#ha-status').textContent = 'Připojeno'; $('#ha-workspace').hidden = false;
    notice('Home Assistant je připojený. Lze upravit integrace a hlasovou pipeline.');
  } catch (error) { $('#ha-status').textContent = 'Nepřipojeno'; problem(error); }
  finally { $('#ha-connect').disabled = false; }
});
function list(value, keys = []) {
  if (Array.isArray(value)) return value;
  for (const key of keys) if (Array.isArray(value?.[key])) return value[key];
  return [];
}
function selectOptions(select, options, current, emptyLabel = null) {
  select.replaceChildren();
  if (emptyLabel !== null) select.append(node('option', {value: ''}, emptyLabel));
  for (const item of options) select.append(node('option', {value: item.id}, item.name || item.id));
  if (current && ![...select.options].some(o => o.value === current)) select.append(node('option', {value: current}, current));
  if (current !== undefined && current !== null) select.value = current;
}
async function refreshHA() {
  if (!state.ha) throw new Error('Nejdřív připoj Home Assistant.');
  const pipelines = await state.ha.call('assist_pipeline/pipeline/list');
  const agents = await state.ha.call('conversation/agent/list');
  const stt = await state.ha.call('stt/engine/list');
  const tts = await state.ha.call('tts/engine/list');
  let states = [];
  try { states = [await haRequest('GET', `/api/states/${encodeURIComponent(state.saved.config.ha_satellite_entity)}`)]; }
  catch (error) { if (!/404|not found|not_found/i.test(error.message)) throw error; }
  const entries = [];
  for (const domain of ['esphome', 'wyoming', 'soptik_voice']) entries.push(...await state.ha.call('config_entries/get', {domain}));
  state.haData = {pipelines: list(pipelines, ['pipelines']), agents: list(agents, ['agents']), stt: list(stt, ['providers']), tts: list(tts, ['providers']), states, entries: list(entries, ['entries'])};
  const parent = $('#ha-entries'); parent.replaceChildren();
  const relevant = state.haData.entries.filter(e => ['esphome', 'wyoming', 'soptik_voice'].includes(e.domain));
  for (const entry of relevant) {
    const row = node('div', {class: 'entry'}); const title = node('div');
    title.append(node('strong', {}, entry.title || entry.domain), node('small', {}, `${entry.domain} · ${entry.state || 'načteno'}`));
    const actions = node('div', {class: 'actions'});
    for (const [label, options] of [['Přenastavit', false], ['Možnosti', true]]) {
      const button = node('button', {type: 'button'}, label);
      button.addEventListener('click', () => startFlow(entry.domain, entry.entry_id, options).catch(problem)); actions.append(button);
    }
    row.append(title, actions); parent.append(row);
  }
  if (!relevant.length) parent.append(node('p', {class: 'hint'}, 'Zatím nejsou přidané hlasové integrace.'));
  const current = $('#pipeline-picker').value || state.saved.config.ha_pipeline_id || state.haData.pipelines.find(p => p.name === 'Soptík')?.id || '';
  selectOptions($('#pipeline-picker'), state.haData.pipelines.map(p => ({id: p.id, name: p.name})), current, 'Nová pipeline');
  const satellites = states.filter(s => s.entity_id.startsWith('select.') && Array.isArray(s.attributes.options) && s.attributes.options.some(o => state.haData.pipelines.some(p => p.name === o)));
  selectOptions($('#satellite-picker'), satellites.map(s => ({id: s.entity_id, name: s.attributes.friendly_name || s.entity_id})),
    $('#satellite-picker').value || satellites.find(s => s.entity_id.startsWith('select.soptikuv_ksicht'))?.entity_id);
  renderPipeline();
}
$('#ha-refresh').addEventListener('click', () => refreshHA().then(() => notice('Integrace a pipeline byly obnoveny.')).catch(problem));

const pipelineKeys = ['name', 'language', 'conversation_engine', 'conversation_language', 'stt_engine', 'stt_language', 'tts_engine', 'tts_language', 'tts_voice', 'wake_word_entity', 'wake_word_id'];
function engineId(engine) { return engine.engine_id || engine.entity_id || engine.agent_id || engine.id; }
function engineName(engine) { return engine.name || engineId(engine); }
function renderPipeline() {
  const selected = state.haData.pipelines.find(p => p.id === $('#pipeline-picker').value);
  const pipeline = selected || {name: 'Soptík', language: 'cs', conversation_engine: 'conversation.soptik_hlas', conversation_language: 'cs', stt_engine: 'stt.faster_whisper', stt_language: 'cs', tts_engine: 'tts.piper', tts_language: 'cs_CZ', tts_voice: ''};
  const parent = $('#pipeline-fields'); parent.replaceChildren();
  const definitions = [['name', 'Název pipeline'], ['language', 'Jazyk pipeline'], ['conversation_engine', 'Konverzační asistent', state.haData.agents], ['conversation_language', 'Jazyk asistenta'],
    ['stt_engine', 'Rozpoznávání řeči (STT)', state.haData.stt], ['stt_language', 'Jazyk STT'], ['tts_engine', 'Hlasový výstup (TTS)', state.haData.tts], ['tts_language', 'Jazyk TTS'], ['tts_voice', 'Hlas TTS (ID)']];
  for (const [key, label, engines] of definitions) {
    const wrap = node('div', {class: 'field'}); wrap.append(node('label', {for: `pipe-${key}`}, label));
    const input = node(engines ? 'select' : 'input', {id: `pipe-${key}`, 'data-pipeline': key});
    if (engines) selectOptions(input, engines.map(e => ({id: engineId(e), name: engineName(e)})), pipeline[key] || '', key === 'conversation_engine' ? null : 'Bez služby');
    else input.value = pipeline[key] || '';
    if (key === 'tts_voice') { input.setAttribute('list', 'tts-voices'); wrap.append(node('p', {class: 'hint'}, 'Prázdné pole použije výchozí hlas daného TTS serveru.')); }
    wrap.append(input); parent.append(wrap);
  }
  parent.append(node('datalist', {id: 'tts-voices'}));
  $('#pipe-tts_engine').addEventListener('change', loadVoices);
  $('#pipe-tts_language').addEventListener('change', loadVoices); loadVoices();
}
async function loadVoices() {
  if (!state.ha || !$('#pipe-tts_engine')?.value) return;
  try {
    const response = await state.ha.call('tts/engine/voices', {engine_id: $('#pipe-tts_engine').value, language: $('#pipe-tts_language').value});
    const data = list(response, ['voices']); const target = $('#tts-voices'); if (!target) return;
    target.replaceChildren(); for (const voice of data) target.append(node('option', {value: voice.voice_id || voice.id}, voice.name || voice.voice_id || voice.id));
  } catch { /* Voice is optional; the engine's default remains available. */ }
}
$('#pipeline-picker').addEventListener('change', renderPipeline);
$('#pipeline-new').addEventListener('click', () => { $('#pipeline-picker').value = ''; renderPipeline(); notice('Vyplň novou pipeline a ulož ji.'); });
$('#pipeline-save').addEventListener('click', async () => {
  try {
    const pipeline = Object.fromEntries(pipelineKeys.map(key => [key, $(`[data-pipeline="${key}"]`)?.value || null]));
    if (!pipeline.name || !pipeline.language || !pipeline.conversation_engine) throw new Error('Vyplň název, jazyk a konverzačního asistenta.');
    const id = $('#pipeline-picker').value;
    const result = await state.ha.call(id ? 'assist_pipeline/pipeline/update' : 'assist_pipeline/pipeline/create', id ? {pipeline_id: id, ...pipeline} : pipeline);
    const savedId = result.id || result.pipeline_id || id;
    await save({ha_pipeline_id: savedId}, true); await refreshHA(); $('#pipeline-picker').value = savedId; renderPipeline();
    notice('Hlasová pipeline je uložená v Home Assistantu.');
  } catch (error) { problem(error); }
});
$('#pipeline-assign').addEventListener('click', async () => {
  try {
    const pipeline = state.haData.pipelines.find(p => p.id === $('#pipeline-picker').value);
    const entity = $('#satellite-picker').value;
    if (!pipeline || !entity) throw new Error('Vyber uloženou pipeline a hlasový terminál.');
    await state.ha.call('call_service', {domain: 'select', service: 'select_option', service_data: {entity_id: entity, option: pipeline.name}});
    await save({ha_pipeline_id: pipeline.id}, true); notice(`Pipeline „${pipeline.name}“ je přiřazená terminálu.`);
  } catch (error) { problem(error); }
});

for (const button of $$('[data-flow]')) button.addEventListener('click', () => startFlow(button.dataset.flow).catch(problem));
async function startFlow(handler, entryId, options = false) {
  await save(null, true);
  const base = `/api/config/config_entries/${options ? 'options/' : ''}flow`;
  const data = options ? {handler: entryId} : {handler, ...(entryId ? {entry_id: entryId} : {})};
  state.flow = {handler, base, id: null, fields: []};
  $('#flow-title').textContent = `${entryId ? 'Upravit' : 'Přidat'} ${handler}`;
  $('#flow-dialog').showModal();
  await renderFlow(await haRequest('POST', base, data));
}
async function renderFlow(result) {
  const target = $('#flow-fields'); target.replaceChildren(); $('#flow-error').textContent = '';
  $('#flow-description').textContent = result.description || result.step_id || '';
  state.flow.id = result.flow_id || state.flow.id;
  if (result.type === 'create_entry' || result.type === 'abort') {
    $('#flow-description').textContent = result.type === 'create_entry' ? `Integrace „${result.title || state.flow.handler}“ je přidaná.` : `Výsledek: ${result.reason || 'dokončeno'}`;
    $('#flow-submit').hidden = true; await refreshHA(); return;
  }
  if (result.type === 'progress' || result.type === 'progress_done') {
    $('#flow-description').textContent = 'Home Assistant dokončuje nastavení…'; $('#flow-submit').hidden = true;
    const id = state.flow.id;
    setTimeout(async () => { if (state.flow?.id === id && $('#flow-dialog').open) { try { await renderFlow(await haRequest('GET', `${state.flow.base}/${encodeURIComponent(id)}`)); } catch (e) { $('#flow-error').textContent = e.message; } } }, 1200); return;
  }
  if (result.type !== 'form') throw new Error(`HA vrátil nepodporovaný krok: ${result.type}`);
  $('#flow-submit').hidden = false; state.flow.fields = result.data_schema || [];
  const names = {host: 'Adresa serveru', port: 'Port', noise_psk: 'Šifrovací klíč ESPHome API', password: 'Heslo', url: 'HTTPS adresa bridge', token: 'Účelový token bridge', certificate: 'Certifikát PEM'};
  for (const schema of state.flow.fields) {
    const wrap = node('div', {class: 'field'}); const id = `flow-${schema.name}`;
    wrap.append(node('label', {for: id}, names[schema.name] || schema.name));
    const choices = schema.selector?.select?.options || (schema.type === 'select' ? schema.options : null);
    const multiline = schema.selector?.text?.multiline || schema.name === 'certificate';
    const input = node(choices ? 'select' : multiline ? 'textarea' : 'input', {id, 'data-flow-field': schema.name});
    if (choices) selectOptions(input, choices.map(c => Array.isArray(c) ? {id: c[0], name: c[1]} : typeof c === 'object' ? {id: c.value, name: c.label} : {id: c, name: c}), schema.default);
    else if (schema.type === 'boolean' || schema.selector?.boolean) input.type = 'checkbox';
    else if (schema.type === 'integer' || schema.type === 'float' || schema.selector?.number) input.type = 'number';
    else if (!multiline) input.type = schema.selector?.text?.type === 'password' || ['noise_psk', 'password', 'token'].includes(schema.name) ? 'password' : 'text';
    if (schema.required) input.required = true;
    let value = schema.default ?? schema.description?.suggested_value ?? '';
    if (state.flow.handler === 'soptik_voice') value = ({url: state.saved.config.bridge_url, certificate: state.saved.config.bridge_certificate})[schema.name] || value;
    if (state.flow.handler === 'esphome') value = ({host: $('#stat-ip').textContent, port: state.saved.config.api_port})[schema.name] || value;
    const savedSecret = schema.name === 'noise_psk' ? 'api_key' : schema.name === 'token' && state.flow.handler === 'soptik_voice' ? 'bridge_token' : null;
    if (savedSecret && state.saved.configured[savedSecret]) { input.required = false; input.placeholder = 'Použít uložený údaj v zařízení'; }
    if (input.type === 'checkbox') input.checked = Boolean(value); else if (!choices) input.value = value;
    wrap.append(input); target.append(wrap);
  }
  if (result.errors && Object.keys(result.errors).length) $('#flow-error').textContent = Object.entries(result.errors).map(([key, value]) => `${key}: ${value}`).join(' · ');
}
$('#flow-form').addEventListener('submit', async event => {
  event.preventDefault(); $('#flow-submit').disabled = true;
  try {
    const data = {};
    for (const input of $$('[data-flow-field]')) data[input.dataset.flowField] = input.type === 'checkbox' ? input.checked : input.type === 'number' ? Number(input.value) : input.value;
    await renderFlow(await haRequest('POST', `${state.flow.base}/${encodeURIComponent(state.flow.id)}`, data));
  } catch (error) { $('#flow-error').textContent = error.message; }
  finally { $('#flow-submit').disabled = false; }
});
$('#flow-close').addEventListener('click', () => { $('#flow-dialog').close(); state.flow = null; });
loadConfig().then(pollStatus).catch(error => { problem(error); setTimeout(() => location.reload(), 5000); });
