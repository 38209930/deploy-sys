#!/usr/bin/env python3
"""构建、发布和检查 DDMP 测试 API、管理端与检查端。"""
import argparse
from email.parser import Parser
import fcntl
import hashlib
from html.parser import HTMLParser
import json
import os
from pathlib import Path
import re
import runpy
import shlex
import shutil
import subprocess
import sys
import tarfile
import tempfile
from urllib.parse import urlsplit
import uuid
import zipfile

SCRIPTS = Path(__file__).resolve().parent
DDMP = Path('/Volumes/SSD/work/ddmp/prod')
SOURCE = DDMP / 'stopmp/DDMP'
API_SITE = 'https://ddmpapi-test.svision100.com'
OSS_SITE = 'https://ddmp-test.svision100.com'
STATE = SCRIPTS.parent / 'data/local-ddmp-test'
RELEASES = '/opt/ddmp-test/releases'
COMMITS = {
    'api': '007c2acf862d2df0219c9720c3a0b1e4ceb9726d',
    'web': '9f8718d61ef9670f0b553f540390c6dbfe8f088a',
    'exam': '8ed284f53256ddc65b1798234f5dd9191bfc1002',
}


def digest(path):
    result = hashlib.sha256()
    with path.open('rb') as stream:
        for part in iter(lambda: stream.read(1024 * 1024), b''):
            result.update(part)
    return result.hexdigest()


def public_get(site, path):
    return subprocess.check_output(['curl', '-fsS', '--connect-timeout', '5', '--max-time', '20',
                                    site + path])


def verify_oss_api_access():
    checks = (
        ('/api/login', 'POST', 'content-type'),
        ('/api/account', 'GET', 'token'),
        ('/api/patient-reports/patient', 'GET', 'token'),
        ('/api/patient-reports/batches', 'GET', 'token'),
        ('/api/patient-reports/detail', 'POST', 'content-type, token'),
    )
    for path, method, requested_headers in checks:
        try:
            response = subprocess.check_output([
                'curl', '-fsS', '--connect-timeout', '5', '--max-time', '10', '--suppress-connect-headers',
                '-X', 'OPTIONS', '-D', '-', '-o', os.devnull, '-H', 'Origin: ' + OSS_SITE,
                '-H', 'Access-Control-Request-Method: ' + method,
                '-H', 'Access-Control-Request-Headers: ' + requested_headers, API_SITE + path,
            ], text=True)
        except (OSError, subprocess.CalledProcessError):
            raise RuntimeError('测试 API 跨域预检请求失败 ' + path) from None
        status, _, header_block = response.partition('\n')
        fields = Parser().parsestr(header_block)
        origins = fields.get_all('Access-Control-Allow-Origin')
        methods = fields.get('Access-Control-Allow-Methods', '').split(',')
        headers = fields.get('Access-Control-Allow-Headers', '').split(',')
        if (not re.match(r'^HTTP/\S+ 2\d\d\b', status) or origins != [OSS_SITE]
                or method not in {value.strip() for value in methods}
                or not {value.strip() for value in requested_headers.split(',')}
                <= {value.strip().lower() for value in headers}):
            raise RuntimeError('测试 API 未允许 OSS 管理端跨域访问 ' + path)


def ecs(connection, component, action, **fields):
    source = (SCRIPTS / 'ddmp-test-ecs.py').read_text()
    request = dict(component=component, action=action, **fields)
    return connection.run('python3 -c ' + shlex.quote(source), payload=json.dumps(request))


def export_source(repo, commit, directory, paths, excludes=()):
    directory.mkdir()
    archive = directory.parent / 'source.tar'
    subprocess.run(['git', '-C', str(repo), 'archive', '-o', str(archive), commit, *paths], check=True)
    options = ['--exclude=' + item for item in excludes]
    subprocess.run(['tar', '-xf', str(archive), '-C', str(directory), *options], check=True)
    archive.unlink()


