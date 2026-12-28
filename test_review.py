import json, unittest, test_scope_storage
from pathlib import Path

class Edge(unittest.TestCase):
    def setUp(self):
        self.s=test_scope_storage.Scope()
        self.s.setUp()
        self.c=self.s.c
        self.gl=self.s.gl
        self.env=self.c.verify_quote.__globals__
        self.n="1"*32
        self.day="2026-12-11"
        self.page=('<a href="https://truthsocial.com/@realDonaldTrump/123" class="status__external-link">'
                   '<a href="https://www.trumpstruth.org/statuses/123"><time datetime="2026-12-10T22:30:00-05:00">'
                   '<div class="status__content">Example archive phrase</div>')

    def quote(self,q="Example archive",day=None):
        self.env["get_text"]=lambda url:self.page
        return self.c.verify_quote(f"{len(self.c.cases):032x}","123",day or self.day,q)

    def test_direct_invalid(self):
        for q in ["\u200b"*8,"\xad"*8,"."*12,"a\0bcdefgh","a"*181,"123     456"]:
            with self.subTest(q=q), self.assertRaises(ValueError):self.quote(q)
        with self.assertRaises(ValueError):self.quote(day="2026-02-29")
        self.assertFalse(self.c.cases)

    def test_archive(self):
        orig=self.page
        for page in [orig.replace("Trump","Other"),orig+orig,orig.replace("-05:00",""),orig.replace("/statuses/123","/statuses/7"),None]:
            self.page=page
            self.assertEqual(self.quote()["verdict"],"INSUFFICIENT")
        self.page=orig.replace("Example archive","Example &lt;redacted&gt; archive")
        self.assertEqual(self.quote()["verdict"],"INSUFFICIENT")
        self.page=orig
        self.assertEqual(self.quote(day="2026-12-10")["verdict"],"INSUFFICIENT")
        row=self.quote(" EXAMPLE\t  ARCHIVE ")
        self.assertEqual((row["query"],row["verdict"]),("example archive","SUPPORTED"))
        self.assertEqual(self.c.get_case(self.gl.message.sender_address+"-"+f"{len(self.c.cases)-1:032x}"),row)

    def test_feed(self):
        for patch in [dict(team_h_score=-1),dict(team_a_score=True),dict(event=14.0)]:
            self.s.rows=[dict(self.s.f,**patch)]
            self.assertEqual(self.s.run_case()["verdict"],"INSUFFICIENT")
        self.s.rows=[self.s.f]
        self.env["get_text"]=lambda url:json.dumps(self.s.rows if "fixtures" in url else dict(teams=self.s.teams+self.s.teams))
        self.assertEqual(self.s.run_case()["verdict"],"INSUFFICIENT")

    def test_bad_clock(self):
        for k in ["2026-02-29T12:00:00Z","2026-01-01T25:00:00Z"]:
            self.s.k=k
            with self.assertRaises(ValueError):self.s.run_case()
        self.assertFalse(self.c.cases)

    def test_web(self):
        src="https://www.nasa.gov/news"
        for url in ["http://www.nasa.gov/","https://www.nasa.gov.example.org/","https://nasa.gov@other.com/","https://localhost/"]:
            with self.assertRaises(ValueError): self.c.verify_web(self.n,"NASA mission",[url],False)
        for q in [" "*30,"\u200b"*10,"."*8]:
            with self.assertRaises(ValueError): self.c.verify_web(self.n,q,[src],False)
        self.assertFalse(self.c.cases)
        self.gl.nondet=self.gl.__class__(web=self.gl.__class__(render=lambda *a,**k:"NASA mission launched on Monday."))
        for i,label in enumerate([None,{},'SUPPORTED|0','SUPPORTED|2','SUPPORTED|1 extra','SUPPORTED|1']):
            self.gl.nondet.exec_prompt=lambda *a,**k:label
            row=self.c.verify_web(f"{i:032x}","NASA mission",[src],False)
            self.assertEqual(row['verdict'],'SUPPORTED' if i==5 else 'INSUFFICIENT')
        with self.assertRaises(ValueError):self.c.verify_quote("0"*32,"123",self.day,"Example archive")

    def test_discovery(self):
        env=dict(gl=self.gl)
        exec(Path("contracts/discovery.py").read_text(encoding="utf8").replace("import genlayer as gl",""),env)
        d=env["Discovery"]()
        self.gl.eq_principle.strict_eq=lambda fn:"ok"
        for start,end in [("2026-02-29",self.day),("2026-12-12",self.day)]:
            with self.assertRaises(ValueError):d.posts(start,end)
        for query in ["   ","\u200b"*8]:
            with self.assertRaises(ValueError):d.search(query,"web")
        self.assertEqual(d.posts("2024-02-29",self.day),"ok")
        self.assertEqual(d.football(),"ok")
