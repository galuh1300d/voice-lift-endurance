import json
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import patch

from tools.deepgram_balance import inspect_balance


class FakeProjects:
    def __init__(self, projects, balances=None, error=None):
        self.projects = projects
        self.balances = balances or []
        self.error = error
        self.balance_calls = []
        self.billing = SimpleNamespace(balances=SimpleNamespace(list=self.list_balances))

    def list(self, *, request_options):
        if self.error is not None:
            raise self.error
        return SimpleNamespace(projects=self.projects)

    def list_balances(self, project_id, *, request_options):
        self.balance_calls.append((project_id, request_options))
        return SimpleNamespace(balances=self.balances)


def client_for(projects, balances=None, error=None):
    return SimpleNamespace(manage=SimpleNamespace(v1=SimpleNamespace(projects=FakeProjects(projects, balances, error))))


class BalanceReadTests(TestCase):
    def test_single_project_returns_only_amount_and_units(self):
        client = client_for(
            [SimpleNamespace(project_id='project-fixture', name='Fixture project')],
            [dict(amount=10.5, units='USD', purchase_order_id='do-not-copy')],
        )
        report = inspect_balance(client)
        self.assertEqual(report['status'], 'completed_balance_read')
        self.assertEqual(report['balances'], [{'amount': 10.5, 'units': 'USD'}])
        self.assertEqual(report['sdk_operations'], ['list_projects', 'list_balances'])
        self.assertNotIn('purchase_order_id', json.dumps(report))
        self.assertNotIn('balance_id', json.dumps(report))
        self.assertEqual(client.manage.v1.projects.balance_calls[0][1]['max_retries'], 0)
        self.assertEqual(client.manage.v1.projects.balance_calls[0][1]['timeout'], 15.0)

    def test_multiple_projects_do_not_guess_or_spend_on_balance_calls(self):
        client = client_for([
            SimpleNamespace(project_id='p1', name='A'),
            SimpleNamespace(project_id='p2', name='B'),
        ])
        report = inspect_balance(client)
        self.assertEqual(report['status'], 'project_selection_required')
        self.assertEqual(report['sdk_operations'], ['list_projects'])
        self.assertEqual(len(report['candidates']), 2)
        self.assertEqual(client.manage.v1.projects.balance_calls, [])
        self.assertEqual(report['balances'], [])
        report = inspect_balance(client, project_index=1)
        self.assertEqual(report['project']['project_id'], 'p2')
        self.assertEqual(len(client.manage.v1.projects.balance_calls), 1)

    def test_provider_error_does_not_retain_arbitrary_payload(self):
        class FakePermissionError(Exception):
            status_code = 403

        secret = 'fixture-only-not-real-secret'
        client = client_for([], error=FakePermissionError(secret))
        report = inspect_balance(client)
        self.assertEqual(report['error']['http_status'], 403)
        self.assertEqual(report['error']['phase'], 'list_projects')
        self.assertNotIn(secret, json.dumps(report))
        self.assertFalse(report['credential_recorded'])
        self.assertFalse(report['model_or_audio_generation'])

    def test_official_sdk_exposes_expected_readonly_resource(self):
        from deepgram import DeepgramClient

        client = DeepgramClient(api_key='not-a-real-key-for-a-local-constructor')
        self.assertTrue(callable(client.manage.v1.projects.list))
        self.assertTrue(callable(client.manage.v1.projects.billing.balances.list))
    def test_main_refuses_to_write_a_credential_in_report(self):
        import sys
        import tempfile
        from pathlib import Path
        import tools.deepgram_balance as balance

        fake_secret = 'test-only-report-credential'
        with tempfile.TemporaryDirectory() as folder:
            output = Path(folder) / 'report.json'
            with patch.object(balance, 'configured_key', return_value=fake_secret):
                with patch.object(balance, 'inspect_balance', return_value={'status': 'failed', 'unexpected': fake_secret}):
                    with patch.object(sys, 'argv', ['balance-test', '--live', '--output', str(output)]):
                        with self.assertRaisesRegex(RuntimeError, 'credential'):
                            balance.main()
            self.assertFalse(output.exists())


if __name__ == '__main__':
    import unittest
    unittest.main()
