# Карьера РТУ МИРЭА

Telegram-бот Центра карьеры РТУ МИРЭА. В личном чате команда `/start` отправляет приветствие и меню со ссылками на сайт и Telegram-канал. В разделе «О нас» есть описание услуг и контакты. Если задан адрес Mini App, бот добавляет кнопку «Записаться на консультацию».

## Локальный запуск в PowerShell

Нужен Python 3.12 или новее. Выполните в корне репозитория:

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -e .
Copy-Item .env.example .env
```

В локальном `.env` укажите `BOT_TOKEN` от BotFather. Для проверки приветствия оставьте `MINI_APP_URL` пустым. Для кнопки укажите HTTPS-адрес Mini App.

```powershell
.\.venv\Scripts\python.exe -m mirea_career.bot
```

Откройте личный чат с ботом и отправьте `/start`. Для каждого токена запускайте один процесс long polling.
