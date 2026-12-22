from __future__ import annotations

import io
import json

import pytest

from artex_client import cli, profiles


def two_profiles(fake, other="http://other.invalid:8787") -> None:
    cli.save_config(
        {
            "active": "prod",
            "profiles": {
                "prod": {"url": fake.url, "token": "prod-token", "username": "joe"},
                "lab": {"url": other, "token": "lab-token"},
            },
        }
    )


def answers(monkeypatch, *lines: str, passwords: tuple[str, ...] = ()) -> list[str]:
    """Feed the wizard its answers; returns the questions it asked."""
    asked: list[str] = []
    replies, secrets = iter(lines), iter(passwords)

    def fake_input(prompt: str = "") -> str:
        asked.append(prompt)
        try:
            return next(replies)
        except StopIteration:
            raise EOFError from None

    monkeypatch.setattr("builtins.input", fake_input)
    monkeypatch.setattr("getpass.getpass", lambda prompt="": next(secrets))
    return asked


# ------------------------------------------------------------ the config file


def test_a_file_from_before_profiles_becomes_the_default_profile(fake):
    cli.config_path().write_text(json.dumps({"url": fake.url, "token": "old"}))
    assert cli.load_config() == {
        "version": 2,
        "active": "default",
        "profiles": {"default": {"url": fake.url, "token": "old"}},
    }
    fake.add("GET", "/tasks", {"tasks": []})
    assert cli.main(["tasks", "list"]) == 0
    assert fake.last.headers["authorization"] == "Bearer old"


def test_a_broken_file_is_an_empty_config():
    cli.config_path().write_text("{not json")
    assert cli.load_config() == {"version": 2, "active": None, "profiles": {}}


@pytest.mark.parametrize("name", ["", "-x", "a b", "a/b", "x" * 65])
def test_bad_profile_names(name):
    with pytest.raises(profiles.ProfileError):
        profiles.check_name(name)


# ------------------------------------------------------- choosing the profile


def test_the_active_profile_is_used(fake):
    fake.add("GET", "/tasks", {"tasks": []})
    two_profiles(fake)
    assert cli.main(["tasks", "list"]) == 0
    assert fake.last.headers["authorization"] == "Bearer prod-token"


def test_profile_option_and_environment_pick_another(fake, monkeypatch):
    fake.add("GET", "/tasks", {"tasks": []})
    cli.save_config(
        {
            "active": "lab",
            "profiles": {
                "prod": {"url": fake.url, "token": "prod-token"},
                "lab": {"url": "http://other.invalid:8787", "token": "lab-token"},
                "third": {"url": fake.url, "token": "third-token"},
            },
        }
    )
    assert cli.main(["--profile", "prod", "tasks", "list"]) == 0
    assert fake.last.headers["authorization"] == "Bearer prod-token"
    monkeypatch.setenv("ARTEX_PROFILE", "third")
    assert cli.main(["tasks", "list"]) == 0
    assert fake.last.headers["authorization"] == "Bearer third-token"
    assert cli.main(["--profile", "prod", "tasks", "list"]) == 0  # the option beats the environment
    assert fake.last.headers["authorization"] == "Bearer prod-token"


def test_an_unknown_profile_is_an_error(fake, capsys):
    two_profiles(fake)
    assert cli.main(["--profile", "nope", "tasks", "list"]) == cli.EXIT_USAGE
    assert "no profile named 'nope' (profiles: lab, prod)" in capsys.readouterr().err
    assert fake.requests == []


def test_a_profile_token_never_goes_to_another_address(fake):
    fake.add("GET", "/tasks", {"tasks": []})
    two_profiles(fake)
    assert cli.main(["--profile", "lab", "--url", fake.url, "tasks", "list"]) == 0
    assert "authorization" not in fake.last.headers


