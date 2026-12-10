import copy
import datetime as dt
import unittest
from unittest.mock import patch
import collector as c

class SafetyChecks(unittest.TestCase):
    def rows(self,age=2):
        stamp=(dt.datetime.now(c.TZ)-dt.timedelta(seconds=age)).isoformat()
        return [dict(symbol=s,price=1,as_of=stamp) for s in c.SYMBOLS]
    def test_reject_stale_missing_future_and_invalid(self):
        for rows in (self.rows(61),self.rows()[:-1],self.rows(-30)):
            with self.assertRaises(ValueError):c.validate(rows,dt.datetime.now(c.TZ))
        rows=self.rows();rows[0]['price']=0
        with self.assertRaises(ValueError):c.validate(rows,dt.datetime.now(c.TZ))
    @patch('collector.time.sleep')
    def test_transport_failure_switches_to_secondary(self,_):
        def fake(source):
            if source=='tencent':raise TimeoutError('injected')
            return self.rows()
        r=c.quotes(fetcher=fake)
        self.assertEqual(r['source'],'sina');self.assertEqual(len(r['attempts']),3)
    @patch('collector.time.sleep')
    def test_stale_primary_switches_and_total_failure_returns_no_quotes(self,_):
        r=c.quotes(fetcher=lambda s:self.rows(120 if s=='tencent' else 1))
        self.assertEqual(r['source'],'sina')
        r=c.quotes(fetcher=lambda s:self.rows(120))
        self.assertEqual(r['status'],'unavailable_or_stale');self.assertEqual(r['quotes'],[])

if __name__=='__main__':unittest.main()
