"""Packaging, installers, release workflows and open-source files stay consistent and safe."""

import importlib.util
import io
import re
import unittest
from pathlib import Path
from unittest.mock import patch

import yaml

from receitas.system.desktop import APP_ID
from receitas.update.release import NATIVE_ASSETS

ROOT = Path(__file__).resolve().parent.parent
WORKFLOWS = ROOT / '.github' / 'workflows'
spec = importlib.util.spec_from_file_location('installer_build', ROOT / 'installer' / 'build.py')
build = importlib.util.module_from_spec(spec)
spec.loader.exec_module(build)


def workflow(name):
    data = yaml.safe_load((WORKFLOWS / name).read_text(encoding='utf-8'))
    data['on'] = data.pop(True, data.get('on'))  # YAML 1.1 reads the key "on" as True
    return data


def steps(data):
    for job in data['jobs'].values():
        yield from job.get('steps', [])


class InnoSetupTests(unittest.TestCase):
    def setUp(self):
        raw = (ROOT / 'installer' / 'windows' / 'esquematizador.iss').read_bytes()
        self.raw = raw
        self.text = raw.decode('utf-8-sig')

    def setting(self, key):
        match = re.search(rf'^{key}=(.*)$', self.text, re.M)
        return match.group(1).strip() if match else None

    def test_encoding_is_utf8_with_bom_and_windows_line_endings(self):
        self.assertTrue(self.raw.startswith(b'\xef\xbb\xbf'), 'Inno Setup needs the BOM to read accents')
        self.assertIn(b'\r\n', self.raw)
        privacy = (ROOT / 'installer' / 'windows' / 'privacidade.txt').read_bytes()
        self.assertTrue(privacy.startswith(b'\xef\xbb\xbf'))

    def test_installs_for_the_user_without_admin_password(self):
        self.assertEqual(self.setting('PrivilegesRequired'), 'lowest')
        self.assertEqual(self.setting('DefaultDirName'), r'{localappdata}\Programs\Esquematizador')
        self.assertEqual(self.setting('UsePreviousAppDir'), 'yes')

    def test_upgrades_and_uninstall_entry(self):
        self.assertEqual(self.setting('AppId'), '{{74304290-27E4-4B3E-873F-6D823EC0678A}')
        self.assertEqual(self.setting('UninstallDisplayName'), '{#AppName}')
        self.assertIn('Type: filesandordirs; Name: "{app}\\_internal"', self.text)

    def test_portuguese_privacy_page_and_names(self):
        self.assertIn('compiler:Languages\\BrazilianPortuguese.isl', self.text)
        self.assertEqual(self.setting('InfoBeforeFile'), 'privacidade.txt')
        self.assertEqual(self.setting('OutputBaseFilename') + '.exe', NATIVE_ASSETS['windows'])
        self.assertEqual(self.setting('VersionInfoProductName'), 'Esquematizador')
        self.assertIn(f'#define AppUserModelID "{APP_ID}"', self.text)
        self.assertIn('Opções avançadas', self.text)

    def test_update_form_is_visible_and_short(self):
        self.assertIn("ExpandConstant('{param:update|0}') = '1'", self.text)
        for page in ('wpWelcome', 'wpInfoBefore', 'AdvancedPage.ID', 'wpSelectDir', 'wpSelectTasks'):
            self.assertIn(page, self.text.split('function ShouldSkipPage')[1].split('end;')[0])
        self.assertIn("CustomMessage('UpdateReady')", self.text)  # "Clique em Instalar"
        self.assertIn('postinstall skipifsilent; Check: not ShouldRelaunch', self.text)  # never opens twice

    def test_antivirus_hygiene(self):
        # Standard, non-solid compression (maximum solid packing looks like a packer to heuristics)
        # and complete version information, consistent with the program's own.
        self.assertEqual(self.setting('Compression'), 'lzma2')
        self.assertEqual(self.setting('SolidCompression'), 'no')
        for key in (
            'VersionInfoCompany',
            'VersionInfoCopyright',
            'VersionInfoDescription',
            'VersionInfoProductName',
            'VersionInfoVersion',
            'VersionInfoProductVersion',
            'VersionInfoOriginalFileName',
        ):
            self.assertTrue(self.setting(key), key)
        self.assertEqual(self.setting('VersionInfoCompany'), self.setting('AppPublisher'))
        self.assertEqual(self.setting('VersionInfoOriginalFileName'), NATIVE_ASSETS['windows'])

    def test_silent_update_reopens_the_app(self):
        self.assertIn("ExpandConstant('{param:relaunch|0}') = '1'", self.text)
        self.assertIn('Check: ShouldRelaunch', self.text)
        self.assertEqual(self.setting('CloseApplications'), 'yes')
        self.assertEqual(self.setting('RestartApplications'), 'yes')
        self.assertIn('procedure DeinitializeSetup', self.text)  # a failed update reopens the old version


