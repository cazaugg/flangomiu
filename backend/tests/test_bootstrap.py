import app.bootstrap as bootstrap


def test_read_secret_prefers_file_over_env(tmp_path, monkeypatch):
    secret = tmp_path / "admin_password.txt"
    secret.write_text("  geheim123  \n")
    monkeypatch.setenv("ADMIN_PASSWORD_FILE", str(secret))
    monkeypatch.setenv("ADMIN_PASSWORD", "from-env")
    assert bootstrap._read_secret("ADMIN_PASSWORD") == "geheim123"


def test_read_secret_plain_env_still_works_in_dev(monkeypatch):
    monkeypatch.setattr(bootstrap, "IS_PRODUCTION", False)
    monkeypatch.setenv("ADMIN_PASSWORD", "from-env")
    assert bootstrap._read_secret("ADMIN_PASSWORD") == "from-env"


def test_read_secret_refuses_plain_env_in_production(monkeypatch):
    monkeypatch.setattr(bootstrap, "IS_PRODUCTION", True)
    monkeypatch.setenv("ADMIN_PASSWORD", "from-env")
    try:
        bootstrap._read_secret("ADMIN_PASSWORD")
    except SystemExit as error:
        assert "APP_ENV=production" in str(error)
        assert "ADMIN_PASSWORD_FILE" in str(error)
    else:
        raise AssertionError("expected SystemExit in production")


def test_read_secret_missing_file_is_skipped(tmp_path, monkeypatch, capsys):
    # The README says the file can be deleted after the first start; a
    # missing file means "no password to apply", not a startup failure.
    monkeypatch.setenv("ADMIN_PASSWORD_FILE", str(tmp_path / "missing.txt"))
    assert bootstrap._read_secret("ADMIN_PASSWORD") == ""
    assert "not found, skipping ADMIN_PASSWORD" in capsys.readouterr().err
