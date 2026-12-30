"""Tests for the pure logic in bin/phonesync. Run from the repo root: python3 -m unittest discover tests"""
import importlib.machinery
import importlib.util
import json
import os
import shutil
import tempfile
import time
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
_loader = importlib.machinery.SourceFileLoader("phonesync", os.path.join(HERE, "..", "bin", "phonesync"))
_spec = importlib.util.spec_from_loader("phonesync", _loader)
ps = importlib.util.module_from_spec(_spec)
_loader.exec_module(ps)

KEY = bytes(range(32))
BODY = '{"theme":"nord"}'
NONCE = "00112233445566778899aabbccddeeff"


def message(kind, sender, ts, body, v=2, nonce=""):
    return {"t": kind, "v": v, "id": sender, "ts": ts, "body": body, "mac": ps.mac(KEY, kind, sender, ts, body, v, nonce)}


class Crypto(unittest.TestCase):
    def test_x25519_matches_rfc_7748(self):
        k = bytes.fromhex("a546e36bf0527c9d3b16154b82465edd62144c0ac1fc5a18506a2244ba449ac4")
        u = bytes.fromhex("e6db6867583030db3594c1a424b15f7c726624ec26b3353b10a903a6d0ab1c4c")
        self.assertEqual(ps.x25519(k, u).hex(), "c3da55379de9c6908e94ea4df28d084f32eccf03491c71f754b4075577a28552")

    def test_mac_matches_the_launchers(self):
        # The same vectors are in LinkMacTest.kt in Hyprtile and Phosphor.
        self.assertEqual(ps.mac(KEY, "theme", "abcdef012345", 1765000000000, BODY, 2, NONCE),
                         "9c5997deded6f881ba9801d7614ba70fd46fa6fa582c0882c502ec165a83fd5e")
        self.assertEqual(ps.mac(KEY, "theme", "abcdef012345", 1765000000000, BODY, 1),
                         "03647b0def832b8c623d2c4ee456d2f605250bdc06e4e5727ef8cfbff1cff9c4")

    def test_verified_takes_the_right_message(self):
        self.assertTrue(ps.verified(KEY, message("theme", "phone", 5, BODY, 2, NONCE), "phone", 2, NONCE))

    def test_a_message_sent_back_to_its_sender_fails(self):
        m = message("theme", "computer", 5, BODY, 2, NONCE)
        m["id"] = "phone"
        self.assertFalse(ps.verified(KEY, m, "phone", 2, NONCE))

    def test_a_message_from_another_line_fails(self):
        m = message("theme", "phone", 5, BODY, 2, NONCE)
        self.assertFalse(ps.verified(KEY, m, "phone", 2, "ffeeddccbbaa99887766554433221100"))

    def test_version_1_on_a_version_2_line_fails(self):
        self.assertFalse(ps.verified(KEY, message("theme", "phone", 5, BODY, 1), "phone", 2, NONCE))

    def test_a_changed_body_fails(self):
        m = message("theme", "phone", 5, BODY, 2, NONCE)
        m["body"] = '{"theme":"gruvbox"}'
        self.assertFalse(ps.verified(KEY, m, "phone", 2, NONCE))


class Clock(unittest.TestCase):
    def test_a_phone_clock_ahead_does_not_win(self):
        # The phone's clock is ten minutes ahead: its pick a minute ago lands a minute ago on ours.
        now = 1_000_000_000
        t = ps.phone_time_to_ours({"changed": now + 600_000 - 60_000, "echo": False}, now + 600_000, now)
        self.assertEqual(t["changed"], now - 60_000)

    def test_an_echo_keeps_the_computer_time(self):
        self.assertEqual(ps.phone_time_to_ours({"changed": 42, "echo": True}, 900, 100)["changed"], 42)

    def test_no_pick_stays_no_pick(self):
        self.assertEqual(ps.phone_time_to_ours({"changed": 0, "echo": False}, 900, 100)["changed"], 0)


