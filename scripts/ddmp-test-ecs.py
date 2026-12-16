"""在 DDMP 测试服务器执行的状态检查与制品切换。"""
import fcntl
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tarfile
import time
from urllib.request import urlopen

ROOT = Path('/opt/ddmp-test')
RELEASES = ROOT / 'releases'
CURRENT = ROOT / 'current'
SITE = 'http://172.27.182.61:8090'
API = 'ddmp-test-api.service'
WEB = 'ddmp-test-web.service'


def systemctl(*args):
    return subprocess.check_output(['systemctl', *args], stderr=subprocess.DEVNULL,
                                   text=True, timeout=45).strip()


def digest(path):
    result = hashlib.sha256()
    with path.open('rb') as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b''):
            result.update(chunk)
    return result.hexdigest()


def ready(service, check):
    deadline = time.monotonic() + (75 if service == API else 15)
    while time.monotonic() < deadline:
        try:
            with urlopen(SITE + check, timeout=2) as response:
                if response.status == 200 and systemctl('is-active', service) == 'active':
                    body = response.read()
                    if service != API or json.loads(body).get('status') == 'UP':
                        return body
        except (OSError, ValueError, subprocess.SubprocessError):
            pass
        time.sleep(1)
    raise RuntimeError('测试服务就绪检查失败 ' + service)


def activate(release, link):
    link.symlink_to(release.relative_to(ROOT), target_is_directory=True)
    os.replace(link, CURRENT)


def update_gateway(release):
    config = release / 'nginx.conf'
    original = config.read_text()
    source = original
    if 'map "$request_method:$uri" $ddmp_channel_read {' in source:
        source = source.replace('$ddmp_channel_read', '$ddmp_legacy_read')
        channel = '        ~^(?:GET|HEAD|OPTIONS):/api/channel/[0-9]+$ 1;'
        if source.count(channel) != 1:
            raise RuntimeError('测试网关未找到现有渠道放行规则')
        source = source.replace(channel, channel +
                                '\n        ~^(?:GET|HEAD|OPTIONS):/api/patients/[0-9]+/exam(?:_userid)?$ 1;')
    if not all(value in source for value in (
        'map "$request_method:$uri" $ddmp_legacy_read {',
        ':/api/patients/[0-9]+/exam(?:_userid)?$ 1;',
    )):
        raise RuntimeError('测试网关缺少检查端兼容规则')
    exam_location = '        location ^~ /exam-client/ {'
    if exam_location not in source:
        anchor = '        location ^~ /integration-unconfigured/ { return 404; }'
        if source.count(anchor) != 1:
            raise RuntimeError('测试网关未找到静态入口配置')
        source = source.replace(anchor, '\n'.join((
            exam_location,
            '            root /opt/ddmp-test/current;',
            '            try_files $uri $uri/ =404;',
            '        }',
            anchor,
        )))
    if source == original:
        return False
    # 制品目录通过硬链接复制，先新建文件再替换。
    staged = release / '.nginx.conf.new'
    staged.write_text(source)
    staged.chmod(config.stat().st_mode & 0o777)
    os.replace(staged, config)
    return True


def reload_gateway():
    prefix = str(CURRENT) + '/'
    command = [str(CURRENT / 'proxy/usr/sbin/nginx'), '-p', prefix,
               '-c', str(CURRENT / 'nginx.conf')]
    subprocess.run(command + ['-t'], check=True, timeout=10)
    subprocess.run(command + ['-s', 'reload'], check=True, timeout=10)


def static_path(component):
    return '/exam-client/index.html' if component == 'exam' else '/index.html'


