"""Prepare/apply/targeted rollback of this release; never restore a whole config.

Run as the OpenClaw operator. Backups/candidates include private configuration
and must remain outside Git. Validate candidate-openclaw.json before `apply`.
"""
import argparse
from copy import deepcopy
import hashlib
import json
import os
from pathlib import Path
import shutil
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from server.limited_tools.contract import POLICY, PLUGIN
from server.limited_tools.policy import check_config


def digest(path): return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def write(path, value):
    path = Path(path)
    temporary = path.with_name(path.name + '.ksicht-new')
    descriptor = os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(descriptor, 'w', encoding='utf-8') as stream:
        json.dump(value, stream, ensure_ascii=False, indent=2); stream.write('\n')
    os.replace(temporary, path)


def prepare(config_path, bridge_path, directory, plugin, runtime_package):
    directory.mkdir(mode=0o700, parents=True, exist_ok=False)
    config, bridge = json.loads(config_path.read_text()), json.loads(bridge_path.read_text())
    workspace = Path(bridge['workspace'])
    for name, source in [('before-openclaw.json', config_path), ('before-bridge.json', bridge_path),
                         ('before-bridge.py', bridge_path.parent/'bridge.py'), ('before-AGENTS.md', workspace/'AGENTS.md')]:
        shutil.copy2(source, directory/name); os.chmod(directory/name, 0o600)
    candidate = deepcopy(config)
    before_tools = deepcopy(candidate['agents']['entries']['ksicht']['tools'])
    candidate['agents']['entries']['ksicht']['tools'] = deepcopy(POLICY)
    plugins = candidate.setdefault('plugins', {})
    entries = plugins.setdefault('entries', {})
    if PLUGIN in entries: raise RuntimeError('Plugin already configured; review an upgrade separately')
    entry = {'enabled':True, 'config':{'workspace':str(workspace),
        'brokerTokenFile':str(bridge_path.parent/'tools-token'), 'auditFile':str(bridge_path.parent/'tools-audit.jsonl')}}
    entries[PLUGIN] = entry
    paths = plugins.setdefault('load', {}).setdefault('paths', [])
    if str(plugin) in paths: raise RuntimeError('Plugin path already present')
    paths.append(str(plugin))
    added_allow = 'allow' in plugins and PLUGIN not in plugins['allow']
    if added_allow: plugins['allow'].append(PLUGIN)
    check_config(candidate, str(workspace))
    bridge_after = deepcopy(bridge)
    bridge_after.update(runtime_package_json=str(runtime_package),
        plugin_sha256={str(plugin/name):digest(plugin/name) for name in ('index.mjs','package.json','openclaw.plugin.json')})
    write(directory/'candidate-openclaw.json', candidate)
    write(directory/'candidate-bridge.json', bridge_after)
    write(directory/'plan.json', {'config':str(config_path), 'bridge':str(bridge_path),
        'config_before_sha256':digest(config_path), 'bridge_before_sha256':digest(bridge_path),
        'tools_before':before_tools, 'plugin_entry':entry,'plugin_path':str(plugin),
        'added_plugins_allow':added_allow,
        'bridge_keys_before':{k:bridge.get(k) for k in ('runtime_package_json','plugin_sha256')},
        'bridge_keys_after':{k:bridge_after[k] for k in ('runtime_package_json','plugin_sha256')}})


def apply(directory):
    plan = json.loads((directory/'plan.json').read_text())
    config_path, bridge_path = Path(plan['config']), Path(plan['bridge'])
    if digest(config_path) != plan['config_before_sha256'] or digest(bridge_path) != plan['bridge_before_sha256']:
        raise RuntimeError('Concurrent configuration change; prepare a new candidate')
    config = json.loads((directory/'candidate-openclaw.json').read_text())
    check_config(config, plan['plugin_entry']['config']['workspace'])
    write(config_path, config)
    write(bridge_path, json.loads((directory/'candidate-bridge.json').read_text()))


def rollback(directory):
    plan = json.loads((directory/'plan.json').read_text())
    config_path, bridge_path = Path(plan['config']), Path(plan['bridge'])
    config, bridge = json.loads(config_path.read_text()), json.loads(bridge_path.read_text())
    agent, plugins = config['agents']['entries']['ksicht'], config['plugins']
    if agent['tools'] != POLICY or plugins['entries'].get(PLUGIN) != plan['plugin_entry']:
        raise RuntimeError('Owned settings changed after deployment; refusing to overwrite them')
    for key,value in plan['bridge_keys_after'].items():
        if bridge.get(key) != value: raise RuntimeError('Bridge policy changed; review rollback')
    for source in plan.get('installed_sources', []):
        if digest(source['target']) != source['sha256']:
            raise RuntimeError('Owned source changed after deployment; review rollback')
    agent['tools'] = plan['tools_before']
    del plugins['entries'][PLUGIN]
    plugins['load']['paths'] = [p for p in plugins['load']['paths'] if p != plan['plugin_path']]
    if plan['added_plugins_allow']: plugins['allow'].remove(PLUGIN)
    for key,value in plan['bridge_keys_before'].items():
        if value is None: bridge.pop(key,None)
        else: bridge[key]=value
    # Preserve all unrelated settings, including changes made after deployment.
    write(config_path, config); write(bridge_path, bridge)
    for source in plan.get('installed_sources', []):
        target = Path(source['target']); temporary = target.with_name(target.name+'.ksicht-rollback')
        shutil.copyfile(directory/source['backup'], temporary); os.chmod(temporary, 0o600); os.replace(temporary,target)


def seal(directory):
    path=directory/'plan.json';plan=json.loads(path.read_text())
    bridge=Path(plan['bridge']);workspace=Path(plan['plugin_entry']['config']['workspace'])
    plan['installed_sources']=[{'target':str(target),'backup':backup,'sha256':digest(target)}
        for target,backup in [(bridge.parent/'bridge.py','before-bridge.py'),(workspace/'AGENTS.md','before-AGENTS.md')]]
    write(path,plan)


def main():
    parser=argparse.ArgumentParser();parser.add_argument('action',choices=('prepare','apply','seal','rollback'))
    parser.add_argument('directory',type=Path);parser.add_argument('--config',type=Path)
    parser.add_argument('--bridge',type=Path);parser.add_argument('--plugin',type=Path)
    parser.add_argument('--runtime-package',type=Path);args=parser.parse_args()
    if args.action=='prepare':
        if not all((args.config,args.bridge,args.plugin,args.runtime_package)):parser.error('prepare requires all paths')
        prepare(args.config,args.bridge,args.directory,args.plugin,args.runtime_package)
    elif args.action=='apply':apply(args.directory)
    elif args.action=='seal':seal(args.directory)
    else:rollback(args.directory)
    print(json.dumps({'action':args.action,'status':'ok'}))


if __name__=='__main__':main()
