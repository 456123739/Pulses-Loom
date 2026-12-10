# Vendored dependencies

These packages are vendored so TLG remains a self-contained, offline desktop app and
does not depend on the user's global Python environment.

| Package | Version | License | Source |
| --- | --- | --- | --- |
| customtkinter | 6.0.0 | MIT (see `licenses/customtkinter-LICENSE`) | workspace `pulses_easier/.venv` |
| darkdetect | 0.8.0 | BSD-3-Clause | workspace `pulses_easier/.venv` |
| packaging | 26.4 | Apache-2.0 / BSD-2-Clause | workspace `pulses_easier/.venv` |

`customtkinter` includes its own `assets/` (fonts, icons). Its `assets` directory must be
included in PyInstaller data files when packaging.

Do not edit vendored files. Upgrade by replacing the package directory and updating this
table plus the license files.
