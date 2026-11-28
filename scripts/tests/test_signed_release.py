"""Exercise signing boundaries and immutable public-publication recovery."""
import copy
import base64
import importlib.util
import json
import io
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import release_contract as contract


def load(name, filename):
    spec = importlib.util.spec_from_file_location(name, Path(__file__).resolve().parents[1] / filename)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


publisher = load('site_publisher', 'publish.py')
importer = load('site_importer', 'import-release.py')


class SignedReleaseTest(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.directory = Path(self.temp.name)
        self.apk = self.directory / 'santa-cruz-modern-1.12.3-30-live.apk'
        self.apk.write_bytes(b'fictional signed APK bytes')
        self.item = dict(filename=self.apk.name, version='1.12.3', versionCode=30, tag='v1.12.3',
                         package=contract.PACKAGES['live'], bytes=self.apk.stat().st_size, sha256=contract.digest(self.apk))
        self.signature = 'Signer #1 certificate SHA-256 digest: ' + contract.CERTIFICATE + '\n'
        self.badging = "package: name='com.santacruz.modern' versionCode='30' versionName='1.12.3' platformBuildVersionName='16'\n"
        (self.directory / 'RELEASE-NOTES.md').write_text('Fictional release.\n')
        self.manifest = dict(schema=1, status='verified', distribution='website', sourceSha='a' * 40,
                             version=dict(versionName='1.12.3', versionCode=30), package=contract.PACKAGES['live'],
                             apk=self.apk.name, certificates=[contract.CERTIFICATE], tag='v1.12.3',
                             assets={self.apk.name: self.item['sha256'], 'RELEASE-NOTES.md': contract.digest(self.directory / 'RELEASE-NOTES.md')})
        self.seal()

    def seal(self):
        path = self.directory / 'release-manifest.json'
        path.write_text(json.dumps(self.manifest) + '\n')
        self.pin = contract.digest(path)
        sums = self.manifest['assets'] | {'release-manifest.json': self.pin}
        (self.directory / 'SHA256SUMS').write_text(''.join(f'{pin}  {name}\n' for name, pin in sorted(sums.items())))

    def test_actual_verifier_commands_and_identity_are_required(self):
        with patch.object(contract, 'command', side_effect=[self.signature, self.badging]) as command:
            result = contract.verify_apk(self.apk, self.item, apksigner='/sdk/apksigner', aapt='/sdk/aapt2')
        self.assertEqual(contract.CERTIFICATE, result['certificateSha256'])
        self.assertEqual(['/sdk/apksigner', 'verify', '--verbose', '--print-certs', self.apk], command.call_args_list[0].args[0])
        self.assertEqual(['/sdk/aapt2', 'dump', 'badging', self.apk], command.call_args_list[1].args[0])

    def test_wrong_multiple_or_missing_signer_fails_before_identity_check(self):
        for output in ['', self.signature.replace(contract.CERTIFICATE, 'f' * 64), self.signature + self.signature]:
            with self.subTest(output=output), patch.object(contract, 'command', return_value=output) as command, self.assertRaises(ValueError):
                contract.verify_apk(self.apk, self.item, apksigner='apksigner', aapt='aapt2')
            self.assertEqual(1, command.call_count)

    def test_tool_rejection_of_unsigned_or_corrupt_apk_stops(self):
        with patch.object(contract, 'command', side_effect=ValueError('unsigned')) as command, self.assertRaises(ValueError):
            contract.verify_apk(self.apk, self.item, apksigner='apksigner', aapt='aapt2')
        self.assertEqual(1, command.call_count)

    def test_debug_wrong_package_and_wrong_versions_fail(self):
        for output in [self.badging + 'application-debuggable\n', self.badging.replace('com.santacruz.modern', 'another.package'),
                       self.badging.replace("versionCode='30'", "versionCode='31'"), self.badging.replace("versionName='1.12.3'", "versionName='1.12.4'")]:
            with self.subTest(output=output), patch.object(contract, 'command', side_effect=[self.signature, output]), self.assertRaises(ValueError):
                contract.verify_apk(self.apk, self.item, apksigner='apksigner', aapt='aapt2')

    def test_changed_size_hash_and_symlink_fail_before_tool_execution(self):
        for item in [self.item | {'bytes': 1}, self.item | {'sha256': '0' * 64}]:
            with patch.object(contract, 'command') as command, self.assertRaises(ValueError):
                contract.verify_apk(self.apk, item)
            command.assert_not_called()
        target = self.directory / 'link.apk'
        target.symlink_to(self.apk)
        with patch.object(contract, 'command') as command, self.assertRaises(ValueError):
            contract.verify_apk(target, self.item)
        command.assert_not_called()

    def test_public_payload_is_exact_and_pinned(self):
        with patch.object(contract, 'verify_apk') as verify:
            manifest, item = contract.public_bundle(self.directory, self.pin)
        self.assertEqual(self.manifest, manifest)
        self.assertEqual(self.item, item)
        verify.assert_called_once_with(self.apk, self.item)
        with patch.object(contract, 'verify_apk') as verify, self.assertRaises(ValueError):
            contract.public_bundle(self.directory, '0' * 64)
        verify.assert_not_called()

    def test_extra_private_assets_or_checksum_edits_cannot_be_published(self):
        for name in ['upgrade-test.apk', 'integration.json', 'private-key.p12']:
            path = self.directory / name
            path.write_text('must remain private')
            with patch.object(contract, 'verify_apk') as verify, self.assertRaises(ValueError):
                contract.public_bundle(self.directory, self.pin)
            verify.assert_not_called()
            path.unlink()
        (self.directory / 'SHA256SUMS').write_text('wrong')
        with patch.object(contract, 'verify_apk') as verify, self.assertRaises(ValueError):
            contract.public_bundle(self.directory, self.pin)
        verify.assert_not_called()

    def test_wrong_public_filename_is_rejected_before_import_or_apk_verification(self):
        renamed = self.directory / 'arbitrary-live.apk'
        self.apk.rename(renamed)
        self.manifest['assets'][renamed.name] = self.manifest['assets'].pop(self.apk.name)
        self.manifest['apk'] = renamed.name
        self.seal()
        with patch.object(contract, 'verify_apk') as verify, self.assertRaises(ValueError):
            contract.public_bundle(self.directory, self.pin)
        verify.assert_not_called()

    def test_self_declared_certificate_and_instrumentation_inventory_do_not_override_policy(self):
        original = copy.deepcopy(self.manifest)
        for changed in [{'certificates': ['0' * 64]}, {'assets': original['assets'] | {'upgrade-test.apk': 'f' * 64}},
                        {'apk': '../escape-live.apk'}, {'package': 'com.santacruz.modern.demo'}]:
            self.manifest = original | changed
            self.seal()
            with patch.object(contract, 'verify_apk') as verify, self.assertRaises(ValueError):
                contract.public_bundle(self.directory, self.pin)
            verify.assert_not_called()

    def make_site(self):
        site = self.directory / 'site'
        (site / 'src').mkdir(parents=True)
        (site / 'docs/privacy/app').mkdir(parents=True)
        release = contract.read(contract.ROOT / 'src/release.json')
        # Keep import fixtures independent of whichever app version the site now
        # advertises; the incoming fictional release is always 1.12.3/code 30.
        release.update(version='1.12.2', versionCode=29, tag='v1.12.2-preview.1')
        downloads = {
            edition: dict(filename=f'santa-cruz-modern-1.12.2-{edition}.apk',
                          version='1.12.2', versionCode=29, tag='v1.12.2-preview.1',
                          package=package, bytes=123, sha256='c' * 64)
            for edition, package in contract.PACKAGES.items()
        }
        (site / 'src/release.json').write_text(json.dumps(release))
        (site / 'src/downloads.json').write_text(json.dumps(downloads))
        return site, release, downloads

    def test_import_preserves_historical_demo_and_capture_source(self):
        site, release, downloads = self.make_site()
        with patch.object(importer, 'public_bundle', return_value=(self.manifest, self.item)), patch.object(importer.subprocess, 'run') as build:
            importer.import_release(self.directory, self.pin, root=site)
        updated = contract.read(site / 'src/release.json')
        self.assertEqual(release['installationIllustrations'], updated['installationIllustrations'])
        self.assertEqual(release['walkthroughs'], updated['walkthroughs'])
        actual = contract.read(site / 'src/downloads.json')
        self.assertEqual(downloads['demo'], actual['demo'])
        self.assertEqual(self.item, actual['live'])
        self.assertEqual(self.pin, updated['publicManifestSHA256'])
        self.assertEqual(self.manifest['sourceSha'], updated['appSourceCommit'])
        build.assert_called_once_with(['python3', 'scripts/build.py'], cwd=site, check=True)

    def test_import_rejects_downgrade_and_version_code_reuse_without_mutation(self):
        site, release, downloads = self.make_site()
        before = (site / 'src/downloads.json').read_bytes()
        for item in [self.item | {'versionCode': 1}, self.item | {'versionCode': 29}, self.item | {'version': '1.0.0'}]:
            with patch.object(importer, 'public_bundle', return_value=(self.manifest, item)), patch.object(importer.subprocess, 'run') as build, self.assertRaises(ValueError):
                importer.import_release(self.directory, self.pin, root=site)
            build.assert_not_called()
            self.assertEqual(before, (site / 'src/downloads.json').read_bytes())

    def test_incomplete_privacy_export_fails_before_metadata_mutation(self):
        site, _, _ = self.make_site()
        privacy = self.directory / 'privacy'
        privacy.mkdir()
        before = (site / 'src/release.json').read_bytes()
        with patch.object(importer, 'public_bundle', return_value=(self.manifest, self.item)), self.assertRaises(ValueError):
            importer.import_release(self.directory, self.pin, privacy, root=site)
        self.assertEqual(before, (site / 'src/release.json').read_bytes())

    def assets(self):
        return [self.directory / name for name in [self.apk.name, 'RELEASE-NOTES.md', 'release-manifest.json', 'SHA256SUMS']]

    def remote(self, paths):
        return dict(id=1, draft=False, prerelease=True, assets=[dict(name=p.name, state='uploaded', size=p.stat().st_size,
                    digest='sha256:' + contract.digest(p)) for p in paths])

    def test_published_and_partial_draft_assets_have_immutable_hash_size_inventory(self):
        paths = self.assets()
        record = self.remote(paths)
        self.assertEqual([], publisher.compare_assets(record, paths))
        for key, value in [('size', 0), ('digest', 'sha256:' + '0' * 64), ('state', 'new')]:
            changed = copy.deepcopy(record)
            changed['assets'][0][key] = value
            with self.subTest(field=key), self.assertRaises(ValueError):
                publisher.compare_assets(changed, paths)
        with self.assertRaises(ValueError):
            publisher.compare_assets(record | {'assets': record['assets'][:-1]}, paths)
        self.assertEqual([paths[-1]], publisher.compare_assets(record | {'assets': record['assets'][:-1]}, paths, allow_missing=True))
        with self.assertRaises(ValueError):
            publisher.compare_assets(record | {'assets': record['assets'] + [{'name': 'private.p12'}]}, paths, allow_missing=True)

    def test_retry_reuses_verified_public_tag_without_pushing_it_again(self):
        paths = self.assets()
        with patch.object(publisher, 'current_release', return_value=self.remote(paths)), patch.object(publisher, 'remote_tag', return_value='a' * 40), \
                patch.object(publisher, 'verify_tag_metadata') as verify, patch.object(publisher, 'gh') as gh, patch.object(publisher.subprocess, 'run') as mutate:
            publisher.publish_assets('v1.12.3', paths, 'b' * 40)
        verify.assert_called_once_with('a' * 40)
        gh.assert_not_called()
        mutate.assert_not_called()

    def test_conflicting_tag_or_published_asset_blocks_all_writes(self):
        paths = self.assets()
        with patch.object(publisher, 'current_release', return_value=self.remote(paths)), patch.object(publisher, 'remote_tag', return_value='a' * 40), \
                patch.object(publisher, 'verify_tag_metadata', side_effect=ValueError('different source')), patch.object(publisher, 'gh') as gh, \
                patch.object(publisher.subprocess, 'run') as mutate, self.assertRaises(ValueError):
            publisher.publish_assets('v1.12.3', paths, 'b' * 40)
        gh.assert_not_called()
        mutate.assert_not_called()
        record = self.remote(paths)
        record['assets'][0]['digest'] = 'sha256:' + '0' * 64
        with patch.object(publisher, 'current_release', return_value=record), patch.object(publisher, 'remote_tag', return_value='b' * 40), \
                patch.object(publisher, 'gh') as gh, patch.object(publisher.subprocess, 'run') as mutate, self.assertRaises(ValueError):
            publisher.publish_assets('v1.12.3', paths, 'b' * 40)
        gh.assert_not_called()
        mutate.assert_not_called()

    def test_dry_run_reads_without_writing_tag_release_or_assets(self):
        with patch.object(publisher, 'current_release', return_value=None), patch.object(publisher, 'remote_tag', return_value=None), \
                patch.object(publisher, 'gh') as gh, patch.object(publisher.subprocess, 'run') as mutate:
            publisher.publish_assets('v1.12.3', self.assets(), 'b' * 40, dry_run=True)
        gh.assert_not_called()
        mutate.assert_not_called()

    def test_uncertain_create_does_not_blindly_retry_or_upload(self):
        with patch.object(publisher, 'current_release', return_value=None), patch.object(publisher, 'remote_tag', return_value='b' * 40), \
                patch.object(publisher, 'gh', side_effect=RuntimeError('uncertain create')) as gh, self.assertRaises(RuntimeError):
            publisher.publish_assets('v1.12.3', self.assets(), 'b' * 40)
        self.assertEqual(1, gh.call_count)
        self.assertEqual(('release', 'create'), gh.call_args.args[:2])

    def test_domain_and_pages_source_are_checked(self):
        valid = dict(source={'branch': 'main', 'path': '/docs'}, build_type='legacy', cname='bsc.apps.bluegrain.org')
        with patch.object(publisher, 'api', return_value=valid):
            publisher.check_pages()
        for changed in [{'cname': None}, {'build_type': 'workflow'}, {'source': {'branch': 'other', 'path': '/docs'}}]:
            with patch.object(publisher, 'api', return_value=valid | changed), self.assertRaises(ValueError):
                publisher.check_pages()

    def test_existing_tag_must_pin_the_same_manifest_app_source_and_live_identity(self):
        site, release, downloads = self.make_site()
        release.update(publicManifestSHA256=self.pin)
        (site / 'src/release.json').write_text(json.dumps(release))
        def response(args, changed=None):
            value = release if 'release.json' in args[-1] else downloads
            if changed and 'release.json' in args[-1]:
                value = value | changed
            return json.dumps({'content': base64.b64encode(json.dumps(value).encode()).decode()})
        with patch.object(publisher, 'ROOT', site), patch.object(publisher, 'gh', side_effect=lambda *args: response(args)):
            publisher.verify_tag_metadata('a' * 40)
        for changed in [{'publicManifestSHA256': '0' * 64}, {'appSourceCommit': 'b' * 40}, {'signingCertificateSHA256': 'f' * 64}]:
            with patch.object(publisher, 'ROOT', site), patch.object(publisher, 'gh', side_effect=lambda *args: response(args, changed)), self.assertRaises(ValueError):
                publisher.verify_tag_metadata('a' * 40)

    def test_pages_mismatch_blocks_before_public_asset_mutation(self):
        site, release, downloads = self.make_site()
        release.update(publicManifestSHA256=self.pin, appSourceCommit=self.manifest['sourceSha'])
        downloads['live'] = self.item
        (site / 'src/release.json').write_text(json.dumps(release))
        (site / 'src/downloads.json').write_text(json.dumps(downloads))
        def gh(*args):
            return json.dumps({'visibility': 'PUBLIC'}) if args[:2] == ('repo', 'view') else 'a' * 40
        def git(command, **kwargs):
            return '' if command[1] == 'status' else 'b' * 40
        with patch.object(publisher, 'ROOT', site), patch.object(publisher, 'gh', side_effect=gh), \
                patch.object(publisher.subprocess, 'run'), patch.object(publisher.subprocess, 'check_output', side_effect=git), \
                patch.object(publisher, 'public_bundle', return_value=(self.manifest, self.item)), \
                patch.object(publisher, 'acquire_apk', return_value=self.apk), patch.object(publisher, 'verify_apk'), \
                patch.object(publisher, 'check_pages', side_effect=ValueError('wrong domain')), patch.object(publisher, 'publish_assets') as assets, \
                patch.object(sys, 'argv', ['publish.py', '--apk-directory', str(self.directory)]), self.assertRaises(ValueError):
            publisher.main()
        assets.assert_not_called()

    def test_anonymous_published_checksum_must_match_once(self):
        line = self.item['sha256'] + '  ' + self.item['filename'] + '\n'
        with patch.object(contract.urllib.request, 'urlopen', return_value=io.BytesIO(line.encode())):
            contract.verify_public_checksums(self.item)
        for content in [b'', line.replace(self.item['sha256'], '0' * 64).encode(), (line + line).encode()]:
            with patch.object(contract.urllib.request, 'urlopen', return_value=io.BytesIO(content)), self.assertRaises(ValueError):
                contract.verify_public_checksums(self.item)


if __name__ == '__main__':
    unittest.main()
