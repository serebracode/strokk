# Contributing / Участие в разработке

## English

Bug reports and focused pull requests are welcome.

Before opening a pull request:

1. Keep geometry and statistical code independent of GlyphsApp and AppKit.
2. Keep Reporter callbacks drawing-only; do heavy analysis in the worker path.
3. Do not edit fonts, outlines, metrics, kerning, or Dimensions data.
4. Add a regression test for every behavioural change.
5. Run `python3 -m unittest discover -s tests -v`.
6. On macOS, run the four AppKit smoke tests listed in the README.
7. Preserve `Contents/MacOS/plugin` unchanged and retain its Apache 2.0 notice.

For geometry changes, state what the model measures, what evidence it rejects, and what the test does **not** prove. Avoid presenting agreement with an inferred reference as expert-labelled optical accuracy.

By submitting a contribution, you agree that it may be distributed under the MIT License.

## Русский

Можно присылать сообщения об ошибках и небольшие целевые pull request.

Перед отправкой pull request:

1. Не связывайте геометрию и статистику с GlyphsApp и AppKit.
2. Оставляйте Reporter callbacks только для рисования; тяжёлый анализ должен выполняться в worker-потоке.
3. Плагин не должен изменять шрифт, контуры, метрики, кернинг и данные Dimensions.
4. Каждое изменение поведения должно сопровождаться регрессионным тестом.
5. Запустите `python3 -m unittest discover -s tests -v`.
6. На macOS запустите четыре AppKit smoke-теста из README.
7. Не изменяйте `Contents/MacOS/plugin` и сохраняйте уведомление Apache 2.0.

Для изменений геометрической модели укажите, что именно измеряется, какие данные отбрасываются и чего тест **не** доказывает. Совпадение с вычисленным эталоном нельзя выдавать за экспертно подтверждённую оптическую точность.

Отправляя изменения, вы соглашаетесь на их распространение по лицензии MIT.
