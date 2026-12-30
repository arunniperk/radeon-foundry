import unittest
from gemma_endurance import summarize, verify_duration


class Endurance(unittest.TestCase):
    def test_total_wall_limit(self):
        verify_duration(480,600,[[590]])
        for seconds,wall,last in [(480,600.01,590),(299,500,490),(480,570,400),(480,560,580)]:
            with self.assertRaises(ValueError):verify_duration(seconds,wall,[[last]])

    def test_rates_and_safety(self):
        samples=[[i/10,15500,280,95,87] for i in range(9100)]
        pairs=[(200,300)]*114
        for n in (20,34,48):self.assertEqual(summarize(pairs[:n],samples[:4500],n)['median'],240)
        self.assertAlmostEqual(summarize(pairs,samples)['median'],240)
        self.assertAlmostEqual(summarize(pairs[:54],samples,54)['median'],240)
        with self.assertRaises(ValueError): summarize(pairs[:54],samples)
        with self.assertRaises(ValueError):
            summarize(pairs[:76]+[(200,200)]*38,samples)
        with self.assertRaises(ValueError):
            summarize(pairs,samples[:4000]+samples[4020:])
        for col,value in [(1,15851),(3,100),(4,0)]:
            bad=samples[-1].copy()
            bad[col]=value
            with self.assertRaises(ValueError):
                summarize(pairs,samples[:-1]+[bad])
