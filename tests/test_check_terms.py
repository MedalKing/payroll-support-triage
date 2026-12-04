import subprocess
from pathlib import Path

import pytest

from payroll_triage import check_terms
from payroll_triage.check_terms import DenylistError, load_terms, main, parse_terms, scan_text

FAKE_DENYLIST = "# fake denylist\nAcmeWidgetCo\nzorblax error 42\n  # indented comment\n\n"


@pytest.fixture
def repo(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    subprocess.run(["git", "init", "-q"], cwd=tmp_path, check=True)
    (tmp_path / ".gitignore").write_text(".forbidden-terms\n")
    (tmp_path / "clean.md").write_text("Nothing to see here.\n")
    monkeypatch.delenv(check_terms.ENV_TERMS, raising=False)
    monkeypatch.delenv(check_terms.ENV_FILE, raising=False)
    return tmp_path


def test_parse_terms_skips_comments_and_blanks() -> None:
    assert parse_terms(FAKE_DENYLIST) == ["AcmeWidgetCo", "zorblax error 42"]


def test_scan_text_is_case_insensitive_and_catches_inflections() -> None:
    hits = scan_text("f.txt", "ok\nWe use ACMEWIDGETCOn tuote\n", ["AcmeWidgetCo"])
    assert [(h.line, h.column, h.entry) for h in hits] == [(2, 8, 1)]


def test_catches_planted_term_without_leaking_it(
    repo: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setenv(check_terms.ENV_TERMS, FAKE_DENYLIST)
    (repo / "docs").mkdir()
    (repo / "docs" / "notes.md").write_text("line one\nsee Zorblax Error 42 here\n")

    assert main(["--root", str(repo)]) == 1

    out = capsys.readouterr()
    assert "docs/notes.md:2:5: forbidden term (denylist entry 2)" in out.out
    assert "zorblax" not in (out.out + out.err).lower()


def test_catches_term_in_file_name(repo: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv(check_terms.ENV_TERMS, "acmewidgetco")
    (repo / "AcmeWidgetCo_export.csv").write_text("a,b\n")
    assert main(["--root", str(repo)]) == 1


def test_reads_gitignored_local_file_and_does_not_flag_it(repo: Path) -> None:
    (repo / ".forbidden-terms").write_text(FAKE_DENYLIST)
    assert main(["--root", str(repo)]) == 0


def test_skips_binary_files(repo: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv(check_terms.ENV_TERMS, "AcmeWidgetCo")
    (repo / "blob.bin").write_bytes(b"\0AcmeWidgetCo")
    assert main(["--root", str(repo)]) == 0


def test_missing_denylist_fails_unless_allowed(repo: Path) -> None:
    assert main(["--root", str(repo)]) == 2
    assert main(["--root", str(repo), "--allow-missing"]) == 0


def test_parse_terms_keeps_hash_inside_terms() -> None:
    assert parse_terms("Error #4012: batch locked\n#comment\nZB#9\n") == [
        "Error #4012: batch locked",
        "ZB#9",
    ]


def test_empty_denylist_is_an_error_even_with_allow_missing(
    repo: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv(check_terms.ENV_TERMS, "# only a comment\n")
    with pytest.raises(DenylistError):
        load_terms(repo)
    assert main(["--root", str(repo), "--allow-missing"]) == 2


def test_missing_denylist_file_is_an_error_even_with_allow_missing(
    repo: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv(check_terms.ENV_FILE, str(repo / "nope.txt"))
    assert main(["--root", str(repo), "--allow-missing"]) == 2


def test_matches_decomposed_letters() -> None:
    decomposed = "Käyttö"  # "Käyttö" with combining diaereses
    assert scan_text("f.txt", decomposed, ["käyttö"])
    assert scan_text("f.txt", "käyttö", [decomposed])


def test_scans_utf16_text_with_bom(repo: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv(check_terms.ENV_TERMS, "AcmeWidgetCo")
    (repo / "notes.txt").write_text("hello AcmeWidgetCo\n", encoding="utf-16")
    assert main(["--root", str(repo)]) == 1


def test_scans_large_files(repo: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv(check_terms.ENV_TERMS, "AcmeWidgetCo")
    (repo / "big.txt").write_text("x" * 100 + "\n" * 60_000 + "AcmeWidgetCo\n")
    assert main(["--root", str(repo)]) == 1


def test_checks_symlink_target_instead_of_following(
    repo: Path, monkeypatch: pytest.MonkeyPatch, tmp_path_factory: pytest.TempPathFactory
) -> None:
    monkeypatch.setenv(check_terms.ENV_TERMS, "AcmeWidgetCo")
    outside = tmp_path_factory.mktemp("outside") / "secret.txt"
    outside.write_text("AcmeWidgetCo\n")
    (repo / "link.txt").symlink_to(outside)
    assert main(["--root", str(repo)]) == 0
    (repo / "named.txt").symlink_to(outside.parent / "AcmeWidgetCo.txt")
    assert main(["--root", str(repo)]) == 1
