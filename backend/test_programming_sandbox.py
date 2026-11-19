"""Real local C compilation and isolation checks; no database or model service."""
import json
from pathlib import Path
import tempfile
import unittest

from backend.programming_judge import execute_suite, runner_status
from backend.programming_questions import builtin_questions, staged_questions
from backend.programming_testcases import test_suite


@unittest.skipUnless(runner_status()['available'],'Install the pinned local WASM toolchain to run integration checks')
class SandboxIntegrationTests(unittest.TestCase):
    def run_c(self,code,expected='7'):
        return execute_suite(code,{'harness':'#include <stdio.h>\nvoid exercise(void); int main(void){exercise();return 0;}',
                                   'cases':[{'title':'隔离测试','input':'1','expected':expected}]})

    def test_all_reference_implementations_pass_real_cases_and_stage_exercises_need_changes(self):
        # Shared answers use the exact same ABI and suite across all three stages.
        for question in builtin_questions():
            with self.subTest(question=question['id']):
                result=execute_suite(question['answer'],test_suite(question['id']))
                self.assertEqual(result['status'],'tested',result)
                self.assertEqual(result['passed'],10,result)
        for question in staged_questions():
            with self.subTest(question=question['id']):
                result=execute_suite(question['starter_code'],test_suite(question['id']))
                self.assertEqual(result['status'],'tested',result)
                self.assertLess(result['passed'],10,result)

    def test_syntax_error_has_a_real_compiler_line_and_no_fake_test_results(self):
        result=self.run_c('void exercise(void) { missing ???; }')
        self.assertEqual(result['status'],'compile_error')
        self.assertIn('student.c:1:',result['compiler_output'])
        self.assertEqual(result['cases'],[])

    def test_infinite_loop_output_flood_and_memory_are_bounded(self):
        endless=self.run_c('void exercise(void) { for(;;){} }')
        self.assertEqual(endless['cases'][0]['status'],'timeout')
        flood=self.run_c('#include <stdio.h>\nvoid exercise(void) { for(;;)putchar(65); }')
        self.assertEqual(flood['cases'][0]['status'],'output_limit')
        limited=self.run_c('#include <stdio.h>\n#include <stdlib.h>\nvoid exercise(void){printf("%d",malloc(80*1024*1024)==NULL);}','1')
        self.assertEqual(limited['passed'],1,limited)

    def test_host_file_environment_and_compile_includes_are_not_accessible(self):
        with tempfile.TemporaryDirectory(prefix='study-agent-sandbox-canary-') as folder:
            canary=Path(folder)/'canary.h';canary.write_text('int secret = 314159;',encoding='utf-8')
            filename=json.dumps(canary.as_posix())
            result=self.run_c('#include <stdio.h>\n#include <stdlib.h>\nvoid exercise(void){'
                f'FILE *f=fopen({filename},"r");printf("%d %d",f==NULL,getenv("SYSTEMROOT")==NULL);'+'}','1 1')
            self.assertEqual(result['passed'],1,result)
            compiler=self.run_c(f'#include {filename}\nvoid exercise(void){{}}')
            self.assertEqual(compiler['status'],'compile_error')
            self.assertNotIn('314159',compiler['compiler_output'])
            self.assertEqual(canary.read_text(encoding='utf-8'),'int secret = 314159;')

    def test_output_preserves_utf8_nul_and_separates_standard_error(self):
        result=self.run_c('#include <stdio.h>\nvoid exercise(void){'
            'const char s[]={65,0,66};fwrite(s,1,3,stdout);printf("中文");fprintf(stderr,"diagnostic");}', 'A\0B中文')
        self.assertEqual(result['passed'],1,result)
        self.assertEqual(result['cases'][0]['actual'],'A\0B中文')
        self.assertEqual(result['cases'][0]['stderr'],'diagnostic')
