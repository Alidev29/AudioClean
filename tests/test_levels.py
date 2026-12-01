from audioclean.levels import DF_ARGS, LABELS, MENU_ORDER, MENU_TITLE, Level


def test_df_args():
    assert DF_ARGS[Level.NORMAL] == ["-a", "100"]
    assert DF_ARGS[Level.LIGHT] == ["-a", "18"]
    assert DF_ARGS[Level.STRONG] == ["-a", "100", "--pf"]


def test_menu_labels_in_order():
    assert MENU_TITLE == "تنقية الصوت"
    assert [LABELS[level] for level in MENU_ORDER] == ["عادي", "خفيف", "قوي — ريح وزحمة"]
    assert MENU_ORDER[0] is Level.NORMAL
