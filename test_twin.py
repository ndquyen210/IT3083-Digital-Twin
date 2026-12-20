import unittest
from unittest.mock import patch
from argparse import Namespace
from digital_twin import Twin, predict, connection_state
from digital_twin_opcua import target
from motor_simulator import advance, network
from network_lab import cases


class TestTwin(unittest.TestCase):
    def test_intervals(self):
        for interval, trigger in [(0.1, 67), (0.5, 68), (1, 69), (2, 72), (5, 80)]:
            model = Twin()
            temp = 25
            for i in range(round(120 / interval)):
                t = round(i * interval, 2)
                model.accept(i, t, round(temp, 2), 1)
                temp = advance(temp, t, interval)
            self.assertEqual(model.trigger, trigger)
            self.assertEqual(model.samples, round(120 / interval))

    def test_missing_and_duplicate(self):
        m = Twin()
        for i in [0, 1, 1, 3, 4]:
            m.accept(i, i, predict(i) + 8, 1)
        self.assertEqual(m.samples, 4)
        self.assertFalse(m.alarm)
        m.accept(5, 5, predict(5) + 8, 1)
        self.assertTrue(m.alarm)
        self.assertTrue(target(m, False, 63, 8, "COOLING_FAULT"))
        m.accept(6, 6, predict(6), 1)
        self.assertFalse(m.alarm)
        self.assertTrue(target(m, True, 57, 2, "COOLING_FAULT"))
        self.assertTrue(target(m, True, 59, 2, "NORMAL"))
        self.assertFalse(target(m, True, 58, 3, "NORMAL"))

    def test_stale(self):
        self.assertEqual(connection_state(True, 4, 1, False), "Dữ liệu quá hạn")
        self.assertEqual(connection_state(True, 4, 5, False), "Đang nhận")
        self.assertEqual(connection_state(False, 0, 1, False), "Mất kết nối MQTT")
        self.assertEqual(connection_state(True, 30, 1, True), "Đã nhận mẫu cuối")

    @patch("motor_simulator.subprocess.run")
    def test_netem_cleanup(self, run):
        args = Namespace(interface="test0", delay=0, loss=0)
        with self.assertRaises(KeyboardInterrupt):
            with network(args) as change:
                change(100)
                raise KeyboardInterrupt
        self.assertEqual(
            [c.args[0][4] for c in run.call_args_list], ["add", "change", "del"]
        )
        self.assertIn("100%", run.call_args_list[1].args[0])
        run.reset_mock()
        run.side_effect = RuntimeError()
        with self.assertRaises(RuntimeError):
            with network(args):
                self.fail()
        self.assertEqual(run.call_count, 1)
        self.assertEqual(
            [len(cases(k)) for k in ["delay", "loss", "outage"]], [5, 4, 1]
        )


if __name__ == "__main__":
    unittest.main()
