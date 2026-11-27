"""Read-only, sanitized evidence from the actual voice Codex thread stores.

Does not dump prompts, history, auth files, event content or raw logs. The MCP
response itself is not exported; OpenClaw requires a successful MCP attestation
before admitting each restricted turn. Record its native receipt + observed RPC.
"""
import argparse
import base64
import hashlib
import hmac
import json
from pathlib import Path
import re
import sqlite3


def main():
    parser=argparse.ArgumentParser();parser.add_argument('bridge_config',type=Path)
    parser.add_argument('calendar_turn',type=Path);parser.add_argument('output',type=Path)
    parser.add_argument('--state',type=Path,default=Path('/home/soptik/.openclaw/state/openclaw.sqlite'))
    parser.add_argument('--codex-home',type=Path,default=Path('/home/soptik/.openclaw/agents/ksicht/agent/codex-home'))
    args=parser.parse_args();config=json.loads(args.bridge_config.read_text())
    cid=json.loads(args.calendar_turn.read_text())['conversation_id']
    session='agent:ksicht:voice:'+hmac.new(Path(config['token_file']).read_text().strip().encode(),cid.encode(),hashlib.sha256).hexdigest()[:32]
    key='session-key:ksicht:'+base64.urlsafe_b64encode(hashlib.sha256(session.encode()).digest()).decode().rstrip('=')
    with sqlite3.connect('file:'+str(args.state)+'?mode=ro',uri=True) as db:
        raw=db.execute('select value_json from plugin_state_entries where plugin_id=? and namespace=? and entry_key=?',('codex','app-server-thread-bindings',key)).fetchone()
        assert raw,'No native binding for the actual bridge conversation'
        binding=json.loads(raw[0])['binding']
    assert binding.get('nativeToolPolicyRestricted') is True
    assert binding.get('restrictedThreadConfigFingerprint')
    assert binding.get('dynamicToolsContainDeferred') is False
    thread=binding['threadId']
    with sqlite3.connect('file:'+str(args.codex_home/'logs_2.sqlite')+'?mode=ro',uri=True) as db:
        row=db.execute("select feedback_log_body from logs where target='feedback_tags' and feedback_log_body like ? and feedback_log_body like '%code_mode%' order by id desc limit 1",('%thread_id='+thread+'%',)).fetchone()
        assert row,'No feature telemetry for the actual voice thread'
        # Feedback tags escape the inner JSON. Extract ONLY known booleans.
        flags=dict(re.findall('"feature[.]([a-zA-Z0-9_]+)"[ ]*:[ ]*"(true|false)"',row[0].replace(chr(92),'')))
        disabled=['code_mode','shell_tool','multi_agent_v2','apps','plugins','view_image','image_generation','goals','computer_use','standalone_web_search','web_search_cached','web_search_request','request_permissions_tool','browser_use']
        assert all(flags.get(k)=='false' for k in disabled),'Unexpected native capability flag'
        mcp_count=db.execute("select count(*) from logs where feedback_log_body like '%app-server request: mcpServerStatus/list%'").fetchone()[0]
        assert mcp_count>0,'No observed native MCP status RPC'
    with sqlite3.connect('file:'+str(args.codex_home/'state_5.sqlite')+'?mode=ro',uri=True) as db:
        row=db.execute('select cli_version from threads where id=?',(thread,)).fetchone();assert row
        version=row[0]
    result={'passed':True,'nativeToolPolicyRestricted':True,'restricted_config_fingerprint':binding['restrictedThreadConfigFingerprint'],
        'deferred_dynamic_tools':False,'thread_hash':hashlib.sha256(thread.encode()).hexdigest()[:12],
        'codex_version':version,'native_flags':{k:flags[k] for k in disabled},
        'unified_exec_backend_flag':flags.get('unified_exec'),
        'mcp_status_rpc_observed_in_agent_process':mcp_count,
        'mcp_evidence_limit':'RPC count is process-wide; raw per-thread MCP response is not exported. Successful restricted turn requires built-in empty-active-MCP attestation.'}
    args.output.write_text(json.dumps(result,indent=2));print(json.dumps(result))


if __name__=='__main__':main()
