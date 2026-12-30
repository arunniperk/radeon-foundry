import unittest
from q4_quality import score


class Quality(unittest.TestCase):
    def test_ast(self):
        self.assertTrue(score('code','(x + 2)','x+2'))
        self.assertFalse(score('code','x+3','x+2'))
        self.assertFalse(score('code','return x+2','x+2'))

    def test_vision(self):
        self.assertTrue(score('vision','Google Chrome','Chrome'))
        self.assertFalse(score('vision','Chrome or Firefox','Chrome'))

    def test_ledger(self):
        self.assertTrue(score('ledger','X, Y','X,Y'))
        self.assertFalse(score('ledger','Y,X','X,Y'))
