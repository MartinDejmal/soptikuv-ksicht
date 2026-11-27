import json
from pathlib import Path
import tempfile
import unittest
from server.tools.limited_tools_config import prepare, apply, rollback


class DeploymentTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.root=Path(self.temp.name)
        self.workspace=self.root/'workspace';self.workspace.mkdir();(self.workspace/'AGENTS.md').write_text('original persona')
        self.config=self.root/'openclaw.json';self.bridge=self.root/'bridge.json';(self.root/'bridge.py').write_text('original bridge')
        self.original={'agents':{'entries':{'ksicht':{'workspace':str(self.workspace),'tools':{'profile':'minimal','deny':['*']}},'main':{'name':'unchanged'}}},'plugins':{'entries':{'other':{'enabled':True}},'load':{'paths':['existing']},'allow':['other']},'tools':{'web':{'search':{'provider':'codex'}}}}
        self.config.write_text(json.dumps(self.original));self.bridge.write_text(json.dumps({'workspace':str(self.workspace),'listen_port':18790}))
        self.plugin=self.root/'plugin';self.plugin.mkdir()
        for name in ('index.mjs','package.json','openclaw.plugin.json'):(self.plugin/name).write_text('reviewed')
        self.backup=self.root/'backup';prepare(self.config,self.bridge,self.backup,self.plugin,self.root/'runtime.json')
    def tearDown(self):self.temp.cleanup()
    def test_targeted_rollback_preserves_unrelated_later_changes(self):
        apply(self.backup)
        config=json.loads(self.config.read_text());config['agents']['entries']['main']['name']='later change';config['plugins']['load']['paths'].append('later-plugin')
        self.config.write_text(json.dumps(config))
        bridge=json.loads(self.bridge.read_text());bridge['listen_port']=18888;self.bridge.write_text(json.dumps(bridge))
        rollback(self.backup)
        config=json.loads(self.config.read_text())
        self.assertEqual(config['agents']['entries']['main']['name'],'later change')
        self.assertEqual(config['agents']['entries']['ksicht'],self.original['agents']['entries']['ksicht'])
        self.assertEqual(config['plugins']['load']['paths'],['existing','later-plugin'])
        self.assertEqual(json.loads(self.bridge.read_text()),{'workspace':str(self.workspace),'listen_port':18888})
    def test_apply_rejects_concurrent_change_and_rollback_rejects_owned_setting_change(self):
        original=self.config.read_text();self.config.write_text(original+' ')
        with self.assertRaises(RuntimeError):apply(self.backup)
        self.config.write_text(original);apply(self.backup)
        config=json.loads(self.config.read_text());config['agents']['entries']['ksicht']['tools']['allow'].append('exec');self.config.write_text(json.dumps(config))
        before=self.config.read_bytes()
        with self.assertRaises(RuntimeError):rollback(self.backup)
        self.assertEqual(self.config.read_bytes(),before)
