#!/usr/bin/env python3
"""在 DeploySys 的 DDMP API 和 PC OSS 菜单增加测试目标。"""
from pathlib import Path
import runpy
import shlex
import sys

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from deploysys_store import ConfigError, ConfigStore


def update_menu(data):
    projects = [project for project in data['projects'] if project['id'] == 'ddmp']
    if len(projects) != 1:
        raise ConfigError('未找到唯一 DDMP 项目')
    services = projects[0]['services']
    command = 'python3 ' + shlex.quote(str(ROOT / 'scripts/ddmp-test-deploy.py'))
    for service_id, component, options in (
        ('flow-ddmp-api-release', 'api', ''),
        ('pc-oss', 'web', ''),
        ('pc-server', 'web', ' --server-only'),
    ):
        matches = [service for service in services if service['id'] == service_id]
        if len(matches) != 1:
            raise ConfigError('未找到唯一 DDMP 服务 ' + service_id)
        if component == 'api':
            tool = runpy.run_path(str(ROOT / 'scripts/vision-test-api.py'))
            matches[0]['targets']['test'] = tool['target']('DDMP')
            continue
        entry = command + ' ' + component
        commands = {'run': [entry + ' deploy' + options]}
        matches[0]['targets']['test'] = {
            'shell': 'bash',
            'release_required': False,
            'commands': commands,
            'status_commands': [entry + ' status' + options],
        }


if __name__ == '__main__':
    store = ConfigStore(ROOT / 'config/projects.local.yaml', ROOT / 'config/projects.yaml',
                        ROOT / 'data/config-backups')
    snapshot = store.load()
    updated = store.mutate(snapshot.revision, update_menu)
    print('已登记 DDMP API、PC OSS 与 PC 服务器测试目标，revision=' + str(updated.revision))
