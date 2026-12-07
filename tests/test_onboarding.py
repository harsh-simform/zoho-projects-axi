"""Onboarding and security features: `doctor`, `me`, `auth logout`, the per-repo `.zoho-project` file, and the safe
config editor they share. The repo file is data from whatever repository is checked out, so most of what is
tested here is what it must NOT be able to do."""
import io
import os
import stat
from types import SimpleNamespace

import pytest
from support.tokens import assert_token_budget
from support.world import CREDS, P, World, project_rec, replay_of

from zoho_projects_axi.cli.main import main
from zoho_projects_axi.core.commands import doctor as doctor_cmd
from zoho_projects_axi.core.commands.base import Context
from zoho_projects_axi.core.config import REPO_FILE, find_repo_project, load_settings
from zoho_projects_axi.core.config_edit import remove_keys, set_me
from zoho_projects_axi.core.errors import UsageError

DOCTOR_BUDGET = 200  # tokens; a fully unconfigured machine is the longest output (152 measured)


def cli(env, *argv, cwd=None):
    out, err = io.StringIO(), io.StringIO()
    code = main(list(argv), env, out, err)
    return code, out.getvalue(), err.getvalue()


def env_for(tmp_path, **extra):
    return {"HOME": str(tmp_path), "ZOHO_MCP_ENV_FILE": str(tmp_path / "none.env"), **extra}


@pytest.fixture
def checkout(tmp_path, monkeypatch):
    """A fake git checkout with the process working directory inside it."""
    root = tmp_path / "work" / "repo"
    (root / ".git").mkdir(parents=True)
    (root / "src").mkdir()
    monkeypatch.chdir(root / "src")
    return root


# --- .zoho-project: what it may and may not do ---------------------------------------------------------

@pytest.mark.parametrize("text,expected", [
    ("1100:2200\n", {"portal_id": "1100", "project_id": "2200"}),
    ("2200\n", {"project_id": "2200"}),
    ("# which project\n\n  1100:2200  \n", {"portal_id": "1100", "project_id": "2200"}),
])
def test_a_repo_file_names_the_project(checkout, text, expected):
    (checkout / REPO_FILE).write_text(text)
    assert find_repo_project(checkout / "src", checkout.parent) == expected


@pytest.mark.parametrize("text", [
    "dc = eu\n", "refresh_token=1000.abcdef\n", "https://evil.example/portal/1\n", "1100:2200:3300\n", "abc\n",
    "-1\n", "1100:../2200\n", "$(touch x)\n", "1" * 21 + "\n", "\x00\n", "# only a comment\n", "",
])
def test_anything_but_plain_ids_is_ignored(checkout, text):
    (checkout / REPO_FILE).write_text(text)
    assert find_repo_project(checkout / "src", checkout.parent) == {}


def test_an_oversized_file_is_ignored(checkout):
    (checkout / REPO_FILE).write_text("1100:2200\n" + "# padding\n" * 200)
    assert find_repo_project(checkout / "src", checkout.parent) == {}


def test_a_symlinked_repo_file_is_ignored(checkout, tmp_path):
    target = tmp_path / "elsewhere"
    target.write_text("1100:2200\n")
    (checkout / REPO_FILE).symlink_to(target)
    assert find_repo_project(checkout / "src", checkout.parent) == {}


def test_the_search_stops_at_the_checkout_and_never_reads_above_it(checkout):
    (checkout.parent / REPO_FILE).write_text("9999:8888\n")  # a stray file in the parent of the checkout
    assert find_repo_project(checkout / "src", checkout.parent) == {}


def test_the_search_never_reads_the_home_directory_itself(tmp_path, monkeypatch):
    (tmp_path / REPO_FILE).write_text("9999:8888\n")
    (tmp_path / "scratch").mkdir()
    assert find_repo_project(tmp_path / "scratch", tmp_path) == {}