def build_api(work, commit):
    source = work / 'api'
    export_source(SOURCE / 'ddmp-api', commit, source, ('pom.xml', 'train-*'),
                  ('*/application*.yml', '*/application*.yaml', '*/application*.properties'))
    token = source / 'train-common/src/main/java/com/ruishi/train/util/TokenUtil.java'
    code, count = re.subn(r'SIGNING_KEY_TYPE\s*=\s*"[^"\r\n]+";',
                          'SIGNING_KEY_TYPE = java.util.Objects.requireNonNull('
                          'System.getenv("DDMP_TEST_JWT_SIGNING_KEY"));', token.read_text())
    if count != 1:
        raise RuntimeError('测试 JWT 构建替换项与源码不匹配')
    token.write_text(code)
    java = '/Library/Java/JavaVirtualMachines/jdk-1.8.jdk/Contents/Home'
    env = dict(os.environ, JAVA_HOME=java, PATH=java + '/bin:' + os.environ['PATH'])
    mvn = shutil.which('mvn') or '/usr/local/apache-maven-4.0.0/bin/mvn'
    subprocess.run([mvn, '-q', '-pl', 'train-web', '-am', '-DskipTests', 'package'],
                   cwd=source, env=env, check=True)
    jar = source / 'train-web/target/train-web-test-1.0.2.jar'
    with zipfile.ZipFile(jar) as artifact:
        names = artifact.namelist()
        if 'BOOT-INF/classes/com/ruishi/train/TrainApplication.class' not in names:
            raise RuntimeError('制品缺少 DDMP API 入口')
        if any(re.search(r'/application[^/]*\.(yml|yaml|properties)$', name) for name in names):
            raise RuntimeError('制品包含 Spring 应用配置')
    return jar


def node14():
    npm_root = Path(os.environ.get('NVM_DIR', str(Path.home() / '.nvm'))) / 'versions/node'
    choices = sorted(npm_root.glob('v14.*/bin/node'), reverse=True)
    node = choices[0] if choices else Path(shutil.which('node') or 'node')
    version = subprocess.check_output([node, '-p', 'process.versions.node.split(".")[0]+":"+process.arch'],
                                      text=True).strip()
    if version != '14:x64':
        raise RuntimeError('DDMP 管理端构建需要 x86_64 Node 14')
    return node


def test_client_credentials(connection):
    # 管理端原有登录协议要求浏览器持有这两个测试参数。服务端签名密钥仍由 systemd 加载。
    client_config = ('import json; from pathlib import Path; '
                     'root = Path("/opt/ddmp-test/secrets"); '
                     'print(json.dumps([(root / name).read_text().strip() for name in ("web-key", "web-iv")]))')
    credentials = json.loads(connection.run('python3 -c ' + shlex.quote(client_config), quiet=True))
    if len(credentials) != 2 or any(not re.fullmatch(r'[ -~]+', item) for item in credentials):
        raise RuntimeError('测试客户端 AES 参数格式不匹配')
    key, iv = credentials
    if len(key) not in (16, 24, 32) or len(iv) != 16:
        raise RuntimeError('测试客户端 AES 参数长度不匹配')
    return credentials


def build_frontend(connection, work, commit, node, api_base, component):
    exam = component == 'exam'
    project = 'exam' if exam else 'pc'
    name_cn = '检查端' if exam else '管理端'
    source = work / project
    repo = SOURCE / ('ddmp-' + project)
    config = 'tsconfig.json' if exam else 'jsconfig.json'
    export_source(repo, commit, source, ('package.json', 'babel.config.js', '.browserslistrc',
                                        '.eslintrc.js', '.prettierrc.js', config,
                                        'vue.config.js', 'postcss.config.js', 'public', 'src'))
    (source / 'node_modules').symlink_to(repo / 'node_modules', target_is_directory=True)
    credentials = test_client_credentials(connection)
    key, iv = credentials
    crypto_file = source / ('src/utils/crypto.ts' if exam else 'src/utils/crypto.js')
    code = crypto_file.read_text()
    for name in ('key', 'iv'):
        if exam:
            pattern = r'(^\s*let ' + name + r' = )[^\r\n]+'
            code, count = re.subn(pattern,
                                  lambda match: match[1] + 'process.env.VUE_APP_DDMP_WEB_' + name.upper(),
                                  code, flags=re.MULTILINE)
        else:
            code, count = re.subn(r'(' + name + r': CryptoJS\.enc\.Latin1\.parse\()[\'"][^\r\n]+?[\'"](\))',
                                  lambda match: match[1] + 'process.env.VUE_APP_DDMP_WEB_' + name.upper() + match[2], code)
        if count != 1:
            raise RuntimeError('测试' + name_cn + '登录构建项与源码不匹配')
    crypto_file.write_text(code)
    env = {name: value for name, value in os.environ.items() if not name.startswith('VUE_APP_')}
    env.update(NODE_ENV='production', PATH=str(node.parent) + ':' + env['PATH'],
               VUE_APP_DDMP_AUTHENTICATED_REPORTS='true',
               VUE_APP_DDMP_WEB_KEY=key, VUE_APP_DDMP_WEB_IV=iv,
               VUE_APP_BASE_API=api_base, VUE_APP_SDX_URL='/integration-unconfigured/sdx',
               VUE_APP_EXAM='/integration-unconfigured/exam',
               VUE_APP_EXAM_REPORT='/integration-unconfigured/exam-report',
               VUE_APP_MALL_API='/integration-unconfigured/mall',
               VUE_APP_MICRO_SERVICE_API='/integration-unconfigured/micro-service')
    # 构建失败时不回显可能带有浏览器配置的源码片段。
    result = subprocess.run([node.parent / 'npm', 'run', 'build:prod'], cwd=source, env=env,
                            capture_output=True, text=True)
    if result.returncode:
        output = result.stdout + '\n' + result.stderr
        for item in credentials:
            output = output.replace(item, '[test client parameter]')
        lines = output.splitlines()
        first_error = next((i for i, line in enumerate(lines)
                            if re.search(r'failed to compile|module build failed|error in ', line, re.IGNORECASE)), None)
        print('\n'.join(lines[-24:] if first_error is None else lines[first_error:first_error + 24]),
              file=sys.stderr)
        raise RuntimeError('测试' + name_cn + '构建失败')
    print(name_cn + '构建成功 commit=' + commit[:8], flush=True)
    return source / 'dist'


