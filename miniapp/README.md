# Карьера РТУ МИРЭА · Mini App

Next.js, TypeScript и Tailwind CSS. Для локальной проверки из корня репозитория запустите
`.\.venv\Scripts\python.exe dev.py`. Подготовка окружения описана в [README](../README.md).

- `src/app/` содержит маршруты и общий макет. Обработчик `api/consultations` передаёт запросы Python API на той же машине.
- `src/components/` содержит общую навигацию.
- `src/features/consultations/` содержит форму, календарь, кабинеты студента и сотрудника, состояние запросов.
- `npm.cmd run build` проверяет типы и собирает приложение.

Для раздельной отладки запустите `.\.venv\Scripts\python.exe -m mirea_career.api --demo`
из корня и `npm.cmd run dev -- --port 3210` из этой папки. Для теста сотрудника запустите из корня
`.\.venv\Scripts\python.exe dev.py --staff` после остановки обоих процессов. Локально один запуск
соответствует одной роли. Используйте только вымышленные данные.
