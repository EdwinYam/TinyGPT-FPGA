"""Controller and generator tests, without hardware access."""
import unittest
from generate_rtl import parallel_v, wider_qk, shorten, ROOT
from optimize import Design, RUNS, scan, trace


class Search(unittest.TestCase):
    def test_replan_after_divider(self):
        data = trace(RUNS/"profile-stream-1215")
        self.assertEqual(scan(data,Design())["div12"],3474.75)
        for r in data.values():
            r.update(Design(12).phases(int(r["context"])))
        self.assertEqual(scan(data,Design(12)),dict(v4=8296.5,v2=6900.375,qk4=4044.0))
        with self.assertRaises(ValueError):
            scan(data,Design())

    def test_transforms_commute(self):
        core = (ROOT/"gelu_stream/rtl/tinygpt_core.sv").read_text()
        for width in (2,4):
            self.assertEqual(wider_qk(parallel_v(core,width)),parallel_v(wider_qk(core),width))
        div = (ROOT/"gelu_stream/rtl/attention_divider.sv").read_text()
        self.assertEqual(shorten(div),(ROOT/"stream_div12/rtl/attention_divider.sv").read_text())
        with self.assertRaises(ValueError):
            shorten(shorten(div))

    def test_no_duplicate_directions(self):
        self.assertEqual(list(Design(12,4,4).options()),[])
        for c in range(1,65):
            for width in (1,2,4):
                groups = (c+width-1)//width
                self.assertEqual([i*width+j for i in range(groups) for j in range(width)
                                  if i*width+j<c],list(range(c)))
                self.assertEqual(Design(12,width,4).phases(c)["weighted_v"],32*(groups+1))


if __name__=="__main__":
    unittest.main()