class Cleaning(unittest.TestCase):
    def test_hex6(self):
        self.assertEqual(ps.hex6("#A0B1C2"), "#a0b1c2")
        self.assertEqual(ps.hex6("ff0068ff"), "#0068ff")
        for bad in ("#12345", "zzzzzz", None, 7, '#000000"\nexec'):
            self.assertIsNone(ps.hex6(bad))

    def test_safe_name_drops_quotes_and_new_lines(self):
        self.assertEqual(ps.safe_name('nord"\nexec = rm'), "nordexec  rm")
        self.assertEqual(len(ps.safe_name("a" * 100)), 64)

    def test_clean_phone_theme(self):
        t = ps.clean_phone_theme({"theme": "x\ny", "bg": "#000000", "fg": "bad", "colors": ["#ffffff", "bad"],
                                  "ansi": ["#000000"] * 16, "changed": "soon", "origin": {"app": "omarchy", "theme": "nord"}})
        self.assertEqual(t["theme"], "xy")
        self.assertEqual(t["bg"], "#000000")
        self.assertNotIn("fg", t)
        self.assertNotIn("colors", t)  # one bad colour drops the list
        self.assertEqual(len(t["ansi"]), 16)
        self.assertEqual(t["changed"], 0)
        self.assertEqual(t["origin"], {"app": "omarchy", "theme": "nord"})
        self.assertEqual(ps.clean_phone_theme([1, 2]), {})

    def test_colors_from_phone_is_all_hex(self):
        c = ps.colors_from_phone({"bg": "#101010", "fg": "#eeeeee", "accent": "#0068ff", "colors": ["#ff0000", "#00ff00"]})
        for k, v in c.items():
            if k not in ("mode", "hyprland_active_border"):
                self.assertRegex(v, r"^#[0-9a-f]{6}$", k)
        self.assertEqual(c["hyprland_active_border"], "rgba(ff0000ee) rgba(00ff00ee) 45deg")

    def test_parse_addr(self):
        self.assertEqual(ps.parse_addr(["192.168.1.20:47801"]), ("192.168.1.20", 47801))
        self.assertEqual(ps.parse_addr(["192.168.1.20", "47800"]), ("192.168.1.20", 47800))
        self.assertEqual(ps.parse_addr(["192.168.1.20"]), ("192.168.1.20", None))


