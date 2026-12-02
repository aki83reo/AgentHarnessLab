"""Skill files can be listed and loaded without calling a model."""

from pathlib import Path

import pytest

from harness.skill_loader import discover_skills, load_skill

SOC_SKILLS = Path(__file__).resolve().parents[1] / "src" / "soc" / "skills"


def write_skill(folder: Path, name: str, description: str, body: str) -> None:
    folder.mkdir(parents=True)
    folder.joinpath("SKILL.md").write_text(
        f"---\nname: {name}\ndescription: {description}\n---\n\n{body}\n",
        encoding="utf-8",
    )


def test_discover_skills_returns_only_name_and_description(tmp_path):
    write_skill(tmp_path / "beta", "beta", "Second skill.", "Beta instructions.")
    write_skill(tmp_path / "alpha", "alpha", "First skill.", "Alpha instructions.")

    found = discover_skills(tmp_path)

    assert found == [
        {"name": "alpha", "description": "First skill."},
        {"name": "beta", "description": "Second skill."},
    ]
    assert "Alpha instructions." not in str(found)


def test_load_skill_returns_the_instructions(tmp_path):
    write_skill(tmp_path / "alpha", "alpha", "First skill.", "# Alpha\n\nDo the work.")

    text = load_skill(tmp_path, "alpha")

    assert text == "# Alpha\n\nDo the work."


def test_unknown_skill_name_is_rejected(tmp_path):
    write_skill(tmp_path / "alpha", "alpha", "First skill.", "Alpha instructions.")

    with pytest.raises(ValueError, match="Unknown skill 'missing'"):
        load_skill(tmp_path, "missing")


def test_path_traversal_is_rejected(tmp_path):
    skills = tmp_path / "skills"
    outside = tmp_path / "outside"
    write_skill(skills / "alpha", "alpha", "First skill.", "Alpha instructions.")
    write_skill(outside, "outside", "Secret skill.", "SECRET BODY")
    (skills / "escape").symlink_to(outside, target_is_directory=True)

    found = discover_skills(skills)

    assert found == [{"name": "alpha", "description": "First skill."}]
    with pytest.raises(ValueError, match="Unknown skill"):
        load_skill(skills, "../outside/SKILL.md")
    with pytest.raises(ValueError, match="Unknown skill"):
        load_skill(skills, "outside")


def test_soc_skills_discover_three_and_identity_loads():
    found = discover_skills(SOC_SKILLS)

    assert [item["name"] for item in found] == [
        "data-exfiltration",
        "endpoint-investigation",
        "identity-investigation",
    ]
    text = load_skill(SOC_SKILLS, "identity-investigation")
    assert text.startswith("# Identity investigation")
    assert "Historical incidents provide context but do not independently confirm a current compromise." in text
    assert "# Data exfiltration" not in text
