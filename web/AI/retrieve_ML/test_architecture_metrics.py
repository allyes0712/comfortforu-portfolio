"""Check ranking metrics against small hand-computed judgments."""
import unittest
from compare_retrieval_architectures import scores

class RankingMetricsTests(unittest.TestCase):
    def test_perfect_and_missing_relevant(self):
        grades={'a':3,'b':2,'c':1,'d':0,'e':0,'outside':2}
        types={k:'literal' for k in grades};types['outside']='metaphorical'
        ranked=[{'quote_id':k} for k in ['a','b','c','d','e']]
        result=scores(ranked,grades,types)
        self.assertAlmostEqual(result['recall10'],2/3)
        self.assertEqual(result['metaphorical_recall10'],0)
        self.assertEqual(result['precision5'],.4)
        self.assertLess(result['ndcg5'],1)

    def test_ideal_and_undefined_denominators(self):
        ranked=[{'quote_id':str(k)} for k in range(5)]
        grades={str(k):3-k if k<4 else 0 for k in range(5)}
        types={k:'literal' for k in grades}
        result=scores(ranked,grades,types)
        self.assertEqual(result['ndcg5'],1)
        self.assertEqual(result['recall10'],1)
        self.assertIsNone(result['metaphorical_recall10'])
        empty=scores(ranked,{k:0 for k in grades},types)
        self.assertIsNone(empty['ndcg5'])
        self.assertIsNone(empty['recall10'])

if __name__=='__main__':unittest.main()
