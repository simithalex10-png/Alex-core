"""Progressive lockout tests for administrator password bootstrap."""
import unittest
import servidor


class AdminLoginLockoutTests(unittest.TestCase):
    def setUp(self):
        with servidor.AUTH_LOCK:
            servidor.AUTH_FAILURES.clear()

    def tearDown(self):
        with servidor.AUTH_LOCK:
            servidor.AUTH_FAILURES.clear()

    def test_fifth_failure_starts_one_minute_lockout(self):
        for index in range(5):
            servidor.record_auth_attempt("192.0.2.10", False, now=100 + index)
        self.assertEqual(servidor.auth_lockout_remaining("192.0.2.10", now=104), 60)

    def test_repeated_failures_increase_lockout_with_one_hour_cap(self):
        for index in range(8):
            servidor.record_auth_attempt("192.0.2.11", False, now=200 + index)
        self.assertEqual(servidor.auth_lockout_remaining("192.0.2.11", now=207), 480)
        for index in range(20):
            servidor.record_auth_attempt("192.0.2.11", False, now=208 + index)
        self.assertLessEqual(servidor.auth_lockout_remaining("192.0.2.11", now=227), 3600)

    def test_success_clears_failures_and_lockout(self):
        for index in range(5):
            servidor.record_auth_attempt("192.0.2.12", False, now=300 + index)
        servidor.record_auth_attempt("192.0.2.12", True, now=305)
        self.assertEqual(servidor.auth_lockout_remaining("192.0.2.12", now=306), 0)

    def test_failure_window_expires(self):
        for index in range(5):
            servidor.record_auth_attempt("192.0.2.13", False, now=400 + index)
        self.assertEqual(servidor.auth_lockout_remaining("192.0.2.13", now=1300), 0)


if __name__ == "__main__":
    unittest.main()
