"""Memory hygiene: locked databases leave memory, one-shot menus don't pile up."""
import gc
import unittest
import weakref

from tests.helpers import HAVE_GI, TempDir, demo_entry, fast_db, group
from velkey import kdbx, memory


class TestRelease(TempDir):
    def test_database_in_a_reference_cycle_is_freed_at_once(self):
        path = self.path("demo.kdbx")
        db = fast_db(path)
        demo_entry(group(db, "Internet"))
        db.save()
        opened = kdbx.Database.open(path, "demo-master")

        class Holder:  # e.g. a closure or widget wrapper that points back at itself
            pass
        h = Holder()
        h.me, h.db = h, opened
        ref = weakref.ref(opened)
        gc.disable()
        try:
            del opened, h
            self.assertIsNotNone(ref(), "kept alive by the cycle until the collector runs")
            memory.release()
            self.assertIsNone(ref(), "release() must free it straight away")
        finally:
            gc.enable()

    def test_release_is_safe_everywhere(self):
        memory.release()
        memory.release()


def _display():
    if not HAVE_GI:
        return False
    from gi.repository import Gtk
    return Gtk.init_check()[0]


@unittest.skipUnless(_display(), "needs GTK and a display")
class TestOneShotMenus(unittest.TestCase):
    def test_context_menus_do_not_pile_up_on_the_view(self):
        from gi.repository import Gtk
        from velkey.window import MainWindow
        view = Gtk.TreeView()
        for _ in range(20):
            m = Gtk.Menu()
            m.append(Gtk.MenuItem(label="Example"))
            MainWindow._popup_once(m, view)
        self.assertEqual(len(Gtk.Menu.get_for_attach_widget(view)), 1)
        keep = Gtk.Menu()  # a menu attached some other way is left alone
        keep.attach_to_widget(view, None)
        MainWindow._popup_once(Gtk.Menu(), view)
        self.assertIn(keep, Gtk.Menu.get_for_attach_widget(view))
        self.assertEqual(len(Gtk.Menu.get_for_attach_widget(view)), 2)
