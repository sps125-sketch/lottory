import importlib.util, pathlib, unittest, tempfile, hashlib, json, subprocess, sys
p=pathlib.Path(__file__).resolve().parents[1]/"scripts/dlt_v32_dual_model.py"
s=importlib.util.spec_from_file_location("v32",p); m=importlib.util.module_from_spec(s); s.loader.exec_module(m)
class TestV32(unittest.TestCase):
 def test_percentile_ties(self): self.assertEqual(m.pct([1,1,3]),[0.25,0.25,1.0])
 def test_borda_ties(self): self.assertEqual(m.borda([1,1,3]),[1.0,1.0,2.5])
 def test_rank_tie_break(self): self.assertEqual(m.rank([0.5,0.5,0.9]),[3,1,2])
 def test_pagerank_sum(self):
  d=[{"front":[1,2,3],"back":[1,2]} for _ in range(50)]
  self.assertAlmostEqual(sum(m.pagerank(d,"front",35)),1.0,places=7)
 def test_read_draws_normalizes_unsorted_columns(self):
  with tempfile.TemporaryDirectory() as td:
   f=pathlib.Path(td)/"draws.csv"
   f.write_text("lottery_type,period_id,front_1,front_2,front_3,front_4,front_5,back_1,back_2\ndlt,2026001,10,2,9,1,35,12,3\n",encoding="utf-8")
   rows=m.read_draws(f)
   self.assertEqual(rows[0]["front"],[1,2,9,10,35])
   self.assertEqual(rows[0]["back"],[3,12])
 def test_freeze_settle_is_idempotent(self):
  with tempfile.TemporaryDirectory() as td:
   root=pathlib.Path(td)
   data=root/"draws.csv"; predictions=root/"predictions.jsonl"; settlements=root/"settlements.jsonl"
   prior="lottery_type,period_id,front_1,front_2,front_3,front_4,front_5,back_1,back_2\n"
   prior+="".join(f"dlt,{2098000+i},1,2,3,4,5,1,2\n" for i in range(1,101))
   data.write_text(prior,encoding="utf-8")
   args=["--data",str(data),"--predictions",str(predictions),"--settlements",str(settlements)]
   def run(command,*extra):
    return subprocess.run([sys.executable,str(p),command,*args,*extra],check=True,capture_output=True,text=True)
   target=2099001
   run("predict","--target-period",str(target))
   frozen_bytes=predictions.read_bytes()
   frozen=m.load_jsonl(predictions)
   self.assertEqual(len(frozen),1)
   record=frozen[0]
   self.assertEqual(record["target_period"],target)
   self.assertEqual(record["cutoff_period"],2098100)
   self.assertEqual(record["data_sha256"],hashlib.sha256(data.read_bytes()).hexdigest())
   self.assertEqual(set(record["models"]),{"V3.0","V3.1"})
   for ranking in record["models"].values():
    self.assertEqual(set(ranking["back_top2"]),{1,2})
   run("settle")
   self.assertFalse(settlements.exists())
   with data.open("a",encoding="utf-8") as f:
    f.write(f"dlt,{target},1,2,3,6,7,2,3\n")
   run("settle")
   ledger=m.load_jsonl(settlements)
   self.assertEqual(len(ledger),1)
   entry=ledger[0]
   self.assertEqual(entry["target_period"],target)
   self.assertEqual(entry["cutoff_period"],record["cutoff_period"])
   self.assertEqual(entry["actual_back"],[2,3])
   self.assertEqual(entry["prediction_sha256"],hashlib.sha256(json.dumps(record,ensure_ascii=False,sort_keys=True).encode()).hexdigest())
   self.assertEqual(set(entry["models"]),{"V3.0","V3.1"})
   for name,ranking in record["models"].items():
    self.assertEqual(entry["models"][name]["back_top2_hits"],1)
    self.assertEqual(entry["models"][name]["front_top5_hits"],3)
    self.assertEqual(entry["models"][name]["back_top4_hits"],len({2,3}&set(ranking["back_top4"])))
   self.assertEqual(predictions.read_bytes(),frozen_bytes)
   ledger_bytes=settlements.read_bytes()
   run("settle")
   self.assertEqual(settlements.read_bytes(),ledger_bytes)
   self.assertEqual(predictions.read_bytes(),frozen_bytes)
if __name__=="__main__": unittest.main()
