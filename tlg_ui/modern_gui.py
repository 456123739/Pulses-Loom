"""Modern customtkinter workbench for TLG.

Business rules live in ``ntlg_lootgen``.  This module only owns presentation,
selection state, progress feedback, and the separate log and issues pages.
The legacy Tk GUI remains in the monolith as a fallback until the v7 refactor
is complete.
"""
from __future__ import annotations

import json
import os
import queue
import re
import threading
import time
import traceback
from datetime import datetime
from pathlib import Path
import tkinter as tk
import tkinter.font as tkfont
from tkinter import filedialog

import customtkinter as ctk

from .components import (
    ChoiceDialog, Segmented, SectionHeader, SlideDrawer, TechCard, Toast,
    attach_focus_ring, focusable_input, hairline, set_subtree_focusable,
)
from .drafts import open_drafts_dialog, save_draft_dialog
from .duplicate_dialog import DuplicateDialog
from .fonts import register_bundled_display_font
from .issue_board import IssueBoard
from .issues import IssueBook, category_for, category_from_tag
from .log_view import LogView
from .workbench import Artwork, StatusPanel, Toggle
from tlg.service import LootService

from .settings_store import load_settings, resolve_theme, save_settings
from .theme import (
    Palette,
    TypeBook,
    apply_theme,
    RADIUS_MD,
    RADIUS_SM,
    RADIUS_LG,
    RADIUS_PILL,
    FS_MICRO,
    FS_BODY,
    FS_ROW,
    FS_HEADING,
    FS_HERO,
    flat_button_kwargs,
)

CREATE_DATAPACK_LABEL = "＋ 创建新数据包"


def _asset_path(core, filename: str) -> str | None:
    """Find an asset in dev, source and PyInstaller one-file layouts."""
    candidates = [
        Path(getattr(core, "get_runtime_path")()) / "assets" / filename,
        Path(__file__).resolve().parent.parent / "assets" / filename,
        Path(getattr(__import__("sys"), "_MEIPASS", "")) / "assets" / filename,
    ]
    for path in candidates:
        if path.is_file():
            return str(path)
    return None


