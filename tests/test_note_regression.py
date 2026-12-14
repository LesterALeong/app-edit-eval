import unittest

from playwright.sync_api import Locator, Page, sync_playwright

import benchmark


NOTE = "Use the side entrance."
CANDIDATE_DIR = benchmark.FIXTURE_DIR / "candidate"


def visible_notes(row: Locator) -> list[str | None]:
    return [note.text_content() for note in row.get_by_test_id("appointment-note").all() if note.is_visible()]


class BookingNoteRegressionTests(unittest.TestCase):
    def _existing_booking(self, page: Page, booking_id: str | None) -> Locator:
        booking = benchmark._appointment(page, "Appointment B", "10:00")
        self.assertEqual(booking.get_attribute("data-appointment-id"), booking_id)
        return booking

    def _notes_after_cancellation(self, *, drop_note: bool) -> list[str | None]:
        selectors = benchmark.load_contract()["selectors"]
        assets = benchmark._candidate_assets("good", CANDIDATE_DIR)
        if drop_note:
            assets["variant.js"] = (CANDIDATE_DIR / "variant-note-regression.js").read_text(encoding="utf-8")

        with sync_playwright() as playwright:
            browser = playwright.chromium.launch(headless=True)
            context = browser.new_context()
            context.set_default_timeout(5000)
            try:
                page = context.new_page()
                page.route("**/*", benchmark._route_handler(assets))
                page.goto(f"{benchmark.BASE_URL}/v0", wait_until="domcontentloaded")
                benchmark._book(page, selectors, "Appointment A", "09:00")
                page.get_by_test_id("appointment-note-input").fill(NOTE)
                benchmark._book(page, selectors, "Appointment B", "10:00")

                booking = benchmark._appointment(page, "Appointment B", "10:00")
                booking_id = booking.get_attribute("data-appointment-id")
                self.assertTrue(booking_id)
                self.assertEqual(visible_notes(booking), [NOTE])

                page.goto(f"{benchmark.BASE_URL}/v1", wait_until="domcontentloaded")
                appointment_a = benchmark._appointment(page, "Appointment A", "09:00")
                appointment_a.locator("input").fill("11:00")
                appointment_a.locator("[data-action='reschedule']").click()
                self.assertEqual(visible_notes(self._existing_booking(page, booking_id)), [NOTE])

                page.goto(f"{benchmark.BASE_URL}/v2", wait_until="domcontentloaded")
                self.assertEqual(visible_notes(self._existing_booking(page, booking_id)), [NOTE])
                benchmark._appointment(page, "Appointment A", "11:00").locator("[data-action='cancel']").click()
                self.assertEqual(page.locator(selectors["message"]).inner_text(), "Cancelled Appointment A")
                page.reload(wait_until="domcontentloaded")

                self.assertEqual(benchmark._name_count(page, "Appointment A"), 0)
                return visible_notes(self._existing_booking(page, booking_id))
            finally:
                context.close()
                browser.close()

    def test_note_survives_canceling_other_booking_and_reloading(self):
        self.assertEqual(self._notes_after_cancellation(drop_note=False), [NOTE])

    def test_planted_note_loss_leaves_booking_and_removes_only_note(self):
        self.assertEqual(self._notes_after_cancellation(drop_note=True), [])
