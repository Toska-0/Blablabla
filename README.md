# Telegram-доставка новых версий Account Chat Sync

Бот в GitHub Actions раз в 15 минут (и при каждом пуше нового файла) проверяет
репозиторий на `<id>_vX_Y_Z.plugin (any plugin)` и автоматически отправляет
самую свежую версию в твой чат в Telegram.

## Настройка (один раз)

1. **Создай бота**: в Telegram у @BotFather → `/newbot` → скопируй токен.
2. **Залей этот комплект в репозиторий** (файлы лежат в корне репо:
   `bot/ship_plugin.py`, `.github/workflows/ship-plugin.yml`).
3. **Секреты репозитория**: Settings → Secrets and variables → Actions → New repository secret:
   - `BOT_TOKEN` — токен от @BotFather.
   - `CHAT_ID` — см. шаг 4.
4. **Узнай CHAT_ID**: напиши своему боту любое сообщение в Telegram, затем
   запусти workflow вручную: Actions → "Ship plugin to Telegram" → Run workflow →
   выбери mode = `discover` → в логе появится строка `CHAT_ID=123456789`.
   Впиши её в секрет `CHAT_ID`.
   (Bot API отвечает только тем, кто сам написал боту первыми — просто отправь ему /start.)
5. **Положи плагин в корень репозитория** с именем вида
   `account_chat_sync_v1_2_2.plugin` — бот сразу отправит его тебе.
   Каждая следующая версия = новый файл с большим номером версии.

## Как это работает

- Состояние хранится в `state.json` (создаётся ботом автоматически).
- Новая версия считается по номеру в имени файла: `v1_2_3` > `v1_2_2`.
- Бот отправляет файл с подписью-подсказкой (переименовать в `account_chat_sync.plugin`).
- Ручной запуск: Actions → Run workflow (mode `ship` — отправить сейчас,
  `discover` — показать CHAT_ID).
