# Telegram-доставка Account Chat Sync и RetroGram APK

Blablabla содержит только инструменты доставки. Существующая доставка exteraGram-плагинов работает отдельно от RetroGram APK: исходники Android-приложения и Gradle проект сюда не добавляются.

## Account Chat Sync plugin

Бот GitHub Actions раз в 15 минут (и при push нового файла) проверяет корень репозитория на файлы вида `<id>_vX_Y_Z.plugin` и отправляет ещё не доставленные версии.

Для этой доставки нужны секреты `BOT_TOKEN` и `CHAT_ID`. Существующий workflow: Actions → **Ship plugin to Telegram**.

## RetroGram APK

Workflow **Ship verified RetroGram APK** проверяет GitHub Releases репозитория `Toska-0/RetroGram-Another` каждые пять минут и отправляет новую стабильную версию в личный чат. Он также обрабатывает команды бота:

- `/start` — помощь.
- `/latest` — скачать последний APK.
- `/build` — состояние последней GitHub Actions сборки.
- `/version` — номер последнего стабильного релиза.
- `/changelog` — описание изменений релиза.

Перед отправкой бот загружает APK и опубликованный рядом `app-release.apk.sha256`, затем сверяет SHA-256. В RetroGram workflow также проверяет APK подпись через `apksigner` до публикации релиза.

Добавьте GitHub Actions secrets в **Blablabla**:

- `BOT_TOKEN` — токен Telegram-бота.
- `CHAT_ID` — ваш личный chat ID (напишите боту `/start` перед доставкой).

Для быстрой отправки после релиза RetroGram настройте в **RetroGram** secret `BLABLABLA_DISPATCH_TOKEN`: fine-grained PAT с доступом к Blablabla и правом Contents: read/write. Release workflow отправляет repository_dispatch; периодическая проверка в Blablabla остаётся резервом, если секрет не задан. Release APK отправляется только после успешной сборки и проверки подписи. При ошибке workflow отправляет уведомление о падении сборки, если dispatch secret настроен.

Команда для ручной проверки: Actions → **Ship verified RetroGram APK** → Run workflow.

## Как это работает

- Состояние доставки APK хранится отдельно в `apk_delivery_state.json`; состояние плагинов остаётся в `state.json`.
- Скрипт APK находится в `bot/ship_retrogram.py`.
- Никакие Android исходники, Gradle файлы или сборки RetroGram не хранятся в Blablabla.
