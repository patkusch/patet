import tempfile
import unittest
from pathlib import Path

from helpers import ANON, PUBLISHABLE, REF, SERVICE, USER_SESSION
from patet.bundle import Found, read_site, scan_paths, scan_text
from patet.http import Response

APP = f"""
const s=createClient("https://{REF}.supabase.co","{ANON}");
await s.from("profiles").select("id, email, full_name");
await s.from( 'notes' ).insert({{a:1}});
const b = s.storage.from("avatars").list();
s.rpc("get_stats");
const xs = Array.from("abc");
const tok = "{USER_SESSION}";
"""


class Bundle(unittest.TestCase):
    def scan(self, text):
        f = Found()
        scan_text(text, "app.js", f)
        return f

    def test_finds_project_key_tables_buckets_functions(self):
        f = self.scan(APP)
        self.assertEqual(f.projects, {REF})
        self.assertEqual([k.kind for k in f.keys.values()], ["anon"])
        self.assertEqual(set(f.tables), {"profiles", "notes"})
        self.assertEqual(f.tables["profiles"], {"id", "email", "full_name"})
        self.assertEqual(f.buckets, {"avatars"})
        self.assertEqual(f.functions, {"get_stats"})

    def test_array_from_is_not_a_table(self):
        self.assertNotIn("abc", self.scan(APP).tables)

    def test_user_session_token_is_not_kept(self):
        self.assertEqual(len(self.scan(APP).keys), 1)

    def test_server_key_and_new_style_key(self):
        f = self.scan(f'x="{SERVICE}";y="{PUBLISHABLE}"')
        self.assertEqual([k.kind for k in f.server_keys], ["service_role"])
        self.assertEqual([k.kind for k in f.browser_keys], ["publishable"])
        self.assertEqual(f.projects, {REF})  # from the JWT's ref claim

    def test_minified_from(self):
        f = self.scan('e.from("orders").select("total,card_number")')
        self.assertEqual(f.tables["orders"], {"total", "card_number"})

    def test_scan_paths_reads_build_folder_and_skips_node_modules(self):
        with tempfile.TemporaryDirectory() as d:
            (Path(d) / "assets").mkdir()
            (Path(d) / "assets" / "index.js").write_text(APP)
            (Path(d) / "node_modules").mkdir()
            (Path(d) / "node_modules" / "x.js").write_text(f'"{SERVICE}"')
            (Path(d) / "readme.txt").write_text(f'"{SERVICE}"')
            f = scan_paths([d])
        self.assertEqual(f.server_keys, [])
        self.assertIn("profiles", f.tables)


class BucketNames(unittest.TestCase):
    def test_a_bucket_name_may_hold_dashes_dots_spaces_or_start_with_a_digit(self):
        f = Found()
        scan_text("""s.storage.from("user-uploads").list(); s.storage.from('2024.files'); s.storage
            .from(`Team photos`); s.from("notes"); s.storage.from("avatars")""", "app.js", f)
        self.assertEqual(f.buckets, {"user-uploads", "2024.files", "Team photos", "avatars"})
        self.assertEqual(set(f.tables), {"notes"})


class Redirects(unittest.TestCase):
    def test_scripts_are_read_from_the_address_the_page_ends_up_at(self):
        pages = {"https://app.example/": Response(200, {}, b'<script src="https://www.app.example/a.js"></script><script src="/b.js"></script>',
                                                  url="https://www.app.example/"),
                 "https://www.app.example/a.js": Response(200, {}, b's.from("orders")'),
                 "https://www.app.example/b.js": Response(200, {}, b's.from("notes")')}

        class Fake:
            def request(self, method, url):
                return pages.get(url, Response(404))

        self.assertEqual(set(read_site(Fake(), "https://app.example/").tables), {"orders", "notes"})


if __name__ == "__main__":
    unittest.main()
