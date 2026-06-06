import unittest


class UiModuleImportTests(unittest.TestCase):
    def test_rich_text_helpers_are_available_in_dedicated_module(self) -> None:
        from ruler_game import ui_rich_text

        self.assertTrue(callable(ui_rich_text.configure_rich_text))
        self.assertTrue(callable(ui_rich_text.render_rich_text))

    def test_window_classes_are_available_in_dedicated_module(self) -> None:
        from ruler_game import ui_windows

        self.assertTrue(hasattr(ui_windows, "ScrollableCardFrame"))
        self.assertTrue(hasattr(ui_windows, "CourtAgendaWindow"))
        self.assertTrue(hasattr(ui_windows, "AdvisorChatWindow"))
        self.assertTrue(hasattr(ui_windows, "NpcDirectoryWindow"))


if __name__ == "__main__":
    unittest.main()