def oss(node, action, *, dist=None, backup=None):
    document = (DDMP / 'deploy/ddmp-ecs.md').read_text()
    block = re.search(r'"OSS测试环境"\s*:\s*(\{[^}]+\})', document)
    settings = json.loads(re.sub(r',\s*}', '}', block[1])) if block else {}
    if (settings.get('Name'), settings.get('endpoint')) != (
        'digital-defocusing-myopia-prevention-test', 'oss-cn-beijing.aliyuncs.com'
    ):
        raise RuntimeError('DDMP 部署文档中的 OSS 测试目标不匹配')
    env = dict(os.environ, DDMP_OSS_ACCESS_KEY_ID=settings['AccessKeyID'],
               DDMP_OSS_ACCESS_KEY_SECRET=settings['AccessKeySecret'])
    dependencies = SOURCE / 'ddmp-pc/node_modules'
    result = subprocess.run([node, SCRIPTS / 'ddmp-test-oss.js', action, dependencies,
                             str(dist or ''), str(backup or '')],
                            env=env, capture_output=True, text=True)
    if result.returncode:
        error = re.fullmatch(r'OSS ([0-9]*) ([A-Za-z0-9_-]+)\s*', result.stderr)
        detail = ' '.join(error.groups()).strip() if error else '请检查测试桶与凭据权限'
        raise RuntimeError('测试 OSS ' + action + ' 失败 ' + detail)
    return result.stdout


class PageAssets(HTMLParser):
    def __init__(self, index):
        super().__init__()
        self.paths = set()
        self.feed(index.decode('utf-8'))

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        value = attrs.get({'script': 'src', 'link': 'href'}.get(tag))
        url = urlsplit(value) if value else None
        if url and not url.netloc and not url.scheme and url.path.endswith(('.js', '.css')):
            self.paths.add(url.path.removeprefix('./').lstrip('/'))


def verify_oss_web(dist=None):
    index = public_get(OSS_SITE, '/')
    sha = hashlib.sha256(index).hexdigest()
    if dist and sha != digest(dist / 'index.html'):
        raise RuntimeError('公网测试入口首页摘要不匹配')
    assets = PageAssets(index).paths
    if not assets:
        raise RuntimeError('公网测试入口缺少管理端静态资源')
    for key in sorted(assets):
        body = public_get(OSS_SITE, '/' + key)
        if dist and hashlib.sha256(body).hexdigest() != digest(dist / key):
            raise RuntimeError('公网测试入口静态资源摘要不匹配')
    print('public_index_sha256=' + sha + ' assets=' + str(len(assets)))
    return sha


def upload(connection, component, commit, artifact, **fields):
    upload_id = uuid.uuid4().hex
    suffix = '.jar' if component == 'api' else '.tar'
    stage = RELEASES + '/.deploy-' + upload_id + suffix
    try:
        connection.run((artifact, stage), copy=True)
        ecs(connection, component, 'deploy', upload_id=upload_id, commit=commit,
            sha256=digest(artifact), **fields)
    except Exception:
        try:
            connection.run('rm -f -- ' + shlex.quote(stage))
        except (RuntimeError, OSError, subprocess.SubprocessError):
            print('测试上传临时文件清理待核实 ' + stage, file=sys.stderr)
        raise