class Themes(unittest.TestCase):
    def setUp(self):
        self.root = tempfile.mkdtemp()
        self.saved = {k: getattr(ps, k) for k in ("USER_THEMES", "OMARCHY_PATH", "OMARCHY_STATE", "STATE_DIR", "background")}
        ps.USER_THEMES = os.path.join(self.root, "themes")
        ps.OMARCHY_PATH = os.path.join(self.root, "omarchy")
        ps.OMARCHY_STATE = os.path.join(self.root, "state")
        ps.STATE_DIR = os.path.join(self.root, "sync")
        os.makedirs(os.path.join(ps.OMARCHY_PATH, "themes", "nord"))
        self.drawn = []

        def background(path, c, wall):
            self.drawn.append(list(wall))
            open(path, "wb").close()
        ps.background = background

    def tearDown(self):
        for k, v in self.saved.items():
            setattr(ps, k, v)
        shutil.rmtree(self.root)

    def phone(self, **kw):
        return dict({"theme": "synthwave", "app": "hyprtile", "bg": "#000000", "fg": "#ffffff", "accent": "#ff00ff"}, **kw)

    def test_a_theme_omarchy_has_is_used(self):
        self.assertEqual(ps.theme_for_phone(self.phone(theme="nord")), "nord")

    def test_dots_never_become_a_twin(self):
        for name in (".", "..", "..."):
            slug = ps.theme_for_phone(self.phone(theme=name))
            self.assertTrue(slug.startswith("phonesync-hyprtile-"), slug)
            self.assertTrue(os.path.isfile(os.path.join(ps.USER_THEMES, slug, "colors.toml")))

    def test_the_background_is_drawn_only_when_it_changes(self):
        ps.theme_for_phone(self.phone(wall=["#111111", "#222222"]))
        ps.theme_for_phone(self.phone(wall=["#111111", "#222222"]))
        ps.theme_for_phone(self.phone(wall=["#331111", "#222222"]))
        self.assertEqual(self.drawn, [["#111111", "#222222"], ["#331111", "#222222"]])

    def yours(self, folder, mark=None):
        d = os.path.join(ps.USER_THEMES, folder)
        os.makedirs(d)
        with open(os.path.join(d, "colors.toml"), "w") as f:
            f.write("yours")
        if mark is not None:
            with open(os.path.join(d, "phonesync.json"), "w") as f:
                json.dump(mark, f)
        return d

    def untouched(self, d):
        with open(os.path.join(d, "colors.toml")) as f:
            self.assertEqual(f.read(), "yours")

    def test_a_folder_with_the_same_name_is_never_written(self):
        base = ps.made_name("hyprtile", "synthwave")
        for mark in (None, {}, {"app": "hyprtile", "theme": "synthwave"}, {"folder": base, "id": "x"}):
            d = self.yours(base, mark)
            slug = ps.theme_for_phone(self.phone())
            self.assertNotEqual(slug, base)
            self.untouched(d)
            self.assertEqual(ps.theme_for_phone(self.phone()), slug)  # the same theme keeps its folder
            shutil.rmtree(ps.USER_THEMES)

    def test_a_theme_from_an_older_version_is_left_alone(self):
        d = self.yours("hyprtile-synthwave", {"app": "hyprtile", "theme": "synthwave"})
        self.assertTrue(ps.theme_for_phone(self.phone()).startswith("phonesync-"))
        self.untouched(d)

    def test_names_that_clean_to_the_same_words_do_not_collide(self):
        long = "a" * 50
        names = ["neon night", "neon_night", "neon.night", "neon--night", long + "1", long + "2"]
        slugs = {ps.theme_for_phone(self.phone(theme=n)) for n in names}
        self.assertEqual(len(slugs), len(names))
        self.assertNotEqual(ps.theme_for_phone(self.phone()), ps.theme_for_phone(self.phone(app="phosphor")))

    def test_a_link_is_never_followed(self):
        base = ps.made_name("hyprtile", "synthwave")
        slug = ps.theme_for_phone(self.phone())
        self.assertEqual(slug, base)
        away = os.path.join(self.root, "away")
        os.rename(os.path.join(ps.USER_THEMES, base), away)
        os.symlink(away, os.path.join(ps.USER_THEMES, base))
        before = os.path.getmtime(os.path.join(away, "colors.toml"))
        self.assertNotEqual(ps.theme_for_phone(self.phone(accent="#00ff00")), base)
        self.assertEqual(os.path.getmtime(os.path.join(away, "colors.toml")), before)

    def test_prune_keeps_the_newest_and_never_yours(self):
        slugs = [ps.theme_for_phone(self.phone(theme=f"t{i}")) for i in range(6)]
        copy = os.path.join(ps.USER_THEMES, "phonesync-my-copy")
        shutil.copytree(os.path.join(ps.USER_THEMES, slugs[0]), copy)  # a copy with our mark in it
        mine = self.yours("mine", {})
        shown = slugs[1]
        ps.current_theme, keep = (lambda: shown), ps.current_theme
        try:
            for i, s in enumerate(slugs):
                os.utime(os.path.join(ps.USER_THEMES, s, "phonesync.json"), (1000 + i, 1000 + i))
            slugs += [ps.theme_for_phone(self.phone(theme=f"t{i}")) for i in range(6, 14)]
        finally:
            ps.current_theme = keep
        left = os.listdir(ps.USER_THEMES)
        self.untouched(mine)
        self.assertTrue(os.path.isfile(os.path.join(copy, "colors.toml")))
        self.assertIn(shown, left)  # Omarchy shows it, although it is old
        self.assertIn(slugs[-1], left)
        self.assertNotIn(slugs[0], left)
        self.assertEqual(len([s for s in slugs if s in left]), ps.KEEP_THEMES + 1)
        self.assertEqual(set(ps.load("themes.json", {}, ps.STATE_DIR)), {s for s in slugs if s in left})


if __name__ == "__main__":
    unittest.main()
