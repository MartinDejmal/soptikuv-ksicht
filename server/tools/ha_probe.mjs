// Run on SOPTIK. The existing HA credential is read locally and never printed.
// Debug requests are restricted to the project's pipeline ID from its status file.
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';

const home = os.homedir();
const credential = JSON.parse(fs.readFileSync(path.join(home, '.config/home-assistant/config.json'), 'utf8'));
const status = JSON.parse(fs.readFileSync(path.join(home, 'ksicht-transfer/server-status.json'), 'utf8'));
if (!status.pipeline_id) throw new Error('Project pipeline is not configured yet');
const socket = new WebSocket(new URL('/api/websocket', credential.url.replace(/^http/, 'ws')));
const pending = new Map();
let nextId = 1;
let readyResolve, readyReject;
const ready = new Promise((resolve, reject) => { readyResolve = resolve; readyReject = reject; });
const authTimer = setTimeout(() => readyReject(new Error('HA authentication timed out')), 15000);
socket.addEventListener('message', event => {
  const message = JSON.parse(event.data);
  if (message.type === 'auth_required') socket.send(JSON.stringify({type: 'auth', access_token: credential.token}));
  else if (message.type === 'auth_ok') { clearTimeout(authTimer); readyResolve(); }
  else if (message.type === 'auth_invalid') { clearTimeout(authTimer); readyReject(new Error('HA rejected local credential')); }
  else if (message.type === 'result' && pending.has(message.id)) {
    const item = pending.get(message.id);
    pending.delete(message.id);
    clearTimeout(item.timer);
    if (message.success) item.resolve(message.result);
    else item.reject(new Error(message.error?.message ?? 'HA request failed'));
  }
});
socket.addEventListener('error', () => readyReject(new Error('HA websocket failed')));

function call(type, data) {
  return new Promise((resolve, reject) => {
    const id = nextId++;
    const timer = setTimeout(() => { pending.delete(id); reject(new Error('HA request timed out')); }, 20000);
    pending.set(id, {resolve, reject, timer});
    socket.send(JSON.stringify({id, type, ...data}));
  });
}

try {
  await ready;
  const runs = await call('assist_pipeline/pipeline_debug/list', {pipeline_id: status.pipeline_id});
  if (process.argv[2] === 'acceptance') {
    const latest = (runs.pipeline_runs ?? []).toSorted((a, b) => a.timestamp.localeCompare(b.timestamp)).slice(-2);
    if (latest.length !== 2) throw new Error('Two pipeline runs required');
    const turns = [];
    for (const run of latest) {
      const debug = await call('assist_pipeline/pipeline_debug/get', {
        pipeline_id: status.pipeline_id, pipeline_run_id: run.pipeline_run_id});
      const event = type => debug.events.find(e => e.type === type);
      turns.push({run: run.pipeline_run_id,
        conversation_id: event('run-start')?.data.conversation_id,
        transcript: event('stt-end')?.data.stt_output.text,
        reply: event('intent-end')?.data.intent_output.response.speech.plain.speech,
        complete: Boolean(event('tts-end') && event('run-end'))});
    }
    const passed = turns.every(t => t.complete) && turns[0].conversation_id === turns[1].conversation_id
      && /pět/i.test(turns[0].reply ?? '') && /deset/i.test(turns[1].reply ?? '');
    console.log(JSON.stringify({passed, turns}, null, 2));
    if (!passed) process.exitCode = 1;
  } else if (process.argv[2] === 'last') {
    const list = runs.pipeline_runs ?? [];
    if (!list.length) throw new Error('No runs for the project pipeline');
    const latest = list.toSorted((a, b) => a.timestamp.localeCompare(b.timestamp)).at(-1);
    const debug = await call('assist_pipeline/pipeline_debug/get', {
      pipeline_id: status.pipeline_id, pipeline_run_id: latest.pipeline_run_id});
    console.log(JSON.stringify({run: latest, events: debug.events}, null, 2));
  } else {
    console.log(JSON.stringify(runs, null, 2));
  }
} finally {
  clearTimeout(authTimer);
  socket.close();
}
