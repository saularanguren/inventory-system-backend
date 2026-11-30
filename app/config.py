from pydantic_settings import BaseSettings, SettingsConfigDict

class Settings(BaseSettings):
    database_url: str
    admin_username: str = "admin"
    admin_email: str
    admin_password: str
    jwt_secret_key: str
    jwt_algorithm: str = "HS256"
    access_token_expire_minutes: int = 60

    """ En producción anexo la URL donde este desplegado el front
        """
    cors_origins: list[str] = ["http://127.0.0.1:4321", "http://localhost:4321"]

    model_config = SettingsConfigDict(env_file=".env")

settings = Settings()