def test_login_creates_a_named_profile_and_keeps_the_active_one(fake, monkeypatch):
    fake.add("POST", "/auth/login", {"token": "jwt-2"})
    two_profiles(fake)
    monkeypatch.setenv("ARTEX_PASSWORD", "pw")
    assert cli.main(["--profile", "staging", "--url", fake.url, "--insecure", "login", "-u", "ann"]) == 0
    config = cli.load_config()
    assert config["active"] == "prod"
    assert config["profiles"]["staging"] == {
        "url": fake.url,
        "token": "jwt-2",
        "username": "ann",
        "insecure": True,
    }
    assert config["profiles"]["prod"]["token"] == "prod-token"


def test_login_remembers_the_username_of_the_profile(fake, monkeypatch):
    fake.add("POST", "/auth/login", {"token": "jwt-3"})
    two_profiles(fake)
    monkeypatch.setenv("ARTEX_PASSWORD", "pw")
    assert cli.main(["login"]) == 0
    assert fake.sent("POST", "/auth/login")[-1].json == {"username": "joe", "password": "pw"}


def test_logout_only_touches_its_own_profile(fake):
    fake.add("POST", "/auth/logout", {"ok": True})
    two_profiles(fake)
    assert cli.main(["logout"]) == 0
    config = cli.load_config()
    assert "token" not in config["profiles"]["prod"]
    assert config["profiles"]["lab"]["token"] == "lab-token"


# ---------------------------------------------------------- profiles command


def test_profiles_list_never_shows_a_token(fake, capsys):
    two_profiles(fake)
    assert cli.main(["profiles", "list"]) == 0
    out = capsys.readouterr().out
    assert "token" not in out
    assert json.loads(out) == [
        {
            "name": "lab",
            "active": False,
            "url": "http://other.invalid:8787",
            "username": "",
            "logged_in": True,
        },
        {"name": "prod", "active": True, "url": fake.url, "username": "joe", "logged_in": True},
    ]
    assert cli.main(["profiles", "list", "-o", "table"]) == 0
    lines = capsys.readouterr().out.splitlines()
    assert lines[0].split() == ["NAME", "ACTIVE", "URL", "USERNAME", "LOGGED_IN"]
    assert lines[2].split() == ["prod", "yes", fake.url, "joe", "yes"]


def test_profiles_show_defaults_to_the_one_in_use(fake, capsys):
    two_profiles(fake)
    assert cli.main(["profiles", "show"]) == 0
    assert json.loads(capsys.readouterr().out)["name"] == "prod"
    assert cli.main(["profiles", "show", "lab"]) == 0
    assert json.loads(capsys.readouterr().out)["name"] == "lab"


def test_profiles_use_sets_the_active_profile(fake, capsys):
    two_profiles(fake)
    assert cli.main(["profiles", "use", "lab"]) == 0
    assert cli.load_config()["active"] == "lab"
    assert cli.main(["profiles", "use", "nope"]) == cli.EXIT_USAGE
    assert cli.load_config()["active"] == "lab"


def test_profiles_remove_asks_first(fake, capsys, monkeypatch):
    two_profiles(fake)
    monkeypatch.setattr("sys.stdin", io.StringIO(""))
    assert cli.main(["profiles", "remove", "lab"]) == cli.EXIT_USAGE
    assert "lab" in cli.load_config()["profiles"]
    assert cli.main(["profiles", "remove", "lab", "--yes"]) == 0
    assert list(cli.load_config()["profiles"]) == ["prod"]


def test_removing_the_active_profile_leaves_none_active(fake, capsys):
    two_profiles(fake)
    cli.save_config(
        {**cli.load_config(), "profiles": {**cli.load_config()["profiles"], "x": {"url": "http://x"}}}
    )
    assert cli.main(["profiles", "remove", "prod", "-y"]) == 0
    assert cli.load_config()["active"] is None
    assert "profiles use" in capsys.readouterr().err


# -------------------------------------------------------------------- setup


