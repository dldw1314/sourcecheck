"""Exercise the deployed source with simulated storage, consensus and feeds."""
import json, unittest
from pathlib import Path
from types import SimpleNamespace as N

class Scope(unittest.TestCase):
    def setUp(self):
        identity=lambda fn:fn
        self.gl=N(message=N(sender_address="0x"+"a"*40),vm=N(UserError=ValueError),
                  eq_principle=N(strict_eq=lambda fn:fn()),public=N(write=identity,view=identity),contract=N(Contract=object))
        env=dict(gl=self.gl,TreeMap=dict,u256=int)
        src=Path("contracts/sourcecheck.py").read_text(encoding="utf8")
        exec("\n".join(line for line in src.splitlines() if not line.startswith(("import genlayer","from genlayer"))),env)
        self.c=env["Sourcecheck"]()
        self.c.cases={}
        self.k="2026-12-05T23:59:00Z"
        self.f=dict(id=137,event=14,code=99,team_h=16,team_a=7,team_h_score=3,team_a_score=1,finished=True,kickoff_time=self.k)
        self.rows=[self.f]
        self.teams=[dict(id=16,name="Man Utd"),dict(id=7,name="Coventry City")]
        env["get_text"]=lambda url:json.dumps(self.rows if "fixtures" in url else dict(teams=self.teams))
    def test_quote_normalization(self):
        sent=[]
        self.gl.eq_principle.strict_eq=lambda fn:sent.append(True)
        for q in [" "*8," "*180,"\t\n"*10,"\u3000"*10," 1234567 ","x"*181,"\ufb03"*61]:
            with self.assertRaises(ValueError):
                self.c.verify_quote("a"*32,"123","2026-12-11",q)
        self.assertFalse(sent)
        self.assertFalse(self.c.cases)
        self.gl.eq_principle.strict_eq=lambda fn:json.dumps(dict(verdict="INSUFFICIENT",source=0))
        for i,q in enumerate([" ABCD  EFG ","a"*180]):
            self.c.verify_quote(str(i)*32,"123","2026-12-11",q)
        self.assertEqual(len(self.c.cases),2)

    def run_case(self,reverse=False,scores=None,outcome=3):
        order=self.teams[::-1] if reverse else self.teams
        a,b=order
        nonce=f"{len(self.c.cases):032x}"
        names=[x["name"] for x in order]
        scores=[3,1] if scores is None else scores
        r=self.c.verify_score(nonce,14,137,99,a["id"],self.k,scores,outcome,b["id"],names)
        self.assertEqual(self.c.get_case(self.gl.message.sender_address+"-"+nonce),r)
        for key,value in dict(team=a["id"],opponent=b["id"],names=names,kickoff=self.k,claimed_scores=scores,competition="Premier League").items():
            self.assertEqual(r[key],value)
        return r
    def test_stale_feed(self):
        self.assertEqual(self.run_case()["verdict"],"SUPPORTED")
        for patch,reason in [(dict(kickoff_time="2026-12-06T00:00:00Z"),"kickoff_changed"),(dict(team_a=9),"teams_changed"),(dict(event=15),"fixture_unmatched"),(dict(finished=False),"unfinished"),(dict(team_h_score=None),"unfinished")]:
            self.rows=[dict(self.f,**patch)]
            r=self.run_case()
            self.assertEqual((r["verdict"],r["reason"]),("INSUFFICIENT",reason))
            self.assertNotIn("home_score",r)
    def test_missing_duplicate_malformed(self):
        for rows in [[],[self.f,self.f],None,[{}]]:
            self.rows=rows
            self.assertEqual(self.run_case()["verdict"],"INSUFFICIENT")
    def test_reverse(self):
        self.assertEqual(self.run_case(True,[1,3])["verdict"],"SUPPORTED")
        self.assertEqual(self.run_case(True,[3,1])["verdict"],"CONTRADICTED")
    def test_outcomes(self):
        for rev,code in [(True,0),(False,2)]:
            r=self.run_case(rev,[],code)
            self.assertEqual((r["claimed_outcome"],r["verdict"]),(code-1,"SUPPORTED"))
        self.f["team_a_score"]=3
        self.assertEqual(self.run_case(True,[],1)["verdict"],"SUPPORTED")
    def test_replay(self):
        self.run_case()
        with self.assertRaises(ValueError): self.c._case_id("0"*32)
        self.gl.message.sender_address="0x"+"b"*40
        self.assertEqual(self.c.get_case(self.c._case_id("0"*32)),{})
    def test_consensus_failure(self):
        self.gl.eq_principle.strict_eq=lambda fn:(_ for _ in ()).throw(RuntimeError())
        with self.assertRaises(RuntimeError): self.run_case()
        self.assertEqual(self.c.cases,{})
