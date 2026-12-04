"""The tray icon must be cheap to serve: the panel re-reads it often."""
import time
import unittest

from tests.helpers import HAVE_GI, needs_gi

if HAVE_GI:
    from velkey import tray


@needs_gi
class TestTray(unittest.TestCase):
    def test_icon_is_built_once_and_served_fast(self):
        t = tray.Tray(lambda: None, [])
        first = t._sni_prop(None, None, None, None, "IconPixmap")
        self.assertEqual(first.get_type_string(), "a(iiay)")
        self.assertGreater(first.n_children(), 0)
        start = time.perf_counter()
        for _ in range(200):
            self.assertIs(t._sni_prop(None, None, None, None, "IconPixmap"), first)
            t._sni_prop(None, None, None, None, "ToolTip")
        self.assertLess(time.perf_counter() - start, 0.2)

    def test_unchanged_tooltip_is_not_resent(self):
        t = tray.Tray(lambda: None, [])
        sent = []
        t.ok, t.bus = True, type("Bus", (), {"emit_signal": lambda self, *a: sent.append(a)})()
        t.set_tooltip("Velkey — Demo")
        t.set_tooltip("Velkey — Demo")
        self.assertEqual(len(sent), 1)

    def test_click_token_is_kept_for_one_activation(self):
        """Plasma sends ProvideXdgActivationToken just before Activate; the window
        needs that token to be allowed to the front on Wayland."""
        from gi.repository import GLib
        t = tray.Tray(lambda: None, [])
        self.assertIn("ProvideXdgActivationToken",
                      [m.name for m in __import__("gi.repository.Gio", fromlist=["Gio"])
                       .DBusNodeInfo.new_for_xml(tray.SNI_XML).interfaces[0].methods])
        replies = []
        inv = type("Inv", (), {"return_value": lambda self, v: replies.append(v)})()
        t._sni_call(None, None, None, None, "ProvideXdgActivationToken", GLib.Variant("(s)", ("demo-token",)), inv)
        self.assertEqual(replies, [None])
        self.assertEqual(t.take_token(), "demo-token")
        self.assertIsNone(t.take_token())


if __name__ == "__main__":
    unittest.main()