class PyInstallerTests(unittest.TestCase):
    def test_onedir_without_upx(self):
        text = (ROOT / 'installer' / 'esquematizador.spec').read_text(encoding='utf-8')
        self.assertIn('exclude_binaries=True', text, '--onedir layout')
        self.assertIn('COLLECT(', text)
        self.assertEqual(text.count('upx=False'), 2)
        self.assertNotIn('upx=True', text)
        self.assertNotIn('onefile', text.replace('never --onefile', ''))

    def test_windows_version_info_names_the_product(self):
        info = build.windows_version_info('3.2.0')
        self.assertIn("StringStruct('ProductName', 'Esquematizador')", info)
        self.assertIn("StringStruct('ProductVersion', '3.2.0')", info)
        self.assertIn('filevers=(3, 2, 0, 0)', info)
        self.assertIn('Elly (lkotlarenko)', info)

    def test_artifact_names_match_the_updater(self):
        self.assertEqual(build.WINDOWS_INSTALLER, NATIVE_ASSETS['windows'])
        self.assertEqual(build.MACOS_INSTALLER, NATIVE_ASSETS['macos'])
        self.assertEqual(build.LINUX_APPIMAGE, NATIVE_ASSETS['appimage'])

    def test_build_tools_are_pinned_and_verified(self):
        for url, digest in (build.APPIMAGETOOL, build.APPIMAGE_RUNTIME):
            self.assertTrue(url.startswith('https://github.com/'))
            self.assertNotIn('continuous', url)
            self.assertRegex(digest, r'^[0-9a-f]{64}$')

    def test_pinned_download_with_wrong_checksum_is_rejected(self):
        import tempfile

        with tempfile.TemporaryDirectory() as d, patch.object(build.urllib.request, 'urlopen') as urlopen:
            urlopen.return_value.__enter__.return_value = io.BytesIO(b'tampered')
            with self.assertRaises(SystemExit):
                build.fetch_pinned('https://example.test/tool', '0' * 64, Path(d) / 'tool')
            self.assertFalse((Path(d) / 'tool').exists())


class BootloaderTests(unittest.TestCase):
    def test_windows_build_compiles_pyinstallers_starter_from_source(self):
        windows = workflow('package.yml')['jobs']['windows']['steps']
        names = [step.get('name', '') for step in windows]
        compile_step = next(step for step in windows if 'starter program from source' in step.get('name', ''))
        self.assertEqual(compile_step['env']['PYINSTALLER_COMPILE_BOOTLOADER'], '1')
        self.assertIn('--no-binary pyinstaller', compile_step['run'])
        self.assertIn('--require-hashes', compile_step['run'])
        self.assertIn('bootloader-check', compile_step['run'])
        self.assertLess(names.index(compile_step['name']), names.index('Build the program folder (--onedir)'))

    def test_bootloader_check_refuses_the_prebuilt_starter(self):
        import os
        import tempfile
        import time
        import types

        with tempfile.TemporaryDirectory() as d:
            package = Path(d) / 'PyInstaller'
            folder = package / 'bootloader' / 'Windows-64bit-intel'
            folder.mkdir(parents=True)
            for name in ('run.exe', 'runw.exe'):
                (folder / name).write_bytes(b'MZ')
            fake = types.SimpleNamespace(__file__=str(package / '__init__.py'))
            with patch.dict('sys.modules', {'PyInstaller': fake}):
                build.bootloader_check()  # just compiled: fine
                old = time.time() - 3 * 24 * 3600
                for name in ('run.exe', 'runw.exe'):
                    os.utime(folder / name, (old, old))
                with self.assertRaises(SystemExit):
                    build.bootloader_check()

    def test_busy_disk_image_tool_is_tried_again(self):
        import subprocess

        calls = []

        def flaky():
            calls.append(1)
            if len(calls) < 3:
                raise subprocess.CalledProcessError(1, 'hdiutil')
            return 'ok'

        self.assertEqual(build.retry(flaky, tries=4, wait=0, sleep=lambda s: None), 'ok')
        self.assertEqual(len(calls), 3)
        with self.assertRaises(subprocess.CalledProcessError):
            build.retry(
                lambda: flaky() if False else (_ for _ in ()).throw(subprocess.CalledProcessError(1, 'x')),
                tries=2,
                wait=0,
                sleep=lambda s: None,
            )

    def test_lock_has_the_source_release_to_compile_from(self):
        text = (ROOT / 'installer' / 'requirements-build.lock').read_text(encoding='utf-8')
        block = text.split('pyinstaller==', 1)[1].split('\n\n')[0]
        self.assertGreaterEqual(block.count('--hash=sha256:'), 2)