def test_setup_creates_the_first_profile(fake, monkeypatch, capsys):
    fake.add("GET", "/health", {"ok": True, "build": {"version": "1.2"}})
    fake.add("POST", "/auth/login", {"token": "jwt-1"})
    asked = answers(monkeypatch, "", fake.url, "", "n", passwords=("pw",))
    assert cli.main(["setup"]) == 0
    assert [q.split(" [")[0].split(" (")[0] for q in asked] == [
        "Profile name",
        "Server address",
        "Username",
        "Add another profile?",
    ]
    assert fake.last.json == {"username": "ARTEX", "password": "pw"}
    assert cli.load_config() == {
        "version": 2,
        "active": "default",
        "profiles": {"default": {"url": fake.url, "token": "jwt-1", "username": "ARTEX"}},
    }
    err = capsys.readouterr().err
    assert "Reached ARTEX 1.2" in err and "jwt-1" not in err


def test_setup_adds_a_second_profile_and_can_make_it_active(fake, monkeypatch):
    fake.add("GET", "/health", {"ok": True})
    fake.add("POST", "/auth/login", {"token": "jwt-9"})
    cli.save_config({"profiles": {"prod": {"url": "http://other.invalid:8787", "token": "t"}}})
    answers(monkeypatch, "lab", fake.url, "ann", "y", "", passwords=("pw",))
    assert cli.main(["setup"]) == 0
    config = cli.load_config()
    assert config["active"] == "lab"
    assert config["profiles"]["lab"] == {"url": fake.url, "token": "jwt-9", "username": "ann"}
    assert config["profiles"]["prod"]["token"] == "t"


def test_setup_can_save_without_logging_in(fake, monkeypatch):
    fake.add("GET", "/health", {"ok": True})
    answers(monkeypatch, "lab", fake.url, "", "", passwords=("",))
    assert cli.main(["setup"]) == 0
    assert cli.load_config()["profiles"]["lab"] == {"url": fake.url, "username": "ARTEX"}
    assert fake.sent("POST", "/auth/login") == []


def test_setup_retries_a_wrong_password(fake, monkeypatch, capsys):
    fake.add("GET", "/health", {"ok": True})
    fake.add("POST", "/auth/login", {"error": "bad credentials"}, status=401)
    answers(monkeypatch, "lab", fake.url, "", "y", "n", "", passwords=("one", "two"))
    assert cli.main(["setup"]) == 0
    assert [r.json["password"] for r in fake.sent("POST", "/auth/login")] == ["one", "two"]
    assert "token" not in cli.load_config()["profiles"]["lab"]
    assert "Login failed" in capsys.readouterr().err


def test_setup_asks_before_saving_an_unreachable_server(monkeypatch):
    answers(monkeypatch, "lab", "http://127.0.0.1:1", "")
    assert cli.main(["--timeout", "2", "setup"]) == cli.EXIT_USAGE
    assert cli.load_config()["profiles"] == {}

    answers(monkeypatch, "lab", "http://127.0.0.1:1", "y", "", "")
    assert cli.main(["--timeout", "2", "setup"]) == 0
    assert cli.load_config()["profiles"]["lab"] == {"url": "http://127.0.0.1:1", "username": "ARTEX"}


def test_setup_drops_a_token_when_the_address_changes(fake, monkeypatch):
    fake.add("GET", "/health", {"ok": True})
    cli.save_config({"profiles": {"lab": {"url": "http://other.invalid:8787", "token": "old"}}})
    answers(monkeypatch, "lab", fake.url, "", "", passwords=("",))
    assert cli.main(["setup"]) == 0
    assert "token" not in cli.load_config()["profiles"]["lab"]


def test_setup_without_a_terminal_says_what_to_do(monkeypatch, capsys):
    answers(monkeypatch)
    assert cli.main(["setup"]) == cli.EXIT_USAGE
    assert "login --password-stdin" in capsys.readouterr().err
