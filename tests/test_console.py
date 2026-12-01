import io

from audioclean.console import ConsoleUI


def test_console_ui_prints_steps():
    out = io.StringIO()
    ui = ConsoleUI(out)
    ui.step("copying files")
    ui.say("Done.")
    assert out.getvalue() == "  copying files\nDone.\n"
