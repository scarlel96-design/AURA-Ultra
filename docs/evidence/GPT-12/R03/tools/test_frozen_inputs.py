import unittest
from frozen_inputs import artifact_map,delta

class FrozenTests(unittest.TestCase):
    def test_reject_duplicate_and_unknown(self):
        row={"coordinate":"g:a:1","artifact":"a.jar","sha256":["a"*64],"trust":"UNREVIEWED"}
        self.assertEqual(artifact_map([row]),{("g:a:1","a.jar"):"a"*64})
        for rows in ([row,row],[dict(row,trust="APPROVED")],[dict(row,sha256=["x"*64])],[dict(row,sha256=[])]):
            with self.assertRaises(ValueError): artifact_map(rows)
    def test_delta(self):
        old={("g:a:1","a.jar"):"a"*64}
        new=dict(old,**{})
        new.update({("g:b:"+str(i),"b.jar"):"b"*64 for i in range(30)})
        self.assertEqual(len(delta(old,new)),30)
        bad=dict(new);bad[next(iter(old))]="c"*64
        with self.assertRaises(ValueError): delta(old,bad)
        bad=dict(new);bad.pop(next(k for k in new if k not in old))
        with self.assertRaises(ValueError): delta(old,bad)

if __name__=="__main__": unittest.main()