def publish_web(connection, work, commit, server_only):
    if not server_only:
        verify_oss_api_access()
    node = node14()
    api_base = '/api' if server_only else API_SITE + '/api'
    dist = build_frontend(connection, work, commit, node, api_base, 'web')
    if server_only:
        publish_static(connection, work, 'web', commit, dist)
        return
    backup = Path(tempfile.mkdtemp(prefix='oss-' + commit[:8] + '-', dir=STATE))
    try:
        print(oss(node, 'publish', dist=dist, backup=backup).strip(), flush=True)
        verify_oss_web(dist)
    except (RuntimeError, OSError, subprocess.SubprocessError):
        oss(node, 'rollback', backup=backup)
        raise


def publish_static(connection, work, component, commit, dist):
    artifact = work / (component + '.tar')
    with tarfile.open(artifact, 'w') as archive:
        for file in sorted(dist.rglob('*')):
            if file.is_file():
                archive.add(file, arcname=str(file.relative_to(dist)), recursive=False)
    upload(connection, component, commit, artifact, index_sha256=digest(dist / 'index.html'))


def verify_public_exam(dist=None):
    prefix = '/exam-client/'
    index = public_get(API_SITE, prefix)
    sha = hashlib.sha256(index).hexdigest()
    if dist and sha != digest(dist / 'index.html'):
        raise RuntimeError('公网检查端首页摘要不匹配')
    assets = PageAssets(index).paths
    if not assets:
        raise RuntimeError('公网检查端缺少静态资源')
    for key in sorted(assets):
        body = public_get(API_SITE, prefix + key)
        if dist and hashlib.sha256(body).hexdigest() != digest(dist / key):
            raise RuntimeError('公网检查端静态资源摘要不匹配')
    print('public_exam_index_sha256=' + sha + ' assets=' + str(len(assets)))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('component', choices=('api', 'web', 'exam'))
    parser.add_argument('action', choices=('deploy', 'status', 'restart'))
    parser.add_argument('--commit', help='已验证且与当前测试配置兼容的完整 Git 提交')
    parser.add_argument('--server-only', action='store_true', help='仅发布或检查测试服务器上的管理端')
    args = parser.parse_args()
    if (args.commit and (args.action != 'deploy' or not re.fullmatch(r'[a-f0-9]{40}', args.commit))
            or args.component != 'api' and args.action == 'restart'):
        parser.error('发布需使用完整 Git 提交，restart 只适用于 API')
    if args.server_only and args.component != 'web':
        parser.error('--server-only 仅适用于管理端')
    if args.component == 'web' and not args.server_only and args.action == 'status':
        actual = verify_oss_web()
        result = oss(node14(), 'status')
        if 'oss_index_sha256=' + actual not in result.splitlines():
            raise RuntimeError('测试入口与测试 OSS 首页摘要不一致')
        print(result.strip())
        verify_oss_api_access()
        print('oss_api_cors=ok')
        return
    if args.component == 'exam' and args.action == 'status':
        verify_public_exam()
        return
    connection = runpy.run_path(str(SCRIPTS / 'm1x-test-api.py'))['Connection']()
    if args.action != 'deploy':
        ecs(connection, args.component, args.action)
        if args.component == 'api':
            print('public_health=' + json.loads(public_get(API_SITE, '/healthz'))['status'])
        return
    commit = args.commit or COMMITS[args.component]
    print('DDMP test ' + args.component + ' commit=' + commit, flush=True)
    STATE.mkdir(parents=True, exist_ok=True, mode=0o700)
    with (STATE / 'publish.lock').open('a') as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            raise RuntimeError('已有 DDMP 测试发布正在执行') from None
        with tempfile.TemporaryDirectory(prefix='build-', dir=STATE) as directory:
            work = Path(directory)
            if args.component == 'api':
                upload(connection, 'api', commit, build_api(work, commit))
                print('public_health=' + json.loads(public_get(API_SITE, '/healthz'))['status'])
            elif args.component == 'exam':
                dist = build_frontend(connection, work, commit, node14(), '/api', 'exam')
                publish_static(connection, work, 'exam', commit, dist)
                verify_public_exam(dist)
            else:
                publish_web(connection, work, commit, args.server_only)


if __name__ == '__main__':
    try:
        main()
    except Exception as error:
        detail = str(error) if isinstance(error, RuntimeError) else type(error).__name__
        print('DDMP 测试操作失败 ' + detail, file=sys.stderr)
        sys.exit(1)
