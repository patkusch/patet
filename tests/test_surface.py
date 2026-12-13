import unittest

from helpers import ANON, FakeSupabase
from patet.http import Response, Transport
from patet.keys import classify
from patet.surface import probe_bucket, read_auth

KEY = classify(ANON, "x")


class Surface(unittest.TestCase):
    def test_auth_settings(self):
        with FakeSupabase() as fake:
            a = read_auth(Transport(delay=0), fake.url, KEY)
        self.assertEqual((a.signup_open, a.autoconfirm, a.anonymous, a.providers), (True, True, False, ["email"]))

    def test_auth_settings_missing_fields_are_unknown(self):
        with FakeSupabase(auth={"external": {}}) as fake:
            a = read_auth(Transport(delay=0), fake.url, KEY)
        self.assertEqual((a.signup_open, a.autoconfirm, a.anonymous), (None, None, None))

    def test_buckets(self):
        with FakeSupabase() as fake:
            t = Transport(delay=0)
            states = {b: probe_bucket(t, fake.url, KEY, b).state for b in ("avatars", "invoices", "nope")}
            bodies = [h for m, _, h in fake.log if m == "POST"]
        self.assertEqual(states, {"avatars": "listable", "invoices": "closed", "nope": "missing"})
        self.assertEqual(len(bodies), 3)

    def test_an_answer_that_is_not_a_file_list_is_not_called_closed(self):
        class Says:
            def __init__(self, body):
                self.body = body

            def request(self, *a):
                return Response(200, {}, self.body)

        for body in (b"<html>maintenance</html>", b'{"message":"hello"}'):
            self.assertEqual(probe_bucket(Says(body), "http://x", KEY, "avatars").state, "error", body)
        self.assertEqual(probe_bucket(Says(b"[]"), "http://x", KEY, "avatars").state, "closed")


if __name__ == "__main__":
    unittest.main()
