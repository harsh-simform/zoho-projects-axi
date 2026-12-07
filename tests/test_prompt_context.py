"""`zoho-projects-axi prompt-context`, the UserPromptSubmit hook, at the product seam.

Contract: a prompt that names no task prints nothing and costs no request; a prompt that names one prints one short
line per item (never a description); an item is printed once per session; at most three items; prose like "task 5"
is not a mention; and every failure is empty output, no stderr, exit 0. Zoho is replayed below the gateway
(tests/support/world.py), the hook JSON is what Claude Code sends on stdin.
"""
import io
import json

import pytest
from support.replay import ReplayTransport
from support.tokens import assert_token_budget
from support.world import CREDS, PR, World, replay_of, task, tasks_body

from zoho_projects_axi.cli.main import main
from zoho_projects_axi.core.config import load_settings
from zoho_projects_axi.core.gateway import ZohoGateway

PAGE = {}
BUDGET_ONE_ITEM = 60       # tokens for a single mentioned task
BUDGET_THREE_ITEMS = 130


@pytest.fixture
def world(tmp_path):
    return World(tmp_path)


def listing():
    return tasks_body(
        task(1, "Prepare release notes", "Open", "Alex Sample", end="2026-12-10"),
        task(2, "Fix checkout validation", "In Progress", "Bea Fixture"),
        task(3, "Plan next quarter", "Open", "Alex Sample"),
        task(4, "Archive old assets", "Closed", "Alex Sample", closed=True),
        task(5, "Triage inbox", "Open", "Chidi Anagonye"),
    )


def learn_keys(world):
    """Fetch the project's task list once, which teaches the index every key -> id (as normal use does)."""
    assert world.run(["tasks"], replay_of((f"{PR}/tasks", listing(), PAGE)))[0] == 0


def details(*numbers, titles=None):
    entries = []
    for n in numbers:
        rec = next(t for t in listing()["tasks"] if t["prefix"] == f"DM1-T{n}")
        if titles and n in titles:
            rec = {**rec, "name": titles[n]}
        entries.append((f"{PR}/tasks/{rec['id']}", {"tasks": [rec]}))
    return replay_of(*entries)


def hook(world, prompt, session="sess-1", replay=None, raw=None, env=None):
    out, err = io.StringIO(), io.StringIO()
    merged = {**world.env, **(env or {})}
    replay = replay if replay is not None else ReplayTransport()
    world.last_replay = replay
    settings = load_settings(env=merged, legacy_env_file=world.tmp / "none.env")
    gateway = ZohoGateway(settings, transport=replay, token_provider=lambda: "tok", sleep=lambda s: None)
    stdin = io.StringIO(raw if raw is not None else json.dumps({"session_id": session, "prompt": prompt}))
    code = main(["prompt-context"], merged, out, err, gateway=gateway, stdin=stdin)
    return code, out.getvalue(), err.getvalue()


def test_a_prompt_naming_nothing_prints_nothing_and_makes_no_request(world):
    learn_keys(world)
    assert hook(world, "please refactor the login module") == (0, "", "")
    assert world.last_replay.calls == []


def test_a_named_task_prints_one_line_without_the_description(world):
    learn_keys(world)
    code, out, err = hook(world, "can you look at DM1-T1 and fix it?", replay=details(1))
    assert (code, err) == (0, "")
    assert out == "\n".join([
        "mentioned[1]{key,title,status,owner,due}:",
        "  DM1-T1,Prepare release notes,Open,Alex Sample,2026-12-10",
        "help[1]{run}:",
        "  zoho-projects-axi task DM1-T1",
    ]) + "\n"
    assert_token_budget(out, BUDGET_ONE_ITEM, label="prompt-context, 1 task")


def test_the_second_time_in_a_session_it_is_not_repeated_and_costs_no_request(world):
    learn_keys(world)
    assert hook(world, "look at DM1-T1", replay=details(1))[1] != ""
    code, out, err = hook(world, "and again DM1-T1 please")
    assert (code, out, err) == (0, "", "")
    assert world.last_replay.calls == []


def test_another_session_sees_it_again(world):
    learn_keys(world)
    hook(world, "look at DM1-T1", session="a", replay=details(1))
    assert "DM1-T1" in hook(world, "look at DM1-T1", session="b", replay=details(1))[1]


def test_at_most_three_items_and_the_rest_wait_for_the_next_prompt(world):
    learn_keys(world)
    code, out, _ = hook(world, "DM1-T1 DM1-T2 DM1-T3 DM1-T5", replay=details(1, 2, 3, 5))
    assert out.count("\n  DM1-T") == 3 and "DM1-T5" not in out
    assert_token_budget(out, BUDGET_THREE_ITEMS, label="prompt-context, 3 tasks")


def test_a_long_title_is_cut(world):
    learn_keys(world)
    out = hook(world, "DM1-T1", replay=details(1, titles={1: "A" * 400}))[1]
    assert "A" * 100 + "..." in out and "A" * 101 not in out


@pytest.mark.parametrize("prose", ["task 5 is slow", "T5 is slow", "ticket #3", "see i18n and t1", "version T5.2"])
def test_loose_words_are_prose_not_mentions(world, prose):
    learn_keys(world)
    assert hook(world, prose) == (0, "", "")
    assert world.last_replay.calls == []


def test_an_unreachable_item_is_skipped_and_never_an_error(world):
    learn_keys(world)
    assert hook(world, "DM1-T1", replay=ReplayTransport()) == (0, "", "")


def test_one_unreachable_item_does_not_hide_the_others(world):
    learn_keys(world)
    code, out, err = hook(world, "DM1-T1 DM1-T2", replay=details(2))  # T1's detail is not in the transport
    assert (code, err) == (0, "") and "DM1-T2" in out and "DM1-T1," not in out


def test_unconfigured_is_silent(tmp_path):
    w = World(tmp_path, configured=False)
    w.env = {k: v for k, v in w.env.items() if k not in CREDS}
    assert hook(w, "DM1-T1") == (0, "", "")


def test_no_default_project_is_silent(tmp_path):
    assert hook(World(tmp_path, configured=False), "DM1-T1") == (0, "", "")


@pytest.mark.parametrize("raw", ["", "not json at all", "[]", "{}", '{"prompt": 5}'])
def test_garbage_input_is_silent(world, raw):
    learn_keys(world)
    assert hook(world, "", raw=raw) == (0, "", "")


def test_plain_text_input_is_read_as_the_prompt(world):
    learn_keys(world)
    assert "DM1-T1" in hook(world, "", raw="look at DM1-T1", replay=details(1))[1]


def test_an_unwritable_ledger_only_means_it_may_repeat(world, tmp_path):
    learn_keys(world)
    seen = tmp_path / ".cache" / "zoho-projects-axi"
    seen.mkdir(parents=True, exist_ok=True)
    (seen / "seen").write_text("a file where the ledger directory should be")
    code, out, err = hook(world, "DM1-T1", replay=details(1))
    assert (code, err) == (0, "") and "DM1-T1" in out
