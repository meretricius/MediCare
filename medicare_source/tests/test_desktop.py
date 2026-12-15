"""Tests for the desktop launcher and the .env settings file."""
import os
import re
import socket
import stat
import sys
import types

import pytest

import db


# ---------- .env settings file ----------
def test_env_file_is_loaded_but_real_environment_wins(tmp_path, monkeypatch):
    env = tmp_path / ".env"
    env.write_text('# comment\nDB_PASSWORD="from-file"\nDB_USER = root\n\nBROKEN LINE\nDB_NAME=fromfile\n',
                   encoding="utf-8")
    for key in ("DB_PASSWORD", "DB_USER", "DB_NAME"):
        monkeypatch.delenv(key, raising=False)
    monkeypatch.setenv("DB_NAME", "already-set")
    db.load_env_file(str(env))
    assert os.environ["DB_PASSWORD"] == "from-file"      # quotes removed
    assert os.environ["DB_USER"] == "root"               # spaces around '=' are fine
    assert os.environ["DB_NAME"] == "already-set"        # a real variable is never overwritten
    db.load_env_file(str(tmp_path / "missing.env"))      # a missing file is fine


def test_save_setting_replaces_old_value_and_keeps_others(tmp_path, monkeypatch):
    env = tmp_path / ".env"
    env.write_text("DB_USER=root\nDB_PASSWORD=old\n", encoding="utf-8")
    monkeypatch.delenv("DB_PASSWORD", raising=False)
    db.save_setting("DB_PASSWORD", "new pass=1", str(env))
    lines = env.read_text(encoding="utf-8").splitlines()
    assert lines == ["DB_USER=root", "DB_PASSWORD=new pass=1"]
    assert os.environ["DB_PASSWORD"] == "new pass=1"
    db.save_setting("SECRET_KEY", "abc", str(tmp_path / "fresh.env"))  # creates the file
    assert (tmp_path / "fresh.env").read_text() == "SECRET_KEY=abc\n"
    monkeypatch.delenv("SECRET_KEY", raising=False)


# ---------- desktop launcher ----------
def test_browser_override_and_launcher_files_exist(monkeypatch):
    import desktop_app
    monkeypatch.setenv("MEDICARE_BROWSER", "/custom/browser")
    assert desktop_app.find_browser() == "/custom/browser"
    for name in ("desktop.pyw", "Setup.bat", "MediCare.bat", "static/logo.ico"):
        assert os.path.exists(os.path.join(desktop_app.HERE, name)), name
    bat = open(os.path.join(desktop_app.HERE, "Setup.bat"), "rb").read()
    assert b"\r\n" in bat and b"pip install" in bat and b"desktop.pyw" in bat


@pytest.mark.skipif(sys.platform == "win32", reason="uses a shell script as the fake browser window")
def test_window_starts_the_server_and_program_stops_when_window_closes(tmp_path, monkeypatch):
    monkeypatch.setenv("DB_BACKEND", "sqlite")
    monkeypatch.setenv("SQLITE_PATH", str(tmp_path / "t.db"))
    monkeypatch.setenv("SECRET_KEY", "test-key")           # so no .env file gets written
    args_file, page_file = tmp_path / "args.txt", tmp_path / "page.html"
    fake = tmp_path / "fake-browser"
    fake.write_text(
        "#!/bin/sh\n"
        f'echo "$@" > {args_file}\n'
        f'{sys.executable} -c "import sys, urllib.request; '
        "url = [a for a in sys.argv[1:] if a.startswith('--app=')][0][6:]; "
        f"open('{page_file}', 'w').write(urllib.request.urlopen(url).read().decode())\" \"$@\"\n")
    fake.chmod(fake.stat().st_mode | stat.S_IEXEC)
    monkeypatch.setenv("MEDICARE_BROWSER", str(fake))

    import desktop_app
    desktop_app.run()                                       # returns when the 'window' is closed

    args = args_file.read_text()
    assert "--user-data-dir=" in args and "--window-size=" in args
    url = re.search(r"--app=(http://127\.0\.0\.1:(\d+)/)", args)
    assert url, args
    assert "Log in" in page_file.read_text()               # the window really showed the login page
    with pytest.raises(OSError):                            # and the server is stopped afterwards
        socket.create_connection(("127.0.0.1", int(url.group(2))), timeout=1)


def test_wrong_password_asks_again_and_saves_it(tmp_path, monkeypatch):
    class AccessError(Exception):
        pass

    fake_pymysql = types.SimpleNamespace(err=types.SimpleNamespace(OperationalError=AccessError))
    monkeypatch.setitem(sys.modules, "pymysql", fake_pymysql)
    import app as app_module
    import desktop_app
    attempts = []

    def create_app():
        attempts.append(os.environ.get("DB_PASSWORD"))
        if len(attempts) == 1:
            raise AccessError(1045, "Access denied")
        return "the-app"

    saved = {}
    monkeypatch.setattr(app_module, "create_app", create_app)
    monkeypatch.setattr(desktop_app, "ask_password", lambda: "1903")
    monkeypatch.setattr(db, "save_setting", lambda k, v, path=None: (saved.update({k: v}), os.environ.update({k: v})))
    monkeypatch.delenv("DB_PASSWORD", raising=False)
    assert desktop_app.build_app() == "the-app"
    assert saved == {"DB_PASSWORD": "1903"} and attempts == [None, "1903"]
    monkeypatch.delenv("DB_PASSWORD", raising=False)


def test_mysql_not_running_shows_a_clear_message(monkeypatch):
    class DownError(Exception):
        pass

    monkeypatch.setitem(sys.modules, "pymysql",
                        types.SimpleNamespace(err=types.SimpleNamespace(OperationalError=DownError)))
    import app as app_module
    import desktop_app
    monkeypatch.setattr(app_module, "create_app",
                        lambda: (_ for _ in ()).throw(DownError(2003, "Can't connect")))
    shown = []
    monkeypatch.setattr(desktop_app, "show", lambda kind, msg: shown.append((kind, msg)))
    with pytest.raises(SystemExit) as exit_info:
        desktop_app.build_app()
    assert exit_info.value.code == 1
    assert shown[0][0] == "error" and "services.msc" in shown[0][1] and "MySQL80" in shown[0][1]
