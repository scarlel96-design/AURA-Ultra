import unittest
from delta_provenance import BC,signature_status
class ProvenanceTests(unittest.TestCase):
    def test_strong_pinned_only(self):
        sub="A"*40
        good=f"[GNUPG:] VALIDSIG {sub} 2026-11-30 1796000000 0 4 0 1 10 00 {BC}"
        self.assertTrue(signature_status(good,BC,{sub}))
        for bad in ("",good.replace(" 10 00 "," 2 00 "),good.replace(BC,"B"*40),good+"\n[GNUPG:] REVKEYSIG x",good+"\n"+good):
            self.assertFalse(signature_status(bad,BC,{sub}))
        self.assertFalse(signature_status(good,BC,set()))
if __name__=="__main__":unittest.main()
