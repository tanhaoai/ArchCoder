"""Portable stdlib-only tests: run on native hosts as well as isolated Linux."""
import importlib.util
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch
import venv

SKILL=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(SKILL/'scripts'))
from lib import runtime_environment
spec=importlib.util.spec_from_file_location('archcoder_entry',SKILL/'run.py')
entry=importlib.util.module_from_spec(spec);spec.loader.exec_module(entry)


class PortableEntry(unittest.TestCase):
    def test_platform_environment_paths(self):
        self.assertEqual(entry.environment_python(Path('skill'), 'nt'),Path('skill/.venv/Scripts/python.exe'))
        self.assertEqual(entry.environment_python(Path('skill'), 'posix'),Path('skill/.venv/bin/python'))

    def test_missing_environment_reports_setup_instead_of_system_fallback(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(entry,'__file__',str(Path(tmp)/'run.py')), patch.object(entry.subprocess,'run') as run:
            self.assertEqual(entry.main(['status']),2)
            run.assert_not_called()

    def test_native_interpreter_unicode_paths_arguments_cwd_and_exit(self):
        with tempfile.TemporaryDirectory(prefix='archcoder 平台 ') as tmp:
            root=Path(tmp)/'技能 space';root.mkdir();(root/'scripts').mkdir()
            (root/'run.py').write_bytes((SKILL/'run.py').read_bytes())
            venv.EnvBuilder(with_pip=False,symlinks=os.name!='nt').create(root/'.venv')
            (root/'scripts/archcoder.py').write_text(
                'import json,os,sys\nfrom pathlib import Path\n'
                'p=Path("内容.txt");p.write_text("支付完成");assert p.read_text()=="支付完成"\n'
                'print(json.dumps({"argv":sys.argv[1:],"cwd":os.getcwd(),"prefix":sys.prefix,"utf8":sys.flags.utf8_mode},ensure_ascii=False))\n'
                'sys.exit(7)\n',encoding='utf-8')
            caller=Path(tmp)/'project 调用';caller.mkdir()
            args=['--project-root',str(caller),'review','--note','支付 $HOME `echo nope` ; & "quoted"']
            result=subprocess.run([sys.executable,str(root/'run.py'),*args],cwd=caller,capture_output=True,encoding='utf-8')
            self.assertEqual(result.returncode,7,result.stderr)
            record=json.loads(result.stdout)
            self.assertEqual(record['argv'],args)
            self.assertEqual(Path(record['cwd']).resolve(),caller.resolve())
            self.assertEqual(Path(record['prefix']).resolve(),(root/'.venv').resolve())
            self.assertEqual(record['utf8'],1)
            self.assertEqual((caller/'内容.txt').read_text(encoding='utf-8'),'支付完成')


class PlatformDependencies(unittest.TestCase):
    def test_all_documented_hosts_resolve_tools_without_shell(self):
        for system in ('Darwin','Linux','Windows'):
            with self.subTest(system=system),patch.object(runtime_environment.platform,'system',return_value=system),patch.object(runtime_environment.shutil,'which',side_effect=lambda name:'/Tools with spaces/'+name):
                result=runtime_environment.inspect_host()
                self.assertEqual(result['failures'],[])
                self.assertEqual(result['system'],system)
                self.assertTrue(result['git_available'])

    def test_missing_windows_fontconfig_has_actionable_failure(self):
        with patch.object(runtime_environment.platform,'system',return_value='Windows'),patch.object(runtime_environment.shutil,'which',side_effect=lambda n:None if n=='fc-match' else 'C:/Tools/'+n+'.exe'):
            result=runtime_environment.inspect_host()
            self.assertEqual(len(result['failures']),1)
            self.assertIn('fc-match.exe',result['failures'][0])
            self.assertIsNone(result['executables']['fontconfig'])

    def test_unrecognized_host_is_not_declared_supported(self):
        with patch.object(runtime_environment.platform,'system',return_value='OtherOS'),patch.object(runtime_environment.shutil,'which',return_value='/tool'):
            self.assertTrue(any('Unsupported host' in f for f in runtime_environment.inspect_host()['failures']))

    def test_java_versions_include_vendor_variants(self):
        for text,expected in [('openjdk version "17.0.2"',17),('java version "1.8.0_392"',1),('openjdk 21.0.2 2024-01-16',21),('java version "25" 2025-09-16',25),('unrecognized runtime',None)]:
            with self.subTest(text=text):self.assertEqual(runtime_environment.java_major(text),expected)

if __name__=='__main__':unittest.main()
