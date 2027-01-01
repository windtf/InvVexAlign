"""The prose says what the files say: quotes, commands, counts and links."""

import json
import pathlib
import re
import shlex
import tomllib

import pytest
from samples import SAMPLES

from invexalign import case
from invexalign.cli import main
from invexalign.forms import FORMS

ROOT = pathlib.Path(__file__).resolve().parents[1]
PROOFS = ["bitflip-cross"]
PAGES = ["README.md", "docs/contracts.md", "docs/exceptions.md", "examples/bitflip-cross.md", "benchmarks/README.md"]
FENCE = re.compile(r"^```(\w+)(?: from=(\S+))?\n(.*?)^```$", re.MULTILINE | re.DOTALL)
WORDS = {"seven": 7, "eight": 8, "nine": 9, "twelve": 12}


def text(page: str) -> str:
    return (ROOT / page).read_text()


def fences(page: str, language: str) -> list[str]:
    return [body for kind, _, body in FENCE.findall(text(page)) if kind == language]


def quotes(quote: str, source: str) -> bool:
    """Whether the source has these lines. A line of dots stands for lines left out."""
    at = 0
    for piece in re.split(r"^\.\.\.\n", quote, flags=re.MULTILINE):
        found = ("\n" + source).find("\n" + piece, at)
        if found < 0:
            return False
        at = found + len(piece)
    return True


def number(word: str) -> int:
    return WORDS.get(word.lower()) or int(word.replace(",", ""))


def test_a_quote_has_whole_lines_in_order():
    source = "one\ntwo\nthree\n"
    assert quotes("one\ntwo\n", source) and quotes("one\n...\nthree\n", source) and quotes("...\ntwo\n...\n", source)
    assert not any(quotes(wrong, source) for wrong in ("two\none\n", "one\nthree\n", "three\n...\none\n", "wo\n", "tw\n"))


@pytest.mark.parametrize("name", PROOFS)
def test_the_committed_proof_still_holds(name, bitwuzla, capsys):
    assert main(["recheck", str(ROOT / "examples" / name), "--regenerate", "--case", str(ROOT / "cases" / f"{name}.toml")]) == 0
    said = capsys.readouterr().out
    assert said.startswith("ACCEPTED: EQUIVALENT") and "lifted again and gave the same semantics" in said
    assert "  equivalence: proved\n  termination: proved\n" in said and f"the one of {ROOT / 'cases' / name}.toml" in said


def test_a_flawless_proof_does_not_answer_another_question(capsys):
    assert main(["recheck", str(ROOT / "examples" / "bitflip-cross"), "--case", str(ROOT / "cases" / "bitflip-x86.toml")]) == 1
    said = capsys.readouterr().out
    assert "another question than the case bitflip-x86. What differs: the binary on the right, " in said and "REJECTED" in said


@pytest.mark.parametrize("name", PROOFS)
def test_the_page_quotes_its_files(name):
    quoted = [(file, body) for _, file, body in FENCE.findall(text(f"examples/{name}.md")) if file]
    assert len(quoted) >= 5
    for file, body in quoted:
        assert quotes(body, text(f"examples/{name}/{file}")), f"{file} does not say\n{body}"


@pytest.mark.parametrize("name", PROOFS)
def test_the_page_shows_all_of_both_functions(name):
    """Two columns of instructions, without the padding."""
    [listing] = fences(f"examples/{name}.md", "text")
    head, _, *rows = listing.splitlines()
    middle = head.index("R, ")
    for side, column in ("left", slice(0, middle)), ("right", slice(middle, None)):
        shown = [tuple(row[column].split(maxsplit=1)) for row in rows if row[column].strip()]
        blocks = json.loads(text(f"examples/{name}/functions/{side}.json"))["blocks"].values()
        code = sorted(((at, what) for block in blocks for at, what in block["instructions"] if "nop" not in what), key=lambda line: int(line[0], 16))
        assert [(at, what.rstrip()) for at, what in shown] == code


@pytest.mark.parametrize("name", PROOFS)
def test_the_page_lists_the_facts_and_the_counts(name):
    page = text(f"examples/{name}.md")
    node = json.loads(text(f"examples/{name}/invariants.json"))["nodes"]["n1"]
    table = page[page.index("| Fact |") :].split("\n\n")[0].splitlines()[2:]
    assert sorted(fact for row in table for fact in re.findall(r"`([^`]+)`", row.split("|")[1])) == sorted(fact["text"] for fact in node["kept"])

    index = json.loads(text(f"examples/{name}/obligations/index.json"))["obligations"]
    counted = {
        r"(\w+) facts (?:about n1|are enough)": len(node["kept"]),
        r"(\d+) (?:files in `obligations/`|questions got)": len(index),
        r"(\w+) such questions show": sum(q["kind"] == "coverage" for q in index),
        r"Another (\d+) guesses": len(node["implied"]),
    }
    for pattern, count in counted.items():
        assert all(number(word) == count for word in re.findall(pattern, page)), pattern


