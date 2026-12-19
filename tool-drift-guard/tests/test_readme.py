"""The README rules, enforced.

Numbers may only appear inside the generated blocks (written from
results.json by eval/report.py), inside code, or as part of the API version
names. No em-dashes, no emoji.
"""
import re
from pathlib import Path

README = Path(__file__).resolve().parents[1] / "README.md"


def prose():
    text = README.read_text()
    text = re.sub(r"<!-- (\w+):start -->.*?<!-- \1:end -->", "", text, flags=re.S)
    text = re.sub(r"```.*?```", "", text, flags=re.S)
    text = re.sub(r"`[^`]*`", "", text)
    return re.sub(r"\bv[1-5]\b", "", text)


def test_no_hand_written_numbers():
    assert re.findall(r"\d+", prose()) == []


def test_no_em_dashes_and_no_emoji():
    text = README.read_text()
    assert "\u2014" not in text and "\u2013" not in text
    assert all(ord(ch) < 0x2190 for ch in text)


def test_required_sections_exist():
    text = README.read_text()
    for heading in ("## The failure", "## How to run",
                    "## What this was tested on", "## What it was not tested on"):
        assert heading in text
    assert "production-ready" in text
