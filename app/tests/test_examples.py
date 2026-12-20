"""Public examples run via separate processes. Only the state folder survives."""
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest


def post(base, *records, ack=0, seal=0):
    return dict(op="post", key=f"batch-{base}", base=base, records=records, ack=ack, seal=seal)


ask = dict(seq=1, kind="ORDER",event=dict(op="NEW",id="A",trader="Z",side="SELL",
                                           type="LIMIT",price=100,qty=5))
buy = dict(seq=2, kind="ORDER",event=dict(op="NEW",id="B",trader="Y",side="BUY",type="MARKET",qty=5))
fix = dict(seq=3,kind="AMEND",target=1,event={**ask["event"],"price":99})
read = dict(op="read",limit=20)


class Examples(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.state = self.tmp/"state"
        self.state.mkdir()

    def call(self, request, cut=None, archive=None):
        p = self.tmp/"input"
        p.write_text(json.dumps(request))
        args = [sys.executable,"-m","matching",str(self.state),str(p)]
        if archive is not None:
            a=self.tmp/"archive"
            a.write_text("".join(json.dumps(x)+"\n" for x in archive))
            args.append(str(a))
        if cut:
            args.extend(["--cut",cut])
        result = subprocess.run(args, capture_output=True, text=True,timeout=5)
        self.assertEqual(result.returncode, 86 if cut else 0, result.stderr)
        if not cut:
            return json.loads(result.stdout)

    def test_trade(self):
        r = self.call(post(0, ask, buy))
        self.assertEqual(r, dict(version=1,through=2,sealed=0,held=[],acked=0,tail=1,
            book=dict(bids=[],asks=[]),pending_stops=[],settled=dict(count=0,qty=0,notional=0),stale=[]))
        self.assertEqual(self.call(read)["entries"], [dict(offset=1,action="ADD",slot=2,part=1,
                                                    price=100,qty=5,aggressor="B",resting="A")])

    def test_gap_and_correction(self):
        self.assertEqual(self.call(post(0,buy,buy))["held"],[2])
        self.call(post(1,ask))
        r = self.call(post(2,fix,ack=1,seal=2))
        self.assertEqual(r["settled"],dict(count=1,qty=5,notional=495))
        self.assertEqual([(e["action"],e["price"]) for e in self.call(read)["entries"]],
                         [("BUST",100),("ADD",99)])
        self.assertEqual(self.call(post(3,dict(seq=4,kind="RETRACT",target=3),seal=2))["stale"],[4])

    def test_cuts(self):
        first=post(0,ask)
        self.call(first,"before")
        self.assertEqual(self.call(read)["version"],0)
        self.call(first,"after")
        self.call(post(1,buy))
        self.assertEqual(self.call(first)["version"],1)
        self.assertEqual(self.call(read)["tail"],1)

    def test_history(self):
        r = self.call(dict(op="import",key="load",base=0),archive=[ask["event"],buy["event"]])
        self.assertEqual((r["sealed"],r["settled"]["notional"],r["tail"]),(2,500,0))