def deploy(request, current):
    component, upload_id, commit = (request[key] for key in ('component', 'upload_id', 'commit'))
    if not re.fullmatch(r'[0-9a-f]{32}', upload_id) or not re.fullmatch(r'[0-9a-f]{40}', commit):
        raise RuntimeError('测试发布标识无效')
    stage = RELEASES / ('.deploy-' + upload_id + ('.jar' if component == 'api' else '.tar'))
    release = RELEASES / (component + '-' + commit[:8] + '-' + upload_id)
    link = ROOT / ('.current-' + upload_id)
    try:
        if not stage.is_file() or stage.is_symlink() or digest(stage) != request['sha256']:
            raise RuntimeError('上传制品摘要不匹配')
        # 同一版本的配置与另一组件沿用当前内容。只替换新版本目录里的文件。
        shutil.copytree(current, release, symlinks=True, copy_function=os.link)
        if component == 'api':
            os.chmod(stage, 0o644)
            os.replace(stage, release / 'api.jar')
        else:
            web = release / ('exam-client' if component == 'exam' else 'web')
            if web.exists():
                shutil.rmtree(web)
            web.mkdir(mode=0o755)
            with tarfile.open(stage, 'r') as archive:
                for entry in archive:
                    path = Path(entry.name)
                    if not entry.isfile() or path.is_absolute() or '..' in path.parts:
                        raise RuntimeError('上传的静态文件路径无效')
                    target = web / path
                    target.parent.mkdir(parents=True, exist_ok=True, mode=0o755)
                    with archive.extractfile(entry) as source, target.open('wb') as output:
                        shutil.copyfileobj(source, output)
                    target.chmod(0o644)
            if digest(web / 'index.html') != request['index_sha256']:
                raise RuntimeError('上传的静态首页摘要不匹配')
        gateway_changed = update_gateway(release)
        activate(release, link)
        try:
            if gateway_changed:
                reload_gateway()
            if component == 'api':
                systemctl('restart', API)
                ready(API, '/healthz')
            elif hashlib.sha256(ready(WEB, static_path(component))).hexdigest() != request['index_sha256']:
                raise RuntimeError('测试入口首页摘要不匹配')
        except (OSError, RuntimeError, subprocess.SubprocessError):
            activate(current, link)
            if gateway_changed:
                reload_gateway()
            if component == 'api':
                systemctl('restart', API)
                ready(API, '/healthz')
            elif (current / 'exam-client/index.html').is_file() or component == 'web':
                ready(WEB, static_path(component))
            raise RuntimeError('发布失败，已恢复上一个测试版本')
    finally:
        stage.unlink(missing_ok=True)
        link.unlink(missing_ok=True)
    print('active_release=' + release.name)
    print('previous_release=' + current.name)


def main(request):
    if request['component'] == 'api':
        raise RuntimeError('旧 DDMP API 单实例操作已停用，请使用双实例入口')
    with (ROOT / '.deploy.lock').open('a') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        current = CURRENT.resolve(strict=True)
        if not CURRENT.is_symlink() or current.parent != RELEASES:
            raise RuntimeError('测试服务版本目录不匹配')
        for service in (API, WEB):
            if systemctl('show', service, '-p', 'WorkingDirectory', '--value') != str(CURRENT):
                raise RuntimeError('测试服务运行目录不匹配 ' + service)
        component, action = request['component'], request['action']
        if component not in ('api', 'web', 'exam'):
            raise RuntimeError('测试发布组件无效')
        if action == 'status':
            body = ready(API, '/healthz') if component == 'api' else ready(WEB, static_path(component))
            if component == 'api':
                print('health=' + json.loads(body)['status'])
                print('api_sha256=' + digest(current / 'api.jar'))
            else:
                print('index_sha256=' + hashlib.sha256(body).hexdigest())
            print('active_release=' + current.name)
        elif component == 'api' and action == 'restart':
            systemctl('restart', API)
            ready(API, '/healthz')
            print('health=UP')
        elif action == 'deploy':
            deploy(request, current)
        else:
            raise RuntimeError('测试发布操作无效')


if __name__ == '__main__':
    try:
        main(json.load(sys.stdin))
    except Exception as error:
        message = str(error) if isinstance(error, RuntimeError) else '操作未确认成功，请检查测试服务状态'
        print('测试 ' + message, file=sys.stderr)
        sys.exit(1)
