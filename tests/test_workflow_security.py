"""GitHub Actions stay locked down: pinned actions, least privilege, no unsafe triggers or script
injection, no stored tokens, and only the one secret the release needs."""

import re
import unittest
from pathlib import Path

import yaml

WORKFLOWS = sorted(Path(__file__).resolve().parent.parent.glob('.github/workflows/*.yml'))
PINNED = re.compile(r'^[\w.-]+/[\w.-]+(?:/[\w./-]+)?@[0-9a-f]{40}$')
# Values a stranger can choose (a pull request's title, branch name, body…): never inside a script.
UNTRUSTED = re.compile(
    r'\$\{\{\s*(?:github\.event\.|github\.head_ref|inputs\.|github\.event_path)', re.IGNORECASE
)
# What a whole workflow may grant by default; anything more belongs to a single job.
TOP_LEVEL_ALLOWED = {'contents': 'read', 'actions': 'read'}
JOB_WRITE_ALLOWED = {
    ('pages.yml', 'deploy'): {'pages', 'id-token'},
    # The release also signs where its installers were built (build provenance, 3.24).
    ('release.yml', 'publish'): {'contents', 'id-token', 'attestations'},
}


def load(path):
    data = yaml.safe_load(path.read_text(encoding='utf-8'))
    # YAML reads the key "on" as True.
    data['on'] = data.pop(True, data.get('on'))
    return data


def steps(data):
    for name, job in (data.get('jobs') or {}).items():
        for step in job.get('steps') or []:
            yield name, step


class WorkflowSecurity(unittest.TestCase):
    def test_there_are_workflows(self):
        self.assertGreaterEqual(len(WORKFLOWS), 5)

    def test_every_action_pinned_to_a_full_commit(self):
        for path in WORKFLOWS:
            data = load(path)
            for job_name, step in steps(data):
                uses = step.get('uses')
                if uses and not uses.startswith('./'):
                    self.assertRegex(uses, PINNED, f'{path.name}:{job_name} uses {uses}')
            for job_name, job in data['jobs'].items():
                uses = job.get('uses')
                if uses:
                    self.assertTrue(uses.startswith('./.github/workflows/'), f'{path.name}:{job_name}')

    def test_least_privilege(self):
        for path in WORKFLOWS:
            data = load(path)
            top = data.get('permissions')
            self.assertIsInstance(top, dict, f'{path.name} must say its permissions')
            for scope, level in top.items():
                self.assertEqual(TOP_LEVEL_ALLOWED.get(scope), level, f'{path.name}: {scope}: {level}')
            for job_name, job in data['jobs'].items():
                for scope, level in (job.get('permissions') or {}).items():
                    if level == 'write':
                        allowed = JOB_WRITE_ALLOWED.get((path.name, job_name), set())
                        self.assertIn(scope, allowed, f'{path.name}:{job_name} writes {scope}')

    def test_no_unsafe_triggers(self):
        for path in WORKFLOWS:
            on = load(path)['on']
            triggers = set(on) if isinstance(on, (dict, list)) else {on}
            self.assertNotIn('pull_request_target', triggers, path.name)
            self.assertNotIn('workflow_run', triggers, path.name)
            self.assertNotIn('issue_comment', triggers, path.name)

    def test_no_untrusted_values_inside_scripts(self):
        for path in WORKFLOWS:
            for job_name, step in steps(load(path)):
                script = step.get('run') or ''
                self.assertIsNone(UNTRUSTED.search(script), f'{path.name}:{job_name}: {script[:80]}')

    def test_checkouts_keep_no_token(self):
        for path in WORKFLOWS:
            for job_name, step in steps(load(path)):
                if str(step.get('uses', '')).startswith('actions/checkout@'):
                    self.assertIs(
                        (step.get('with') or {}).get('persist-credentials'),
                        False,
                        f'{path.name}:{job_name}',
                    )

    def test_secrets_passed_one_by_one(self):
        for path in WORKFLOWS:
            for job_name, job in load(path)['jobs'].items():
                self.assertNotEqual(job.get('secrets'), 'inherit', f'{path.name}:{job_name}')

    def test_releases_carry_signed_build_provenance(self):
        publish = load(Path(WORKFLOWS[0]).with_name('release.yml'))['jobs']['publish']
        uses = [str(step.get('uses', '')) for step in publish['steps']]
        self.assertTrue(any(u.startswith('actions/attest-build-provenance@') for u in uses), uses)
        attest = next(s for s in publish['steps'] if str(s.get('uses', '')).startswith('actions/attest'))
        for installer in ('Windows.exe', 'macOS.dmg', 'Linux.AppImage'):
            self.assertIn(installer, attest['with']['subject-path'])
        # Signed before anything is published.
        names = [s.get('name', '') for s in publish['steps']]
        self.assertLess(names.index(attest['name']), names.index('Publish'))

    def test_pull_requests_never_sign_or_publish(self):
        for path in WORKFLOWS:
            data = load(path)
            on = data['on']
            if isinstance(on, dict) and 'pull_request' in on:
                for job_name, job in data['jobs'].items():
                    self.assertNotIn(True, (job.get('with') or {}).values(), f'{path.name}:{job_name}')
                    self.assertFalse(job.get('secrets'), f'{path.name}:{job_name}')
                    for level in (job.get('permissions') or {}).values():
                        self.assertNotEqual(level, 'write', f'{path.name}:{job_name}')


if __name__ == '__main__':
    unittest.main()
