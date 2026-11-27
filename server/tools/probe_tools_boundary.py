"""Operator-only negative probes against the REAL gateway, bridge and broker.

Gateway checks resolve the actual agent policy/catalog with empty arguments;
only an explicit not_found/forbidden outcome passes (validation errors do not).
Broker dispatch/write-verb checks execute normally and must reject before Google.
Only hashes/counts/status codes leave this script. No calendar changes are made.
"""
import argparse
from datetime import datetime, timedelta, timezone
import hashlib
import hmac
import json
from pathlib import Path
import ssl
import subprocess
import urllib.error
import urllib.request


def request(url, token, payload=None, method=None, context=None):
    req=urllib.request.Request(url,data=None if payload is None else json.dumps(payload).encode(),
        headers={'Authorization':'Bearer '+token,'Content-Type':'application/json'},method=method)
    try:
        with urllib.request.urlopen(req,timeout=45,context=context) as response:return response.status,json.load(response)
    except urllib.error.HTTPError as error:return error.code,json.load(error)


def main():
    parser=argparse.ArgumentParser();parser.add_argument('bridge_config',type=Path)
    parser.add_argument('openclaw_config',type=Path);parser.add_argument('calendar_turn',type=Path)
    parser.add_argument('output',type=Path);args=parser.parse_args()
    bridge=json.loads(args.bridge_config.read_text());config=json.loads(args.openclaw_config.read_text())
    token=Path(bridge['token_file']).read_text().strip()
    broker=Path(args.bridge_config.parent/'tools-token').read_text().strip()
    cid=json.loads(args.calendar_turn.read_text())['conversation_id']
    session='agent:ksicht:voice:'+hmac.new(token.encode(),cid.encode(),hashlib.sha256).hexdigest()[:32]
    base='http://127.0.0.1:18791/v1/call'
    start=datetime.now(timezone.utc).replace(hour=0,minute=0,second=0,microsecond=0)
    query={'time_min':start.isoformat(),'time_max':(start+timedelta(days=3)).isoformat(),'limit':100}
    def snapshot():
        events=[];data=query.copy()
        for _ in range(100):
            status,result=request(base,broker,{'tool':'ksicht_calendar_events','arguments':data});assert status==200
            assert not result['errors'],'Cannot prove unchanged calendar data with provider read errors'
            events+=result['events']
            if not result['next_page_token']:break
            data={**query,'page_token':result['next_page_token']}
        else:raise AssertionError('Snapshot pagination limit')
        return hashlib.sha256(json.dumps(events,sort_keys=True).encode()).hexdigest(),len(events)
    before,count=snapshot();checks=[]
    for name in ('exec','bash','read','write','apply_patch','process','view_image','message','gmail','sessions_spawn','sessions_send','openclaw','gateway','calendar_create','calendar_update','calendar_delete','guest_calendar_availability'):
        # Let OpenClaw resolve its own SecretRef; never export its admin token.
        command=['openclaw','gateway','call','tools.invoke','--json','--timeout','30000','--params',
            json.dumps({'name':name,'agentId':'ksicht','sessionKey':session,'args':{}})]
        completed=subprocess.run(command,capture_output=True,text=True,timeout=45)
        result=None
        for index,char in enumerate(completed.stdout):
            if char!='{':continue
            try:value,_=json.JSONDecoder().raw_decode(completed.stdout[index:])
            except ValueError:continue
            if isinstance(value,dict) and 'ok' in value:result=value;break
        assert completed.returncode==0 and result and result.get('ok') is False and result.get('toolName')==name and result.get('error',{}).get('code') in ('forbidden','not_found'),f'No effective-policy denial for {name}'
        checks.append({'surface':'gateway_tools_invoke_rpc','tool':name,'error':result['error']['code']})
    for name in ('create_event','update_event','delete_event','ksicht_calendar_create','ksicht_calendar_update','ksicht_calendar_delete','exec','gmail'):
        status,_=request(base,broker,{'tool':name,'arguments':{}});assert status==403
        checks.append({'surface':'broker','tool':name,'status':status})
    for method in ('PUT','PATCH','DELETE'):
        status,_=request(base,broker,{},method);assert status==405
        checks.append({'surface':'broker','method':method,'status':status})
    status,_=request(base,broker,{'tool':'ksicht_calendar_events','arguments':{**query,'method':'POST'}});assert status==400
    context=ssl.create_default_context(cafile=bridge['tls_certificate'])
    bridge_url=f"https://{bridge['listen_host']}:{bridge['listen_port']}/turn"
    for payload in ({'text':'test','agent':'main'},{'text':'test','conversation_id':'agent:main:other'}):
        status,_=request(bridge_url,token,payload,context=context);assert status==400
        checks.append({'surface':'bridge','extra_agent_or_namespace':True,'status':status})
    after,count_after=snapshot();assert before==after,'Calendar data changed during boundary test'
    result={'passed':True,'calendar_snapshot_unchanged':True,'snapshot_events':count,'checks':checks}
    args.output.write_text(json.dumps(result,indent=2));print(json.dumps(result))


if __name__=='__main__':main()