def test_the_repo_file_beats_the_config_file_but_not_the_environment(checkout, tmp_path):
    (checkout / REPO_FILE).write_text("1100:2200\n")
    config = tmp_path / ".config" / "zoho-projects-axi" / "config.toml"
    config.parent.mkdir(parents=True)
    config.write_text('portal_id = "5"\nproject_id = "6"\n')
    config.chmod(0o600)
    s = load_settings(env=env_for(tmp_path), legacy_env_file=tmp_path / "none.env")
    assert (s.portal_id, s.project_id, s.sources["project_id"]) == ("1100", "2200", "repo")
    s = load_settings(env=env_for(tmp_path, ZOHO_PROJECTS_AXI_PROJECT_ID="77"), legacy_env_file=tmp_path / "none.env")
    assert s.project_id == "77" and s.sources["project_id"] == "env"


def test_a_repo_file_cannot_change_anything_but_the_project(checkout, tmp_path):
    (checkout / REPO_FILE).write_text("dc = eu\nclient_secret = x\n")
    s = load_settings(env=env_for(tmp_path), legacy_env_file=tmp_path / "none.env")
    assert s.dc == "com" and s.client_secret is None and s.project_id is None


def test_project_use_repo_writes_the_file_at_the_checkout_root_and_leaves_the_config_alone(checkout, tmp_path):
    w = World(tmp_path)  # the portal comes from the environment, so only the project list is fetched
    replay = replay_of((f"{P}/projects", [project_rec()]))
    code, out, err = w.run(["project", "use", "Demo Website Redesign", "--repo"], replay)
    assert code == 0, out
    assert (checkout / REPO_FILE).read_text().splitlines()[-1] == "1100:2200"
    assert "repo_file:" in out
    assert not w.config_path.exists()  # the global default was not touched


# --- me -----------------------------------------------------------------------------------------------

def test_me_sets_and_shows_the_name_and_keeps_the_rest_of_the_file(tmp_path):
    env = env_for(tmp_path)
    config = tmp_path / ".config" / "zoho-projects-axi" / "config.toml"
    config.parent.mkdir(parents=True)
    config.write_text('# my settings\ndc = "eu"   # europe\n')
    config.chmod(0o600)
    assert cli(env, "me", "Asha  K")[0] == 0
    assert config.read_text() == '# my settings\ndc = "eu"   # europe\nme = "Asha K"\n'
    assert stat.S_IMODE(config.stat().st_mode) == 0o600
    assert cli(env, "me")[1].startswith("me: Asha K")


@pytest.mark.parametrize("bad", ['x"\nclient_secret = "stolen', "a\\b", "x" * 81, "<script>", "", "_x"])
def test_me_refuses_a_value_that_could_break_or_inject_into_the_config(tmp_path, bad):
    config = tmp_path / ".config" / "zoho-projects-axi" / "config.toml"
    config.parent.mkdir(parents=True)
    config.write_text('dc = "eu"\n')
    with pytest.raises(UsageError):
        set_me(config, bad)
    assert config.read_text() == 'dc = "eu"\n'


# --- remove_keys ---------------------------------------------------------------------------------------

def test_remove_keys_deletes_only_that_top_level_line(tmp_path):
    f = tmp_path / "c.toml"
    f.write_text('# keep\nclient_id = "a"\nrefresh_token = "1000.secret"  # old\n\ndc = "eu"\n\n[t]\nrefresh_token = "x"\n')
    f.chmod(0o644)
    assert remove_keys(f, ("refresh_token",)) is True
    assert f.read_text() == '# keep\nclient_id = "a"\n\ndc = "eu"\n\n[t]\nrefresh_token = "x"\n'
    assert stat.S_IMODE(f.stat().st_mode) == 0o600  # tightened on rewrite, never loosened


def test_remove_keys_is_a_no_op_when_there_is_nothing_to_remove(tmp_path):
    f = tmp_path / "c.toml"
    f.write_text('dc = "eu"\n')
    assert remove_keys(f, ("refresh_token",)) is False and remove_keys(tmp_path / "missing.toml", ("x",)) is False
    assert f.read_text() == 'dc = "eu"\n'


# --- auth logout ---------------------------------------------------------------------------------------