class SignPathReadinessTests(unittest.TestCase):
    def test_artifact_configurations_sign_our_own_programs(self):
        import xml.etree.ElementTree as ET

        ns = '{http://signpath.io/artifact-configuration/v1}'
        for file, program in (
            ('program.xml', 'Esquematizador.exe'),
            ('installer.xml', NATIVE_ASSETS['windows']),
        ):
            with self.subTest(file=file):
                root = ET.parse(ROOT / 'installer' / 'signpath' / file).getroot()
                self.assertEqual(root.tag, ns + 'artifact-configuration')
                pe = root.find(f'{ns}zip-file/{ns}pe-file')
                self.assertEqual(pe.get('path'), program)
                self.assertIsNotNone(pe.find(ns + 'authenticode-sign'))

    def test_false_positive_steps_are_documented(self):
        text = (ROOT / 'docs' / 'TESTING.md').read_text(encoding='utf-8')
        self.assertIn('https://www.microsoft.com/wdsi/filesubmission', text)
        self.assertIn('Incorrectly detected as malware', text)
        self.assertIn('installer/signpath/program.xml', text)


class LinuxDesktopTests(unittest.TestCase):
    def test_desktop_entry_and_apprun(self):
        entry = (ROOT / 'installer' / 'linux' / 'esquematizador.desktop').read_text(encoding='utf-8')
        for line in ('Type=Application', 'Exec=Esquematizador %U', 'Icon=esquematizador', 'Terminal=false'):
            self.assertIn(line, entry)
        apprun = (ROOT / 'installer' / 'linux' / 'AppRun').read_text(encoding='utf-8')
        self.assertTrue(apprun.startswith('#!/bin/sh'))
        self.assertIn('usr/bin/Esquematizador', apprun)


class LockFileTests(unittest.TestCase):
    def requirements(self, path):
        text = (ROOT / path).read_text(encoding='utf-8')
        return [line for line in text.splitlines() if re.match(r'^[a-z0-9]', line)], text

    def test_every_dependency_is_pinned_with_hashes(self):
        for path in ('requirements.lock', 'installer/requirements-build.lock'):
            lines, text = self.requirements(path)
            self.assertTrue(lines, path)
            for line in lines:
                self.assertRegex(line, r'^[A-Za-z0-9._-]+==[^ ;]+', f'{path}: {line}')
            self.assertGreaterEqual(text.count('--hash=sha256:'), len(lines))

    def test_runtime_lock_covers_the_requirements(self):
        try:
            import tomllib
        except ImportError:  # Python 3.10
            self.skipTest('tomllib needs Python 3.11+')

        locked = {line.split('==')[0].lower() for line in self.requirements('requirements.lock')[0]}
        project = tomllib.loads((ROOT / 'pyproject.toml').read_text(encoding='utf-8'))['project']
        wanted = project['dependencies'] + project['optional-dependencies']['transcript']
        for line in wanted:
            name = re.split(r'[<>=!~ \[]', line.strip())[0].lower()
            self.assertIn(name.replace('_', '-'), locked)
        self.assertIn(
            'pyinstaller==', (ROOT / 'installer' / 'requirements-build.lock').read_text(encoding='utf-8')
        )


