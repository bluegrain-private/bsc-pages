"""Public release boundaries shared by import, rendering and publication."""
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import urllib.request

ROOT = Path(__file__).resolve().parents[1]
SITE = 'https://bsc.apps.bluegrain.org'
REPO = 'bluegrain-private/bsc-pages'
CERTIFICATE = 'ee060319af55793ea750a3f9b0dc4f372a2ba072812d664416a704548f8f5ecd'
PACKAGES = {'live': 'com.santacruz.modern', 'demo': 'com.santacruz.modern.demo'}


def read(path):
    return json.loads(Path(path).read_text())


def digest(path):
    with Path(path).open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def filename(value):
    if not isinstance(value, str) or not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_.-]*', value):
        raise ValueError('Unsafe release filename.')
    return value


def metadata(downloads, release):
    if release.get('signingCertificateSHA256') != CERTIFICATE or set(downloads) != set(PACKAGES):
        raise ValueError('Website package/certificate policy differs from the retained identity.')
    result = {}
    for edition, supplied in downloads.items():
        item = dict(version=release['version'], versionCode=release['versionCode'],
                    tag=release['tag'], package=PACKAGES[edition]) | supplied
        if (item['package'] != PACKAGES[edition]
                or not re.fullmatch(r'\d+\.\d+\.\d+', item['version'])
                or type(item['versionCode']) is not int or item['versionCode'] < 1
                or not re.fullmatch('v' + re.escape(item['version']) + r'(?:-preview\.\d+)?', item['tag'])
                or not re.fullmatch('[0-9a-f]{64}', item['sha256'])
                or type(item['bytes']) is not int or item['bytes'] < 1
                or filename(item['filename']) not in (f"santa-cruz-modern-{item['version']}-{edition}.apk",
                    f"santa-cruz-modern-{item['version']}-{item['versionCode']}-{edition}.apk")):
            raise ValueError('Invalid edition identity, version, tag, size or checksum.')
        result[edition] = item
    return result


def release_url(item):
    return f'https://github.com/{REPO}/releases/download/{item["tag"]}'


def command(argv):
    result = subprocess.run(list(map(str, argv)), capture_output=True, text=True, timeout=120)
    if result.returncode:
        raise ValueError(Path(str(argv[0])).name + ' rejected the APK; no publication occurred.')
    return result.stdout


def android_tool(name):
    sdk = Path(os.environ.get('ANDROID_HOME', os.environ.get('ANDROID_SDK_ROOT',
               str(Path.home() / '.local/share/santacruz-tools/android-sdk'))))
    choices = sorted((sdk / 'build-tools').glob('*/' + name), reverse=True)
    if choices:
        return choices[0]
    found = shutil.which(name)
    if found:
        return Path(found)
    raise ValueError('Install Android SDK build-tools containing ' + name + ' before publication.')


def verify_apk(path, item, *, apksigner=None, aapt=None):
    path = Path(path)
    if path.is_symlink() or not path.is_file() or path.stat().st_size != item['bytes'] or digest(path) != item['sha256']:
        raise ValueError('APK bytes differ from the pinned download metadata.')
    output = command([apksigner or android_tool('apksigner'), 'verify', '--verbose', '--print-certs', path])
    certificates = re.findall(r'^Signer #\d+ certificate SHA-256 digest: ([0-9a-fA-F:]+)$', output, re.M)
    if len(certificates) != 1 or certificates[0].replace(':', '').lower() != CERTIFICATE:
        raise ValueError('APK signing certificate differs from the retained distribution certificate.')
    badging = command([aapt or android_tool('aapt2'), 'dump', 'badging', path])
    identity = re.search(r"^package: name='([^']+)' versionCode='(\d+)' versionName='([^']+)'", badging, re.M)
    if (not identity or identity.groups() != (item['package'], str(item['versionCode']), item['version'])
            or re.search(r'^application-debuggable(?:\s|$)', badging, re.M)):
        raise ValueError('APK package/version differs or the APK is debuggable.')
    return {'package': item['package'], 'versionCode': item['versionCode'], 'version': item['version'],
            'certificateSha256': CERTIFICATE, 'sha256': item['sha256']}