class ModernLootTableGUI:
    """customtkinter implementation with the same public surface as the old GUI."""

    def __init__(self, core, initial_state: dict | None = None):
        self.core = core
        self.app_name = getattr(core, "APP_NAME", "Pulses Loom")
        self.app_version = getattr(core, "APP_VERSION", "1.2.3")
        self.app_author = getattr(core, "APP_AUTHOR", "Pulses0 Studio")
        self.settings = load_settings(core)
        env_theme = os.environ.get("PULSES_LOOM_THEME", os.environ.get("TLG_THEME"))
        self.theme_name = apply_theme(resolve_theme(self.settings, env_theme))
        self.theme_mode = self.settings.get("theme_mode", "auto")
        self.light_palette = self.settings.get("light_palette", "ink")
        ctk.set_appearance_mode("dark" if self.theme_name == "midnight" else "light")
        ctk.set_default_color_theme("blue")
        # A dedicated automation viewport keeps screenshots reproducible on
        # small Windows CI desktops without changing the production default.
        self._automation_mode = os.environ.get("PULSES_LOOM_UI_TEST") == "1"
        if self._automation_mode:
            ctk.set_widget_scaling(0.82)

        # Register the private display face before Tk creates its font list;
        # TypeBook calls this again, but the earlier call matters on Windows.
        register_bundled_display_font()
        self.root = ctk.CTk(fg_color=Palette.PAGE)
        self.root.title(f"{self.app_name} — TaCZ 数据包工作台")
        icon_ico = _asset_path(core, "pulses-loom.ico")
        icon_png = _asset_path(core, "pulses-loom-symbol-128.png")
        try:
            if icon_ico:
                self.root.iconbitmap(icon_ico)
            elif icon_png:
                icon_img = tk.PhotoImage(file=icon_png)
                self.root.iconphoto(True, icon_img)
                self._icon_image = icon_img
        except Exception:
            pass
        self.root.geometry("1000x720" if self._automation_mode else "1200x780")
        self.root.minsize(860, 600)
        self.fonts = TypeBook(self.root)
        self._activity_font = tkfont.Font(root=self.root, family=self.fonts.cjk, size=-14)
        self._activity_pending = False
        self._resize_bound = False
        self._active_target = None
        self._completed = False
        self._elapsed = "00:00"
        self.log_queue: queue.Queue = queue.Queue()
        self.ui_queue: queue.Queue = queue.Queue()
        self.is_processing = False
        self.stop_requested = False
        self.datapack_create_mode = False
        self.custom_datapack_name = ctk.StringVar(value="ntlg_tacz_loottable")

        self.runtime_path = core.get_runtime_path()
        self.workspace_root = self.runtime_path
        self.source_dir = core.get_relative_path("tacz")
        self.backend = LootService(
            core=core,
            source_dir=self.source_dir,
            saves_root=core.get_saves_directory(),
        )

        self.current_save = ctk.StringVar(value="")
        self.current_datapack = ctk.StringVar(value="")
        self.saves_list: list[str] = []
        self.datapacks_list: list[str] = []

        self.gun_main_output_dir = ""
        self.gun_type_output_dir = ""
        self.attachment_output_dir = ""
        self.melee_output_dir = ""

        self.nrg_var = ctk.BooleanVar(value=True)
        self.nrg_mode = True
        self.lrtactical_var = ctk.BooleanVar(value=bool(self.settings.get("lrtactical", True)))
        self.thread_count_var = ctk.StringVar(value=str(self.settings.get("threads", "4")))
        self.generate_guns_var = ctk.BooleanVar(value=True)
        self.generate_type_tables_var = ctk.BooleanVar(value=True)
        self.generate_melee_var = ctk.BooleanVar(value=True)
        self.generate_attachment_var = ctk.BooleanVar(value=True)
        self.open_files_var = ctk.BooleanVar(value=bool(self.settings.get("open_files", False)))
        self.remember_choices = ctk.BooleanVar(value=bool(self.settings.get("remember_choices", True)))
        self.log_follow_var = ctk.BooleanVar(value=True)
        selected = self.settings.get("selected_tables")
        self.options = (
            ("guns", "枪械主表", self.generate_guns_var),
            ("types", "类型附表", self.generate_type_tables_var),
            ("attachments", "配件副表", self.generate_attachment_var),
            ("melee", "近战武器表", self.generate_melee_var),
        )
        if self.remember_choices.get() and isinstance(selected, list):
            for key, _, variable in self.options:
                variable.set(key in selected)

        self.blacklist_file_path = os.path.join(self.source_dir, "blacklist.txt")
        stored_blacklist = str(self.settings.get("blacklist_path") or "")
        if stored_blacklist and os.path.isfile(stored_blacklist):
            self.blacklist_file_path = stored_blacklist
        self.blacklist_file_var = ctk.StringVar(value=self.blacklist_file_path)
        # Typing a path in Settings must take effect for the next run, not only
        # update the visual variable.
        self.blacklist_file_var.trace_add("write", self._on_blacklist_var_changed)

        self.gun_loot_table_path = None
        self.melee_loot_table_path = None
        self.type_loot_tables: dict = {}
        self.attachment_loot_tables: dict = {}
        self.all_gun_results: list = []
        self.all_filtered_guns: list = []
        self.all_missing_texture_guns: list = []
        self.all_error_entries: list = []
        self.all_no_type_guns: list = []
        self.all_melee_items: list = []
        self.all_filtered_melee: list = []
        self.all_attachment_items: list = []

        self.total_packages = 0
        self.current_package_index = 0
        self.total_processed = 0
        self._error_count = 0
        self.issue_book = IssueBook()
        self._issue_render_pending = False
        self._log_entries: list[tuple[str, str]] = []
        self._page_name: str | None = None
        self._preview_lines: list[tuple[str, str, str]] = []
        self._started_at = None
        self._progress_lock = threading.Lock()
        self._progress = {
            "done": 0, "total": 0, "stage": "STANDBY / 0 PACKS",
            "package": "无", "guns": 0, "attachments": 0, "melee": 0,
        }
        self._settings_open = False
        self._page_anim_token = 0
        self._build_ui()
        self._install_compat_aliases()
        self._bind_shortcuts()
        self.start_log_updater()
        self._set_metrics(0, 0, 0)
        self._center_window()

        if self.nrg_var.get():
            self._apply_nrg_settings(show_warning=False)
        self.load_saves_list()
        self.root.protocol("WM_DELETE_WINDOW", self.on_closing)
        self.root.after(5000, self._poll_auto_theme)

        self.log("工作台初始化完成", "SUCCESS")
        self.log("已启用本地模式")
        self.log("已载入生成选项")
        if not self.saves_list:
            self.log("等待选择整合包目录" if not os.path.isdir(self.source_dir) else "目录中没有存档", "WARNING")
        else:
            self.log(f"已载入存档 · {self.current_save.get()}", "SUCCESS")
        if initial_state:
            self._restore_state(initial_state)
        self.root.after(400, self._publish_ui_probe)

    def _restore_state(self, state: dict) -> None:
        """Restore the workbench after a theme-driven window rebuild."""
        try:
            workspace_root = state.get("workspace_root")
            source_dir = state.get("source_dir")
            if source_dir and os.path.isdir(source_dir):
                self.workspace_root = workspace_root or os.path.dirname(source_dir)
                self.source_dir = source_dir
                self.backend.source_dir = source_dir
                self.backend.saves_root = self.core.get_saves_directory()
                blacklist = state.get("blacklist_path") or os.path.join(source_dir, "blacklist.txt")
                self.backend.blacklist_path = blacklist
                self.blacklist_file_path = blacklist
                self.blacklist_file_var.set(blacklist)
                if state.get("nrg_mode"):
                    self.nrg_var.set(True)
                    self.nrg_mode = True
                self.load_saves_list()
                save = state.get("save")
                datapack = state.get("datapack")
                if save and save in self.saves_list:
                    self.current_save.set(save)
                    self.save_combo.set(save)
                    self.load_datapacks_list(save)
                    if datapack and datapack in self.datapacks_list:
                        self.current_datapack.set(datapack)
                        self.datapack_combo.set(datapack)
                    self.update_output_paths()
        except Exception:
            pass

    # ------------------------------------------------------------------ UI
    def _build_ui(self):
        self.art = Artwork(self.root, self.theme_name)
        self.root.grid_columnconfigure(0, weight=1)
        self.root.grid_rowconfigure(1, weight=1)
        self._build_header()
        self.page_host = ctk.CTkFrame(self.root, fg_color=Palette.PAGE, corner_radius=0)
        self.page_host.grid(row=1, column=0, sticky="nsew")
        self.page_host.grid_columnconfigure(0, weight=1)
        self.page_host.grid_rowconfigure(0, weight=1)
        self.content = ctk.CTkFrame(self.page_host, fg_color="transparent", corner_radius=0)
        self.content.grid(row=0, column=0, sticky="nsew", padx=48, pady=(26, 34))
        self.content.grid_columnconfigure(0, weight=1)
        self.content.grid_rowconfigure(1, weight=1)
        self._build_actions()

        self.body = ctk.CTkFrame(self.content, fg_color="transparent", corner_radius=0)
        self.body.grid(row=1, column=0, sticky="nsew")
        for i, weight in enumerate((27, 20)):
            self.body.grid_columnconfigure(i, weight=weight, uniform="column")
        for i, weight in enumerate((49, 51)):
            self.body.grid_rowconfigure(i, weight=weight, uniform="row")
        self._build_target_card(self._card(0, 0, "focus", "目标与输出"))
        self._build_content_card(self._card(1, 0, "layers", "生成内容"))
        self.status_label = StatusPanel(self.body, self.fonts, self.art)
        self.status_label.grid(row=0, column=1, sticky="nsew", padx=(9, 0), pady=(0, 9))
        self.status_bar = self.status_label
        self.activity_rows = []
        self._build_output_card(self._card(1, 1, "folder", "将写入"))

        self._build_log_page()
        self._build_issues_page()
        self._build_inventory_drawer()
        self.inventory_drawer.on_settled = self._publish_ui_probe
        self._build_settings_page()
        self.toast = Toast(self.root, self.fonts)
        self._set_nav_active("工作台")
        self.content.bind("<Configure>", self._fit_text, add="+")
        if not self._resize_bound:
            self.root.bind("<Configure>", self._resize_workbench, add="+")
            self._resize_bound = True
        self._gutter = None

    def _resize_workbench(self, event):
        if event.widget is not self.root:
            return
        width = round(event.width / self.content._get_widget_scaling())
        gutter = max(24, (width - 1200) // 2, min(56, (width - 820) // 6))
        compact = event.height / self.content._get_widget_scaling() < 735
        if (gutter, compact) != getattr(self, "_gutter", None):
            self._gutter = (gutter, compact)
            self.content.grid(padx=gutter, pady=(14, 18) if compact else (26, 34))
            self.header.grid(padx=gutter)
        self._set_header_compact(width)
        if self._automation_mode:
            if getattr(self, "_probe_job", None):
                self.root.after_cancel(self._probe_job)
            self._probe_job = self.root.after(120, self._publish_ui_probe)

    def _set_header_compact(self, width: int):
        """Drop the non-essential status block before the page tabs crowd."""
        compact = width < 960
        if compact == getattr(self, "_header_compact", None):
            return
        self._header_compact = compact
        if compact:
            self.header_dot.grid_remove()
            self.header_status_label.grid_remove()
            self.header_separator.grid_remove()
            self.brand_label.grid_configure(padx=(0, 16))
            for button, line in self._header_nav_widgets:
                button.grid_configure(padx=(0, 10))
                line.grid_configure(padx=(0, 10))
        else:
            self.header_dot.grid()
            self.header_status_label.grid()
            self.header_separator.grid()
            self.brand_label.grid_configure(padx=(0, 40))
            for button, line in self._header_nav_widgets:
                button.grid_configure(padx=(0, 18))
                line.grid_configure(padx=(0, 18))

    def _install_compat_aliases(self):
        """Map the legacy ttk foreground option to CTk."""
        def adapt(widget):
            def config(**kwargs):
                if "foreground" in kwargs:
                    kwargs["text_color"] = kwargs.pop("foreground")
                return widget.configure(**kwargs)
            return config
        for widget in (self.status_label, self.start_button, self.stop_button):
            widget.config = adapt(widget)

    def _label(self, master, text, size=13, weight="normal", mono=False, cjk=True,
               color=None, anchor="w", height=20):
        return ctk.CTkLabel(
            master, text=text, anchor=anchor, height=height,
            font=self.fonts.font(size, weight, mono=mono, cjk=cjk),
            text_color=color or Palette.MUTED,
        )

    def _button(self, parent, text, command, icon=None, kind="ghost", width=84, height=36,
                size=14, weight="normal"):
        style = flat_button_kwargs(kind)
        if kind == "signal":
            style.update(fg_color=Palette.ACTION, hover_color=Palette.ACTION_HOVER,
                         text_color="white", border_width=0)
        button = ctk.CTkButton(parent, text=text, command=command, width=width, height=height,
                               image=self.art(icon) if icon else None,
                               font=self.fonts.font(size, weight, cjk=True), **style)
        return attach_focus_ring(button)

    def _build_header(self):
        bar = ctk.CTkFrame(self.root, fg_color=Palette.SURFACE, corner_radius=0)
        bar.grid(row=0, column=0, sticky="ew")
        bar.grid_columnconfigure(0, weight=1)
        self.header = row = ctk.CTkFrame(bar, fg_color="transparent", corner_radius=0)
        row.grid(row=0, column=0, sticky="ew", padx=48)
        row.grid_rowconfigure(0, minsize=round(62 * row._get_widget_scaling()))
        hairline(bar).grid(row=1, column=0, sticky="ew")
        brand = ctk.CTkLabel(row, text="Pulses Loom", image=self.art("logo"), compound="left",
                             padx=9, font=self.fonts.font(22, "bold"), text_color=Palette.INK)
        brand.grid(row=0, column=0, sticky="w", padx=(0, 40))
        self.brand_label = brand
        self._header_nav_widgets = []
        self.nav_buttons = {}
        self.nav_lines = {}
        column = 1
        for key, title, icon, action in (
            ("工作台", "工作台", "grid", self.show_workbench),
            ("草稿箱", "草稿箱", "drafts", self._open_drafts),
            ("日志", "运行日志", "history", self.open_console),
            ("问题", "问题", "issues", self.open_issues),
        ):
            btn = self._button(row, title, action, icon, width=100 if key == "日志" else 86, size=15)
            btn.grid(row=0, column=column, padx=(0, 18))
            line = ctk.CTkFrame(row, height=3, width=1, corner_radius=1, fg_color=Palette.SURFACE)
            line.grid(row=1, column=column, sticky="ew", padx=(0, 18))
            self.nav_lines[key] = line
            self._header_nav_widgets.append((btn, line))
            if key == "草稿箱":
                self.drafts_button = btn
            else:
                self.nav_buttons[key] = btn
            column += 1
        # One flexible spacer keeps the utility cluster on the right while the
        # four page tabs stay with the brand on the left.
        row.grid_columnconfigure(column, weight=1)
        column += 1
        self.header_dot = self._label(row, "●", 13, color=Palette.SUCCESS)
        self.header_dot.grid(row=0, column=column, padx=(0, 6))
        self.header_status_label = self._label(row, "本地模式", color=Palette.INK_SOFT)
        self.header_status_label.grid(row=0, column=column + 1)
        self.header_separator = ctk.CTkFrame(row, width=1, height=20, fg_color=Palette.HAIRLINE)
        self.header_separator.grid(row=0, column=column + 2, padx=16)
        self.theme_button = self._button(row, "", self._toggle_theme,
                                         "sun" if self.theme_name == "midnight" else "moon", width=38)
        self.theme_button.grid(row=0, column=column + 3)
        for offset, (label, icon, action) in enumerate((
            ("帮助", "help", self.show_guide),
            ("设置", "gear", self.show_settings),
        ), 4):
            btn = self._button(row, "", action, icon, width=38)
            btn.grid(row=0, column=column + offset, padx=(4, 0))
            self.nav_buttons[label] = btn
        self._header_compact = None

    def _toggle_theme(self):
        if not self.is_processing:
            self._on_theme_mode_change("白昼" if self.theme_name == "midnight" else "夜间")

    def _open_drafts(self):
        if not self.is_processing:
            self.show_workbench()
            open_drafts_dialog(self)

    def _build_actions(self):
        row = ctk.CTkFrame(self.content, fg_color="transparent", corner_radius=0)
        row.grid(row=0, column=0, sticky="ew", pady=(0, 20))
        row.grid_columnconfigure(0, weight=1)
        ctk.CTkLabel(
            row, text="TaCZ 战利品生成器", anchor="w", height=42,
            font=self.fonts.font(FS_HERO, "normal", display=True), text_color=Palette.INK,
        ).grid(row=0, column=0, sticky="w", padx=(32, 0))
        self.save_draft_button = self._button(row, "保存草稿", lambda: save_draft_dialog(self),
                                               "save", "secondary", 124, 44, weight="bold")
        self.save_draft_button.grid(row=0, column=1, padx=(0, 12))
        self.open_output_button = self._button(row, "打开输出目录", self.open_output_directory,
                                                "arrow", "secondary", 148, 44)
        self.open_output_button.grid(row=0, column=2, padx=(0, 12))
        self.open_output_button.grid_remove()
        self.start_button = self._button(row, "开始生成", self.start_processing,
                                         "play", "signal", 132, 44, weight="bold")
        self.start_button.grid(row=0, column=3)
        self.stop_button = self._button(row, "停止任务", self.stop_processing,
                                        kind="danger", width=132, height=44, weight="bold")
        self.stop_button.grid(row=0, column=3)
        self.stop_button.grid_remove()

    def _card(self, row, col, icon, title, rowspan: int = 1):
        """One card language for both pages: borderless TechCard + soft shadow."""
        card = TechCard(self.body, self.fonts, padding=18)
        card.grid(row=row, column=col, rowspan=rowspan, sticky="nsew",
                  padx=(0, 9) if col else (0, 9), pady=(0, 9))
        card.grid_columnconfigure(0, weight=1)
        head = ctk.CTkFrame(card.inner, corner_radius=0, fg_color="transparent", height=30)
        head.grid(row=0, column=0, sticky="ew", pady=(0, 10))
        head.grid_columnconfigure(1, weight=1)
        ctk.CTkLabel(head, text=title, image=self.art(icon), compound="left", padx=8, height=30,
                     text_color=Palette.INK, font=self.fonts.font(FS_ROW, "bold", cjk=True)).grid(
                         row=0, column=0, sticky="w")
        inner = ctk.CTkFrame(card.inner, corner_radius=0, fg_color="transparent", height=1)
        inner.grid(row=1, column=0, sticky="nsew")
        card.inner.grid_rowconfigure(1, weight=1)
        inner.grid_columnconfigure(0, weight=1)
        return head, inner

    def _build_target_card(self, panel):
        head, inner = panel
        self.inventory_button = self._button(head, "枪包清单", self.open_inventory, width=94, size=13, height=32)
        self.inventory_button.grid(row=0, column=2)
        for r in (0, 1, 3):
            inner.grid_rowconfigure(r, weight=1)
        self.workspace_button = self._button(inner, "选择整合包目录", self.choose_workspace,
                                              "folder", "secondary", 100, 42)
        self.workspace_button.configure(anchor="w", border_spacing=8)
        self.workspace_button.grid(row=0, column=0, sticky="ew")
        self.browse_button = self._button(inner, "浏览", self.choose_workspace, width=56, height=32, size=13)
        self.browse_button.grid(row=0, column=0, sticky="e", padx=(0, 6))

        pair = ctk.CTkFrame(inner, fg_color="transparent", corner_radius=0)
        pair.grid(row=1, column=0, sticky="ew", pady=(2, 4))
        fields = (("存档", self.current_save, self.on_save_selected),
                  ("数据包", self.current_datapack, self.on_datapack_selected))
        combos = []
        for col, (label, variable, command) in enumerate(fields):
            pair.grid_columnconfigure(col, weight=1, uniform="target")
            gap = (0, 9) if not col else (9, 0)
            self._label(pair, label, 14, "bold", color=Palette.INK_SOFT).grid(
                row=0, column=col, sticky="w", padx=gap, pady=(0, 6))
            combo = self._combo(pair, variable, [], command, filled=True)
            combo.grid(row=1, column=col, sticky="ew", padx=gap)
            combos.append(combo)
        self.save_combo, self.datapack_combo = combos

        self.create_frame = ctk.CTkFrame(inner, fg_color="transparent", corner_radius=0)
        self.create_frame.grid(row=2, column=0, sticky="ew", pady=(0, 5))
        self.create_frame.grid_columnconfigure(1, weight=1)
        self._label(self.create_frame, "新数据包名称").grid(row=0, column=0, padx=(0, 8))
        self.datapack_name_entry = focusable_input(ctk.CTkEntry(
            self.create_frame, textvariable=self.custom_datapack_name, height=34,
            font=self.fonts.font(13), fg_color=Palette.SURFACE_ALT, border_width=1,
            border_color=Palette.HAIRLINE_STRONG, text_color=Palette.INK))
        self.datapack_name_entry.grid(row=0, column=1, sticky="ew", padx=(0, 8))
        self.create_button = self._button(self.create_frame, "创建", self.create_new_datapack,
                                          kind="secondary", width=72, height=34)
        self.create_button.grid(row=0, column=2)
        self.create_frame.grid_remove()
        preset = ctk.CTkFrame(inner, fg_color="transparent", corner_radius=0)
        preset.grid(row=3, column=0, sticky="sew")
        preset.grid_columnconfigure(1, weight=1)
        hairline(preset).grid(row=0, column=0, columnspan=3, sticky="ew", pady=(0, 6))
        self._label(preset, "NRG 适配", 14, "bold", color=Palette.INK).grid(row=1, column=0, sticky="w")
        self._button(preset, "", self._explain_nrg, "help", width=30, height=28).grid(
            row=1, column=1, sticky="w", padx=(3, 8))
        self.nrg_hint = self._label(preset, "自动选择 Summit 存档", 13, color=Palette.MUTED)
        self.nrg_hint.grid(row=1, column=1, sticky="e", padx=(36, 12))
        self.nrg_checkbox = Toggle(preset, self.nrg_var, self.on_nrg_toggled)
        self.nrg_checkbox.grid(row=1, column=2)

    def _explain_nrg(self):
        self.notify("NRG 自动选择 Summit / nrg_maincontrol", "INFO", 3600)

    def _build_content_card(self, panel):
        head, grid = panel
        self.select_all_button = self._button(head, "取消全选", self._toggle_all, width=72, size=13, height=32)
        self.select_all_button.grid(row=0, column=2)
        self.option_switches = []
        for i, (icon, title, variable) in enumerate(self.options):
            grid.grid_rowconfigure(i, weight=1, uniform="option")
            row = ctk.CTkFrame(grid, fg_color="transparent", corner_radius=0, height=1)
            row.grid(row=i, column=0, sticky="nsew")
            row.grid_columnconfigure(0, weight=1)
            row.grid_rowconfigure(1, weight=1)
            if i:
                hairline(row).grid(row=0, column=0, columnspan=2, sticky="ew")
            switch = Toggle(row, variable, self._choices_changed)
            switch.grid(row=1, column=1)
            self.option_switches.append(switch)
            name = ctk.CTkLabel(row, text=title, image=self.art(icon), compound="left",
                                anchor="w", padx=10, text_color=Palette.INK, cursor="hand2",
                                font=self.fonts.font(14, "bold", cjk=True))
            name.grid(row=1, column=0, sticky="ew")
            name.bind("<Button-1>", lambda event, s=switch: s.toggle() if not self.is_processing else None)

    def _toggle_all(self):
        selected = not all(v.get() for _, _, v in self.options)
        for _, _, var in self.options:
            var.set(selected)
        self._choices_changed()

    def _choices_changed(self):
        self._refresh_output_card()
        self.sync_workbench()
        if self.remember_choices.get():
            self._save_settings()

    def _build_output_card(self, panel):
        """What this run will produce: the four files, and whether they are on."""
        head, grid = panel
        self.output_card_rows = []
        files = (
            ("guns", "tacz_gun.json", "枪械主表"),
            ("types", "类型附表", "rifle / dmr / smg"),
            ("attachments", "配件副表", "按配件类型分表"),
            ("melee", "melee.json", "近战与投掷物"),
        )
        for index, (key, name, hint) in enumerate(files):
            grid.grid_rowconfigure(index, weight=1, uniform="output")
            row = ctk.CTkFrame(grid, fg_color="transparent", corner_radius=0, height=1)
            row.grid(row=index, column=0, sticky="nsew")
            row.grid_columnconfigure(1, weight=1)
            row.grid_rowconfigure(1, weight=1)
            if index:
                hairline(row).grid(row=0, column=0, columnspan=3, sticky="ew")
            mark = self._label(row, "✓", 15, cjk=False)
            mark.grid(row=1, column=0, sticky="w", padx=(0, 10))
            text = self._label(row, name, 14, "bold", mono=True, cjk=False)
            text.grid(row=1, column=1, sticky="w")
            note = self._label(row, hint, 13, color=Palette.MUTED)
            note.grid(row=1, column=2, sticky="e", padx=(8, 0))
            self.output_card_rows.append((key, mark, text, note))
        self._refresh_output_card()

    def _refresh_output_card(self):
        rows = getattr(self, "output_card_rows", None)
        if not rows:
            return
        enabled = {key: bool(variable.get()) for key, _, variable in self.options}
        for key, mark, text, note in rows:
            on = enabled.get(key, False)
            colour = Palette.INK if on else Palette.MUTED_LIGHT
            mark.configure(text="✓" if on else "·", text_color=Palette.SUCCESS if on else Palette.MUTED_LIGHT)
            text.configure(text_color=colour)
            note.configure(text_color=Palette.MUTED if on else Palette.MUTED_LIGHT)

    # ---------------------------------------------------------------- pages
    def _page_header(self, page, title: str, caption: str):
        """Shared editorial header: Kai display title, quiet caption, actions."""
        header = ctk.CTkFrame(page, fg_color="transparent", corner_radius=0)
        header.grid(row=0, column=0, sticky="ew", padx=48, pady=(28, 18))
        header.grid_columnconfigure(0, weight=1)
        title_row = ctk.CTkFrame(header, fg_color="transparent", corner_radius=0)
        title_row.grid(row=0, column=0, sticky="w")
        ctk.CTkLabel(
            title_row, text=title, anchor="w", height=44,
            font=self.fonts.font(FS_HERO, "normal", display=True),
            text_color=Palette.INK,
        ).grid(row=0, column=0, sticky="w")
        ctk.CTkLabel(
            header, text=caption, anchor="w", justify="left",
            font=self.fonts.font(FS_BODY, cjk=True), text_color=Palette.MUTED,
        ).grid(row=1, column=0, sticky="w", pady=(2, 0))
        actions = ctk.CTkFrame(header, fg_color="transparent", corner_radius=0)
        actions.grid(row=0, column=1, rowspan=2, sticky="ne", pady=(4, 0))
        return title_row, actions

    def _build_log_page(self):
        page = ctk.CTkFrame(self.page_host, fg_color=Palette.PAGE, corner_radius=0)
        self.log_page = page
        page.grid_columnconfigure(0, weight=1)
        page.grid_rowconfigure(1, weight=1)
        _title_row, actions = self._page_header(
            page, "运行日志",
            "每次运行都从磁盘重新读取枪包；这里按时间记录完整的处理过程。",
        )
        self.log_export_button = self._button(
            actions, "导出", self._export_log, "save", "secondary",
            width=86, height=34, size=13,
        )
        self.log_export_button.grid(row=0, column=0, padx=(0, 6))
        self.log_clear_button = self._button(
            actions, "清空", self.clear_log, kind="ghost", width=72, height=34, size=13,
        )
        self.log_clear_button.grid(row=0, column=1)

        card = TechCard(page, self.fonts, padding=0, elevation=0.9, inset=12)
        card.grid(row=1, column=0, sticky="nsew", padx=48, pady=(0, 30))
        card.inner.grid_columnconfigure(0, weight=1)
        card.inner.grid_rowconfigure(1, weight=1)

        meta = ctk.CTkFrame(card.inner, fg_color="transparent", corner_radius=0)
        meta.grid(row=0, column=0, sticky="ew", padx=20, pady=(14, 8))
        meta.grid_columnconfigure(0, weight=1)
        left = ctk.CTkFrame(meta, fg_color="transparent", corner_radius=0)
        left.grid(row=0, column=0, sticky="w")
        self.log_status_dot = ctk.CTkFrame(
            left, width=8, height=8, corner_radius=4, fg_color=Palette.MUTED_LIGHT,
        )
        self.log_status_dot.grid(row=0, column=0, padx=(0, 8))
        self.log_status_label = ctk.CTkLabel(
            left, text="准备就绪", anchor="w", height=22,
            font=self.fonts.font(FS_MICRO, "bold", cjk=True), text_color=Palette.INK_SOFT,
        )
        self.log_status_label.grid(row=0, column=1, sticky="w")
        self.log_count_label = ctk.CTkLabel(
            left, text="0 条记录", anchor="w", height=22,
            font=self.fonts.font(FS_MICRO, cjk=True), text_color=Palette.MUTED,
        )
        self.log_count_label.grid(row=0, column=2, sticky="w", padx=(14, 0))

        follow = ctk.CTkFrame(meta, fg_color="transparent", corner_radius=0)
        follow.grid(row=0, column=1, sticky="e")
        ctk.CTkLabel(
            follow, text="跟随最新", anchor="e", height=22,
            font=self.fonts.font(FS_MICRO, cjk=True), text_color=Palette.MUTED,
        ).grid(row=0, column=0, padx=(0, 8))
        self.log_follow_toggle = Toggle(follow, self.log_follow_var, self._toggle_log_follow)
        self.log_follow_toggle.grid(row=0, column=1)

        self.log_view = LogView(card.inner, self.fonts, self.log_follow_var)
        self.log_view.grid(row=1, column=0, sticky="nsew", padx=18, pady=(0, 18))
        # The raw Tk text remains available to tests and copy helpers.
        self.log_text = self.log_view.text_widget
        self._refresh_log_meta()
        self._refresh_log_state()

    def _build_issues_page(self):
        page = ctk.CTkFrame(self.page_host, fg_color=Palette.PAGE, corner_radius=0)
        self.issues_page = page
        page.grid_columnconfigure(0, weight=1)
        page.grid_rowconfigure(1, weight=1)
        title_row, actions = self._page_header(
            page, "问题",
            "按类别核对本次生成；每一行保持单行，长枪械 ID 可横向滚动。",
        )
        self.issue_summary = ctk.CTkLabel(
            title_row, text="暂无问题", anchor="w", height=24,
            font=self.fonts.font(FS_MICRO, "bold", cjk=True), text_color=Palette.MUTED,
            fg_color=Palette.SURFACE_ALT, corner_radius=RADIUS_PILL, padx=12,
        )
        self.issue_summary.grid(row=0, column=1, sticky="w", padx=(16, 0), pady=(12, 0))
        self.issues_export_button = self._button(
            actions, "导出", self._export_issues, "save", "secondary",
            width=86, height=34, size=13,
        )
        self.issues_export_button.grid(row=0, column=0, padx=(0, 6))
        self.issues_clear_button = self._button(
            actions, "清空", self._clear_issues_clicked, kind="ghost",
            width=72, height=34, size=13,
        )
        self.issues_clear_button.grid(row=0, column=1)

        self.issue_board = IssueBoard(page, self.fonts)
        self.issue_board.grid(row=1, column=0, sticky="nsew", padx=48, pady=(0, 30))
        self.issue_board.render(self.issue_book)
        self._refresh_issue_count()

    def _export_log(self):
        content = self.log_view.text()
        if not content.strip():
            self.notify("还没有可导出的日志", "WARNING")
            return
        filename = filedialog.asksaveasfilename(
            parent=self.root, title="导出日志", defaultextension=".log",
            initialfile="pulses-loom.log",
            filetypes=[("日志文件", "*.log"), ("文本文件", "*.txt")],
        )
        if filename:
            try:
                Path(filename).write_text(content, encoding="utf-8")
                self.notify("日志已导出", "SUCCESS")
            except OSError as exc:
                self.notify(str(exc), "ERROR")

    def _export_issues(self):
        content = self.issue_book.as_text()
        if not content.strip():
            self.notify("还没有可导出的问题", "WARNING")
            return
        filename = filedialog.asksaveasfilename(
            parent=self.root, title="导出问题", defaultextension=".log",
            initialfile="pulses-loom-issues.log",
            filetypes=[("日志文件", "*.log"), ("文本文件", "*.txt")],
        )
        if filename:
            try:
                Path(filename).write_text(content, encoding="utf-8")
                self.notify("问题清单已导出", "SUCCESS")
            except OSError as exc:
                self.notify(str(exc), "ERROR")

    def _toggle_log_follow(self):
        if self.log_follow_var.get() and hasattr(self, "log_view"):
            self.log_view.see_end()

    def _refresh_log_meta(self):
        count = len(getattr(self, "_log_entries", ()))
        if hasattr(self, "log_count_label"):
            self.log_count_label.configure(text=f"{count} 条记录")
        for name in ("log_export_button", "log_clear_button"):
            button = getattr(self, name, None)
            if button is not None:
                try:
                    button.configure(state="normal" if count else "disabled")
                except Exception:
                    pass

    def _refresh_log_state(self):
        if not hasattr(self, "log_status_label"):
            return
        try:
            if self.is_processing:
                colour, text = Palette.ACTION, "正在运行"
            elif getattr(self, "_completed", False):
                colour, text = Palette.SUCCESS, "生成完成"
            else:
                colour, text = Palette.MUTED_LIGHT, "准备就绪"
            self.log_status_dot.configure(fg_color=colour)
            self.log_status_label.configure(text=text)
        except Exception:
            pass

    def _build_inventory_drawer(self):
        self.inventory_drawer = SlideDrawer(self.root, self.fonts, width=520, title="枪包清单")
        body = self.inventory_drawer.body
        body.grid_rowconfigure(1, weight=0)
        body.grid_columnconfigure(0, weight=1)
        body.grid_rowconfigure(2, weight=1)

        head = ctk.CTkFrame(body, fg_color="transparent", corner_radius=0)
        head.grid(row=0, column=0, sticky="ew", padx=18, pady=(18, 6))
        head.grid_columnconfigure(0, weight=1)
        self.inventory_summary = self._label(
            head, "尚未读取工作区", 13, mono=False, cjk=True, color=Palette.MUTED,
        )
        self.inventory_summary.grid(row=0, column=0, sticky="w", pady=(1, 0))

        toolbar = ctk.CTkFrame(body, fg_color="transparent", corner_radius=0)
        toolbar.grid(row=1, column=0, sticky="ew", padx=18, pady=(10, 0))
        toolbar.grid_columnconfigure(0, weight=1)
        self.inventory_scan_button = ctk.CTkButton(
            toolbar, text="扫描预检", width=104, height=34,
            font=self.fonts.font(13, "bold", cjk=True), command=self.scan_inventory,
            **flat_button_kwargs("primary"),
        )
        self.inventory_scan_button.grid(row=0, column=0, sticky="w")
        ctk.CTkButton(
            toolbar, text="刷新列表", width=92, height=34,
            font=self.fonts.font(13, cjk=True), command=self._refresh_inventory,
            **flat_button_kwargs("secondary"),
        ).grid(row=0, column=1, sticky="e", padx=(6, 0))

        self.inventory_text = ctk.CTkTextbox(
            body, fg_color=Palette.CONSOLE, border_width=1,
            border_color=Palette.HAIRLINE, corner_radius=RADIUS_SM,
            font=self.fonts.font(13, mono=True), text_color=Palette.CONSOLE_TEXT,
            scrollbar_button_color=Palette.CONSOLE_LINE,
            scrollbar_button_hover_color=Palette.CONSOLE_LINE,
            wrap="word",
        )
        self.inventory_text.grid(row=2, column=0, sticky="nsew", padx=18, pady=(10, 8))
        self.inventory_text.configure(state="disabled")

        footer = ctk.CTkFrame(body, fg_color="transparent", corner_radius=0)
        footer.grid(row=3, column=0, sticky="ew", padx=18, pady=(0, 16))
        footer.grid_columnconfigure(0, weight=1)
        ctk.CTkLabel(
            footer, text="只读预检 · 不写入任何文件", anchor="w", height=18,
            font=self.fonts.font(12, cjk=True), text_color=Palette.MUTED,
        ).grid(row=0, column=0, sticky="w")
        ctk.CTkButton(
            footer, text="关闭", width=90, height=34,
            font=self.fonts.font(13, "bold", cjk=True),
            command=self.inventory_drawer.close, **flat_button_kwargs("secondary"),
        ).grid(row=0, column=1, sticky="e")

    def _refresh_inventory(self):
        try:
            packs = self.backend.list_packs()
            self.inventory_text.configure(state="normal")
            self.inventory_text.delete("1.0", "end")
            if not packs:
                self.inventory_text.insert("end", "没有找到枪包。\n请检查工作区的 tacz/ 目录。\n")
            else:
                for index, path in enumerate(packs, 1):
                    name = os.path.basename(path)
                    kind = "ZIP" if path.lower().endswith(".zip") else (
                        "DEFAULT" if name == "tacz_default_gun" else "FOLDER"
                    )
                    self.inventory_text.insert("end", f"{index:02d}  [{kind:7s}]  {name}\n")
                self.inventory_text.insert("end", f"\n共 {len(packs)} 个枪包。\n")
            self.inventory_text.configure(state="disabled")
            self.inventory_summary.configure(text=f"{len(packs)} 个枪包 · 只读预检")
        except Exception as exc:
            self.inventory_summary.configure(text=f"读取失败：{exc}")

    def scan_inventory(self):
        if self.is_processing:
            self.notify("生成任务进行中，请完成后再预检", "WARNING")
            return
        threads = int(self.thread_count_var.get())
        tactical = self.lrtactical_var.get()
        self.inventory_scan_button.configure(state="disabled", text="扫描中…")
        self.inventory_summary.configure(text="正在扫描枪包，不写入文件…")

        def work():
            try:
                summary = self.backend.scan(
                    threads=threads, lrtactical=tactical,
                )
                self._ui(lambda: self._show_inventory_scan(summary))
            except Exception as exc:
                self._ui(lambda msg=str(exc): self._inventory_scan_failed(msg))

        threading.Thread(target=work, daemon=True).start()

    def _show_inventory_scan(self, summary):
        self.inventory_scan_button.configure(state="normal", text="扫描预检")
        self.inventory_summary.configure(
            text=f"{summary.packages} 包 · {summary.guns} 枪 · {summary.attachments} 配件 · {summary.melee} 近战"
        )
        self._append_text(
            self.inventory_text,
            f"\n扫描完成：{summary.guns} 枪 / {summary.attachments} 配件 / {summary.melee} 近战"
            f"；错误 {summary.errors}，未分类 {summary.untyped}。",
        )
        self.notify("预检完成，未写入文件", "SUCCESS")

    def _inventory_scan_failed(self, message):
        self.inventory_scan_button.configure(state="normal", text="扫描预检")
        self.inventory_summary.configure(text="扫描失败")
        self.notify(message, "ERROR")

    # --------------------------------------------------------- issue console
    def _refresh_issue_count(self):
        total = self.issue_book.total
        categories = self.issue_book.category_count
        if hasattr(self, "issue_summary"):
            try:
                self.issue_summary.configure(
                    text="暂无问题" if not total else f"{total} 条 · {categories} 类",
                    text_color=Palette.MUTED if not total else Palette.INK_SOFT,
                )
            except Exception:
                pass
        for name in ("issues_export_button", "issues_clear_button"):
            button = getattr(self, name, None)
            if button is not None:
                try:
                    button.configure(state="normal" if total else "disabled")
                except Exception:
                    pass

    def _schedule_issue_render(self):
        if self._issue_render_pending:
            return
        self._issue_render_pending = True

        def draw():
            self._issue_render_pending = False
            try:
                self._render_issues()
            except Exception:
                pass

        try:
            self.root.after(60, draw)
        except Exception:
            draw()

    def _render_issues(self):
        """Rebuild the per-category issue cards."""
        if not hasattr(self, "issue_board"):
            return
        try:
            self.issue_board.render(self.issue_book)
        except Exception:
            pass

    def _combo(self, master, variable, values, command, filled: bool = False):
        surface = Palette.SURFACE_ALT if filled else Palette.SURFACE
        return focusable_input(ctk.CTkComboBox(
            master, variable=variable, values=values, command=command,
            height=40 if filled else 34, width=120,
            font=self.fonts.font(FS_ROW if filled else 14, cjk=True),
            fg_color=surface, border_color=Palette.HAIRLINE_STRONG, border_width=0,
            corner_radius=9 if filled else 6,
            button_color=surface, button_hover_color=Palette.SURFACE_SUNKEN,
            dropdown_fg_color=Palette.SURFACE, dropdown_hover_color=Palette.SURFACE_SUNKEN,
            dropdown_text_color=Palette.INK, text_color=Palette.INK,
            dropdown_font=self.fonts.font(14, cjk=True),
            state="readonly",
        ))

    def _bind_shortcuts(self):
        self.root.bind("<Control-Return>", lambda _e: self.start_processing())
        self.root.bind("<Control-l>", lambda _e: self.open_console())
        self.root.bind("<Control-L>", lambda _e: self.open_console())
        self.root.bind("<Control-i>", lambda _e: self.open_issues())
        self.root.bind("<Control-I>", lambda _e: self.open_issues())
        self.root.bind("<Control-grave>", lambda _e: self.open_console())
        self.root.bind("<Control-s>", lambda _e: self.save_draft_button.invoke())
        self.root.bind("<Escape>", lambda _e: self.show_workbench())

    def _center_window(self):
        self.root.update_idletasks()
        scale = self.root._get_window_scaling()
        sw, sh = self.root.winfo_screenwidth(), self.root.winfo_screenheight()
        width = 1000 if self._automation_mode else min(1200, max(930, int(sw / scale) - 60))
        height = 720 if self._automation_mode else min(790, max(680, int(sh / scale) - 84))
        x, y = max(0, int((sw-width*scale)/2)), max(0, int((sh-height*scale)/2)-18)
        self.root.geometry(f"{width}x{height}+{x}+{y}")

    # ------------------------------------------------------------- feedback
    def _fit_text(self, event=None):
        """Shorten only the visible strings. The console retains full paths and messages."""
        scale = self.content._get_widget_scaling()
        width = self.content.winfo_width() / scale
        if width < 200:
            width = 990
        limit = max(16, int((width * .57 - 186) / 14))
        path = self.workspace_root if os.path.isdir(self.source_dir) else ""
        if len(path) > limit:
            path = "…" + path[-limit:]
        # On the first-run CTA the button is the primary action (orange), so the
        # label must stay light; it only becomes muted once a path exists.
        primary_cta = getattr(self, "_cta_primary", False) and not path
        self.workspace_button.configure(
            text="先选择整合包目录" if primary_cta else (path or "选择整合包目录"),
            text_color=Palette.SURFACE if primary_cta else (
                Palette.INK if path else Palette.MUTED),
        )
        self._line_width = max(100, int(width * .425 - 201))
        self._draw_activity()

    def _write_activity(self, line, level="INFO"):
        match = re.match(r"^\[(\d\d:\d\d:\d\d)\]\s*(.*)", line)
        timestamp, body = match.groups() if match else (datetime.now().strftime("%H:%M:%S"), line)
        self._preview_lines.insert(0, (timestamp, body.strip(), level))
        del self._preview_lines[4:]
        # Many messages may arrive together from the worker. Redraw once per batch.
        if not self._activity_pending:
            self._activity_pending = True
            self.root.after_idle(self._draw_activity)

    def _draw_activity(self):
        self._activity_pending = False
        if not self.activity_rows or not self.activity_rows[0][0].winfo_exists():
            return
        # The first-run placeholder is written before a workspace is known;
        # once one is loaded the truthful line replaces it everywhere (the
        # console reads the same list).
        saves = getattr(self, "saves_list", None)
        if saves:
            for index, (when, message, level) in enumerate(self._preview_lines):
                if message.strip() == "等待选择整合包目录":
                    self._preview_lines[index] = (
                        when, f"已找到 {len(saves)} 个存档", "SUCCESS")
        styles = {"SUCCESS": ("✓", Palette.SUCCESS), "WARNING": ("◷", Palette.ACTIVE),
                  "ERROR": ("!", Palette.DANGER)}
        limit = getattr(self, "_line_width", 230)
        for i, (mark, text, stamp) in enumerate(self.activity_rows):
            when, message, level = self._preview_lines[i] if i < len(self._preview_lines) else ("", "", "")
            symbol, color = styles.get(level, ("•" if message else "", Palette.MUTED))
            mark.configure(text=symbol, text_color=color)
            if message.startswith("✓ "):
                message = message[2:]
            if self._activity_font.measure(message) > limit:
                left, right = 0, min(len(message), limit)
                while left < right:
                    mid = (left+right+1)//2
                    if self._activity_font.measure(message[:mid] + "…") <= limit:
                        left = mid
                    else:
                        right = mid - 1
                message = message[:left] + "…"
            text.configure(text=message)
            stamp.configure(text=when)

    def _append_text(self, widget, text: str, tags=()):
        try:
            widget.configure(state="normal")
            widget.insert("end", text + "\n", tags if tags else None)
            widget.see("end")
            widget.configure(state="disabled")
        except Exception:
            pass

    def _clear_text(self, widget):
        try:
            widget.configure(state="normal")
            widget.delete("1.0", "end")
            widget.configure(state="disabled")
        except Exception:
            pass

    def notify(self, message: str, kind: str = "INFO", duration: int = 2400):
        if not self._on_main_thread():
            self._ui(lambda: self.notify(message, kind, duration))
            return
        try:
            self.toast.show(message, kind, duration)
        except Exception:
            pass

    def _set_progress(self, done: int, total: int):
        self.total_processed = max(0, done)
        self.total_packages = max(0, total)
        self.status_label.progress(done, total)

    def _set_metrics(self, guns: int, attachments: int, melee: int):
        self.status_label.metrics(guns, attachments, melee)

    def _set_busy(self, busy):
        state = "disabled" if busy else "normal"
        for widget in (self.workspace_button, self.browse_button, self.nrg_checkbox,
                       self.create_button, self.datapack_name_entry, self.select_all_button,
                       self.theme_button, self.drafts_button, self.save_draft_button,
                       self.nav_buttons["设置"], *self.option_switches):
            widget.configure(state=state)
        for combo in (self.save_combo, self.datapack_combo):
            combo.configure(state="disabled" if busy or not self.saves_list else "readonly")
        if busy:
            self.start_button.grid_remove()
            self.open_output_button.grid_remove()
            self.stop_button.configure(state="normal", text="停止任务")
            self.stop_button.grid()
        else:
            self.stop_button.grid_remove()
            self.start_button.grid()
        self._refresh_log_state()

    def sync_workbench(self):
        """Reconcile controls after a selection, workspace change or draft restore."""
        if self.is_processing:
            return
        target = (self.workspace_root, self.current_save.get(), self.current_datapack.get())
        if target != self._active_target:
            self._active_target = target
            self._completed = False
            self._elapsed = "00:00"
            self.open_output_button.grid_remove()
            self.gun_loot_table_path = self.melee_loot_table_path = None
            self.type_loot_tables.clear()
            self.attachment_loot_tables.clear()
            self.all_gun_results.clear()
            self.all_attachment_items.clear()
            self.all_melee_items.clear()
            self._set_metrics(0, 0, 0)
            self._set_progress(0, 0)
            self.status_label.elapsed(self._elapsed)
            self.status_label.detail()
        active = sum(var.get() for _, _, var in self.options)
        # "Ready" means the run would actually produce something: tables chosen,
        # a workspace with saves, and a concrete datapack (not the create form).
        ready = bool(active) and os.path.isdir(self.source_dir) and bool(self.saves_list) \
            and not self.datapack_create_mode
        self.select_all_button.configure(text="取消全选" if active == len(self.options) else "全选")
        self.start_button.configure(
            state="normal" if ready else "disabled",
            fg_color=Palette.ACTION if ready else Palette.SURFACE_SUNKEN,
            text_color=Palette.ON_ACTION, text_color_disabled=Palette.INK_SOFT,
            text="再次生成" if self._completed else "开始生成",
        )
        if not self._completed:
            status = "准备就绪"
            if not active:
                status = "未选生成内容"
            elif not os.path.isdir(self.source_dir) or not self.saves_list:
                status = "还没找到 saves/ 目录"
            elif self.datapack_create_mode:
                status = "待创建数据包"
            self.status_label.configure(text=status)
        self._fit_text()

    # ----------------------------------------------------------- data lists
    def _apply_nrg_settings(self, show_warning=False):
        available = ("Summit" in self.backend.list_saves() and
                     "nrg_maincontrol" in self.backend.list_datapacks("Summit"))
        self.nrg_mode = available
        self.nrg_var.set(available)
        if available:
            self.current_save.set("Summit")
            self.current_datapack.set("nrg_maincontrol")
        elif show_warning:
            self.notify("未找到 Summit / nrg_maincontrol", "WARNING")
        try:
            self.nrg_hint.configure(
                text="Summit · nrg_maincontrol" if available else "需要 Summit 存档 + nrg_maincontrol",
            )
            self.nrg_checkbox.configure(state="normal" if available else "disabled")
        except Exception:
            pass

    def _note_workspace_ready(self):
        """Swap the first-run placeholder for a real result, once per workspace."""
        try:
            stale = "等待选择整合包目录"
            if any(text == stale for _, text, _ in self._preview_lines):
                self._preview_lines = [row for row in self._preview_lines if row[1] != stale]
            if not getattr(self, "_workspace_noted", False):
                self._workspace_noted = True
                self._write_activity(f"已找到 {len(self.saves_list)} 个存档", "SUCCESS")
            self._draw_activity()
        except Exception:
            pass

    def _enter_empty_state(self):
        """First run: make the one useful action impossible to miss."""
        self._cta_primary = True
        try:
            self.workspace_button.configure(
                text="先选择整合包目录", fg_color=Palette.ACTION,
                hover_color=Palette.ACTION_HOVER, text_color=Palette.SURFACE,
                border_width=0, image=None, compound="left",
            )
            self.browse_button.grid_remove()
            self.status_label.configure(text="还没找到 saves/ 目录")
            self.status_label.detail("旁边要有 saves/ 和 tacz/")
            self.start_button.configure(state="disabled", fg_color=Palette.SURFACE_SUNKEN,
                                        text_color=Palette.INK_SOFT,
                                        text_color_disabled=Palette.INK_SOFT)
        except Exception:
            pass

    def _leave_empty_state(self):
        self._cta_primary = False
        try:
            path = getattr(self, "workspace_root", "") or ""
            self.workspace_button.configure(
                text=path or "选择整合包目录",
                fg_color=Palette.SURFACE_ALT, hover_color=Palette.SURFACE_SUNKEN,
                text_color=Palette.INK_SOFT, border_width=0,
            )
            self.browse_button.grid()
            self.start_button.configure(
                text_color=Palette.SURFACE, text_color_disabled=Palette.MUTED,
            )
        except Exception:
            pass

    def load_saves_list(self):
        self.saves_list = self.backend.list_saves()
        self.save_combo.configure(values=self.saves_list, state="readonly" if self.saves_list else "disabled")
        self.datapack_combo.configure(state="readonly" if self.saves_list else "disabled")
        if not self.saves_list:
            self.nrg_var.set(False)
            self.nrg_mode = False
            self.datapacks_list = []
            self.datapack_create_mode = False
            self.create_frame.grid_remove()
            self.current_save.set("")
            self.datapack_combo.configure(values=[])
            self.current_datapack.set("")
            self.update_output_paths()
            self._enter_empty_state()
            return
        self._leave_empty_state()
        current = self.current_save.get()
        if current not in self.saves_list:
            current = self.saves_list[0]
        self.save_combo.set(current)
        self.load_datapacks_list(current)
        self._note_workspace_ready()

    def load_datapacks_list(self, save_name):
        self.datapacks_list = self.backend.list_datapacks(save_name)
        values = self.datapacks_list + [CREATE_DATAPACK_LABEL]
        self.datapack_combo.configure(values=values)
        current = self.current_datapack.get()
        if current and current in self.datapacks_list:
            self.datapack_combo.set(current)
            self.datapack_create_mode = False
            self.create_frame.grid_remove()
        elif self.datapacks_list:
            current = self.datapacks_list[0]
            self.current_datapack.set(current)
            self.datapack_combo.set(current)
            self.datapack_create_mode = False
            self.create_frame.grid_remove()
        else:
            self.current_datapack.set(CREATE_DATAPACK_LABEL)
            self.datapack_combo.set(CREATE_DATAPACK_LABEL)
            self.datapack_create_mode = True
            self.create_frame.grid()
        self.update_output_paths()

    def on_save_selected(self, value=None):
        if value:
            self.current_save.set(value)
        if self.nrg_mode:
            if not self._ask_yes_no("切换存档", "当前处于 NRG 适配模式。切换存档将关闭 NRG，是否继续？", "继续", "取消"):
                if "Summit" in self.saves_list:
                    self.save_combo.set("Summit")
                    self.current_save.set("Summit")
                    self.load_datapacks_list("Summit")
                return
            self.nrg_var.set(False)
            self.nrg_mode = False
        self.load_datapacks_list(self.current_save.get())
        self.update_output_paths()

    def on_datapack_selected(self, value=None):
        if value:
            self.current_datapack.set(value)
        if self.nrg_mode:
            if not self._ask_yes_no("切换数据包", "当前处于 NRG 适配模式。切换数据包将关闭 NRG，是否继续？", "继续", "取消"):
                if "nrg_maincontrol" in self.datapacks_list:
                    self.datapack_combo.set("nrg_maincontrol")
                    self.current_datapack.set("nrg_maincontrol")
                return
            self.nrg_var.set(False)
            self.nrg_mode = False
        if self.current_datapack.get() == CREATE_DATAPACK_LABEL:
            self.datapack_create_mode = True
            self.create_frame.grid()
            self.custom_datapack_name.set("ntlg_tacz_loottable")
            self.update_output_paths()
        else:
            self.datapack_create_mode = False
            self.create_frame.grid_remove()
            self.update_output_paths()

    def on_nrg_toggled(self):
        if self.nrg_var.get():
            self._apply_nrg_settings(show_warning=True)
            if self.nrg_mode:
                self.load_saves_list()
                self.notify("NRG 适配已开启", "SUCCESS")
        else:
            self.nrg_mode = False
            self.notify("NRG 适配已关闭", "INFO")

    def choose_workspace(self):
        if self.is_processing:
            return
        selected = filedialog.askdirectory(
            title="选择整合包目录（包含 saves / tacz）",
            initialdir=self.workspace_root,
        )
        if not selected:
            return
        try:
            workspace = self.backend.set_workspace(selected)
        except Exception as exc:
            self.notify(str(exc), "ERROR")
            return
        self.workspace_root = os.path.abspath(selected)
        self.source_dir = self.backend.source_dir
        self.blacklist_file_path = self.backend.blacklist_path
        self.blacklist_file_var.set(self.blacklist_file_path)
        self.current_save.set("")
        self.current_datapack.set("")
        self._apply_nrg_settings()
        self.load_saves_list()
        self.log(f"已切换工作区 · {os.path.basename(selected)}", "SUCCESS")
        if workspace.saves_exists:
            self.notify("工作区已切换", "SUCCESS")
        else:
            self.notify("已找到 tacz，但没有 saves 文件夹", "WARNING", 3200)

    def browse_blacklist_file(self):
        path = filedialog.askopenfilename(
            title="选择黑名单文件", filetypes=[("文本文件", "*.txt"), ("所有文件", "*.*")],
            initialdir=os.path.dirname(self.blacklist_file_path) or self.runtime_path,
        )
        if path:
            self.blacklist_file_path = path
            self.blacklist_file_var.set(path)
            self.notify("黑名单文件已更新", "SUCCESS")

    def reset_blacklist_file(self):
        self.blacklist_file_path = os.path.join(self.source_dir, "blacklist.txt")
        self.blacklist_file_var.set(self.blacklist_file_path)
        self.notify("黑名单已重置为默认路径", "INFO")

    def _validate_datapack_name(self, name: str) -> str | None:
        name = name.strip()
        if not name or len(name) > 64:
            return "名称长度需要在 1–64 个字符之间。"
        if name in {".", ".."} or any(ch in name for ch in ("/", "\\", "\x00", "<", ">", ":", '"', "|", "?", "*")):
            return "名称不能包含路径分隔符或系统保留字符。"
        return None

    def create_new_datapack(self):
        save_name = self.current_save.get()
        if self.is_processing or save_name not in self.saves_list:
            self.notify("请先选择有效存档", "ERROR")
            return
        name = self.custom_datapack_name.get().strip()
        error = self._validate_datapack_name(name)
        if error:
            self.notify(error, "ERROR")
            return
        try:
            result = self.backend.create_datapack(save_name, name)
            message = result.get("message", "数据包已创建")
            self.load_datapacks_list(save_name)
            self.current_datapack.set(name)
            self.datapack_combo.set(name)
            self.datapack_create_mode = False
            self.create_frame.grid_remove()
            self.update_output_paths()
            self.notify(f"数据包 {name} 已创建", "SUCCESS")
            self.log(message, "SUCCESS")
        except Exception as exc:
            self.notify("创建数据包失败", "ERROR")
            self.log(str(exc), "ERROR")

    def update_output_paths(self):
        save = self.current_save.get()
        datapack = self.current_datapack.get()
        if save in self.saves_list and datapack and datapack != CREATE_DATAPACK_LABEL:
            paths = self.backend.output_paths(save, datapack)
            self.gun_main_output_dir = paths["gun_main"]
            self.gun_type_output_dir = paths["gun_type"]
            self.attachment_output_dir = paths["attachment"]
            self.melee_output_dir = paths["melee"]
        else:
            self.gun_main_output_dir = self.gun_type_output_dir = ""
            self.attachment_output_dir = self.melee_output_dir = ""
        self.sync_workbench()

    # -------------------------------------------------------------- logging
    def log(self, message, level="INFO"):
        timestamp = datetime.now().strftime("%H:%M:%S")
        self.log_queue.put((f"[{timestamp}] {message}", level, None, message))

    def _on_main_thread(self):
        return threading.current_thread() is threading.main_thread()

    def _ui(self, action):
        if self._on_main_thread():
            try:
                action()
            except Exception:
                pass
        else:
            self.ui_queue.put(action)

    def add_error_entry(self, gun_id, error_types):
        """Queue one entry per problem category (shown grouped in 问题)."""
        if isinstance(error_types, str):
            error_types = [error_types]
        seen: set[tuple[str, str]] = set()
        for error_type in error_types or ():
            key = category_for(error_type)
            text = str(gun_id) if key != "other" else f"{gun_id}   {error_type}"
            marker = (key, text)
            if marker in seen:
                continue
            seen.add(marker)
            self.log_queue.put((text, "ISSUE", [key]))

    def add_melee_blacklist_entry(self, melee_ids):
        for melee_id in melee_ids:
            self.log_queue.put((str(melee_id), "ISSUE", ["melee_blacklist"]))

    def add_duplicate_entry(self, duplicate_info, supplement_packages):
        """Compatibility entry point: list copies without asking for a decision."""
        for namespace, groups_ in (duplicate_info or {}).items():
            for main_pkg, dup_pkgs in groups_:
                for copy in dup_pkgs:
                    self.log_queue.put((
                        f"{os.path.basename(copy)}  ←  {os.path.basename(main_pkg)}（{namespace}）",
                        "ISSUE", ["duplicate"],
                    ))
        for path in supplement_packages or ():
            self.log_queue.put((os.path.basename(path), "ISSUE", ["supplement"]))

    def start_log_updater(self):
        # Theme rebuilds recreate the widgets; keep exactly one poller alive so
        # log lines are not processed twice.
        self._log_poll_token = getattr(self, "_log_poll_token", 0) + 1
        token = self._log_poll_token

        def poll():
            if token != getattr(self, "_log_poll_token", 0):
                return
            try:
                for _ in range(80):
                    try:
                        action = self.ui_queue.get_nowait()
                    except queue.Empty:
                        break
                    try:
                        action()
                    except Exception:
                        pass
                for _ in range(180):
                    try:
                        item = self.log_queue.get_nowait()
                    except queue.Empty:
                        break
                    if len(item) >= 4:
                        message, level, tags, plain = item[:4]
                    else:
                        message, level, tags = item[:3]
                        plain = message
                    if level == "ISSUE":
                        self._add_issue_message(
                            (tags or ["other"])[0], message,
                        )
                    elif level in ("ERROR_ENTRY", "DUPLICATE", "SUPPLEMENT", "MELEE_BLACKLIST"):
                        # Older queue producers still emit colour tags.
                        tag = (tags or ["other"])[0]
                        self._add_issue_message(category_from_tag(tag), message)
                    else:
                        self._add_log_message(message, level)
            except Exception:
                pass
            finally:
                try:
                    self.root.after(80, poll)
                except Exception:
                    pass

        self.root.after(80, poll)

    def _add_log_message(self, message, level):
        level = str(level or "INFO")
        self._log_entries.append((str(message), level))
        if len(self._log_entries) > 20000:
            del self._log_entries[:len(self._log_entries) - 20000]
        if hasattr(self, "log_view"):
            self.log_view.append(message, level)
        compact = " ".join(str(message).split())
        body = re.sub(r"^\[\d{2}:\d{2}:\d{2}\]\s*", "", compact)
        if compact and not re.fullmatch(r"[-=_]{3,}", body):
            self._write_activity(compact, level)
        self._refresh_log_meta()

    def _add_issue_message(self, key, message):
        if not self.issue_book.add(key, message):
            return
        self._error_count = self.issue_book.total
        self._refresh_issue_count()
        self._write_activity(message, "ERROR")
        self._schedule_issue_render()

    def clear_error_entries(self):
        self.issue_book.clear()
        self._error_count = 0
        try:
            self._render_issues()
            self._refresh_issue_count()
        except Exception:
            pass

    def _clear_issues_clicked(self):
        if not self.issue_book.total:
            return
        self.clear_error_entries()
        self.notify("问题已清空", "INFO")

    def clear_log(self, notify=True):
        self._log_entries.clear()
        if hasattr(self, "log_view"):
            self.log_view.clear()
        self._preview_lines = []
        self._refresh_log_meta()
        if notify:
            self._write_activity("日志已清空")
            self.notify("日志已清空", "INFO")
        else:
            self._draw_activity()

    # -------------------------------------------------------------- pages
    def _page_width(self):
        try:
            return max(1, self.page_host.winfo_width())
        except Exception:
            return 1200

    def _publish_ui_probe(self):
        """Write widget rects/state for the Windows automation harness.

        Only active when ``PULSES_LOOM_UI_TEST=1``; production runs never write
        this file. It lets the test click real pixels and still assert the
        resulting UI state deterministically.
        """
        if os.environ.get("PULSES_LOOM_UI_TEST") != "1":
            return
        try:
            self.root.update_idletasks()
            # Publish fractions of the client area: Tk and the Win32 harness can
            # use different DPI units, but a ratio is unit-independent.
            root_x, root_y = self.root.winfo_rootx(), self.root.winfo_rooty()
            root_w = max(1, self.root.winfo_width())
            root_h = max(1, self.root.winfo_height())
            nav = {}
            for label, button in getattr(self, "nav_buttons", {}).items():
                cx = button.winfo_rootx() - root_x + button.winfo_width() // 2
                cy = button.winfo_rooty() - root_y + button.winfo_height() // 2
                nav[label] = [round(cx / root_w, 4), round(cy / root_h, 4)]
            buttons = {"inventory": self.inventory_button, "start": self.start_button}
            if self.inventory_drawer.is_open and not self.inventory_drawer.is_animating:
                buttons["close_inventory"] = self.inventory_drawer.close_button
            actions = {
                name: [round((button.winfo_rootx()-root_x+button.winfo_width()/2)/root_w, 4),
                       round((button.winfo_rooty()-root_y+button.winfo_height()/2)/root_h, 4)]
                for name, button in buttons.items() if button.winfo_ismapped()
            }
            payload = {
                "actions": actions,
                "nav": nav,
                "settings_open": bool(getattr(self, "_settings_open", False)),
                "page": getattr(self, "_page_name", None) or "workbench",
                "theme": self.theme_name,
                "status": self.status_label.cget("text") if hasattr(self, "status_label") else "",
                "processing": bool(getattr(self, "is_processing", False)),
                "window": [
                    self.root.winfo_rootx(),
                    self.root.winfo_rooty(),
                    self.root.winfo_width(),
                    self.root.winfo_height(),
                ],
            }
            path = os.path.join(self.runtime_path, "ui_probe.json")
            with open(path, "w", encoding="utf-8") as handle:
                json.dump(payload, handle, ensure_ascii=False)
        except Exception:
            pass

    def _set_nav_active(self, active: str):
        labels = {"settings": "设置"}
        active = labels.get(active, active)
        for key, indicator in self.nav_lines.items():
            indicator.configure(fg_color=Palette.ACTION if key == active else Palette.SURFACE)
            button = self.drafts_button if key == "草稿箱" else self.nav_buttons.get(key)
            if button is not None:
                button.configure(text_color=Palette.INK if key == active else Palette.MUTED)
        workbench = self.nav_buttons.get("工作台")
        if workbench is not None:
            workbench.configure(image=self.art("grid-active" if active == "工作台" else "grid"))

    def _page_frames(self):
        return {"settings": self.settings_page, "日志": self.log_page, "问题": self.issues_page}

    def _show_page(self, name: str):
        frames = self._page_frames()
        if name not in frames:
            return
        if name == "settings" and self.is_processing:
            self.notify("生成任务进行中，完成后再打开设置", "WARNING")
            return
        if self._page_name == name:
            return
        try:
            self.inventory_drawer.close()
        except Exception:
            pass
        if self._page_name in frames:
            old = frames[self._page_name]
            set_subtree_focusable(old, False)
            old.place_forget()
        target = frames[name]
        width = self._page_width()
        target.place(x=width, y=0, relwidth=1, relheight=1)
        set_subtree_focusable(target, True)
        target.lift()
        self._page_name = name
        self._settings_open = name == "settings"
        self._set_nav_active(name)
        self.root.update_idletasks()
        if name == "settings":
            self._layout_settings_cards(target.winfo_width())
        elif name == "问题":
            self._render_issues()
        elif name == "日志" and self.log_follow_var.get():
            self.log_view.see_end()
        self._animate_page(target, 0)
        self._publish_ui_probe()

    def show_settings(self):
        self._show_page("settings")

    def show_workbench(self):
        try:
            self.inventory_drawer.close()
        except Exception:
            pass
        self._set_nav_active("工作台")
        if self._page_name is None:
            return
        frame = self._page_frames()[self._page_name]
        self._page_name = None
        self._settings_open = False
        self._animate_page(frame, self._page_width(), close=True)
        self._publish_ui_probe()

    def _animate_page(self, page, target_x: int, close: bool = False):
        self._page_anim_token += 1
        token = self._page_anim_token
        try:
            start_x = page.winfo_x()
        except Exception:
            start_x = target_x
        steps = 16

        def tick(i=0):
            if token != self._page_anim_token:
                return
            t = min(1.0, i / steps)
            eased = 1 - (1 - t) ** 3
            x = int(start_x + (target_x - start_x) * eased)
            try:
                page.place_configure(x=x)
            except Exception:
                return
            if i < steps:
                self.root.after(14, lambda: tick(i + 1))
            elif close:
                set_subtree_focusable(page, False)
                page.place_forget()

        tick()

    def _build_settings_page(self):
        self.settings_page = ctk.CTkFrame(self.page_host, fg_color=Palette.PAGE, corner_radius=0)
        self.settings_page.grid_columnconfigure(0, weight=1)
        self.settings_page.grid_rowconfigure(1, weight=1)

        header = ctk.CTkFrame(self.settings_page, fg_color="transparent", corner_radius=0)
        self.settings_header = header
        header.grid(row=0, column=0, sticky="ew", padx=(68, 22), pady=(14, 8))
        header.grid_columnconfigure(0, weight=1)
        ctk.CTkLabel(
            header, text="设置", anchor="w", height=44,
            font=self.fonts.font(FS_HERO, "normal", display=True), text_color=Palette.INK,
        ).grid(row=0, column=0, sticky="w")
        ctk.CTkLabel(
            header, text="外观、生成默认值与工作区。常用开关仍留在工作台。",
            anchor="w", height=18, font=self.fonts.font(FS_BODY, cjk=True),
            text_color=Palette.MUTED,
        ).grid(row=1, column=0, sticky="w", pady=(2, 0))
        ctk.CTkButton(
            header, text="返回工作台", width=118, height=34,
            font=self.fonts.font(FS_BODY, cjk=True), command=self.show_workbench,
            **flat_button_kwargs("ghost"),
        ).grid(row=0, column=1, rowspan=2, sticky="e")

        scroll = ctk.CTkScrollableFrame(
            self.settings_page, fg_color=Palette.PAGE, corner_radius=0,
            scrollbar_button_color=Palette.HAIRLINE_STRONG,
            scrollbar_button_hover_color=Palette.MUTED,
        )
        scroll.grid(row=1, column=0, sticky="nsew", padx=(36, 22), pady=(0, 8))
        scroll.grid_columnconfigure(0, weight=3, minsize=520)
        scroll.grid_columnconfigure(1, weight=2, minsize=360)
        self.settings_scroll = scroll
        self._settings_cards = []

        # --- appearance -------------------------------------------------
        card = TechCard(scroll, self.fonts, padding=14)
        card.grid(row=0, column=0, sticky="ew", pady=(0, 14))
        self._settings_cards.append(card)
        inner = card.inner
        SectionHeader(inner, self.fonts, "外观", caption="白昼与夜间共用同一套布局").grid(
            row=0, column=0, sticky="ew", pady=(0, 8)
        )

        mode_display = {"auto": "自动", "light": "白昼", "dark": "夜间"}
        self.theme_mode_display = ctk.StringVar(value=mode_display.get(self.theme_mode, "自动"))
        row = self._settings_row(inner, "主题模式", "自动会跟随系统深浅色")
        self.theme_mode_selector = self._segmented(
            row, ["自动", "白昼", "夜间"], self.theme_mode_display, self._on_theme_mode_change,
        )
        self.theme_mode_selector.pack(side="left")

        palette_display = {"ink": "水墨", "frost": "霜银", "celadon": "青瓷"}
        self.light_palette_display = ctk.StringVar(value=palette_display.get(self.light_palette, "水墨"))
        row = self._settings_row(inner, "白昼配色", "三套纸面，同一个信号色")
        self.light_palette_selector = self._segmented(
            row, ["水墨", "霜银", "青瓷"], self.light_palette_display, self._on_light_palette_change,
        )
        self.light_palette_selector.pack(side="left")

        # --- generation defaults ---------------------------------------
        card = TechCard(scroll, self.fonts, padding=14)
        card.grid(row=1, column=0, sticky="ew", pady=(0, 14))
        self._settings_cards.append(card)
        inner = card.inner
        SectionHeader(inner, self.fonts, "生成默认值", caption="不常改，改完即生效").grid(
            row=0, column=0, sticky="ew", pady=(0, 8)
        )

        row = self._settings_row(inner, "记住生成选项", "下次打开沿用这次的勾选")
        holder = ctk.CTkFrame(row, fg_color="transparent", corner_radius=0)
        holder.pack(side="left")
        Toggle(holder, self.remember_choices, self._save_settings).pack(side="left")
        self._button(holder, "恢复默认", self._reset_choices, width=96, height=32, size=FS_MICRO).pack(
            side="left", padx=(10, 0))

        row = self._settings_row(inner, "并行线程", "包多时调高，磁盘慢时调低")
        self.settings_thread_selector = self._segmented(
            row, ["2", "4", "6", "8"], self.thread_count_var,
            lambda _value: self._save_settings(), mono=True,
        )
        self.settings_thread_selector.pack(side="left")

        row = self._settings_row(inner, "近战武器", "同时提取近战与投掷物")
        Toggle(row, self.lrtactical_var, self._save_settings).pack(side="left")

        row = self._settings_row(inner, "完成后打开主表", "生成结束后自动打开 tacz_gun.json")
        Toggle(row, self.open_files_var, self._save_settings).pack(side="left")

        row = self._settings_row(inner, "黑名单", "每行一个 namespace:gun 或 namespace:*", stack=True)
        field = ctk.CTkFrame(row, fg_color="transparent", corner_radius=0)
        field.pack(side="left", fill="x", expand=True)
        field.grid_columnconfigure(0, weight=1)
        self.settings_blacklist_entry = focusable_input(ctk.CTkEntry(
            field, textvariable=self.blacklist_file_var, height=34,
            font=self.fonts.font(FS_MICRO, mono=True), fg_color=Palette.SURFACE_ALT,
            border_width=0, corner_radius=RADIUS_SM, text_color=Palette.INK_SOFT,
        ))
        self.settings_blacklist_entry.grid(row=0, column=0, sticky="ew", padx=(0, 8))
        ctk.CTkButton(
            field, text="浏览", width=58, height=34, font=self.fonts.font(FS_MICRO, cjk=True),
            command=self._browse_settings_blacklist, **flat_button_kwargs("secondary"),
        ).grid(row=0, column=1)
        ctk.CTkButton(
            field, text="重置", width=58, height=34, font=self.fonts.font(FS_MICRO, cjk=True),
            command=self._reset_settings_blacklist, **flat_button_kwargs("ghost"),
        ).grid(row=0, column=2, padx=(6, 0))

        # --- workspace / about -----------------------------------------
        card = TechCard(scroll, self.fonts, padding=14)
        card.grid(row=2, column=0, sticky="ew", pady=(0, 14))
        self._settings_cards.append(card)
        inner = card.inner
        SectionHeader(
            inner, self.fonts, "工作区",
            caption=f"v{self.app_version} · Pulses0 Studio · 全部在本机运行",
        ).grid(row=0, column=0, sticky="ew", pady=(0, 10))
        ctk.CTkLabel(
            inner, text=self.workspace_root or self.runtime_path, anchor="w", height=20,
            font=self.fonts.font(FS_MICRO, mono=True), text_color=Palette.MUTED,
        ).grid(row=1, column=0, sticky="w")
        actions = ctk.CTkFrame(inner, fg_color="transparent", corner_radius=0)
        actions.grid(row=2, column=0, sticky="w", pady=(8, 0))
        ctk.CTkButton(
            actions, text="打开工作区目录", width=142, height=34,
            font=self.fonts.font(FS_MICRO, cjk=True), command=self._open_workspace,
            **flat_button_kwargs("secondary"),
        ).pack(side="left")
        ctk.CTkButton(
            actions, text="查看运行日志", width=118, height=34,
            font=self.fonts.font(FS_MICRO, cjk=True), command=self.open_console,
            **flat_button_kwargs("ghost"),
        ).pack(side="left", padx=(8, 0))

        self._layout_settings_cards()
        self.settings_page.bind(
            "<Configure>",
            lambda event: self._layout_settings_cards(
                round(event.width / self.settings_page._get_widget_scaling())),
            add="+")
        self.settings_status = self._label(
            self.settings_page, "", FS_MICRO, mono=False, cjk=True, color=Palette.MUTED,
        )
        self.settings_status.grid(row=2, column=0, sticky="w", padx=36, pady=(0, 10))

    def _layout_settings_cards(self, width: int | None = None):
        """Two columns on a wide window, one when it would squeeze."""
        cards = getattr(self, "_settings_cards", None)
        if not cards:
            return
        width = width or self.settings_page.winfo_width()
        wide = width >= 1080
        scroll = self.settings_scroll
        if wide:
            scroll.grid_columnconfigure(0, weight=3, minsize=520)
            scroll.grid_columnconfigure(1, weight=2, minsize=360)
        else:
            scroll.grid_columnconfigure(0, weight=1, minsize=0)
            scroll.grid_columnconfigure(1, weight=0, minsize=0)
        placements = ((0, 0), (1, 0), (0, 1)) if wide else ((0, 0), (1, 0), (2, 0))
        for card, (row, column) in zip(cards, placements):
            card.grid_configure(row=row, column=column, sticky="nsew" if wide else "ew",
                                pady=(0, 14), padx=(0, 0))
        self.root.after_idle(self._sync_settings_scrollbar)

    def _sync_settings_scrollbar(self):
        """Hide the scrollbar when the page fits (an inert bar reads unfinished)."""
        scroll = getattr(self, "settings_scroll", None)
        if scroll is None:
            return
        try:
            canvas = scroll._parent_canvas
            bbox = canvas.bbox("all")
            needed = (bbox[3] - bbox[1]) if bbox else 0
            visible = canvas.winfo_height()
            bar = scroll._scrollbar
            # a few px of overflow is invisible; showing a bar for it looks broken
            if needed <= visible + 10:
                bar.grid_remove()
            else:
                bar.grid()
        except Exception:
            pass

    def _segmented(self, master, values, variable, command, mono: bool = False):
        return Segmented(master, self.fonts, values, variable, command, mono=mono)

    def _settings_row(self, master, title: str, detail: str = "", stack: bool = False):
        """Label column + control right next to it (no dead space at the far edge)."""
        index = getattr(master, "_settings_row_index", 0)
        row = ctk.CTkFrame(master, fg_color="transparent", corner_radius=0)
        row.grid(row=index * 2 + 1, column=0, sticky="ew", pady=(0, 2))
        row.grid_columnconfigure(0, minsize=208, weight=0)
        row.grid_columnconfigure(1, weight=1)
        ctk.CTkLabel(
            row, text=title, anchor="w", height=20,
            font=self.fonts.font(FS_ROW, "bold", cjk=True), text_color=Palette.INK,
        ).grid(row=0, column=0, sticky="w")
        if detail:
            ctk.CTkLabel(
                row, text=detail, anchor="w", justify="left", height=16, wraplength=196,
                font=self.fonts.font(FS_MICRO, cjk=True), text_color=Palette.MUTED,
            ).grid(row=1, column=0, sticky="w", pady=(1, 0))
        controls = ctk.CTkFrame(row, fg_color="transparent", corner_radius=0)
        if stack:
            controls.grid(row=2, column=0, columnspan=2, sticky="ew", pady=(4, 0))
        else:
            controls.grid(row=0, column=1, rowspan=2, sticky="ew")
        controls.grid_columnconfigure(0, weight=1)
        master._settings_row_index = index + 1
        return controls

    def _on_theme_mode_change(self, display: str):
        self.theme_mode = {"自动": "auto", "白昼": "light", "夜间": "dark"}.get(display, "auto")
        self.settings["theme_mode"] = self.theme_mode
        self._save_settings()
        target = resolve_theme(self.settings, os.environ.get("PULSES_LOOM_THEME", os.environ.get("TLG_THEME")))
        if target != self.theme_name:
            self._restart_with_theme(target)

    def _on_light_palette_change(self, display: str):
        self.light_palette = {"水墨": "ink", "霜银": "frost", "青瓷": "celadon"}.get(display, "ink")
        self.settings["light_palette"] = self.light_palette
        self._save_settings()
        if self.theme_mode in ("light", "auto"):
            target = resolve_theme(self.settings, os.environ.get("PULSES_LOOM_THEME", os.environ.get("TLG_THEME")))
            if target != self.theme_name:
                self._restart_with_theme(target)

    def _reset_choices(self):
        for _, _, variable in self.options:
            variable.set(True)
        self._choices_changed()
        self.notify("已恢复默认生成选项", "SUCCESS")

    def _save_settings(self):
        if hasattr(self, "settings"):
            self.settings.update({
                "theme_mode": self.theme_mode,
                "light_palette": self.light_palette,
                "threads": self.thread_count_var.get(),
                "lrtactical": bool(self.lrtactical_var.get()),
                "open_files": bool(self.open_files_var.get()),
                "remember_choices": self.remember_choices.get(),
                "selected_tables": ([key for key, _, var in self.options if var.get()]
                                    if self.remember_choices.get() else None),
                "blacklist_path": self.blacklist_file_path,
            })
            save_settings(self.core, self.settings)

    def _on_blacklist_var_changed(self, *_args):
        try:
            value = self.blacklist_file_var.get().strip()
        except Exception:
            return
        if not value or value == self.blacklist_file_path:
            return
        self.blacklist_file_path = value
        try:
            self.backend.blacklist_path = value
        except Exception:
            pass
        if hasattr(self, "settings"):
            self.settings["blacklist_path"] = value
            save_settings(self.core, self.settings)

    def _browse_settings_blacklist(self):
        self.browse_blacklist_file()
        self._save_settings()

    def _reset_settings_blacklist(self):
        self.reset_blacklist_file()
        self._save_settings()

    def _open_workspace(self):
        try:
            self.backend.open_path(self.workspace_root)
            self.notify("已打开工作区目录", "INFO")
        except Exception as exc:
            self.notify(str(exc), "ERROR")

    def _restore_progress_view(self, state: dict) -> None:
        same_target = (self.workspace_root, self.current_save.get(), self.current_datapack.get()) == (
            state["workspace_root"], state["save"], state["datapack"]
        )
        self._completed = same_target and state["completed"]
        self.sync_workbench()
        if same_target:
            self._set_metrics(*state["metrics"])
            self._set_progress(*state["packages"])
        self.status_label.elapsed(self._elapsed)
        if self._completed:
            self.status_label.configure(text="生成完成")
            self.open_output_button.grid()
        self._preview_lines = state["activity"]
        self._draw_activity()
        # The log and issue books survive a theme rebuild; redraw them in the
        # freshly built widgets rather than copying flattened text.
        if hasattr(self, "log_view"):
            self.log_view.replace(self._log_entries)
            self._refresh_log_meta()
        self._render_issues()
        self._refresh_issue_count()
        self._refresh_log_state()

    def _restart_with_theme(self, palette_name: str):
        """Rebuild the widget tree in place when the theme changes.

        The palette is applied at construction time for every CTk widget, so a
        full in-place rebuild is safer (and much faster) than trying to recolor
        hundreds of existing canvases. The root window itself is kept, which
        avoids the white flash and orphan window that a destroy/recreate root
        can leave behind on some Windows/X11 window managers.
        """
        if self.is_processing:
            self.notify("生成任务进行中，完成后再切换主题", "WARNING")
            return
        reopen_page = self._page_name
        # Capture the full workbench state before the widget tree is replaced;
        # without this a theme change would silently fall back to the default
        # runtime workspace and could scan the wrong tacz directory.
        state = {
            "workspace_root": self.workspace_root,
            "source_dir": self.source_dir,
            "blacklist_path": self.blacklist_file_path,
            "save": self.current_save.get(),
            "datapack": self.current_datapack.get(),
            "nrg_mode": bool(getattr(self, "nrg_mode", False)),
            "metrics": (
                len(getattr(self, "all_gun_results", [])),
                len(getattr(self, "all_attachment_items", [])),
                len(getattr(self, "all_melee_items", [])),
            ),
            "packages": (getattr(self, "total_processed", 0), getattr(self, "total_packages", 0)),
            "completed": self._completed or bool(self.gun_loot_table_path),
            "activity": list(getattr(self, "_preview_lines", [])),
        }
        self.settings["theme_mode"] = self.theme_mode
        self.settings["light_palette"] = self.light_palette
        save_settings(self.core, self.settings)
        try:
            apply_theme(palette_name)
            self.theme_name = palette_name
            ctk.set_appearance_mode("dark" if palette_name == "midnight" else "light")
            self.root.configure(fg_color=Palette.PAGE)
            self._page_anim_token = getattr(self, "_page_anim_token", 0) + 1
            for child in list(self.root.winfo_children()):
                try:
                    child.destroy()
                except Exception:
                    pass
            self._settings_open = False
            self._page_name = None
            self._build_ui()
            self._install_compat_aliases()
            self._bind_shortcuts()
            self.start_log_updater()
            # The Tk variables and LootService live on the retained root.
            self._active_target = (self.workspace_root, state["save"], state["datapack"])
            self.load_saves_list()
            if state["datapack"] == CREATE_DATAPACK_LABEL and self.saves_list:
                self.datapack_combo.set(CREATE_DATAPACK_LABEL)
                self.datapack_create_mode = True
                self.create_frame.grid()
                self.update_output_paths()
            self._restore_progress_view(state)
            self.root.update_idletasks()
            if reopen_page:
                self.root.after(120, lambda target=reopen_page: self._show_page(target))
        except Exception as exc:
            print(f"主题切换失败: {exc}")

    def _poll_auto_theme(self):
        try:
            if self.theme_mode == "auto" and not self.is_processing and not self.root.grab_current():
                env_theme = os.environ.get("PULSES_LOOM_THEME", os.environ.get("TLG_THEME"))
                target = resolve_theme(self.settings, env_theme)
                if target != self.theme_name:
                    self._restart_with_theme(target)
                    self.root.after(5000, self._poll_auto_theme)
                    return
        except Exception:
            pass
        try:
            self.root.after(5000, self._poll_auto_theme)
        except Exception:
            pass

    def open_console(self):
        self._show_page("日志")

    def open_issues(self):
        self._show_page("问题")

    def open_inventory(self):
        if self._page_name is not None:
            self.show_workbench()
        self._refresh_inventory()
        self._set_nav_active("工作台")
        self.inventory_drawer.open()

    # ----------------------------------------------------------- processing
    def update_totals(self):
        counts = (
            len(self.all_gun_results),
            len(self.all_attachment_items),
            len(self.all_melee_items),
        )
        if self._on_main_thread():
            self._set_metrics(*counts)
        else:
            self._ui(lambda: self._set_metrics(*counts))

    def handle_progress_event(self, progress_type, *args):
        """Thread-safe progress state; the main-thread tick renders it.

        The v6 controller may emit progress from worker threads.  Keeping the
        model separate from Tk calls makes the package counter reliable for
        both zip and folder packs.
        """
        # The legacy callback passes the event tuple as one positional
        # argument; normalise both forms here.
        if isinstance(progress_type, (tuple, list)):
            if not progress_type:
                return
            progress_type, *inner = progress_type
            args = tuple(inner) + tuple(args)
        if len(args) == 1 and isinstance(args[0], (tuple, list)):
            args = tuple(args[0])
        with self._progress_lock:
            p = self._progress
            if progress_type == "extract_start":
                package, total, index = args[0], int(args[1]), int(args[2])
                p["total"] = total
                p["done"] = max(p["done"], index - 1)
                p["package"] = package
                p["stage"] = f"SCANNING / {index:02d} OF {total:02d}"
            elif progress_type == "extract_done":
                package, total, index = args[0], int(args[1]), int(args[2])
                p["total"] = total
                p["done"] = max(p["done"], index)
                p["package"] = package
                p["stage"] = f"READING / {package}"
            elif progress_type == "parse_start":
                p["package"] = args[0]
                p["stage"] = f"PARSING / {args[0]}"
            elif progress_type == "parse_done":
                p["package"] = args[0]
                p["stage"] = f"PARSED / {args[0]}"
            elif progress_type == "process_start":
                package, total, index = args[0], int(args[1]), int(args[2])
                p["total"] = total
                p["done"] = max(p["done"], index - 1)
                p["package"] = package
                p["stage"] = f"PROCESSING / {package}"
            elif progress_type == "overall":
                done, total = int(args[0]), int(args[1])
                p["total"] = total
                p["done"] = max(p["done"], done)
                p["stage"] = f"SCANNING / {done:02d} OF {total:02d}"
            elif progress_type == "partial":
                p["guns"], p["attachments"], p["melee"] = int(args[0]), int(args[1]), int(args[2])
            elif progress_type == "generating":
                p["stage"] = f"GENERATING / {args[0]}"
        if self._on_main_thread():
            self._refresh_progress_ui()

    def update_progress(self, progress_type, *args):
        self.handle_progress_event(progress_type, *args)

    def _refresh_progress_ui(self):
        with self._progress_lock:
            p = dict(self._progress)
        if not self.is_processing:
            return
        self._set_progress(p["done"], p["total"])
        self.status_label.detail(f"{p['done']} / {p['total']}  ·  {str(p['package'])[:18]}")
        if p["stage"].startswith(("SCANNING", "READING", "PARSING", "PROCESSING")):
            self.status_label.configure(text="正在扫描")
        elif p["stage"].startswith("GENERATING"):
            self.status_label.configure(text="正在写入")
        self._set_metrics(p["guns"], p["attachments"], p["melee"])

    def _progress_tick(self):
        if not self.is_processing:
            return
        self._refresh_progress_ui()
        self.root.after(100, self._progress_tick)

    def start_processing(self):
        if self.is_processing:
            return
        if not any(v.get() for _, _, v in self.options):
            self.notify("请至少选择一项生成内容", "WARNING")
            return
        if not self.saves_list and not os.path.isdir(self.source_dir):
            self.choose_workspace()
            return
        save_name = self.current_save.get()
        datapack_name = self.current_datapack.get()
        if save_name not in self.saves_list:
            self.notify("请先选择一个有效存档", "ERROR")
            return
        if not datapack_name or datapack_name == CREATE_DATAPACK_LABEL:
            if not self._ask_yes_no("创建数据包", "还没有选择数据包。是否现在创建？", "创建", "稍后"):
                return
            self.create_new_datapack()
            if self.current_datapack.get() in ("", CREATE_DATAPACK_LABEL):
                return
            datapack_name = self.current_datapack.get()
        if not os.path.exists(self.source_dir):
            self.notify("找不到 tacz 目录，请检查程序位置", "ERROR")
            self.log(f"源目录不存在: {self.source_dir}", "ERROR")
            return

        self.backend.source_dir = os.path.abspath(self.source_dir)
        self.backend.saves_root = self.core.get_saves_directory()
        default_gun = os.path.join(self.source_dir, "tacz_default_gun")
        if not os.path.exists(default_gun):
            if not self._ask_yes_no(
                "缺少默认枪包",
                "未找到 tacz_default_gun，通常表示整合包还没有启动过。\n仍要继续吗？",
                "仍然继续", "取消", danger=True,
            ):
                return

        # This run's log starts clean *before* the duplicate findings are
        # queued; otherwise the later state reset would erase the very entries
        # the user is about to review.
        self.clear_error_entries()
        self.clear_log(notify=False)
        try:
            while True:
                self.log_queue.get_nowait()
        except queue.Empty:
            pass

        self.log("正在检测重复枪包（实时读取，未使用缓存）…", "INFO")
        duplicate_info, supplement_packages = self.backend.raw_duplicates()
        if supplement_packages:
            self.log(f"发现 {len(supplement_packages)} 个补充包（正常处理）。", "INFO")
            for path in supplement_packages:
                self.log_queue.put((os.path.basename(path), "ISSUE", ["supplement"]))

        all_package_paths = self.backend.list_packs()
        if duplicate_info:
            group_count = sum(len(groups) for groups in duplicate_info.values())
            copy_count = sum(
                len(copies) for groups in duplicate_info.values() for _main, copies in groups
            )
            self.log(
                f"发现 {group_count} 组重复枪包，共 {copy_count} 个副本；等待逐个处理决定。",
                "WARNING",
            )
            first_copy = None
            for namespace in sorted(duplicate_info):
                for _main, copies in duplicate_info[namespace]:
                    if copies:
                        first_copy = sorted(copies)[0]
                        break
                if first_copy:
                    break

            dialog = DuplicateDialog(
                self.root, self.fonts, duplicate_info,
                on_reveal=getattr(self.backend, "reveal", None),
            )
            if first_copy:
                # Show the user exactly which file is meant instead of only a
                # name in a list.  Windows Explorer supports one selected file
                # per window; the dialog carries a locate button for the rest.
                try:
                    self.backend.reveal(first_copy)
                except Exception:
                    pass

                def relift():
                    try:
                        if dialog.winfo_exists():
                            dialog.lift()
                    except Exception:
                        pass

                self.root.after(700, relift)
            self.root.wait_window(dialog)
            decisions = dialog.result
            if decisions is None:
                self.log("已取消（重复枪包处理）", "WARNING")
                self.notify("已取消", "INFO")
                return
            try:
                resolution = self.backend.resolve_duplicate_decisions(decisions)
            except Exception as exc:
                self.notify(f"处理重复包失败：{exc}", "ERROR")
                self.log(f"处理重复包失败：{exc}", "ERROR")
                return

            labels = {
                "kept": "不是重复 · 按正常枪包并入表",
                "ignored": "忽略 · 本次不处理（文件保留）",
                "deleted": "删除 · 已移入回收站",
                "failed": "删除失败 · 本轮跳过",
                "changed": "已变化 · 不再是重复，按正常处理",
                "missing": "已不存在",
            }
            for detail in resolution.get("details", ()):
                label = labels.get(detail.get("state", ""), detail.get("state", ""))
                self.log_queue.put((
                    f"{os.path.basename(detail.get('path', ''))}  ·  {label}",
                    "ISSUE", ["duplicate"],
                ))
            count = {key: 0 for key in ("kept", "ignored", "deleted", "failed", "changed", "missing")}
            for detail in resolution.get("details", ()):
                state = detail.get("state", "")
                count[state] = count.get(state, 0) + 1
            summary = (
                f"重复包决定：不是重复 {count['kept']} · 忽略 {count['ignored']} · "
                f"移入回收站 {count['deleted']}"
            )
            if count["failed"]:
                summary += f" · 删除失败 {count['failed']}"
            if count["changed"]:
                summary += f" · 已变化 {count['changed']}"
            self.log(summary, "SUCCESS" if not count["failed"] else "WARNING")
            all_package_paths = list(resolution.get("packages", ()))
        else:
            self.log("未发现重复枪包。", "SUCCESS")
        if not all_package_paths:
            self.notify("没有找到任何枪包", "ERROR")
            self.log("没有找到任何枪包，已停止。", "ERROR")
            return
        self.log(f"准备处理 {len(all_package_paths)} 个枪包。", "INFO")

        if self.blacklist_file_path == os.path.join(self.source_dir, "blacklist.txt"):
            if not os.path.exists(self.blacklist_file_path):
                try:
                    with open(self.blacklist_file_path, "w", encoding="utf-8") as handle:
                        handle.write("# Pulses Loom 黑名单\n# namespace:gun / namespace:* / !namespace:gun\n")
                except Exception:
                    pass

        self.is_processing = True
        self.stop_requested = False
        self._started_at = time.monotonic()
        self.all_gun_results = []
        self.all_filtered_guns = []
        self.all_missing_texture_guns = []
        self.all_error_entries = []
        self.all_no_type_guns = []
        self.all_melee_items = []
        self.all_filtered_melee = []
        self.all_attachment_items = []
        self.total_packages = len(all_package_paths)
        self.current_package_index = 0
        self.total_processed = 0
        with self._progress_lock:
            self._progress.update({
                "done": 0, "total": len(all_package_paths), "stage": "PREPARING / 0%",
                "package": "正在准备", "guns": 0, "attachments": 0, "melee": 0,
            })
        self.gun_loot_table_path = None
        self.melee_loot_table_path = None
        self.type_loot_tables = {}
        self.attachment_loot_tables = {}

        self._set_metrics(0, 0, 0)
        self._set_progress(0, len(all_package_paths))
        self._completed = False
        self._set_busy(True)
        self.status_label.configure(text="正在准备")
        self.status_label.detail()
        self._start_elapsed()
        self._progress_tick()
        self.notify("任务已启动，正在扫描枪包…", "INFO", 2200)
        self.log("=" * 56, "INFO")
        self.log("Pulses Loom 生成任务开始", "SUCCESS")
        self.log(f"存档: {save_name}   数据包: {datapack_name}", "INFO")
        self.log(f"源目录: {self.source_dir}", "INFO")
        self.log(f"线程: {self.thread_count_var.get()}   包数: {len(all_package_paths)}", "INFO")
        self.log("=" * 56, "INFO")

        thread = threading.Thread(
            target=self.run_processing,
            args=(int(self.thread_count_var.get()), all_package_paths),
            daemon=True,
        )
        thread.start()

    def run_processing(self, thread_count=4, package_paths=None):
        """Run the UI through the same LootService used by the local API.

        The legacy v6 controller remains available as the compatibility
        fallback, but the modern workbench no longer drives generation through
        Tk-specific controller state.
        """
        try:
            self.log("阶段1: 准备黑名单与工作区", "INFO")
            self.backend.source_dir = os.path.abspath(self.source_dir)
            self.backend.saves_root = self.core.get_saves_directory()
            self.backend.blacklist_path = self.blacklist_file_path

            def progress(kind, value=None):
                if kind == "log":
                    self.log(str(value), "INFO")
                elif kind == "progress":
                    # Some core events arrive as a nested tuple.  The UI
                    # normaliser handles both forms.
                    self.handle_progress_event(value)
                else:
                    self.handle_progress_event(kind, value)

            self.log("阶段2: 并行扫描枪包", "INFO")
            report, data = self.backend.generate_detailed(
                self.current_save.get(),
                self.current_datapack.get(),
                threads=thread_count,
                lrtactical=self.lrtactical_var.get(),
                include_main=self.generate_guns_var.get(),
                include_types=self.generate_type_tables_var.get(),
                include_attachments=self.generate_attachment_var.get(),
                include_melee=self.generate_melee_var.get(),
                progress=progress,
                cancel_check=lambda: bool(self.stop_requested),
                packages=package_paths,
            )

            if report.status == "cancelled" or self.stop_requested:
                self.log("处理已停止", "WARNING")
                self.finish_processing(False, "用户停止")
                return

            self.all_gun_results = list(data.get("gun_results", []))
            self.all_filtered_guns = list(data.get("filtered_guns", []))
            self.all_missing_texture_guns = list(data.get("missing_texture_guns", []))
            self.all_error_entries = list(data.get("error_entries", []))
            self.all_no_type_guns = list(data.get("no_type_guns", []))
            self.all_melee_items = list(data.get("melee_items", []))
            self.all_filtered_melee = list(data.get("filtered_melee", []))
            self.all_attachment_items = list(data.get("attachment_items", []))
            self.total_processed = len(data.get("processed_packages", ()))
            self.update_totals()

            for gun_id in self.all_filtered_guns:
                self.add_error_entry(gun_id, ["黑名单过滤"])
            for gun_id in self.all_missing_texture_guns:
                self.add_error_entry(gun_id, ["缺少贴图"])
            for error in self.all_error_entries:
                self.add_error_entry(error["gun_id"], error["error_type"])
            if self.all_filtered_melee:
                self.add_melee_blacklist_entry(self.all_filtered_melee)
            for gun_id in self.all_no_type_guns:
                if gun_id not in self.all_filtered_guns and gun_id not in self.all_missing_texture_guns:
                    if not any(error["gun_id"] == gun_id for error in self.all_error_entries):
                        self.add_error_entry(gun_id, ["类型数据缺失"])

            self.gun_loot_table_path = report.files.get("gun_main")
            self.melee_loot_table_path = report.files.get("melee")
            type_counts: dict[str, int] = {}
            if self.generate_type_tables_var.get():
                for entry in self.all_gun_results:
                    key = entry[3] or "untyped"
                    type_counts[key] = type_counts.get(key, 0) + 1
            self.type_loot_tables = {
                key: {"count": count} for key, count in sorted(type_counts.items())
            }
            attachment_counts: dict[str, int] = {}
            if self.generate_attachment_var.get():
                for item in self.all_attachment_items:
                    key = item.get("type") or "untyped"
                    attachment_counts[key] = attachment_counts.get(key, 0) + 1
            self.attachment_loot_tables = {
                key: {"count": count} for key, count in sorted(attachment_counts.items())
            }

            self.log(report.message or "处理完成", "SUCCESS")
            self.log("阶段3: 战利品表写入完成", "SUCCESS")
            if self.gun_loot_table_path:
                self.log(f"  ✓ tacz_gun.json", "SUCCESS")
            if self.type_loot_tables:
                self.log(f"  ✓ 类型附表 ({len(self.type_loot_tables)} 类)", "SUCCESS")
            if self.attachment_loot_tables:
                self.log(f"  ✓ 配件副表 ({len(self.attachment_loot_tables)} 类)", "SUCCESS")
            if self.melee_loot_table_path:
                self.log(f"  ✓ melee.json", "SUCCESS")

            if self.open_files_var.get() and self.gun_loot_table_path and os.path.exists(self.gun_loot_table_path):
                self.backend.open_path(self.gun_loot_table_path)
            self.finish_processing(True, "处理完成")
        except Exception as exc:
            self.log(f"❌ 处理过程中发生错误: {exc}", "ERROR")
            for line in traceback.format_exc().splitlines():
                if line.strip():
                    self.log(line, "ERROR")
            self.finish_processing(False, f"处理错误: {exc}")

    def stop_processing(self):
        if not self.is_processing:
            return
        self.stop_requested = True
        self.stop_button.configure(text="正在停止…", state="disabled")
        self.notify("已请求停止，正在结束已启动的包…", "WARNING", 2800)
        self.log("用户请求停止；已取消待处理包，已启动的包会完成。", "WARNING")

    def finish_processing(self, success, message=None):
        self._ui(lambda: self._finish_processing_ui(success, message))

    def open_output_directory(self):
        outputs = (self.gun_main_output_dir, self.gun_type_output_dir,
                   self.attachment_output_dir, self.melee_output_dir)
        path = next((path for path in outputs if path and os.path.isdir(path)), None)
        if path:
            try:
                self.backend.open_path(path)
            except Exception as exc:
                self.notify(str(exc), "ERROR")
        else:
            self.notify("输出目录还不存在，请先生成一次", "WARNING")

    def _finish_processing_ui(self, success, message=None):
        self.is_processing = False
        self.stop_requested = False
        self._completed = success
        self._set_busy(False)
        self.sync_workbench()
        if self._started_at is not None:
            seconds = max(0.0, time.monotonic() - self._started_at)
            self._elapsed = (f"{seconds:.1f}s" if seconds < 60 else
                             f"{int(seconds // 60):02d}:{int(seconds % 60):02d}")
            self.status_label.elapsed(self._elapsed)
        self.status_label.detail()
        if success:
            self.open_output_button.grid()
            self._set_progress(self.total_packages, self.total_packages)
            self.status_label.configure(text="生成完成")
            self.log(message or "处理完成", "SUCCESS")
        else:
            cancelled = message == "用户停止"
            self.status_label.configure(text="已停止" if cancelled else "生成失败")
            self.notify(message or "处理失败", "WARNING" if cancelled else "ERROR", 3600)
            self.log(message or "处理失败", "WARNING" if cancelled else "ERROR")
        self._refresh_log_state()

    def _start_elapsed(self):
        self._elapsed_token = getattr(self, "_elapsed_token", 0) + 1
        token = self._elapsed_token

        def tick():
            if token != self._elapsed_token or not self.is_processing:
                return
            if self._started_at is not None:
                seconds = max(0, int(time.monotonic() - self._started_at))
                self.status_label.elapsed(f"{seconds // 60:02d}:{seconds % 60:02d}")
            self.root.after(1000, tick)

        tick()

    def on_closing(self):
        if self.is_processing:
            if not self._ask_yes_no("退出任务", "任务仍在进行。确定要关闭吗？", "关闭", "继续等待", danger=True):
                return
            self.is_processing = False
            self.stop_requested = True
            self.root.after(120, self.root.destroy)
        else:
            self.root.destroy()

    def run(self):
        self.root.mainloop()

    # -------------------------------------------------------------- dialogs
    def _ask_yes_no(self, title, message, yes="继续", no="取消", danger=False):
        dialog = ChoiceDialog(self.root, self.fonts, title, message, yes=yes, no=no, danger=danger)
        self.root.wait_window(dialog)
        return bool(dialog.result)

    def _ask_yes_no_cancel(self, title, message, yes="继续", no="保留", cancel="取消"):
        dialog = ChoiceDialog(
            self.root, self.fonts, title, message,
            yes=yes, no=no, cancel=cancel, danger=True,
        )
        self.root.wait_window(dialog)
        return dialog.result

    def show_guide(self):
        text = (
            "1. 将 Pulses Loom 放在整合包目录，确保旁边有 saves/ 与 tacz/。\n"
            "2. 选择存档与数据包；没有数据包时可新建。\n"
            "3. 生成内容默认全开；右上角“设置”可改主题、线程与黑名单。\n"
            "4. 点击“开始生成”。“运行日志”记录完整过程，“问题”页按类别列出需要核对的内容。\n\n"
            "快捷键：Ctrl+Enter 开始 · Ctrl+L 运行日志 · Ctrl+I 问题 · Ctrl+S 保存草稿。"
        )
        dialog = ChoiceDialog(self.root, self.fonts, "怎么用", text, yes="知道了", no="", width=520)
        self.root.wait_window(dialog)
