from audioclean.levels import DF_ARGS, LABELS, MENU_ORDER, MENU_TITLE, SHORT_NAMES, Level


def test_df_args():
    assert DF_ARGS[Level.LIGHT] == ["-a", "100"]  # lighter cleaning is mixed in afterwards (bands.py)
    assert DF_ARGS[Level.STRONG] == ["-a", "100", "--pf"]


def test_menu_labels_in_order():
    assert MENU_TITLE == "تنقية الصوت"
    assert [LABELS[level] for level in MENU_ORDER] == ["عادي", "خفيف", "قوي — ريح وزحمة"]
    assert MENU_ORDER[0] is Level.NORMAL


def test_short_names_go_into_file_names():
    assert SHORT_NAMES == {Level.NORMAL: "عادي", Level.LIGHT: "خفيف", Level.STRONG: "قوي"}


def test_compare_item_is_gone():
    assert [level.value for level in Level] == ["normal", "light", "strong"]
