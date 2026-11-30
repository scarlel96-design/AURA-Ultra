import json
import unittest

from test_coverage_inventory import JUNIT, JUNIT_URL, end, start, trace
import coverage_inventory as inv


def progress(i, at, url=JUNIT_URL):
    return {"id": i, "time": at, "detailsClassName": "ResourceProgress",
            "details": {"location": url}}


class TraceIntegrityTest(unittest.TestCase):
    def test_inv01_progress_only_resource(self):
        r = trace(start(1, "Evaluate settings"), start(2, "Resolve plugin x", 1),
                  progress(2, 3), end(2), end(1))
        row, = r["requests"]
        self.assertEqual((row["coordinate"], row["artifact"]), JUNIT)
        self.assertEqual(row["context"], ["plugin", "settings"])
        self.assertEqual(row["event_kind"], "progress")
        self.assertEqual(row["event_time"], 3)
        self.assertEqual(row["operation_result"], "FINISHED")

    def test_inv02_orphan_progress_is_recoverable(self):
        r = trace(start(1, "Other"), end(1), progress(999, 3))
        self.assertEqual(r["orphan_progress"], [{"id": 999, "time": 3}])
        row, = r["requests"]
        self.assertEqual(row["operation_result"], "ORPHAN_PROGRESS")
        self.assertFalse(row["ancestry_complete"])

    def test_inv03_reversed_time_and_late_progress(self):
        s = start(1, "Download " + JUNIT_URL)
        s["startTime"] = 100
        r = trace(s, end(1), start(2, "Other"), progress(2, 11), end(2))
        self.assertEqual(r["invalid_operation_times"], [1])
        self.assertEqual(r["invalid_progress_times"], [{"id": 2, "time": 11}])
        self.assertEqual([x["operation_result"] for x in r["requests"]], ["INVALID_TIME_ORDER"] * 2)

    def test_inv04_duplicate_json_keys_both_levels(self):
        records = [
            '{"id":1,"id":2,"startTime":0,"displayName":"Other"}',
            '{"id":1,"startTime":0,"displayName":"Other","details":{"uri":"a","uri":"b"}}',
        ]
        for source in records:
            with self.subTest(source=source), self.assertRaisesRegex(ValueError, "Duplicate JSON key"):
                inv.analyze([source, json.dumps(end(2))], {})

    def test_boolean_and_nonfinite_time_rejected(self):
        for time in ("true", "1.5", "NaN"):
            with self.subTest(time=time), self.assertRaises(ValueError):
                inv.analyze(['{"id":1,"startTime":' + time + ',"displayName":"Other"}'], {})


if __name__ == "__main__":
    unittest.main()
