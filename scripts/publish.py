#!/usr/bin/env python3
"""Verify signed downloads, publish immutable public assets, then deploy the site."""
import argparse
import base64
import concurrent.futures
import json
from pathlib import Path
import subprocess
import tempfile
import time
import urllib.parse
import urllib.request
from release_contract import ROOT, REPO, SITE, acquire_apk, digest, metadata, public_bundle, read, verify_apk, verify_public_checksums


def gh(*args):
    result = subprocess.run(['gh', *map(str, args)], cwd=ROOT, capture_output=True, text=True, timeout=300)
    if result.returncode:
        raise RuntimeError('GitHub operation failed; reconcile remote state before retrying: ' + ' '.join(map(str, args[:2])))
    return result.stdout


def api(endpoint, method='GET', value=None, *, allow_conflict=False):
    argv = ['gh', 'api', 'repos/' + REPO + '/' + endpoint, '--method', method]
    if value is None:
        result = subprocess.run(argv, cwd=ROOT, capture_output=True, text=True, timeout=120)
    else:
        result = subprocess.run(argv + ['--input', '-'], input=json.dumps(value), cwd=ROOT,
                                capture_output=True, text=True, timeout=120)
    if result.returncode:
        if allow_conflict and 'HTTP 409' in result.stderr:
            # A branch push may already have queued the same Pages build.
            return {}
        raise RuntimeError('GitHub API operation failed; reconcile before retrying: ' + endpoint)
    return json.loads(result.stdout)


def current_release(tag):
    # Include drafts in authenticated inventory; a failed read must not become a create.
    pages = json.loads(gh('api', '--paginate', '--slurp', f'repos/{REPO}/releases?per_page=100'))
    matches = [r for page in pages for r in page if r['tag_name'] == tag]
    if len(matches) > 1:
        raise ValueError('Duplicate release tag inventory.')
    return matches[0] if matches else None


def compare_assets(release, paths, *, allow_missing=False):
    by_name = {asset['name']: asset for asset in release['assets']}
    expected = {path.name for path in paths}
    if len(by_name) != len(release['assets']) or set(by_name) - expected:
        raise ValueError('Unexpected public release assets; never overwrite or broaden the allowlist.')
    missing = []
    for path in paths:
        remote = by_name.get(path.name)
        if remote is None:
            missing.append(path)
        elif (remote.get('state') != 'uploaded' or remote.get('size') != path.stat().st_size
                or remote.get('digest') != 'sha256:' + digest(path)):
            raise ValueError('Existing release asset conflicts with verified bytes: ' + path.name)
    if missing and not allow_missing:
        raise ValueError('Existing public release is incomplete.')
    return missing


def remote_tag(tag):
    output = subprocess.check_output(['git', 'ls-remote', '--tags', 'origin', 'refs/tags/' + tag], cwd=ROOT, text=True)
    rows = output.splitlines()
    if len(rows) > 1:
        raise ValueError('Ambiguous release tag.')
    return rows[0].split()[0] if rows else None


def verify_tag_metadata(commit):
    def tagged(name):
        value = json.loads(gh('api', f'repos/{REPO}/contents/src/{name}?ref={commit}'))
        return json.loads(base64.b64decode(value['content'], validate=False))
    local = read(ROOT / 'src/release.json')
    remote = tagged('release.json')
    keys = ('version', 'versionCode', 'tag', 'appSourceCommit', 'signingCertificateSHA256', 'publicManifestSHA256')
    if any(remote.get(key) != local.get(key) for key in keys):
        raise ValueError('Existing public tag records a different signed release.')
    if metadata(tagged('downloads.json'), remote)['live'] != metadata(read(ROOT / 'src/downloads.json'), local)['live']:
        raise ValueError('Existing public tag records different live download bytes.')


def publish_assets(tag, paths, expected_commit, *, dry_run=False, stable=False):
    release = current_release(tag)
    existing_tag = remote_tag(tag)
    if existing_tag and existing_tag != expected_commit:
        # An earlier upload can succeed before its site push. Recreated commits
        # can have a different timestamp; verify release identity and retain the tag.
        verify_tag_metadata(existing_tag)
    if release:
        missing = compare_assets(release, paths, allow_missing=release['draft'])
        if release['prerelease'] != (not stable):
            raise ValueError('Existing public release channel conflicts with this request.')
        if not existing_tag:
            raise ValueError('Existing release is missing its immutable source tag.')
    else:
        missing = paths
    if dry_run:
        return
    if not existing_tag:
        subprocess.run(['git', 'push', 'origin', f'{expected_commit}:refs/tags/{tag}'], cwd=ROOT, check=True)
    if release is None:
        args = ['release', 'create', tag, '--repo', REPO, '--verify-tag', '--draft',
                '--title', 'Santa Cruz Modern ' + tag[1:], '--notes-file', next(p for p in paths if p.name == 'RELEASE-NOTES.md')]
        if not stable:
            args += ['--prerelease']
        gh(*args)
        release = current_release(tag)
        if release is None or not release['draft']:
            raise ValueError('Created release state could not be reconciled; stop and inspect.')
        missing = compare_assets(release, paths, allow_missing=True)
    if missing:
        gh('release', 'upload', tag, *missing, '--repo', REPO)
    release = current_release(tag)
    compare_assets(release, paths)
    if release['draft']:
        gh('release', 'edit', tag, '--repo', REPO, '--draft=false', '--latest=' + str(stable).lower())
        release = current_release(tag)
        if release['draft'] or release['prerelease'] != (not stable):
            raise ValueError('Publication outcome is uncertain; reconcile without reuploading.')
        compare_assets(release, paths)