class WorkflowTests(unittest.TestCase):
    def test_every_action_is_pinned_to_a_commit(self):
        for path in WORKFLOWS.glob('*.yml'):
            data = workflow(path.name)
            for job in data['jobs'].values():
                for step in job.get('steps', []):
                    uses = step.get('uses')
                    if uses and not uses.startswith('./'):
                        self.assertRegex(uses, r'@[0-9a-f]{40}$', f'{path.name}: {uses}')

    def test_secrets_never_appear_in_if_conditions(self):
        for path in WORKFLOWS.glob('*.yml'):
            for match in re.finditer(r'^\s*if:\s*(.*)$', path.read_text(encoding='utf-8'), re.M):
                self.assertNotIn('secrets.', match.group(1), f'{path.name}: GitHub rejects secrets in if:')

    def test_signing_is_optional_and_gated(self):
        data = workflow('package.yml')
        windows = data['jobs']['windows']
        self.assertIn("secrets.SIGNPATH_API_TOKEN != ''", windows['env']['SIGNING'])
        self.assertIn('inputs.sign', windows['env']['SIGNING'])
        signing = [
            s
            for s in windows['steps']
            if 'signpath/github-action-submit-signing-request' in s.get('uses', '')
        ]
        self.assertEqual(len(signing), 2, 'program folder and installer')
        for step in signing:
            self.assertEqual(step['if'], "env.SIGNING == 'true'")
            for key in (
                'organization-id',
                'project-slug',
                'signing-policy-slug',
                'artifact-configuration-slug',
            ):
                self.assertIn('vars.SIGNPATH_', step['with'][key])
            self.assertTrue(step['with']['wait-for-completion'])
        self.assertNotIn('--onefile', (WORKFLOWS / 'package.yml').read_text(encoding='utf-8'))

    def test_installers_build_on_github_hosted_runners_with_locked_dependencies(self):
        data = workflow('package.yml')
        for name, job in data['jobs'].items():
            self.assertNotIn('self-hosted', str(job['runs-on']), name)
            installs = [s['run'] for s in job['steps'] if 'pip install' in s.get('run', '')]
            self.assertTrue(installs and all('--require-hashes' in cmd for cmd in installs), name)

    def test_release_order_and_published_files(self):
        data = workflow('release.yml')
        jobs = data['jobs']
        self.assertEqual(jobs['checks']['needs'], 'verify')
        self.assertEqual(jobs['package']['needs'], 'checks')
        self.assertEqual(jobs['package']['with']['sign'], True)
        self.assertEqual(jobs['publish']['needs'], 'package')
        publish = next(s['run'] for s in jobs['publish']['steps'] if s.get('name') == 'Publish')
        for name in (*NATIVE_ASSETS.values(), 'SHA256SUMS.txt'):
            self.assertIn(name, publish)
        self.assertNotIn('.zip', publish)  # the 3.1 bridge ZIP was dropped in 3.3
        self.assertIn('workflow_call', workflow('ci.yml')['on'])
        self.assertIn('workflow_call', workflow('package.yml')['on'])
        self.assertEqual(data['on'], {'push': {'tags': ['v*.*.*']}})


class OpenSourceFilesTests(unittest.TestCase):
    def test_governance_files_exist(self):
        for name in ('LICENSE', 'CODE_OF_CONDUCT.md', 'CONTRIBUTING.md', 'SECURITY.md', 'PRIVACY.md'):
            self.assertTrue((ROOT / name).is_file(), name)
        license_text = (ROOT / 'LICENSE').read_text(encoding='utf-8')
        self.assertTrue(license_text.startswith('MIT License'))
        self.assertIn('Copyright (c) 2026 Elly (lkotlarenko)', license_text)
        self.assertIn('Contributor Covenant', (ROOT / 'CODE_OF_CONDUCT.md').read_text(encoding='utf-8'))
        self.assertIn('security/advisories/new', (ROOT / 'SECURITY.md').read_text(encoding='utf-8'))

    def test_readme_states_license_and_code_signing_policy(self):
        readme = (ROOT / 'README.md').read_text(encoding='utf-8')
        self.assertIn('MIT', readme)
        self.assertIn('Code signing policy', readme)
        self.assertIn('Free code signing provided by SignPath.io, certificate by SignPath Foundation', readme)
        self.assertIn('releases/latest/download/Esquematizador-Instalador-Windows.exe', readme)
        self.assertIn('Executar assim mesmo', readme)
        self.assertNotIn('Abrir.bat', readme)
