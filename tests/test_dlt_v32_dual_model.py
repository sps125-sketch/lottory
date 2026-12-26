import importlib.util, pathlib, unittest
p=pathlib.Path(__file__).resolve().parents[1]/"scripts/dlt_v32_dual_model.py"
s=importlib.util.spec_from_file_location("v32",p); m=importlib.util.module_from_spec(s); s.loader.exec_module(m)
class TestV32(unittest.TestCase):
 def test_percentile_ties(self): self.assertEqual(m.pct([1,1,3]),[0.25,0.25,1.0])
 def test_borda_ties(self): self.assertEqual(m.borda([1,1,3]),[1.0,1.0,2.5])
 def test_rank_tie_break(self): self.assertEqual(m.rank([0.5,0.5,0.9]),[3,1,2])
 def test_pagerank_sum(self):
  d=[{"front":[1,2,3],"back":[1,2]} for _ in range(50)]
  self.assertAlmostEqual(sum(m.pagerank(d,"front",35)),1.0,places=7)
if __name__=="__main__": unittest.main()
