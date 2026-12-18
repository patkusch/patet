import contextlib
import io
import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from helpers import ANON, SECRET, SERVICE, TABLES, FakeSupabase
from patet.bundle import Found
from patet.cli import main


def run(argv):
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        code = main(argv)
    return code, out.getvalue(), err.getvalue()


class Check(unittest.TestCase):
    def test_end_to_end(self):
        with FakeSupabase() as fake:
            code, out, _ = run(["check", fake.url + "/", "--supabase-url", fake.url,
                                "--i-own-this", "--json", "--delay", "0"])
        d = json.loads(out)
        states = {t["name"]: t["state"] for t in d["tables"]}
        self.assertEqual(states, {"profiles": "exposed", "notes": "hidden", "payroll": "blocked",
                                  "orders": "missing"})  # orders comes from the lazily loaded chunk
        self.assertEqual({b["name"]: b["state"] for b in d["buckets"]},
                         {"avatars": "listable", "invoices": "closed"})
        self.assertEqual(d["summary"]["high"], 2)  # profiles (email) and the listable bucket
        self.assertEqual(code, 1)

    def test_without_ownership_nothing_is_asked_of_supabase(self):
        with FakeSupabase() as fake:
            code, out, err = run(["check", fake.url + "/", "--supabase-url", fake.url, "--delay", "0"])
            paths = [p for _, p, _ in fake.log]
        self.assertFalse([p for p in paths if p.startswith(("/rest", "/auth", "/storage"))], paths)
        self.assertIn("--i-own-this", err)
        self.assertIn("profiles", out)
        self.assertEqual(code, 0)

    def test_columns_makes_passport_table_critical_and_fix_prints_sql(self):
        with FakeSupabase() as fake:
            code, out, _ = run(["check", fake.url + "/", "--supabase-url", fake.url, "--i-own-this",
                                "--columns", "--fix", "--delay", "0"])
        self.assertIn("[CRITICAL] Anyone can read 57 rows of `profiles`", out)
        self.assertIn("alter table public.profiles enable row level security;", out)
        self.assertNotIn("X0000000", out)
        self.assertNotIn(ANON, out)

    def test_server_key_in_page_fails_even_without_ownership(self):
        with FakeSupabase() as fake:
            code, out, _ = run(["check", fake.url + "/leaky", "--delay", "0"])
        self.assertIn("A server key is in your website's code", out)
        self.assertNotIn(SERVICE, out)
        self.assertEqual(code, 1)

    def test_url_or_project_and_key_required(self):
        self.assertEqual(run(["check"])[0], 2)

    def test_a_check_that_failed_is_not_a_pass(self):
        with FakeSupabase() as fake:
            base = ["check", "--supabase-url", fake.url, "--key", ANON, "--i-own-this", "--delay", "0", "--tables"]
            with mock.patch.dict(TABLES, {"broken": (500, None, None)}):
                self.assertEqual(run(base + ["notes"])[0], 0)
                code, out, _ = run(base + ["notes,broken"])
                self.assertEqual(code, 2)
                self.assertIn("Could not check: table `broken`", out)
                self.assertEqual(run(base + ["profiles,broken", "--columns"])[0], 1)  # something open matters more

    def test_two_projects_in_one_page_asks_which_one(self):
        two = Found(projects={"a" * 20, "b" * 20})
        with mock.patch("patet.cli.read_site", return_value=two), mock.patch("patet.cli.probe_tables") as asked:
            code, _, err = run(["check", "https://app.example", "--i-own-this", "--key", ANON])
        self.assertEqual(code, 2)
        self.assertIn("--supabase-url", err)
        asked.assert_not_called()

    def test_no_browser_key_in_the_page_is_not_a_pass(self):
        with mock.patch("patet.cli.read_site", return_value=Found()), mock.patch("patet.cli.probe_tables") as asked:
            code, out, err = run(["check", "https://app.example", "--i-own-this", "--supabase-url", "http://x"])
        self.assertEqual(code, 2)
        self.assertIn("no browser key", err)
        self.assertNotIn("Nothing open found", out)
        asked.assert_not_called()

    def test_bad_key(self):
        self.assertEqual(run(["check", "--supabase-url", "http://x", "--key", "nope"])[0], 2)

    def test_unreachable_site(self):
        self.assertEqual(run(["check", "http://127.0.0.1:9/", "--delay", "0"])[0], 2)


class Scan(unittest.TestCase):
    def test_build_folder(self):
        with tempfile.TemporaryDirectory() as d:
            (Path(d) / "index.js").write_text(f'createClient("https://abcdefghijklmnopqrst.supabase.co","{ANON}")')
            self.assertEqual(run(["scan", d])[0], 0)
            (Path(d) / "admin.js").write_text(f'"{SERVICE}"')
            code, out, _ = run(["scan", d, "--json"])
        self.assertEqual(code, 1)
        self.assertEqual(json.loads(out)["summary"]["critical"], 1)


class ScanReadNothing(unittest.TestCase):
    def test_a_folder_that_does_not_exist_is_not_a_pass(self):
        with tempfile.TemporaryDirectory() as d:
            (Path(d) / "index.js").write_text("1")
            for argv in (["scan", d + "/dits"], ["scan", d, d + "/dits"]):
                code, out, err = run(argv)
                self.assertEqual((code, out), (2, ""))
                self.assertIn("dits: no such file or folder", err)

    def test_a_folder_with_no_pages_or_scripts_is_not_a_pass(self):
        with tempfile.TemporaryDirectory() as d:
            (Path(d) / "readme.txt").write_text("hello")
            code, out, err = run(["scan", d])
        self.assertEqual((code, out), (2, ""))
        self.assertIn("found no HTML or JavaScript", err)


class Addresses(unittest.TestCase):
    def test_an_address_without_https_or_a_site_is_refused_with_an_example(self):
        for url in ("myapp.example", "file:///etc/hosts", "https://", "https://my app.example"):
            for argv in (["check", url], ["check", "--supabase-url", url, "--key", ANON, "--i-own-this", "--tables", "notes"]):
                code, out, err = run(argv)
                self.assertEqual((code, out), (2, ""), argv)
                self.assertIn("is not a web address", err)


class TableNames(unittest.TestCase):
    def test_a_name_patet_cannot_ask_for_is_refused_not_dropped(self):
        with FakeSupabase() as fake:
            base = ["check", "--supabase-url", fake.url, "--key", ANON, "--i-own-this", "--delay", "0", "--tables"]
            code, out, err = run(base + ["notes,public.payroll,user list"])
            self.assertEqual((code, out), (2, ""))
            self.assertIn("public.payroll, user list", err)
            self.assertEqual(fake.log, [])
            self.assertEqual(run(base + [" notes , "])[0], 0)


class ServerKeyGiven(unittest.TestCase):
    def test_a_server_key_is_refused_and_not_blamed_on_the_page(self):
        for key in (SERVICE, SECRET):
            with FakeSupabase() as fake:
                code, out, err = run(["check", "--supabase-url", fake.url, "--key", key, "--i-own-this", "--delay", "0"])
                self.assertEqual((code, out), (2, ""))
                self.assertIn("--key is a server key", err)
                self.assertNotIn(key, err)
                self.assertEqual(fake.log, [])


if __name__ == "__main__":
    unittest.main()
