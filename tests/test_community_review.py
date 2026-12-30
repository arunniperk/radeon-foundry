import json
import unittest
from pathlib import Path
import community_review as cr
import test_validate_report as fixtures


class Intake(unittest.TestCase):
    def setUp(self):
        fixture=fixtures.ReviewTests()
        fixture.setUp()
        self.report=fixture.report
        self.issue=dict(number=12,title='[Reference] Test',user={'login':'tester'})

    def check(self, credit=False, seen=()):
        text=Path(cr.ROOT.parent/'.github/ISSUE_TEMPLATE/reference.md').read_text()
        self.issue['body']=text.replace('REPLACE WITH REPORT.JSON',json.dumps(self.report)).replace('[ ]','[x]',3 if credit else 2)
        return cr.inspect_issue(self.issue,seen)

    def test_opt_in(self):
        a=self.check()
        b=self.check(True)
        self.assertIsNone(a['contributor'])
        self.assertEqual(b['contributor'],'tester')
        self.assertNotEqual(a['body_sha256'],b['body_sha256'])
        with self.assertRaises(ValueError): self.check(seen={a['signature']})

    def test_duplicate_reordered(self):
        original=self.check()['signature']
        self.report['runs'].reverse()
        self.report['runs'][0]['prompt_ms']=3.0
        with self.assertRaises(ValueError): self.check(True,{original})

    def test_consent_and_blocks(self):
        self.check()
        for text in (self.issue['body'].replace('[x]','[ ]'),self.issue['body']+'\n```json\n{}\n```'):
            with self.assertRaises(ValueError):cr.inspect_issue(dict(self.issue,body=text),set())

    def test_failed_and_extra(self):
        self.report['runs'][0]['exact_answer']=False
        with self.assertRaises(ValueError):self.check()
        self.report['runs'][0]['exact_answer']=True
        self.report['private']='private'
        with self.assertRaises(ValueError):self.check()

    def test_recognition(self):
        from recognition import render
        self.assertNotIn('github.com/tester',render([self.check()]))
        row=self.check(True)
        self.assertIn('Reference tester',render([row]))
        self.assertIn('gfx1201',render([row]))
        self.assertIn('Extended tester',render([dict(row,tier='extended',launches=10)]))
        with self.assertRaises(ValueError): render([dict(row,contributor='invalid | name')])
