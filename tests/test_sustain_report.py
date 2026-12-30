import unittest
from sustain_report import assess, inkling


class SustainTest(unittest.TestCase):
    def setUp(self):
        self.rows = [dict(cycle=i//3, task=i%3, tokens=1024 if i%3 != 2 else 8,
                          rate=(150, 200, 50)[i%3], seconds=5*(i+1)) for i in range(180)]
        self.memory = [15000]*6000
        self.sensors = [[240, 65, 90, 80]]*6000

    def report(self):
        return assess(self.rows, self.memory, self.sensors)

    def test_equal_token_time(self):
        self.assertEqual(self.report()['median'], 171.43)

    def test_cap(self):
        self.rows=[dict(r,limit=600) for r in self.rows[:96]]
        self.assertEqual(self.report()['seconds'],480)
        self.rows[-1]['seconds']=601
        with self.assertRaises(ValueError):self.report()

    def test_inkling(self):
        answers = [dict(task=t, ok=True) for t in 'count python math recall warm exact context'.split()]
        answers.extend(dict(task=t, usage={'completion_tokens':1024}) for t in ('code','sqlite'))
        record = dict(peak=15000, thermal=[94,83], endurance=self.report(), answers=answers)
        self.assertEqual(inkling(self.rows, record)['cycles'], 60)
        for update in [dict(guard=True), dict(peak=15851), dict(thermal=[100,84]),
                       dict(answers=answers[1:]), dict(endurance=dict(self.report(), median=190))]:
            with self.assertRaises(ValueError):
                inkling(self.rows, dict(record, **update))
        answers[0]['ok'] = False
        with self.assertRaises(ValueError):
            inkling(self.rows, record)

    def test_guard(self):
        self.memory[-1] = 15851
        with self.assertRaises(ValueError):
            self.report()
        self.memory[-1] = 15000
        self.sensors[-1] = [230, 70, 100, 90]
        with self.assertRaises(ValueError):
            self.report()

    def test_incomplete(self):
        self.rows.pop()
        with self.assertRaises(ValueError):
            self.report()

    def test_slowdown(self):
        for row in self.rows[-60:]:
            row['rate'] *= .90
        with self.assertRaises(ValueError):
            self.report()
