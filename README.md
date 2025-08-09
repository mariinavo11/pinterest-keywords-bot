# Telegram бот для Pinterest-ключевых слов

## Как запустить локально
1) Python 3.11+
2) `pip install -r requirements.txt`
3) Создайте .env (опционально) или экспортируйте переменные окружения:
   - BOT_TOKEN=ваш_токен_бота
   - WEBHOOK_HOST=http://localhost:8080 (для локального теста можно оставить пустым и использовать polling через ngrok, но в коде уже webhook)
4) `python bot.py`

## Деплой на Render (free)
1) Создайте репозиторий с этими файлами.
2) В Render: New → Web Service → подключите репозиторий.
3) Build Command: `pip install -r requirements.txt`
   Start Command: `python bot.py`
4) В переменных окружения добавьте:
   - BOT_TOKEN (от @BotFather)
   - WEBHOOK_HOST = ваш публичный https URL от Render (например, https://your-app.onrender.com)
5) Нажмите Deploy. При старте бот вызовет `setWebhook` автоматически.

## Формат CSV
Столбцы: `Ниша,Подтема,Название группы ключей,Ключи через запятую`.

Файл `data.csv` уже сгенерирован.