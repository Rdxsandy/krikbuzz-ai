import os

# Keep the API tests isolated from the developer's local database and .env.
os.environ.update({
    "DATABASE_URL": "sqlite+aiosqlite:///:memory:",
    "DATABASE_BACKEND": "url",
    "REDIS_URL": "",
    "JWT_SECRET_KEY": "test-only-secret-with-at-least-32-characters",
    "ADMIN_SEED_EMAIL": "admin@example.com",
    "ADMIN_SEED_PASSWORD": "test-admin-password",
    "SIMULATOR_ENABLED": "false",
    "LLM_PROVIDER": "none",
    "ASK_MATCH_PROVIDER": "none",
    "DEMO_MATCH_ID": "demo",
})
