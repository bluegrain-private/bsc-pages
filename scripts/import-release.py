#!/usr/bin/env python3
"""Import only verified public bytes; preserve the historical demo and media pins."""
import argparse
import json
from pathlib import Path
import shutil
import subprocess
from release_contract import ROOT, CERTIFICATE, metadata, public_bundle, read


def import_release(directory, expected, privacy_directory=None, *, root=ROOT):
    manifest, live = public_bundle(directory, expected)
    release = read(root / 'src/release.json')
    downloads = metadata(read(root / 'src/downloads.json'), release)
    current = downloads['live']
    incoming = (live['versionCode'], tuple(map(int, live['version'].split('.'))))
    previous = (current['versionCode'], tuple(map(int, current['version'].split('.'))))
    if incoming < previous or (live['versionCode'] == current['versionCode'] and live != current):
        raise ValueError('A published Android version cannot be downgraded or reused for different bytes.')
    if incoming > previous and (live['versionCode'] <= current['versionCode']
            or tuple(map(int, live['version'].split('.'))) <= tuple(map(int, current['version'].split('.')))):
        raise ValueError('Both Android version name and code must advance.')
    privacy = None
    if privacy_directory is not None:
        privacy = Path(privacy_directory)
        expected_files = {f'{lang}.html' for lang in ('es', 'en', 'de', 'fr', 'ru', 'uk', 'pt')} | {'index.html'}
        if {p.name for p in privacy.iterdir()} != expected_files or any(not p.is_file() or p.is_symlink() for p in privacy.iterdir()):
            raise ValueError('Privacy export must contain exactly the seven localized pages and index.html.')
    downloads['live'] = live
    release.update(version=live['version'], versionCode=live['versionCode'], tag=live['tag'],
                   appSourceRepository='https://github.com/bluegrain-private/bsc',
                   appSourceCommit=manifest['sourceSha'], appSourceTag=manifest['tag'],
                   signingCertificateSHA256=CERTIFICATE, publicManifestSHA256=expected)
    for name, value in [('release.json', release), ('downloads.json', downloads)]:
        (root / 'src' / name).write_text(json.dumps(value, indent=2) + '\n')
    shutil.copyfile(Path(directory) / 'RELEASE-NOTES.md', root / 'RELEASE-NOTES.md')
    if privacy:
        for path in privacy.iterdir():
            shutil.copyfile(path, root / 'docs/privacy/app' / path.name)
    subprocess.run(['python3', 'scripts/build.py'], cwd=root, check=True)
    return manifest


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--directory', type=Path, required=True)
    parser.add_argument('--manifest-sha256', required=True)
    parser.add_argument('--privacy-directory', type=Path)
    args = parser.parse_args()
    import_release(args.directory, args.manifest_sha256, args.privacy_directory)
    print('Imported the signature-verified live release; demo and capture provenance remain pinned.')


if __name__ == '__main__':
    main()
