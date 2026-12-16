import copy
from pathlib import Path
import runpy
import sys
import unittest
from unittest.mock import patch

SCRIPTS = Path(__file__).resolve().parents[1] / 'scripts'
ops = runpy.run_path(str(SCRIPTS / 'vision-test-api.py'))


class VisionTestMenu(unittest.TestCase):
    def setUp(self):
        self.data = {'projects': []}
        for product, (pid, sid, old) in ops['SERVICES'].items():
            targets = {'prod': {'commands': {'run': ['keep']}}}
            if old:
                targets['test'] = ops['target'](product, legacy=True)
            self.data['projects'].append({'id': pid, 'services': [
                {'id': sid, 'targets': targets},
                {'id': 'pc-oss', 'targets': {'test': {'commands': {'run': ['keep']}}}}]})

    def test_only_api_test_changes(self):
        before = copy.deepcopy(self.data)
        self.assertEqual(ops['update_menu'](self.data), 3)
        self.assertEqual(ops['update_menu'](self.data), 0)
        for product, old, new in zip(ops['SERVICES'], before['projects'], self.data['projects']):
            self.assertEqual(old['services'][1], new['services'][1])
            api = new['services'][0]['targets']
            self.assertEqual(old['services'][0]['targets']['prod'], api['prod'])
            for action in ('run', 'restart'):
                self.assertIn('vision-test-api.py ' + product, api['test']['commands'][action][0])
            self.assertIn(product + ' status', api['test']['status_commands'][0])

    def test_unknown_target_blocks_all(self):
        self.data['projects'][-1]['services'][0]['targets']['test'] = {'custom': True}
        before = copy.deepcopy(self.data)
        with self.assertRaises(RuntimeError):
            ops['update_menu'](self.data)
        self.assertEqual(before, self.data)

    def test_only_fixed_products_and_actions(self):
        for pair in [('prod', 'deploy'), ('M1-X', 'worker'), ('DDMP', 'delete')]:
            with self.assertRaises(ValueError):
                ops['command'](*pair)
        with patch('subprocess.run') as run:
            run.return_value.returncode = 1
            with self.assertRaises(RuntimeError):
                ops['operate']('M1-X', 'restart')
            run.assert_called_once()

    def test_legacy_scripts_delegate(self):
        for script, argv, product in [('m1x-test-api.py', ['restart'], 'M1-X'),
                                      ('ddmp-test-deploy.py', ['api', 'deploy'], 'DDMP')]:
            module = runpy.run_path(str(SCRIPTS / script))
            with patch.object(sys, 'argv', [script, *argv]), patch('runpy.run_path') as loader:
                module['main']()
                loader.return_value.__getitem__.return_value.assert_called_once_with(product, argv[-1])

    def test_no_direct_legacy_commit(self):
        module = runpy.run_path(str(SCRIPTS / 'ddmp-test-deploy.py'))
        with patch.object(sys, 'argv', ['ddmp-test-deploy.py', 'api', 'deploy', '--commit', 'a'*40]), \
                patch('sys.stderr'), patch('runpy.run_path') as loader:
            with self.assertRaises(SystemExit):
                module['main']()
            loader.assert_not_called()


if __name__ == '__main__':
    unittest.main()
