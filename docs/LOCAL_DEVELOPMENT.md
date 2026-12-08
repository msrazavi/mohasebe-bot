# توسعهٔ محلی

با Python 3.12 و Docker Compose:

```sh
uv sync --locked
uv run --locked ruff check app tests
uv run --locked ruff format --check app tests
uv run --locked mypy app
uv run --locked python -m pytest -m 'not integration'
docker run -d --name mohasebe-test-db -p 127.0.0.1:55432:5432 -e POSTGRES_PASSWORD=test_only docker-mirror.liara.ir/library/postgres:17-alpine
TEST_DATABASE_URL=postgresql://postgres:test_only@127.0.0.1:55432/postgres uv run --locked python -m pytest
```

در PowerShell مقدار را با `$env:TEST_DATABASE_URL='…'` تنظیم کن. تست‌ها برای هر سناریو schema موقت می‌سازند؛ فقط از DB دورریختنی استفاده کن. تست‌های محلی به توکن بله نیاز ندارند.
