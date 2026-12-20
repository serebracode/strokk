# Changelog / История изменений

## 0.3.7 — 2026-12-20

### English

- Renamed the visible plug-in to **Strokk**.
- Added a persistent, user-defined absolute tolerance; default `3`, minimum `0`.
- Kept tolerance separate from reference calibration and physical measurement.
- Reduced the Option readout to status, width/reference, absolute difference, and angle.
- Switched the readout to the system monospaced font.
- Retained stroke type and structural evidence internally while removing them from the compact UI.
- Added regression coverage for tolerance boundaries, persistence, cached reclassification, and monospaced rendering.

### Русский

- Видимое название плагина изменено на **Strokk**.
- Добавлен сохраняемый пользовательский абсолютный допуск: по умолчанию `3`, минимум `0`.
- Допуск отделён от калибровки эталона и физического измерения.
- Подпись по Option сокращена до статуса, толщины и эталона, абсолютной разницы и угла.
- Для подписи используется системный моноширинный шрифт.
- Тип штриха и структурные данные сохранены в расчёте, но убраны из компактного интерфейса.
- Добавлены регрессионные тесты границ допуска, сохранения настройки, обновления кеша и моноширинного вывода.

## 0.3.4–0.3.6

- Added independent contour-lane evidence for extreme-contrast diagonal constructions.
- Made the diagnostic gauge momentary with Option and simplified its wording.

## 0.3.1–0.3.3

- Added italic-frame normalization, angle-local diagonal references, and construction-aware diagonal roles.
- Kept native Glyphs tools, Space preview, panning, and modifier gestures independent of Strokk.

## 0.3.0

- Introduced nonzero-fill measurement, UPM-scaled geometry thresholds, case-specific calibration, asynchronous analysis, and contour warnings.
