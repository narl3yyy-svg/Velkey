"""Public Suffix List matching used by Auto-Type (demo hosts only)."""
import unittest

from tests.helpers import ROOT  # noqa: F401
from velkey import browser, psl


class TestPublicSuffixList(unittest.TestCase):
    def test_list_ships_with_velkey(self):
        self.assertTrue(psl.loaded())

    def test_normal_wildcard_and_exception_rules(self):
        self.assertEqual(psl.public_suffix("www.example.co.uk"), "co.uk")
        self.assertEqual(psl.public_suffix("alice.github.io"), "github.io")   # PRIVATE section
        self.assertEqual(psl.public_suffix("a.b.ck"), "b.ck")                 # *.ck
        self.assertEqual(psl.public_suffix("www.ck"), "ck")                   # !www.ck
        self.assertEqual(psl.public_suffix("example.unknowntld"), "unknowntld")  # implicit "*"

    def test_registrable_domain(self):
        self.assertEqual(psl.registrable_domain("login.example.com"), "example.com")
        self.assertEqual(psl.registrable_domain("a.b.ck"), "a.b.ck")
        self.assertEqual(psl.registrable_domain("www.ck"), "www.ck")
        self.assertEqual(psl.registrable_domain("co.uk"), "co.uk")  # a bare suffix stays whole
        self.assertEqual(psl.registrable_domain("Example.COM."), "example.com")

    def test_ips_and_single_label_hosts_are_whole(self):
        self.assertEqual(psl.registrable_domain("192.168.1.10"), "192.168.1.10")
        self.assertEqual(psl.registrable_domain("::1"), "::1")
        self.assertEqual(psl.registrable_domain("localhost"), "localhost")
        self.assertEqual(psl.site_label("192.168.1.10"), "")

    def test_idn_rules_match_punycode_hosts(self):
        self.assertEqual(psl.public_suffix("example.xn--55qx5d.cn"), "xn--55qx5d.cn")

    def test_hostname(self):
        self.assertEqual(psl.hostname("https://alex@example.com:8443/a?b"), "example.com")
        self.assertEqual(psl.hostname("example.com/path"), "example.com")
        self.assertEqual(psl.hostname("http://[::1]:8080/"), "::1")
        self.assertEqual(psl.hostname(""), "")

    def test_site_label(self):
        self.assertEqual(psl.site_label("login.examplebank.co.uk"), "examplebank")
        self.assertEqual(psl.site_label("alice.github.io"), "alice")
        self.assertEqual(psl.site_label("github.io"), "")


SHARED_HOSTING = [
    ("alice.github.io", "evil.github.io"),
    ("myapp.vercel.app", "phish.vercel.app"),
    ("shop.myshopify.com", "scam.myshopify.com"),
    ("a.s3.amazonaws.com", "b.s3.amazonaws.com"),
]
SAME_SITE = [
    ("accounts.google.com", "mail.google.com"),
    ("foo.co.uk", "www.foo.co.uk"),
    ("bank.com.au", "login.bank.com.au"),
]


class TestSameSite(unittest.TestCase):
    def test_tenants_of_shared_hosting_are_different_sites(self):
        for a, b in SHARED_HOSTING:
            with self.subTest(a=a, b=b):
                self.assertNotEqual(browser.site("https://%s/" % a), browser.site("https://%s/" % b))
                self.assertFalse(browser.same_site("https://%s/" % a, "https://%s/x" % b))
                self.assertFalse(browser.same_site("https://%s/" % a, "https://%s/x" % b, strict=True))

    def test_subdomains_of_one_site_match(self):
        for a, b in SAME_SITE:
            with self.subTest(a=a, b=b):
                self.assertEqual(browser.site("https://%s/" % a), browser.site("https://%s/" % b))
                self.assertTrue(browser.same_site("https://%s/" % a, "https://%s/login" % b))

    def test_different_registrable_domains_under_one_suffix(self):
        self.assertFalse(browser.same_site("https://foo.co.uk/", "https://bar.co.uk/"))

    def test_ips_and_localhost(self):
        self.assertTrue(browser.same_site("http://192.168.1.10/", "http://192.168.1.10:8080/login"))
        self.assertFalse(browser.same_site("http://192.168.1.10/", "http://192.168.1.11/"))
        self.assertTrue(browser.same_site("http://localhost:3000/", "http://localhost/"))
        self.assertFalse(browser.same_site("http://localhost/", "http://example.com/"))
        self.assertFalse(browser.same_site("", "https://example.com/"))

    def test_strict_host_needs_same_host_or_parent(self):
        self.assertTrue(browser.same_site("https://example.com/", "https://login.example.com/", strict=True))
        self.assertTrue(browser.same_site("https://www.example.com/", "https://example.com/", strict=True))
        self.assertTrue(browser.same_site("https://foo.co.uk/", "https://www.foo.co.uk/", strict=True))
        self.assertFalse(browser.same_site("https://accounts.google.com/", "https://mail.google.com/", strict=True))
        self.assertFalse(browser.same_site("https://login.example.com/", "https://example.com/", strict=True))


if __name__ == "__main__":
    unittest.main()
