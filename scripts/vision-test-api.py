#!/usr/bin/env python3
"""管理 DDMP、ETBST、M1-X 测试 API 的已审核双实例，不操作生产或前端。"""
import argparse
from pathlib import Path
import shlex
import subprocess
import sys

ROOT = Path(__file__).resolve().parent.parent
OPS = Path('/Volumes/SSD/work/ddmp/prod/stopmp/vision-platform/verification/vision_test_ops.py')
SERVICES = {
    'M1-X': ('m1x', 'm1x-api-test', 'm1x-test-api.py'),
    'DDMP': ('ddmp', 'flow-ddmp-api-release', 'ddmp-test-deploy.py api'),
    'ETBST': ('etbst', 'flow-etbst-api-release', None),
}


def command(product, action):
    if product not in SERVICES or action not in ('status', 'deploy', 'restart'):
        raise ValueError('仅支持测试 API')
    return [sys.executable, '-B', str(OPS), product, action, '--deploy-sys', str(ROOT)]


def operate(product, action):
    if not OPS.is_file():
        raise RuntimeError('统一平台工具缺失，禁止回落到单实例脚本')
    result = subprocess.run(command(product, action))
    if result.returncode:
        raise RuntimeError('未确认成功，请先检查当前状态，不要重复提交')


def target(product, legacy=False):
    entry = SERVICES[product][2] if legacy else 'vision-test-api.py ' + product
    script, *args = entry.split()
    prefix = shlex.join(['python3', str(ROOT / 'scripts' / script), *args])
    return {'shell': 'bash', 'release_required': False,
            'commands': {'run': [prefix + ' deploy'], 'restart': [prefix + ' restart']},
            'status_commands': [prefix + ' status']}


def update_menu(data):
    pending = []
    for product, (pid, sid, old) in SERVICES.items():
        project, = [p for p in data['projects'] if p['id'] == pid]
        service, = [s for s in project['services'] if s['id'] == sid]
        current = service['targets'].get('test')
        desired = target(product)
        if current == desired:
            continue
        if current is not None and (not old or current != target(product, legacy=True)):
            raise RuntimeError(product + ' 测试入口已变化，保留人工改动')
        pending.append((service, desired))
    for service, desired in pending:
        service['targets']['test'] = desired
    return len(pending)


def configure():
    import copy
    sys.path.insert(0, str(ROOT))
    from deploysys_store import ConfigStore
    store = ConfigStore(ROOT / 'config/projects.local.yaml', ROOT / 'config/projects.yaml',
                        ROOT / 'data/config-backups')
    original = store.load()
    expected = copy.deepcopy(original.data)
    count = update_menu(expected)
    if count:
        saved = store.mutate(original.revision, update_menu)
        expected['revision'] = saved.revision
        if store.load().data != expected:
            raise RuntimeError('菜单回读差异，请检查版本')
    print('测试 API 菜单核验通过，更新数量', count)


if __name__ == '__main__':
    try:
        if sys.argv[1:] == ['--configure']:
            configure()
        else:
            parser = argparse.ArgumentParser(description=__doc__)
            parser.add_argument('product', choices=SERVICES)
            parser.add_argument('action', choices=['status', 'deploy', 'restart'])
            args = parser.parse_args()
            operate(args.product, args.action)
    except (RuntimeError, ValueError) as exc:
        sys.exit(str(exc))
