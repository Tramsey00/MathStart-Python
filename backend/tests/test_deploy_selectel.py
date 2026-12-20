"""Operator-only Selectel selection and accidental removal protection."""
import json
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch, MagicMock

from deploy.operate import ROOT, SELECTEL_TARGET, Stack, compose_configuration


class SelectelOperatorTests(unittest.TestCase):
    def setUp(self):
        parent = ROOT.parent / 'var' / 'tmp'
        parent.mkdir(parents=True, exist_ok=True)
        self.temporary = tempfile.TemporaryDirectory(prefix='selectel-unit-', dir=parent)
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name)
        self.source = self.root / 'selectel.json'
        self.source.write_text('{}')

    def stack(self, enabled=False):
        stack = Stack.__new__(Stack)
        stack.cmd = ['docker', 'compose', '--project-name', 'synthetic-selectel']
        stack.lock = self.root
        stack.selectel_marker = self.root / 'selectel.state.json'
        stack.selectel_identity = dict(version=1, project='synthetic-selectel',
                                     database_volume='synthetic-db', public_volume='synthetic-public')
        stack.selectel_enabled = enabled
        return stack

    def test_initial_off_has_no_overlay_or_marker(self):
        with patch('deploy.operate.capture', return_value=json.dumps({'x-mathstart-selectel-file': ''})) as call:
            command, _ = compose_configuration(self.root / 'stack.env')
        self.assertNotIn('deploy/compose.selectel.yaml', command)
        self.assertEqual(call.call_count, 1)
        stack = self.stack()
        with patch('deploy.operate.capture', return_value=''):
            stack.guard_selectel()
        self.assertFalse(stack.selectel_marker.exists())

    def test_existing_private_path_selects_overlay_on_every_command(self):
        config = {'x-mathstart-selectel-file': str(self.source)}
        with patch('deploy.operate.capture', return_value=json.dumps(config)) as call:
            command, returned = compose_configuration(self.root / 'stack.env')
        self.assertEqual(command[-4:], ['-f', 'deploy/compose.selectel.yaml', '--profile', 'tools'])
        self.assertEqual(call.call_count, 2)
        self.assertEqual(returned, config)

    def test_invalid_path_refused_without_selectel_render(self):
        for source in ('relative.json', str(ROOT / 'README.md'), str(self.root), str(self.root / 'missing.json')):
            with self.subTest(source=source), patch('deploy.operate.capture', return_value=json.dumps({
                    'x-mathstart-selectel-file': source})) as call:
                with self.assertRaises((SystemExit, FileNotFoundError)):
                    compose_configuration(self.root / 'stack.env')
                self.assertEqual(call.call_count, 1)

    def test_enabled_mode_is_retained_before_replacement(self):
        stack = self.stack(True)
        with patch('deploy.operate.capture', return_value=''):
            stack.guard_selectel()
            stack.guard_selectel()
        self.assertEqual(json.loads(stack.selectel_marker.read_text()), stack.selectel_identity)

    def test_marker_blocks_omission_even_without_container(self):
        stack = self.stack()
        stack.selectel_marker.write_text(json.dumps(stack.selectel_identity))
        with patch('deploy.operate.capture', return_value=''):
            with self.assertRaisesRegex(SystemExit, 'Selectel was enabled'):
                stack.guard_selectel()

    def test_existing_manual_mount_blocks_omission_without_marker(self):
        stack = self.stack()
        with patch('deploy.operate.capture', side_effect=['owned-container', json.dumps([
                {'Destination': SELECTEL_TARGET}])]) as call:
            with self.assertRaisesRegex(SystemExit, 'Selectel was enabled'):
                stack.guard_selectel()
        self.assertIn('--all', call.call_args_list[0].args)

    def test_unrelated_mount_does_not_enable_selectel(self):
        stack = self.stack()
        with patch('deploy.operate.capture', side_effect=['owned-container', json.dumps([
                {'Destination': '/runtime'}])]):
            stack.guard_selectel()
        self.assertFalse(stack.selectel_marker.exists())

    def test_marker_for_another_stack_is_refused(self):
        stack = self.stack(True)
        stack.selectel_marker.write_text(json.dumps({**stack.selectel_identity, 'project': 'other'}))
        with patch('deploy.operate.capture') as call:
            with self.assertRaisesRegex(SystemExit, 'another stack'):
                stack.guard_selectel()
        call.assert_not_called()

    def test_switch_and_rollback_refuse_before_database_or_replacement(self):
        for action in ('switch', 'rollback'):
            with self.subTest(action=action):
                stack = self.stack()
                stack.active = MagicMock()
                stack.dc = MagicMock()
                stack.selectel_marker.write_text(json.dumps(stack.selectel_identity))
                with patch('deploy.operate.capture', return_value=''):
                    with self.assertRaisesRegex(SystemExit, 'Selectel was enabled'):
                        stack.execute(SimpleNamespace(action=action))
                stack.active.assert_not_called()
                stack.dc.assert_not_called()
