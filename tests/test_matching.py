"""Auto-Type matching: which entry may be typed into which window or page.
Security-critical, and pure: these tests run without GTK or a display."""
from tests.helpers import TempDir, demo_entry, fast_db, group
from velkey.autotype import matching


class TestMatching(TempDir):
    def setUp(self):
        super().setUp()
        self.db = fast_db(self.path("demo.kdbx"))
        self.e = demo_entry(group(self.db, "Internet"), url="https://shop.example.com/login")

    def match(self, title, url=""):
        return matching.match_sequence(self.e, title, True, url) is not None

    def test_real_url_must_match_the_entry_site(self):
        self.assertTrue(self.match("Sign in - Helium", "https://shop.example.com/signin"))
        self.assertTrue(self.match("Sign in - Helium", "https://accounts.example.com/"))  # same site
        self.assertFalse(self.match("Example Shop - Helium", "https://example.com.evil.test/"))
        self.assertFalse(self.match("Example Shop - Helium", "https://examp1e.com/"))

    def test_shared_hosting_tenants_never_match(self):
        self.e.url = "https://alice.github.io/login"
        self.assertTrue(self.match("Sign in - Helium", "https://alice.github.io/login"))
        self.assertFalse(self.match("Sign in - Helium", "https://evil.github.io/login"))
        self.e.url = "https://myapp.vercel.app/"
        self.assertFalse(self.match("Sign in - Helium", "https://phish.vercel.app/"))

    def test_strict_host_option(self):
        e = self.e  # https://shop.example.com/login
        self.assertIsNotNone(matching.match_sequence(e, "x", True, "https://shop.example.com/a", True))
        self.assertIsNotNone(matching.match_sequence(e, "x", True, "https://eu.shop.example.com/a", True))
        self.assertIsNone(matching.match_sequence(e, "x", True, "https://accounts.example.com/", True))

    def test_title_match_uses_the_tenant_name_not_the_host(self):
        self.e.url = "https://alice.github.io/"
        self.e.title = "Alice blog"
        self.assertFalse(self.match("GitHub — Mozilla Firefox"))
        self.assertTrue(matching._domain_hit("alice.github.io", "alice's page — firefox"))
        self.assertFalse(matching._domain_hit("alice.github.io", "github — firefox"))

    def test_lookalike_title_is_not_enough_when_url_known(self):
        self.assertFalse(self.match("Example Shop login", "https://phish.test/"))

    def test_title_fallback_without_url(self):
        self.assertTrue(self.match("Example Shop — Mozilla Firefox"))
        self.assertFalse(self.match("Some Other Site"))

    def test_url_window_rules(self):
        self.e.set_associations([("https://login.example.org/users/*", "")])
        self.assertTrue(self.match("Login", "https://login.example.org/users/sign_in?x=1"))
        self.assertFalse(self.match("Login", "https://evil.test/?https://login.example.org/users/"))
        self.e.set_associations([("??:URL:https://login.example.org/*", "")])
        self.assertTrue(self.match("Login", "https://login.example.org/a"))
        self.assertFalse(self.match("Login", ""))

    def test_disabled_entries_are_never_offered(self):
        self.e.autotype_enabled = False
        self.assertEqual(matching.find_matches(self.db, "Example Shop", True, "https://shop.example.com/"), [])