def acquire_apk(item, directory, cache):
    local = Path(directory) / item['filename']
    if local.exists():
        return local
    cached = Path(cache) / item['filename']
    # Only the pinned public repository/tag may supply a historical edition.
    with urllib.request.urlopen(release_url(item) + '/' + item['filename'], timeout=120) as response:
        if response.status != 200:
            raise ValueError('Historical APK download failed.')
        with cached.open('wb') as output:
            shutil.copyfileobj(response, output)
    return cached


def verify_public_checksums(item):
    with urllib.request.urlopen(release_url(item) + '/SHA256SUMS', timeout=45) as response:
        content = response.read(1024 * 1024 + 1)
    if len(content) > 1024 * 1024:
        raise ValueError('Published checksum document exceeds its bounded size.')
    matching = [parts[0] for line in content.decode('utf-8').splitlines()
                if len(parts := line.split('  ', 1)) == 2 and parts[1] == item['filename']]
    if matching != [item['sha256']]:
        raise ValueError('Published checksum document differs from the advertised APK.')


def public_bundle(directory, expected):
    directory = Path(directory)
    if any(not p.is_file() or p.is_symlink() for p in directory.iterdir()):
        raise ValueError('Public release payloads must be regular files, without directories or symlinks.')
    if not isinstance(expected, str) or not re.fullmatch('[0-9a-f]{64}', expected) or digest(directory / 'release-manifest.json') != expected:
        raise ValueError('Public release manifest differs from its explicit SHA-256 pin.')
    manifest = read(directory / 'release-manifest.json')
    required = {'schema', 'status', 'distribution', 'sourceSha', 'version', 'package', 'apk',
                'certificates', 'tag', 'assets'}
    if (set(manifest) != required or manifest['schema'] != 1 or manifest['status'] != 'verified'
            or manifest['distribution'] != 'website' or manifest['package'] != PACKAGES['live']
            or manifest['certificates'] != [CERTIFICATE]
            or not re.fullmatch('[0-9a-f]{40}', manifest['sourceSha'])
            or set(manifest['version']) != {'versionName', 'versionCode'}
            or not isinstance(manifest['version']['versionName'], str)
            or not re.fullmatch(r'\d+\.\d+\.\d+', manifest['version']['versionName'])
            or type(manifest['version']['versionCode']) is not int or manifest['version']['versionCode'] < 1
            or manifest['tag'] != 'v' + manifest['version']['versionName']):
        raise ValueError('Invalid public release identity or provenance.')
    apk = filename(manifest['apk'])
    name = manifest['version']['versionName']
    code = manifest['version']['versionCode']
    if (apk not in {f'santa-cruz-modern-{name}-live.apk', f'santa-cruz-modern-{name}-{code}-live.apk'}
            or set(manifest['assets']) != {apk, 'RELEASE-NOTES.md'}):
        raise ValueError('Public assets must contain only the signed live APK and release notes.')
    for name, pin in manifest['assets'].items():
        path = directory / filename(name)
        if path.is_symlink() or not re.fullmatch('[0-9a-f]{64}', pin) or digest(path) != pin:
            raise ValueError('Public release asset differs from the manifest.')
    hashes = manifest['assets'] | {'release-manifest.json': expected}
    sums = ''.join(f'{pin}  {name}\n' for name, pin in sorted(hashes.items()))
    if (directory / 'SHA256SUMS').read_text() != sums:
        raise ValueError('Public SHA256SUMS differs from the manifest.')
    if {p.name for p in directory.iterdir()} != set(hashes) | {'SHA256SUMS'}:
        raise ValueError('Unexpected public files; private reports or signing inputs must not be published.')
    item = dict(filename=apk, sha256=manifest['assets'][apk], bytes=(directory / apk).stat().st_size,
                version=manifest['version']['versionName'], versionCode=manifest['version']['versionCode'],
                package=PACKAGES['live'], tag=manifest['tag'])
    verify_apk(directory / apk, item)
    return manifest, item
