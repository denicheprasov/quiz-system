from dotenv import load_dotenv

from app.logging_config import configure_logging

# .env подхватывается до импорта модулей, читающих переменные окружения
# (app.database, app.auth, app.main).
load_dotenv()
configure_logging()
