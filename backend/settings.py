from pydantic import BaseSettings


class Settings(BaseSettings):
    database_url: str = (
        "postgresql+psycopg://habit_user:habit_password"
        "@postgres:5432/habit_tracking"
    )
    jwt_secret: str = "change-this-secret-in-production"
    jwt_algorithm: str = "HS256"
    jwt_expiration_minutes: int = 60 * 24
    bot_api_secret: str = "change-this-bot-secret"
    telegram_bot_token: str = ""
    timezone: str = "Europe/Moscow"
    rollout_completion_limit: int = 21
    notification_repeat_minutes: int = 60

    class Config:
        env_file = ".env"


settings = Settings()
