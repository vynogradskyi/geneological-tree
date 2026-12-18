"""Browser tests of the left edge of the tree (STORY-046, criterion 1; TC-STORY-046-01 .. 03): synthetic data only.

Run: python3 tests/test_closure_046_geometry_e2e.py [-k name].

The generation-scale gutter (48 px) is hidden for the guest (web/guest-view.css), but `.tree-canvas` used to keep the clip-path that reserves
the gutter, so the leftmost 48 px of the guest tree were cut off. The guest tree has no clip-path now; family mode and the local viewer/editor
(the gutter is visible there) keep exactly the clip-path they had before the change.
"""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_e2e
import test_guest_view_e2e
from test_guest_view_e2e import GuestCase, GuestPage

DESKTOP, PHONE = test_e2e.DESKTOP, test_e2e.PHONE
# Recorded on 18.12.2026 BEFORE the change, synthetic fixture, PL: the computed clip-path of `.tree-canvas`, the width of the gutter and `left` of the leftmost card
# (the family view opens zoomed on the root, so the first card lies left of the viewport on purpose; it must not move)
BEFORE = {1280: ('inset(0px 0px 0px 48px)', 48, -107.96), 390: ('inset(0px 0px 0px 40px)', 40, -464.59)}
MEASURE = """selector => {
    const canvas = document.querySelector('.tree-canvas'), view = document.getElementById('viewport').getBoundingClientRect();
    const cards = [...document.querySelectorAll(selector)].map(e => ({e, r: e.getBoundingClientRect()})).filter(c => c.r.width > 0);
    cards.sort((a, b) => a.r.left - b.r.left);
    const first = cards[0], r = first.r, sample = [r.left + 3, r.top + r.height / 2];
    const hit = document.elementFromPoint(sample[0], sample[1]);
    return {clip: getComputedStyle(canvas).clipPath, viewLeft: view.left, left: r.left, right: r.right, cards: cards.length,
            hitIsCard: !!hit && (hit === first.e || first.e.contains(hit)), gutter: document.getElementById('generation-scale').getBoundingClientRect().width};
}"""
SIZES = ((DESKTOP, False), (PHONE, True))

setUpModule, tearDownModule = test_guest_view_e2e.setUpModule, test_guest_view_e2e.tearDownModule


class TC01GuestLeftEdge(GuestCase):
    def test_TC_STORY_046_01_the_first_card_column_is_not_clipped_for_the_guest(self):
        for size, mobile in SIZES:
            ui = self.guest(size, mobile)
            m = ui.page.evaluate(MEASURE, '.guest-card')
            self.assertEqual(m['clip'], 'none', (size, m))
            self.assertEqual(m['gutter'], 0, (size, m))  # the gutter is not rendered for the guest
            self.assertGreaterEqual(m['left'], m['viewLeft'], (size, m))
            self.assertTrue(m['hitIsCard'], (size, m))  # the pixel at the card's left edge belongs to the card (a clip would show the page behind)
            ui.close()
            self.ui = None

    def test_TC_STORY_046_01_a_card_dragged_into_the_old_gutter_stays_visible(self):
        ui = self.guest()
        before = ui.page.evaluate(MEASURE, '.guest-card')
        # push the tree so that its leftmost card lies inside the old 48 px strip: the strip must not hide it
        shift = 20 - before['left']
        ui.page.mouse.move(640, 400)
        ui.page.mouse.down()
        ui.page.mouse.move(640 + shift, 400, steps=6)
        ui.page.mouse.up()
        ui.page.wait_for_timeout(150)
        m = ui.page.evaluate(MEASURE, '.guest-card')
        self.assertLess(m['left'], 48, m)
        self.assertEqual(m['clip'], 'none')
        self.assertTrue(m['hitIsCard'], m)


def same_as_before(case, size, m):
    clip, gutter, left = BEFORE[size['width']]
    case.assertEqual((m['clip'], m['gutter']), (clip, gutter), (size, m))
    case.assertAlmostEqual(m['left'], left, delta=0.5, msg=(size, m))


class TC02FamilyKeepsGutter(GuestCase):
    same_as_before = same_as_before

    def test_TC_STORY_046_02_family_mode_keeps_the_gutter_clip_and_the_first_card_position(self):
        for size, mobile in SIZES:
            ui = self.guest(size, mobile)
            ui.sign_in('member', '#guest-sign-in')
            ui.wait_family()
            m = ui.page.evaluate(MEASURE, '.person-node')
            self.same_as_before(size, m)
            ui.close()
            self.ui = None


class TC03LocalViewerKeepsGutter(unittest.TestCase):
    same_as_before = same_as_before

    def test_TC_STORY_046_03_the_viewer_with_the_gutter_keeps_the_clip_and_the_first_card_position(self):
        for size, mobile in SIZES:
            ui = test_e2e.Page(size, mobile).open()  # the page every other mode has: header, scale, no guest class
            try:
                m = ui.page.evaluate(MEASURE, '.person-node')
                self.same_as_before(size, m)
                self.assertEqual(ui.errors, [])
            finally:
                ui.close()


if __name__ == '__main__':
    unittest.main()
