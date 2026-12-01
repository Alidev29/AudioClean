from audioclean.levels import COMPARE_VARIANTS, DF_ARGS, LABELS, MENU_ORDER, MENU_TITLE, SHORT_NAMES, Level


def test_df_args():
    assert DF_ARGS[Level.NORMAL] == ["-a", "100"]
    assert DF_ARGS[Level.LIGHT] == ["-a", "18"]
    assert DF_ARGS[Level.STRONG] == ["-a", "100", "--pf"]


def test_menu_labels_in_order():
    assert MENU_TITLE == "تنقية الصوت"
    assert [LABELS[level] for level in MENU_ORDER] == ["عادي", "خفيف", "قوي — ريح وزحمة", "مقارنة (تجربة)"]
    assert MENU_ORDER[0] is Level.NORMAL


def test_short_names_go_into_file_names():
    assert SHORT_NAMES == {Level.NORMAL: "عادي", Level.LIGHT: "خفيف", Level.STRONG: "قوي"}


def test_compare_makes_five_versions_from_lightest_to_strongest():
    assert COMPARE_VARIANTS == [
        ("1", ["-a", "6"]),
        ("2", ["-a", "18"]),
        ("3", ["-a", "30"]),
        ("4", ["-a", "100"]),
        ("5", ["-a", "100", "--pf"]),
    ]
    assert COMPARE_VARIANTS[1][1] == DF_ARGS[Level.LIGHT]  # 2 = today's light
    assert COMPARE_VARIANTS[3][1] == DF_ARGS[Level.NORMAL]  # 4 = today's normal
    assert COMPARE_VARIANTS[4][1] == DF_ARGS[Level.STRONG]  # 5 = today's strong
