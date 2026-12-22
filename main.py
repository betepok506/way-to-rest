"""Локальный скрипт запуска WayToRest API.

Приложение собирается только фабрикой create_app. Запуск:

    python main.py

Настройки берутся из .env в корне проекта.
"""

import uvicorn

HOST = "127.0.0.1"
PORT = 8000
APP_FACTORY = "app.presentation.main:create_app"


def main() -> None:
    """Запустить API с автоперезагрузкой для локальной разработки."""
    uvicorn.run(
        APP_FACTORY,
        factory=True,
        host=HOST,
        port=PORT,
        reload=True,
    )


if __name__ == "__main__":
    main()
