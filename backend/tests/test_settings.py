import pytest
from pydantic import ValidationError

from app.core.config import Settings


def test_environment_config_takes_precedence_over_dotenv(tmp_path, monkeypatch):
    env = tmp_path / ".env"
    env.write_text('INVESTIQ_CORS_ORIGINS=["https://app.example.invalid"]\n', encoding="utf-8")
    monkeypatch.delenv("INVESTIQ_CORS_ORIGINS", raising=False)
    assert Settings(_env_file=env).cors_origins == ("https://app.example.invalid",)

    monkeypatch.setenv("INVESTIQ_CORS_ORIGINS", '["http://localhost:3000"]')
    assert Settings(_env_file=env).cors_origins == ("http://localhost:3000",)


@pytest.mark.parametrize("origin", ["*", "http://localhost:3000/", "http://localhost:bad"])
def test_rejects_invalid_cors_origins(origin):
    with pytest.raises(ValidationError, match="explicit HTTP"):
        Settings(_env_file=None, cors_origins=(origin,), database_url=None)


def test_invalid_database_url_does_not_show_input_in_startup_error():
    with pytest.raises(ValidationError, match=r"postgresql\+psycopg") as exc:
        Settings(_env_file=None, database_url="postgresql+psycopg://user:test-password@localhost:abc/db")
    assert "test-password" not in str(exc.value)