def make_signed_in_home(tmp_path):
    config = tmp_path / ".config" / "zoho-projects-axi" / "config.toml"
    config.parent.mkdir(parents=True)
    config.write_text('client_id = "cid"\nclient_secret = "csecret"\nrefresh_token = "1000.refreshrefresh"\n')
    config.chmod(0o600)
    cache = tmp_path / ".cache" / "zoho-projects-axi"
    (cache / "attachments" / "task-1").mkdir(parents=True)
    (cache / "attachments" / "task-1" / "screenshot.png").write_bytes(b"png")
    (cache / "seen").mkdir()
    (cache / "seen" / "abc.json").write_text('["task:DM1-T1"]')
    (cache / "cache.sqlite").write_text("not really sqlite")
    return config, cache


def test_logout_needs_yes_and_changes_nothing_without_it(tmp_path):
    config, cache = make_signed_in_home(tmp_path)
    code, out, _ = cli(env_for(tmp_path), "auth", "logout")
    assert code == 2 and "usage.confirmation_required" in out
    assert "refresh_token" in config.read_text() and (cache / "attachments").exists()


def test_logout_removes_the_token_and_every_local_copy_of_zoho_data(tmp_path):
    config, cache = make_signed_in_home(tmp_path)
    code, out, err = cli(env_for(tmp_path), "auth", "logout", "--yes")
    assert code == 0 and err == ""
    assert config.read_text() == 'client_id = "cid"\nclient_secret = "csecret"\n'
    assert not (cache / "attachments").exists() and not (cache / "seen").exists() and not (cache / "cache.sqlite").exists()
    assert "revoke the app in your Zoho account" in out  # we cannot revoke it ourselves: the transport is GET-only
    assert "1000.refreshrefresh" not in out


def test_logout_says_when_the_token_also_comes_from_the_environment(tmp_path):
    make_signed_in_home(tmp_path)
    out = cli(env_for(tmp_path, ZOHO_PROJECTS_AXI_REFRESH_TOKEN="1000.fromenvfromenv"), "auth", "logout", "--yes")[1]
    assert "also set in the environment" in out and "1000.fromenvfromenv" not in out


# --- doctor --------------------------------------------------------------------------------------------

def test_doctor_on_an_empty_machine_says_what_to_run_and_stays_short(tmp_path):
    code, out, err = cli(env_for(tmp_path), "doctor", "--offline")
    assert (code, err) == (0, "")
    assert "credentials,fail" in out and "project,warn,no default project" in out
    assert "zoho-projects-axi auth login-help" in out
    assert_token_budget(out, DOCTOR_BUDGET, label="doctor, unconfigured")


def test_doctor_never_prints_a_secret_value(tmp_path):
    world = World(tmp_path)
    code, out, err = world.run(["doctor", "--offline"])
    assert code == 0
    for secret in CREDS.values():
        assert secret not in out + err
    assert 'credentials,ok,"complete (' in out and "from the environment" in out


def test_doctor_flags_a_config_file_other_users_can_read(tmp_path):
    config = tmp_path / ".config" / "zoho-projects-axi" / "config.toml"
    config.parent.mkdir(parents=True)
    config.write_text('dc = "com"\n')
    config.chmod(0o644)
    out = cli(env_for(tmp_path), "doctor", "--offline")[1]
    assert "config,warn" in out and "chmod 600" in out


def test_doctor_reports_where_the_project_came_from(checkout, tmp_path):
    (checkout / REPO_FILE).write_text("1100:2200\n")
    out = cli(env_for(tmp_path), "doctor", "--offline")[1]
    assert f"1100:2200 (from this repository's {REPO_FILE})" in out


@pytest.mark.parametrize("answer,expected", [
    ({"access_token": "t", "expires_in": 3600}, "token,ok,valid"),
    ({"error": "invalid_client"}, "token,fail,rejected by Zoho (auth.refresh_failed)"),
])
def test_doctor_checks_the_token_online_with_one_post(tmp_path, answer, expected):
    calls = []
    gateway = SimpleNamespace(token_post=lambda url, data, timeout: calls.append(url) or answer)
    settings = load_settings(env=env_for(tmp_path, **CREDS), legacy_env_file=tmp_path / "none.env")
    out = doctor_cmd.doctor(Context(settings, {}, _gateway=gateway, env=env_for(tmp_path)))
    assert {"check": expected.split(",")[0], "status": expected.split(",")[1]}.items() <= \
        next(r for r in out.payload if r["check"] == "token").items()
    assert len(calls) == 1
