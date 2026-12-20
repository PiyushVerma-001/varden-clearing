import unittest
from matching.auction import uncross
from matching.engine import Trade


def cross(buys, sells, limits=(), reference=100):
    return dict(op="CROSS",id="X",reference=reference,
        orders=[dict(id=i,member=m,side=side,price=p,qty=q)
                for side,rows in [("BUY",buys),("SELL",sells)] for i,m,p,q in rows],
        limits=[dict(buyer=b,seller=s,qty=q) for b,s,q in limits])


class CrossTests(unittest.TestCase):
    def test_third_party_volume(self):
        x=cross([("b1","A",102,2),("b2","B",102,2)],
                [("s1","C",99,2),("s2","B",99,2)],[("A","C",1)])
        self.assertEqual(uncross(x), [Trade(100,2,"b1","s2"),Trade(100,2,"b2","s1")])

    def test_credit_is_per_pair(self):
        x=cross([("b","X",100,5),("a","X",105,3)],[("q","Y",99,9)],[("X","Y",4)])
        self.assertEqual(uncross(x),[Trade(100,3,"a","q"),Trade(100,1,"b","q")])

    def test_no_self_execution(self):
        x=cross([("b","Z",123,7)],[("s","Z",97,2)])
        self.assertEqual(uncross(x),[])

    def test_high_priority_block_can_expire(self):
        x=cross([("a","A",100,5),("b","B",100,4),("c","C",100,4)],[("s","D",100,8)])
        for o in x["orders"][:3]:
            o["min_fill"]=o["qty"]
        self.assertEqual(uncross(x),[Trade(100,4,"b","s"),Trade(100,4,"c","s")])

    def test_minimum_can_span_counterparties(self):
        x=cross([("a","A",100,10)],[("s","B",100,3),("t","C",100,4)])
        x["orders"][0]["min_fill"]=6
        self.assertEqual(uncross(x),[Trade(100,3,"a","s"),Trade(100,4,"a","t")])
