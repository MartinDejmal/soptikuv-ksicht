import {test} from 'node:test';
import assert from 'node:assert/strict';
import {mkdtempSync,readFileSync,mkdirSync,rmSync,writeFileSync} from 'node:fs';
import {tmpdir} from 'node:os';
import {join} from 'node:path';
import plugin,{names,assertPolicy,validateQuery} from './index.mjs';

const config = workspace => ({agents:{entries:{ksicht:{workspace,tools:{profile:'full',allow:[...names],deny:[]}}}},tools:{allow:['*'],alsoAllow:['exec'],web:{search:{provider:'codex'}}}});
test('policy and execution guards keep exact tools despite broad global grants', () => {
 const root=mkdtempSync(join(tmpdir(),'ksicht-'));
 try {
  assertPolicy(config(root),root);
  for (const extra of ['exec','bash','read','sessions_spawn','message','calendar_create','unknown','*']) {
   const c=config(root);c.agents.entries.ksicht.tools.allow.push(extra);assert.throws(()=>assertPolicy(c,root));
  }
  const c=config(root);c.agents.entries.ksicht.tools.alsoAllow=['exec'];assert.throws(()=>assertPolicy(c,root));
  const other=join(root,'other');mkdirSync(other);assert.throws(()=>assertPolicy(config(root),other));
 } finally {rmSync(root,{recursive:true,force:true});}
});
test('direct URL, private address, metadata, alternate IP forms and credential paths are never fetched',()=>{
 for(const query of ['http://192.168.0.245/','fetch file:///etc/passwd','localhost:18789','169.254.169.254','metadata.google.internal','0x7f000001','2130706433','[::1]','http://127.1','http://example.org/','host.home.arpa']) assert.throws(()=>validateQuery({query}));
 assert.equal(validateQuery({query:'OpenClaw 2026.11.3 novinky'}),'OpenClaw 2026.11.3 novinky');
 assert.throws(()=>validateQuery({query:'hello',url:'http://internal/'}));
});
test('registered tools are direct, scoped, auditable and search requires actual provider calls',async()=>{
 const root=mkdtempSync(join(tmpdir(),'ksicht-'));let registration,hook;let calls=0;
 const c=config(root),auditFile=join(root,'audit.jsonl');
 const api={pluginConfig:{workspace:root,auditFile,brokerTokenFile:join(root,'token')},
  on(name,fn){hook=fn;},registerTool(factory,options){registration={factory,options};},
  runtime:{webSearch:{search:async()=>{calls++;return {provider:'codex',result:{content:'public result',searches:[{type:'search'}]}};}}}};
 try {
  plugin.register(api);
  const ctx={agentId:'ksicht',workspaceDir:root,sessionKey:'agent:ksicht:voice:'+'a'.repeat(32),config:c,assertInvocationCurrent(){}};
  const tools=registration.factory.create(ctx);
  assert.deepEqual(tools.map(t=>t.name),names);assert.ok(tools.every(t=>t.catalogMode==='direct-only'));
  assert.equal(registration.factory.create({...ctx,agentId:'main'}),null);
  assert.throws(()=>registration.factory.create({...ctx,sessionKey:'agent:main:test'}));
  assert.equal(hook({toolName:'exec'},{agentId:'ksicht'}).block,true);
  assert.equal(hook({toolName:'ksicht_weather'},{agentId:'ksicht'}),undefined);
  assert.equal(hook({toolName:'exec'},{agentId:'main'}),undefined);
  const result=await tools[0].execute('real-call',{query:'veřejné zprávy'});
  assert.equal(calls,1);assert.equal(result.isError,undefined);
  const blocked=await tools[0].execute('blocked-call',{query:'http://192.168.0.245/'});
  assert.equal(blocked.isError,true);assert.equal(calls,1);
  api.runtime.webSearch.search=async()=>({provider:'codex',result:{content:'pretend',searches:[]}});
  assert.equal((await tools[0].execute('no-evidence',{query:'novinky'})).isError,true);
  const audit=readFileSync(auditFile,'utf8');assert.ok(!audit.includes('veřejné zprávy')&&!audit.includes('192.168.0.245'));
  assert.ok(audit.includes('provider_calls'));
 }finally{rmSync(root,{recursive:true,force:true});}
});