@pytest.mark.parametrize("name", PROOFS)
def test_the_page_gives_trace_rows_for_every_edge(name):
    page = text(f"examples/{name}.md")
    edges = {edge["name"]: edge["examples"] for edge in json.loads(text(f"examples/{name}/alignment.json"))["edges"]}
    assert set(re.findall(r"\be\d+\b", page)) == set(edges)
    rows = re.findall(r"^\| (e\d+) \|.*\| (\d+) \| (\d+)–(\d+) \| (\d+)–(\d+) \|$", page, re.MULTILINE)
    assert [edge for edge, *_ in rows] == sorted(edges)
    for edge, length, *numbers in rows:
        a, b, c, d = map(int, numbers)
        assert any(e["test"].startswith(f"training-{length}-") and (e["left rows"], e["right rows"]) == ([a, b], [c, d]) for e in edges[edge]), edge


# --------------------------------------------------------------------- README


def test_the_readme_shows_the_minimal_case():
    assert text("cases/minimal.toml") in fences("README.md", "toml")


def test_the_page_about_contracts_shows_valid_settings():
    """Each block of the page fits into a case, and each setting that it explains exists."""
    page, known = text("docs/contracts.md"), text("src/invexalign/case.py")
    ends, conditions, unseen, final, step, apart, search = map(tomllib.loads, fences("docs/contracts.md", "toml"))
    whole = tomllib.loads(text("cases/minimal.toml")) | {"schema": 2}
    unusual = whole | {"left": whole["left"] | ends["left"], "right": whole["right"] | ends["left"], "contract": ends["contract"]}
    assert case.from_mapping(unusual, ROOT / "cases").contract.outputs
    pointer = {"P": "rdi", "N": "rsi"}
    sides = {side: whole[side] | {"arguments": pointer} for side in ("left", "right")}
    stated = {"inputs": {"P": 64, "N": 64}, "profile": "historical", **conditions["contract"]}
    assert len(case.from_mapping(whole | sides | {"contract": stated} | search, ROOT / "cases").contract.assume) == 2
    assert len(case.from_mapping(whole | sides | {"contract": stated | final["contract"]}, ROOT / "cases").contract.ensure) == 2
    assert len(case.from_mapping(whole | sides | {"contract": stated | apart["contract"]}, ROOT / "cases").contract.assume) == 1
    looking = {side: whole[side] | {"arguments": {"S": "rdi"}} for side in ("left", "right")}
    assert [i.name for i in case.from_mapping(whole | looking | {"contract": unseen["contract"] | {"returns": 64}}, ROOT / "cases").contract.passed] == ["S"]
    alone = {side: whole[side] | {"arguments": {}} for side in ("left", "right")}
    one = case.from_mapping(whole | alone | step, ROOT / "cases").contract
    assert one.assume == one.ensure != ()
    settings = {name for names in re.findall(r"^\| (`\w+\.\w+[^|]*)\|", page, re.MULTILINE) for name in re.findall(r"`\w+\.(\w+)", names)}
    assert len(settings) >= 9 and all(f'"{name}"' in known for name in settings), settings


def test_the_readme_counts_right():
    page = text("README.md")
    said = re.search(r"(\d+) instruction names on x86-64 and (\d+) on AArch64, in ([\d,]+) and ([\d,]+) forms", page)
    names, forms = ([count(FORMS[isa]) for isa in ("x86_64", "aarch64")] for count in (len, lambda table: sum(map(len, table.values()))))
    assert [number(n) for n in said.groups()] == names + forms
    samples = re.search(r"the tests run ([\d,]+) small functions", page)
    accepted = {isa: sum(not sample.refused for sample in SAMPLES[isa]) for isa in SAMPLES}
    assert number(samples[1]) == sum(accepted.values())
    listed = re.search(r"lists the loads and stores of all ([\d,]+) functions for x86-64", page)
    assert number(listed[1]) == accepted["x86_64"]
    code = sum(path.read_text().count("\n") for path in (ROOT / "src" / "invexalign").glob("*.py"))
    assert number(re.search(r"the ([\d,]+) lines of Python here", page)[1]) == round(code, -3)


@pytest.mark.parametrize("page", PAGES)
def test_a_shown_command_prints_what_is_shown(page, bitwuzla, capsys, monkeypatch, tmp_path):
    monkeypatch.chdir(ROOT)
    for shown in fences(page, "console"):
        command, expected = shown.split("\n", 1)
        program, *arguments = shlex.split(command.removeprefix("$ "))
        assert program == "aligncheck"
        if "--out" in arguments:
            kept = arguments[arguments.index("--out") + 1]
            arguments[arguments.index("--out") + 1] = str(tmp_path / "out")
            expected = expected.replace(kept, str(tmp_path / "out"))
        assert main(arguments) == 0
        said = capsys.readouterr()
        timeless = [re.sub(r"\(\d+\.\d s\)", "(some time)", part) for part in (expected, said.err + said.out)]
        assert quotes(*timeless), f"{command} printed\n{said.err + said.out}"


@pytest.mark.parametrize("page", PAGES)
def test_what_a_page_names_exists(page):
    prose = text(page)
    here = (ROOT / page).parent
    for link in re.findall(r"\]\(([^)#]+)[^)]*\)", prose):
        assert link.startswith("https://") or (here / link).exists(), link
    for path in re.findall(r"(?<![\w/-])((?:cases|tests|tools|examples|benchmarks)/[\w./*-]+)", prose):
        assert list(ROOT.glob(path.rstrip("."))), path
    targets = re.findall(r"^([a-z-]+):", text("Makefile"), re.MULTILINE)
    assert set(re.findall(r"make ([a-z-]+)", "\n".join(fences(page, "bash") + re.findall(r"`(make [a-z-]+)`", prose)))) <= set(targets)
