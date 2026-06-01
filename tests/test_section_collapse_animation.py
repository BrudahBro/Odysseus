from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]


def test_section_collapse_counts_model_rows():
    source = (ROOT / "static/js/section-management.js").read_text()

    assert "querySelectorAll('.list-item, .models-row')" in source


def test_domino_animation_targets_model_rows():
    css = (ROOT / "static/style.css").read_text()

    assert ".section.section-just-expanded .models-row" in css
    assert ".section.section-just-collapsing .models-row" in css
