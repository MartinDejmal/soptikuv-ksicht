const {test} = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const {JSDOM} = require('jsdom');

function defaults() {
  const source = fs.readFileSync('components/ksicht_web/ksicht_web.cpp', 'utf8');
  const config = {}, configured = {};
  for (const match of source.matchAll(/\{"([a-z0-9_]+)", '([sbn])', "([^"]*)", [^\n]+?, (true|false), (?:true|false)\}/g)) {
    config[match[1]] = match[2] === 'b' ? match[3] === 'true' : match[2] === 'n' ? Number(match[3]) : match[3];
    if (match[4] === 'true') { config[match[1]] = ''; configured[match[1]] = true; }
  }
  config.wifi_ssid = 'test-wifi';
  return {version: 1, revision: 1, config, configured, reboot_required: false};
}
async function setup() {
  const dom = new JSDOM(fs.readFileSync('web/index.html', 'utf8'), {url: 'http://device.test/', runScripts: 'outside-only'});
  const {window} = dom;
  window.CSS = {escape: value => value};
  window.confirm = () => true;
  let data = defaults(), job = null, next = 1;
  const requests = [];
  const pipeline = {id: 'test-pipeline', name: 'Soptík', language: 'cs', conversation_engine: 'conversation.soptik_hlas', conversation_language: 'cs', stt_engine: 'stt.faster_whisper', stt_language: 'cs', tts_engine: 'tts.piper', tts_language: 'cs_CZ'};
  window.fetch = async (path, options) => {
    const body = options?.body ? JSON.parse(options.body) : undefined;
    requests.push({path, body});
    let result = {};
    if (path === '/api/config' && !body) result = structuredClone(data);
    else if (path === '/api/config') {
      Object.assign(data.config, body.config); data.revision++; result = {ok: true, revision: data.revision};
    } else if (path === '/api/status') result = {state: 'Jsem tu', ip: '192.168.0.144', voice_connected: true, privacy: data.config.privacy, revision: data.revision, uptime: 60, heap: 200000};
    else if (path === '/api/ha/ws' || path === '/api/ha/request') {
      if (path.endsWith('/ws')) {
        if (body.type === 'assist_pipeline/pipeline/list') result = {pipelines: [pipeline]};
        else if (body.type === 'conversation/agent/list') result = [{id: 'conversation.soptik_hlas', name: 'Soptík'}];
        else if (body.type === 'config_entries/get') result = [{entry_id: 'entry-' + body.domain, domain: body.domain, title: body.domain, state: 'loaded'}];
        else if (body.type === 'tts/engine/voices') result = {voices: []};
        else result = {providers: [{engine_id: body.type.startsWith('stt') ? 'stt.faster_whisper' : 'tts.piper', name: 'Local engine'}]};
      } else result = {entity_id: 'select.soptikuv_ksicht_assistant', attributes: {options: ['Soptík'], friendly_name: 'Soptík terminal'}};
      job = {id: next++, busy: false, status: 200, body: JSON.stringify(result)};
      result = {id: job.id};
    } else if (path === '/api/ha/job') result = job;
    return {ok: true, status: 200, json: async () => structuredClone(result)};
  };
  window.WebSocket = class { constructor() { throw new Error('HA credentials must not be used in a browser WebSocket'); } };
  window.eval(fs.readFileSync('web/app.js', 'utf8'));
  await new Promise(resolve => setTimeout(resolve, 30));
  return {dom, window, requests};
}
const pause = milliseconds => new Promise(resolve => setTimeout(resolve, milliseconds));

test('editing settings sends a typed delta, preserves credentials and clears dirty state', async () => {
  const {dom, window, requests} = await setup();
  try {
    const input = window.document.querySelector('#setting-volume');
    assert.equal(window.document.querySelector('#setting-api_key').value, '');
    assert.match(window.document.querySelector('#setting-api_key').placeholder, /Uloženo/);
    input.value = '67'; input.dispatchEvent(new window.Event('input', {bubbles: true}));
    assert.equal(window.document.querySelector('#save-settings').disabled, false);
    window.document.querySelector('#settings-form').dispatchEvent(new window.Event('submit', {bubbles: true, cancelable: true}));
    await pause(30);
    const saved = requests.find(r => r.path === '/api/config' && r.body);
    assert.deepEqual(saved.body.config, {volume: 67});
    assert.equal(window.document.querySelector('#save-settings').disabled, true);
  } finally { dom.window.close(); }
});

test('navigation exposes the requested panel without discarding unsaved edits', async () => {
  const {dom, window} = await setup();
  try {
    const input = window.document.querySelector('#setting-device_label');
    input.value = 'Můj Soptík'; input.dispatchEvent(new window.Event('input'));
    window.location.hash = '#network'; await pause(20);
    assert.equal(window.document.querySelector('[data-page="network"]').hidden, false);
    assert.equal(window.document.querySelector('[data-page="overview"]').hidden, true);
    assert.equal(input.value, 'Můj Soptík');
    assert.equal(window.document.querySelector('#save-settings').disabled, false);
  } finally { dom.window.close(); }
});

test('import is reviewed before saving and includes pipeline metadata without clearing blank secrets', async () => {
  const {dom, window, requests} = await setup();
  try {
    const input = window.document.querySelector('#import-config');
    const config = {volume: 62, mirror_x: false, ha_pipeline_id: 'imported-pipeline', api_key: ''};
    Object.defineProperty(input, 'files', {value: [{size: 200, text: async () => JSON.stringify({version: 1, config})}]});
    input.dispatchEvent(new window.Event('change'));
    await pause(30);
    assert.equal(requests.some(r => r.path === '/api/config' && r.body), false);
    assert.equal(window.document.querySelector('#setting-volume').value, '62');
    window.document.querySelector('#settings-form').dispatchEvent(new window.Event('submit', {cancelable: true}));
    await pause(30);
    const saved = requests.find(r => r.path === '/api/config' && r.body);
    assert.deepEqual(saved.body.config, {ha_pipeline_id: 'imported-pipeline', volume: 62, mirror_x: false});
  } finally { dom.window.close(); }
});

test('integration discovers engines and pipeline entirely through the device proxy', async () => {
  const {dom, window, requests} = await setup();
  try {
    window.document.querySelector('#ha-connect').click();
    for (let attempt = 0; attempt < 70 && window.document.querySelector('#ha-workspace').hidden; attempt++) await pause(100);
    assert.equal(window.document.querySelector('#ha-workspace').hidden, false);
    assert.equal(window.document.querySelector('#pipe-stt_engine').value, 'stt.faster_whisper');
    assert.equal(window.document.querySelector('#pipe-tts_engine').value, 'tts.piper');
    assert.equal(window.document.querySelector('#pipeline-picker').value, 'test-pipeline');
    assert.equal(requests.some(r => r.path.includes('/session')), false);
    assert.equal(requests.some(r => /get_states|access_token/.test(JSON.stringify(r))), false);
    const entryCalls = requests.filter(r => r.body?.type === 'config_entries/get');
    assert.deepEqual(entryCalls.map(r => r.body.domain), ['esphome', 'wyoming', 'soptik_voice']);
  } finally { dom.window.close(); }
});
