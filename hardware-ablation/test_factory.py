"""Regression checks for the factory gates, independent of a connected FPGA."""
import csv
import tempfile
import unittest
from pathlib import Path

from eval_board import parse_board
from factory import trace, PHASES
from schedule_model import cost


class Gates(unittest.TestCase):
    def test_divider_crossover(self):
        self.assertEqual(cost(4), 160+652)
        self.assertEqual(cost(23), 32*24+82)
        self.assertEqual(cost(37), 1216+82)
        self.assertEqual(cost(23)-cost(22), 2)
        self.assertEqual(cost(24)-cost(23), 32)

    def test_duplicate_readback(self):
        sample = "CYCLE,0,4f6e6365,191667\n"
        self.assertEqual(parse_board(sample), {("Once",0):191667})
        with self.assertRaises(ValueError):
            parse_board(sample+sample)

    def test_bad_accounting(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp)
            def populate(last, cycles):
                with (path/"phases.csv").open("w",newline="") as file:
                    writer = csv.writer(file)
                    writer.writerow(["request_id","token","cycles",*PHASES])
                    for i in [*range(767),last]:
                        writer.writerow([i//24,i%24+1,cycles,*([1]*len(PHASES))])
            populate(767,len(PHASES))
            self.assertEqual(len(trace(path)),768)
            populate(766,len(PHASES))
            with self.assertRaises(ValueError):
                trace(path)
            populate(767,len(PHASES)+1)
            with self.assertRaises(ValueError):
                trace(path)


if __name__ == "__main__":
    unittest.main()
