import unittest
from quota import capacity, run
from types import SimpleNamespace


def sample(used):
    return dict(allowed=True, windows=[dict(usedPercent=used, resetsAt=3600)])


class Scheduling(unittest.TestCase):
    def test_limits(self):
        data = sample(50)
        self.assertEqual(capacity(data, 0, 3, 10, 10), 3)
        data["windows"].extend(sample(79)["windows"])
        self.assertEqual(capacity(data, 0, 3, 10, 10), 1)
        data["allowed"] = False
        self.assertEqual(capacity(data, 0, 3, 10, 10), 0)
        with self.assertRaises(ValueError):
            capacity(data, 3600, 3, 10, 10)

    def test_pause_then_resume(self):
        args = SimpleNamespace(run=True, prompts=["a", "b", "c"], maximum=2, reserve=10, rate=10)
        snapshots = iter(map(sample, [60, 90, 80]))
        order = []
        def launch(prompt):
            order.append(prompt)
            return SimpleNamespace(poll=lambda: 0, wait=lambda: 0, returncode=0)
        run(args, lambda: next(snapshots), launch, lambda: 0, order.append)
        self.assertEqual(order, ["a", "b", 60, 60, "c"])