def check_pages():
    page = api('pages')
    if page.get('source') != {'branch': 'main', 'path': '/docs'} or page.get('build_type') != 'legacy':
        raise ValueError('Configure GitHub Pages main:/docs before publishing this site.')
    if page.get('cname') != urllib.parse.urlsplit(SITE).hostname:
        raise ValueError('GitHub Pages custom domain differs from the reviewed site origin.')


def deployment(expected_commit):
    check_pages()
    subprocess.run(['git', 'push', 'origin', f'{expected_commit}:refs/heads/main'], cwd=ROOT, check=True)
    api('pages/builds', 'POST', allow_conflict=True)
    deadline = time.monotonic() + 300
    while time.monotonic() < deadline:
        build = api('pages/builds/latest')
        if build['status'] == 'built' and build.get('commit') == expected_commit:
            return
        if build['status'] == 'errored':
            raise ValueError('GitHub Pages build failed; inspect its retained error.')
        time.sleep(5)
    raise ValueError('Pages build is pending; resume verification without rebuilding APKs.')


def verify_documents(expected_commit):
    def check(path):
        relative = path.relative_to(ROOT / 'docs').as_posix()
        url = SITE + '/' + urllib.parse.quote(relative) + '?v=' + expected_commit[:12]
        with urllib.request.urlopen(url, timeout=45) as response:
            if response.status != 200:
                raise ValueError('Anonymous site response failed.')
            import hashlib
            hasher = hashlib.sha256()
            while block := response.read(1024 * 1024):
                hasher.update(block)
        if hasher.hexdigest() != digest(path):
            raise ValueError('Anonymous deployed file differs: ' + relative)
    files = [path for path in (ROOT / 'docs').rglob('*') if path.is_file() and not path.name.startswith('.')]
    with concurrent.futures.ThreadPoolExecutor(max_workers=8) as pool:
        list(pool.map(check, files))
    print('Anonymous deployed files matched:', len(files))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--apk-directory', type=Path, required=True)
    parser.add_argument('--website-only', action='store_true')
    parser.add_argument('--dry-run', action='store_true', help='Verify local and remote inputs without any remote writes.')
    parser.add_argument('--stable', action='store_true')
    parser.add_argument('--verify-only', action='store_true', help='Resume anonymous verification without publication or deployment writes.')
    parser.add_argument('--receipt', type=Path, help='Retain public source and signature verification identities outside the payload directory.')
    args = parser.parse_args()
    subprocess.run(['python3', 'scripts/check.py'], cwd=ROOT, check=True)
    info = json.loads(gh('repo', 'view', REPO, '--json', 'visibility'))
    if info['visibility'] != 'PUBLIC':
        raise ValueError('Website publication requires the configured public repository.')
    if subprocess.check_output(['git', 'status', '--porcelain'], cwd=ROOT, text=True):
        raise ValueError('Commit verified website source and generated docs before publication.')
    expected_commit = subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=ROOT, text=True).strip()
    current_main = gh('api', f'repos/{REPO}/git/ref/heads/main', '--jq', '.object.sha').strip()
    subprocess.run(['git', 'merge-base', '--is-ancestor', current_main, expected_commit], cwd=ROOT, check=True)
    release = read(ROOT / 'src/release.json')
    downloads = metadata(read(ROOT / 'src/downloads.json'), release)
    paths = []
    if not args.website_only:
        pin = release.get('publicManifestSHA256')
        if not pin:
            raise ValueError('Import a manifest-pinned signed public release before publishing new APKs.')
        manifest, live = public_bundle(args.apk_directory, pin)
        if live != downloads['live'] or manifest['sourceSha'] != release['appSourceCommit']:
            raise ValueError('Imported website metadata differs from the verified public release.')
        paths = [args.apk_directory / name for name in sorted(set(manifest['assets']) | {'release-manifest.json', 'SHA256SUMS'})]
    with tempfile.TemporaryDirectory(prefix='bsc-public-verification-') as temporary:
        for item in downloads.values():
            verify_apk(acquire_apk(item, args.apk_directory, temporary), item)
        if args.website_only:
            for item in downloads.values():
                existing = current_release(item['tag'])
                if existing is None or existing['draft']:
                    raise ValueError('Every advertised APK must already be publicly downloadable.')
                matches = [a for a in existing['assets'] if a['name'] == item['filename']]
                if len(matches) != 1 or matches[0]['size'] != item['bytes'] or matches[0].get('digest') != 'sha256:' + item['sha256']:
                    raise ValueError('Existing advertised release differs from its pinned bytes.')
                verify_public_checksums(item)
        elif not args.verify_only:
            if not args.dry_run:
                check_pages()
            publish_assets(release['tag'], paths, expected_commit, dry_run=args.dry_run, stable=args.stable)
    if args.dry_run:
        print('Dry run passed: all advertised APK signatures, identity and bytes verified; no remote writes.')
        return
    if not args.verify_only:
        deployment(expected_commit)
    verify_documents(expected_commit)
    with tempfile.TemporaryDirectory(prefix='bsc-anonymous-downloads-') as temporary:
        for item in downloads.values():
            verify_apk(acquire_apk(item, temporary, temporary), item)
            verify_public_checksums(item)
    print(SITE + '/')
    print('Anonymous pages, media, privacy and signed APK downloads verified.')
    receipt = dict(site=SITE + '/', websiteCommit=expected_commit, publicTag=release['tag'],
                   publicTagCommit=remote_tag(release['tag']), appSourceCommit=release['appSourceCommit'],
                   publicManifestSHA256=release.get('publicManifestSHA256'),
                   signedDownloads=downloads, anonymousVerification='passed')
    if args.receipt:
        args.receipt.write_text(json.dumps(receipt, indent=2) + '\n')
    print(json.dumps(receipt, sort_keys=True))


if __name__ == '__main__':
    main()
