"""Modern customtkinter workbench for TLG.

Business rules live in ``ntlg_lootgen``.  This module only owns presentation,
selection state, progress feedback and the console drawer.  The legacy Tk GUI
remains in the monolith as a fallback until the v7 refactor is complete.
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
from tkinter import filedialog

import customtkinter as ctk

from .components import (
    ChoiceDialog,
    CollapsiblePanel,
    MetricCard,
    RaisedButton,
    SectionHeader,
    SlideDrawer,
    StepRail,
    TechCard,
    Toast,
    ToggleRow,
    hairline,
)
from tlg.service import LootService

from .settings_store import load_settings, resolve_theme, save_settings, system_is_dark
from .theme import (
    Palette,
    TypeBook,
    apply_theme,
    S2,
    S3,
    S4,
    S5,
    RADIUS_MD,
    RADIUS_SM,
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

        self.root = ctk.CTk(fg_color=Palette.BG)
        self.root.title(f"{self.app_name} — TaCZ Loot Generator")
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
        if self._automation_mode:
            self.root.geometry("1000x720")
            self.root.minsize(900, 680)
        else:
            self.root.geometry("1200x760")
            self.root.minsize(1000, 760)

        self.fonts = TypeBook(self.root)
        self._logo_images = {}
        logo_resource = (
            "pulses-loom-mark-h56-light.png"
            if self.theme_name == "midnight"
            else "pulses-loom-mark-h56.png"
        )
        for key, resource in (("header", logo_resource),):
            path = _asset_path(core, resource)
            if path:
                try:
                    self._logo_images[key] = tk.PhotoImage(file=path)
                except Exception:
                    self._logo_images[key] = None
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
        self._preview_lines: list[str] = []
        self._pulse_token = 0
        self._pulse_state = False
        self._started_at = None
        self._progress_lock = threading.Lock()
        self._progress = {
            "done": 0, "total": 0, "stage": "STANDBY / 0 PACKS",
            "package": "无", "guns": 0, "attachments": 0, "melee": 0,
        }
        self._progress_tick_token = 0
        self._settings_open = False
        self._page_anim_token = 0
        self._build_ui()
        self._install_compat_aliases()
        self._bind_shortcuts()
        self.start_log_updater()
        self._set_step(0)
        self._set_metrics(0, 0, 0)
        self._center_window()

        if self.nrg_var.get():
            self._apply_nrg_settings(show_warning=False)
        self.load_saves_list()
        self.root.protocol("WM_DELETE_WINDOW", self.on_closing)
        self.root.after(5000, self._poll_auto_theme)

        self.log(f"{self.app_name} workbench · local mode", "INFO")
        self.log(f"运行目录: {self.runtime_path}", "INFO")
        self.log("未上传任何数据；所有处理都在本机完成。", "INFO")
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
        self.root.grid_rowconfigure(0, weight=1)
        self.root.grid_columnconfigure(1, weight=1)

        self._build_rail()

        self.page_host = ctk.CTkFrame(self.root, fg_color=Palette.BG, corner_radius=0)
        self.page_host.grid(row=0, column=1, sticky="nsew")
        self.page_host.grid_columnconfigure(0, weight=1)
        self.page_host.grid_rowconfigure(0, weight=1)

        self.content = ctk.CTkFrame(self.page_host, fg_color="transparent", corner_radius=0)
        self.content.grid(row=0, column=0, sticky="nsew", padx=(0, 18), pady=14)
        self.content.grid_columnconfigure(0, weight=1)
        self.content.grid_rowconfigure(3, weight=1)

        self._build_header()
        self._build_hero()
        self._build_body()
        self._build_command_bar()
        self._build_drawer()
        self._build_advanced_drawer()
        self._build_inventory_drawer()
        self._build_settings_page()
        self.toast = Toast(self.root, self.fonts)
        self._set_nav_active("工作台")
        self.toast.lift()

    def _install_compat_aliases(self):
        """The v6 controller uses ttk's .config(foreground=...); map it to CTk."""
        def make_config(widget):
            def config(**kwargs):
                if "foreground" in kwargs:
                    kwargs["text_color"] = kwargs.pop("foreground")
                return widget.configure(**kwargs)
            return config

        for widget in (self.status_label, self.status_bar, self.start_button, self.stop_button):
            try:
                widget.config = make_config(widget)
            except Exception:
                pass

    def _build_rail(self):
        self.rail = ctk.CTkFrame(
            self.root, width=68, fg_color=Palette.SURFACE, corner_radius=0,
            border_width=0,
        )
        self.rail.grid(row=0, column=0, sticky="ns")
        self.rail.grid_propagate(False)
        self.rail.grid_rowconfigure(2, weight=1)

        brand = ctk.CTkFrame(
            self.rail, width=40, height=40, fg_color=Palette.SURFACE_ALT,
            border_width=1, border_color=Palette.HAIRLINE, corner_radius=6,
        )
        brand.grid(row=0, column=0, pady=(20, 2))
        brand.grid_propagate(False)
        ctk.CTkLabel(
            brand, text="PL", font=self.fonts.font(15, "bold", mono=True),
            text_color=Palette.INK,
        ).place(relx=0.5, rely=0.5, anchor="center")
        nav = ctk.CTkFrame(self.rail, fg_color="transparent", corner_radius=0)
        nav.grid(row=2, column=0, pady=(30, 0), sticky="n")
        self.nav_buttons = {}
        for text, command in (
            ("工作台", self.show_workbench),
            ("日志", self.open_console),
            ("帮助", self.show_guide),
            ("设置", self.show_settings),
        ):
            button = ctk.CTkButton(
                nav, text=text, width=46, height=36,
                font=self.fonts.font(9, "bold", mono=True),
                command=command, **flat_button_kwargs("ghost"),
            )
            button.pack(pady=5)
            self.nav_buttons[text] = button

        bottom = ctk.CTkFrame(self.rail, fg_color="transparent", corner_radius=0)
        bottom.grid(row=3, column=0, pady=(0, 18))
        self.rail_dot = ctk.CTkLabel(
            bottom, text="●", font=self.fonts.font(11), text_color=Palette.SUCCESS,
        )
        self.rail_dot.pack()
        ctk.CTkLabel(
            bottom, text="LOCAL", font=self.fonts.font(8, "bold", mono=True),
            text_color=Palette.MUTED,
        ).pack(pady=(2, 0))

    def _build_header(self):
        header = ctk.CTkFrame(self.content, fg_color="transparent", height=58, corner_radius=0)
        header.grid(row=0, column=0, sticky="ew")
        header.grid_columnconfigure(1, weight=1)

        mark = ctk.CTkFrame(header, fg_color="transparent", corner_radius=0)
        mark.grid(row=0, column=0, sticky="w")
        mark.grid_columnconfigure(1, weight=1)
        if self._logo_images.get("header"):
            # Keep the mark's own aspect ratio; squeezing the lockup into a
            # square box made it look like a smudge.
            ctk.CTkLabel(
                mark, image=self._logo_images["header"], text="", width=90, height=56,
            ).grid(row=0, column=0, rowspan=2, sticky="w", padx=(0, 12))
        ctk.CTkLabel(
            mark, text="PULSES LOOM", font=self.fonts.font(22, "bold", mono=True),
            text_color=Palette.INK, anchor="w",
        ).grid(row=0, column=1, sticky="w")
        ctk.CTkLabel(
            mark, text="PULSES0 STUDIO  /  TaCZ WORKBENCH", anchor="w",
            font=self.fonts.font(9, "bold", mono=True), text_color=Palette.MUTED,
        ).grid(row=1, column=1, sticky="w", pady=(0, 2))

        right = ctk.CTkFrame(header, fg_color="transparent", corner_radius=0)
        right.grid(row=0, column=2, sticky="e")
        status_pill = ctk.CTkFrame(
            right, fg_color=Palette.SURFACE, border_width=1,
            border_color=Palette.HAIRLINE, corner_radius=12, height=26,
        )
        status_pill.pack(side="left", padx=(0, 12))
        self.header_dot = ctk.CTkLabel(
            status_pill, text="●", font=self.fonts.font(9), text_color=Palette.SUCCESS,
        )
        self.header_dot.pack(side="left", padx=(10, 4), pady=4)
        self.header_status = ctk.CTkLabel(
            status_pill, text="READY / LOCAL", font=self.fonts.font(8, "bold", mono=True),
            text_color=Palette.INK_SOFT,
        )
        self.header_status.pack(side="left", padx=(0, 10), pady=4)
        ctk.CTkLabel(
            right, text=f"v{self.app_version}", font=self.fonts.font(9, "normal", mono=True),
            text_color=Palette.MUTED,
        ).pack(side="left")
        self.theme_badge = ctk.CTkLabel(
            right, text=self.theme_name.upper(), font=self.fonts.font(8, "bold", mono=True),
            text_color=Palette.MUTED_LIGHT,
        )
        self.theme_badge.pack(side="left", padx=(9, 0))

        hairline(self.content).grid(row=1, column=0, sticky="ew", pady=(10, 0))

    def _build_hero(self):
        hero = ctk.CTkFrame(self.content, fg_color="transparent", corner_radius=0)
        hero.grid(row=2, column=0, sticky="ew", pady=(18, 14))
        hero.grid_columnconfigure(0, weight=1)
        title_row = ctk.CTkFrame(hero, fg_color="transparent", corner_radius=0)
        title_row.grid(row=0, column=0, sticky="w")
        seal = ctk.CTkFrame(title_row, width=28, height=28, fg_color=Palette.SIGNAL, corner_radius=2)
        seal.grid(row=0, column=0, sticky="w", padx=(0, 10))
        seal.grid_propagate(False)
        ctk.CTkLabel(
            seal, text="P", font=self.fonts.font(14, "bold", mono=True),
            text_color=Palette.SURFACE,
        ).place(relx=0.5, rely=0.5, anchor="center")
        ctk.CTkLabel(
            title_row, text="让每一把枪，恰如其分地出现。", anchor="w",
            font=self.fonts.font(22, "bold", cjk=True), text_color=Palette.INK,
        ).grid(row=0, column=1, sticky="w")
        ctk.CTkLabel(
            hero, text="扫描 · 核对 · 生成。所有计算留在本地，结果保持 TaCZ 原格式。", anchor="w",
            font=self.fonts.font(11, cjk=True), text_color=Palette.MUTED,
        ).grid(row=1, column=0, sticky="w", padx=(38, 0), pady=(3, 0))
        self.step_rail = StepRail(hero, self.fonts)
        self.step_rail.grid(row=0, column=1, rowspan=2, sticky="e", padx=(12, 0))

    def _build_body(self):
        body = ctk.CTkFrame(self.content, fg_color="transparent", corner_radius=0)
        body.grid(row=3, column=0, sticky="nsew")
        body.grid_columnconfigure(0, weight=5, minsize=520)
        body.grid_columnconfigure(1, weight=4, minsize=380)
        body.grid_rowconfigure(0, weight=1)
        self.body = body

        left = ctk.CTkFrame(body, fg_color="transparent", corner_radius=0)
        left.grid(row=0, column=0, sticky="nsew", padx=(0, 12))
        left.grid_columnconfigure(0, weight=1)

        right = ctk.CTkFrame(body, fg_color="transparent", corner_radius=0)
        right.grid(row=0, column=1, sticky="nsew")
        right.grid_columnconfigure(0, weight=1)

        self._build_target_card(left)
        self._build_content_card(left)
        self._build_left_footer(left)
        self._build_status_card(right)
        self._build_activity_card(right)

    def _label(self, master, text, size=10, weight="normal", mono=False, cjk=True, color=None, anchor="w", height=18):
        return ctk.CTkLabel(
            master, text=text, anchor=anchor, height=height,
            font=self.fonts.font(size, weight, mono=mono, cjk=cjk),
            text_color=color or Palette.MUTED,
        )

    def _build_target_card(self, parent):
        card = TechCard(parent, self.fonts)
        card.grid(row=0, column=0, sticky="ew")
        inner = card.inner
        head = ctk.CTkFrame(inner, fg_color="transparent", corner_radius=0)
        head.grid(row=0, column=0, sticky="ew", pady=(0, 8))
        head.grid_columnconfigure(0, weight=1)
        SectionHeader(head, self.fonts, "01", "目标与输出").grid(row=0, column=0, sticky="ew")
        self.start_button = RaisedButton(
            head, self.fonts, "开始生成  ↗", self.start_processing,
            width=236, height=54, font_size=14, kind="signal",
        )
        self.start_button.grid(row=0, column=1, sticky="e", padx=(12, 10))

        row = ctk.CTkFrame(inner, fg_color="transparent", corner_radius=0)
        row.grid(row=1, column=0, sticky="ew")
        row.grid_columnconfigure(1, weight=1)
        row.grid_columnconfigure(3, weight=1)

        self._label(row, "SAVE / 存档", 9, "bold", mono=True).grid(row=0, column=0, sticky="w", padx=(0, 8))
        self.save_combo = self._combo(row, self.current_save, [], self.on_save_selected)
        self.save_combo.configure(width=112)
        self.save_combo.grid(row=0, column=1, sticky="ew", padx=(0, 10))
        self._label(row, "PACK / 数据包", 9, "bold", mono=True).grid(row=0, column=2, sticky="w", padx=(0, 8))
        self.datapack_combo = self._combo(row, self.current_datapack, [CREATE_DATAPACK_LABEL], self.on_datapack_selected)
        self.datapack_combo.configure(width=152)
        self.datapack_combo.grid(row=0, column=3, sticky="ew", padx=(0, 8))

        # NRG is a named preset, not an unlabeled tiny toggle.
        preset = ctk.CTkFrame(
            inner, fg_color=Palette.SURFACE_ALT, border_width=1,
            border_color=Palette.HAIRLINE, corner_radius=RADIUS_SM,
        )
        preset.grid(row=2, column=0, sticky="ew", pady=(6, 0))
        preset.grid_columnconfigure(1, weight=1)
        ctk.CTkLabel(
            preset, text="NRG 适配", anchor="w", height=20,
            font=self.fonts.font(10, "bold", cjk=True), text_color=Palette.INK,
        ).grid(row=0, column=0, sticky="w", padx=(12, 8), pady=7)
        self.nrg_hint = ctk.CTkLabel(
            preset, text="Summit / nrg_maincontrol", anchor="w", height=18,
            font=self.fonts.font(9, mono=True, cjk=True), text_color=Palette.MUTED,
        )
        self.nrg_hint.grid(row=0, column=1, sticky="w", pady=7)
        self.nrg_checkbox = ctk.CTkSwitch(
            preset, text="开启", width=102, height=30,
            switch_width=42, switch_height=22,
            border_width=1, border_color=Palette.HAIRLINE_STRONG,
            font=self.fonts.font(10, "bold", cjk=True),
            variable=self.nrg_var, command=self.on_nrg_toggled,
            fg_color=Palette.HAIRLINE_STRONG, progress_color=Palette.INK,
            button_color=Palette.SURFACE, button_hover_color=Palette.SURFACE,
            text_color=Palette.INK_SOFT,
        )
        self.nrg_checkbox.grid(row=0, column=2, sticky="e", padx=(8, 10), pady=7)

        self.create_frame = ctk.CTkFrame(inner, fg_color="transparent", corner_radius=0)
        self.create_frame.grid(row=3, column=0, sticky="ew", pady=(10, 0))
        self.create_frame.grid_columnconfigure(1, weight=1)
        self._label(self.create_frame, "新数据包名称", 10, cjk=True).grid(row=0, column=0, sticky="w", padx=(0, 8))
        self.datapack_name_entry = ctk.CTkEntry(
            self.create_frame, textvariable=self.custom_datapack_name, height=34,
            font=self.fonts.font(11), fg_color=Palette.SURFACE_ALT,
            border_color=Palette.HAIRLINE, text_color=Palette.INK,
        )
        self.datapack_name_entry.grid(row=0, column=1, sticky="ew", padx=(0, 8))
        ctk.CTkButton(
            self.create_frame, text="创建", width=70, height=34,
            font=self.fonts.font(11, "bold"), command=self.create_new_datapack,
            **flat_button_kwargs("secondary"),
        ).grid(row=0, column=2)
        self.create_frame.grid_remove()

        output_row = ctk.CTkFrame(inner, fg_color="transparent", corner_radius=0)
        output_row.grid(row=4, column=0, sticky="ew", pady=(6, 0))
        output_row.grid_columnconfigure(0, weight=1)
        self.output_path_label = self._label(
            output_row, "输出路径将在选择数据包后显示。", 9, mono=True, cjk=False,
            color=Palette.MUTED_LIGHT,
        )
        self.output_path_label.grid(row=0, column=0, sticky="w")
        self.workspace_button = ctk.CTkButton(
            output_row, text="选择整合包目录…", width=126, height=30,
            font=self.fonts.font(10, "bold", cjk=True), command=self.choose_workspace,
            **flat_button_kwargs("ghost"),
        )
        self.workspace_button.grid(row=0, column=1, sticky="e", padx=(8, 0))

    def _build_content_card(self, parent):
        card = TechCard(parent, self.fonts)
        card.grid(row=1, column=0, sticky="ew", pady=(6, 0))
        inner = card.inner
        head = ctk.CTkFrame(inner, fg_color="transparent", corner_radius=0)
        head.grid(row=0, column=0, sticky="ew", pady=(0, 8))
        head.grid_columnconfigure(0, weight=1)
        SectionHeader(head, self.fonts, "02", "生成内容").grid(row=0, column=0, sticky="ew")
        ctk.CTkButton(
            head, text="枪包清单  ↗", width=96, height=30,
            font=self.fonts.font(10, "bold", cjk=True), command=self.open_inventory,
            **flat_button_kwargs("ghost"),
        ).grid(row=0, column=1, sticky="e", padx=(0, 6))
        # Advanced/global options now live on the Settings page.

        grid = ctk.CTkFrame(inner, fg_color="transparent", corner_radius=0)
        grid.grid(row=1, column=0, sticky="ew")
        grid.grid_columnconfigure(0, weight=1)
        grid.grid_columnconfigure(1, weight=1)
        toggles = (
            ("枪械主表", "全部枪械，写入弹药与开火模式", self.generate_guns_var),
            ("类型附表", "rifle / dmr / smg … 分表", self.generate_type_tables_var),
            ("配件副表", "按 scope / grip … 与权重生成", self.generate_attachment_var),
            ("近战武器表", "lrtactical 近战与投掷物", self.generate_melee_var),
        )
        for index, (title, detail, variable) in enumerate(toggles):
            row, col = divmod(index, 2)
            ToggleRow(grid, self.fonts, title, detail, variable).grid(
                row=row, column=col, sticky="ew",
                padx=(0, 12) if col == 0 else (12, 0),
                pady=(0, 8) if row == 0 else (8, 0),
            )

        self.estimate_label = self._label(
            inner, "输出：tacz_gun.json  +  类型附表  +  配件副表  +  melee.json", 9,
            mono=True, cjk=False, color=Palette.MUTED_LIGHT,
        )
        self.estimate_label.grid(row=2, column=0, sticky="w", pady=(2, 0))

    def _build_safe_note(self, parent):
        note = ctk.CTkFrame(
            parent, fg_color=Palette.SURFACE_ALT, border_width=1,
            border_color=Palette.HAIRLINE, corner_radius=RADIUS_MD, height=46,
        )
        note.grid(row=3, column=0, sticky="ew", pady=(10, 0))
        note.grid_propagate(False)
        note.grid_columnconfigure(1, weight=1)
        ctk.CTkLabel(
            note, text="SAFE", width=52, height=18, anchor="w",
            font=self.fonts.font(9, "bold", mono=True), text_color=Palette.SIGNAL,
        ).grid(row=0, column=0, sticky="w", padx=(12, 4), pady=13)
        ctk.CTkLabel(
            note, text="重复包只提示，不自动删除源文件。", anchor="w", height=18,
            font=self.fonts.font(10, cjk=True), text_color=Palette.INK_SOFT,
        ).grid(row=0, column=1, sticky="w", pady=13)

    def _build_left_footer(self, parent):
        parent.grid_rowconfigure(2, weight=1)
        footer = ctk.CTkFrame(parent, fg_color="transparent", corner_radius=0)
        footer.grid(row=2, column=0, sticky="sw", pady=(6, 0))
        footer.grid_columnconfigure(0, weight=1)
        hairline(footer, color=Palette.HAIRLINE).grid(row=0, column=0, sticky="ew", pady=(0, 5))
        ctk.CTkLabel(
            footer, text="PULSES0 STUDIO  ·  LOCAL ONLY  ·  NO DATA LEAVES THIS MACHINE",
            anchor="w", height=15, font=self.fonts.font(9, "bold", mono=True),
            text_color=Palette.MUTED,
        ).grid(row=1, column=0, sticky="w")

    def _build_status_card(self, parent):
        card = TechCard(parent, self.fonts, padding=14)
        card.grid(row=0, column=0, sticky="ew")
        inner = card.inner
        SectionHeader(inner, self.fonts, "03", "运行状态").grid(
            row=0, column=0, sticky="ew", pady=(0, 8)
        )
        self.stage_label = self._label(
            inner, "STANDBY / 0 PACKS", 9, "bold", mono=True, cjk=False,
            color=Palette.MUTED_LIGHT,
        )
        self.stage_label.grid(row=1, column=0, sticky="w")
        self.status_label = ctk.CTkLabel(
            inner, text="等待开始", anchor="w", font=self.fonts.font(21, "bold", cjk=True),
            text_color=Palette.INK,
        )
        self.status_label.grid(row=2, column=0, sticky="w", pady=(3, 2))
        self.current_label = self._label(inner, "当前 · 无", 9, cjk=True, color=Palette.MUTED)
        self.current_label.grid(row=3, column=0, sticky="w")

        progress_row = ctk.CTkFrame(inner, fg_color="transparent", corner_radius=0)
        progress_row.grid(row=4, column=0, sticky="ew", pady=(12, 4))
        progress_row.grid_columnconfigure(0, weight=1)
        self.progress_bar = ctk.CTkProgressBar(
            progress_row, height=6, corner_radius=3,
            fg_color=Palette.SURFACE_SUNKEN, progress_color=Palette.SIGNAL,
        )
        self.progress_bar.grid(row=0, column=0, sticky="ew")
        self.progress_bar.set(0)
        self.progress_value = self._label(
            progress_row, "0%", 9, "bold", mono=True, cjk=False, color=Palette.MUTED,
        )
        self.progress_value.grid(row=0, column=1, padx=(10, 0))
        self.package_label = self._label(
            inner, "包 0 / 0", 9, mono=True, cjk=True, color=Palette.MUTED_LIGHT,
        )
        self.package_label.grid(row=5, column=0, sticky="w")

        metrics = ctk.CTkFrame(inner, fg_color="transparent", corner_radius=0)
        metrics.grid(row=6, column=0, sticky="ew", pady=(14, 0))
        for index in range(3):
            metrics.grid_columnconfigure(index, weight=1, uniform="metric")
        self.metric_guns = MetricCard(metrics, self.fonts, "FIREARMS", "枪械", Palette.INK)
        self.metric_guns.grid(row=0, column=0, sticky="ew", padx=(0, 5))
        self.metric_attachments = MetricCard(metrics, self.fonts, "ATTACH", "配件", Palette.INK)
        self.metric_attachments.grid(row=0, column=1, sticky="ew", padx=5)
        self.metric_melee = MetricCard(metrics, self.fonts, "MELEE", "近战", Palette.INK)
        self.metric_melee.grid(row=0, column=2, sticky="ew", padx=(5, 0))

        self.elapsed_label = self._label(
            inner, "ELAPSED 00:00", 10, mono=True, cjk=False, color=Palette.MUTED,
        )
        self.elapsed_label.grid(row=7, column=0, sticky="w", pady=(10, 0))

    def _build_activity_card(self, parent):
        card = TechCard(parent, self.fonts, padding=14)
        card.grid(row=1, column=0, sticky="nsew", pady=(12, 0))
        parent.grid_rowconfigure(1, weight=1)
        inner = card.inner
        inner.grid_rowconfigure(1, weight=1)

        head = ctk.CTkFrame(inner, fg_color="transparent", corner_radius=0)
        head.grid(row=0, column=0, sticky="ew", pady=(0, 4))
        head.grid_columnconfigure(0, weight=1)
        SectionHeader(head, self.fonts, "LIVE", "最近活动").grid(row=0, column=0, sticky="ew")
        ctk.CTkButton(
            head, text="控制台  ↗", width=116, height=34,
            font=self.fonts.font(10, "bold", cjk=True), command=self.open_console,
            **flat_button_kwargs("ghost"),
        ).grid(row=0, column=1, sticky="e")

        self.activity_text = ctk.CTkTextbox(
            inner, height=48, fg_color=Palette.SURFACE_ALT, border_width=0,
            corner_radius=RADIUS_SM, font=self.fonts.font(10, mono=True), text_color=Palette.INK_SOFT,
            activate_scrollbars=False, wrap="word",
        )
        self.activity_text.grid(row=1, column=0, sticky="nsew")
        self.activity_text.configure(state="disabled")
        self._write_activity("Pulses Loom workbench ready.")
        self._write_activity("等待目标选择。")

        ctk.CTkLabel(
            inner, text="Ctrl + `  打开完整控制台", anchor="w", height=16,
            font=self.fonts.font(9, mono=True, cjk=True), text_color=Palette.MUTED_LIGHT,
        ).grid(row=2, column=0, sticky="w", pady=(3, 0))

    def _build_command_bar(self):
        bar = ctk.CTkFrame(
            self.content, fg_color=Palette.SURFACE, corner_radius=RADIUS_MD,
            border_width=1, border_color=Palette.HAIRLINE, height=56,
        )
        bar.grid(row=4, column=0, sticky="ew", pady=(12, 0))
        bar.grid_columnconfigure(2, weight=1)
        bar.grid_propagate(False)

        left = ctk.CTkFrame(bar, fg_color="transparent", corner_radius=0)
        left.grid(row=0, column=0, sticky="w", padx=(14, 18), pady=9)
        self.command_dot = ctk.CTkLabel(
            left, text="●", font=self.fonts.font(11), text_color=Palette.SUCCESS,
        )
        self.command_dot.pack(side="left", padx=(0, 7))
        labels = ctk.CTkFrame(left, fg_color="transparent", corner_radius=0)
        labels.pack(side="left")
        self.command_status = ctk.CTkLabel(
            labels, text="READY", anchor="w", height=18,
            font=self.fonts.font(10, "bold", mono=True), text_color=Palette.INK,
        )
        self.command_status.pack(anchor="w")
        self.command_sub = ctk.CTkLabel(
            labels, text="选择目标后开始生成", anchor="w", height=16,
            font=self.fonts.font(9, cjk=True), text_color=Palette.MUTED,
        )
        self.command_sub.pack(anchor="w", pady=(0, 0))
        self.status_bar = self.command_status

        self.stop_button = ctk.CTkButton(
            bar, text="停止任务", width=94, height=38, state="disabled",
            font=self.fonts.font(10, "bold", cjk=True), command=self.stop_processing,
            **flat_button_kwargs("secondary"),
        )
        self.stop_button.grid(row=0, column=3, padx=(0, 14))
        self.stop_button.grid_remove()
        self.open_output_button = ctk.CTkButton(
            bar, text="打开输出目录  ↗", width=156, height=38,
            font=self.fonts.font(10, "bold", cjk=True), command=self.open_output_directory,
            **flat_button_kwargs("primary"),
        )
        self.open_output_button.grid(row=0, column=3, padx=(0, 14))
        self.open_output_button.grid_remove()

    def _build_drawer(self):
        self.drawer = SlideDrawer(self.root, self.fonts, width=440, title="CONSOLE")
        body = self.drawer.body
        body.grid_rowconfigure(1, weight=1)
        body.grid_columnconfigure(0, weight=1)

        tabs = ctk.CTkFrame(body, fg_color="transparent", corner_radius=0)
        tabs.grid(row=0, column=0, sticky="ew", padx=16, pady=(14, 8))
        tabs.grid_columnconfigure(0, weight=1)
        self.console_tabs = ctk.CTkSegmentedButton(
            tabs, values=["日志", "问题"], height=32,
            font=self.fonts.font(10, "bold", cjk=True), command=self._switch_console_tab,
            fg_color=Palette.SURFACE_SUNKEN, selected_color=Palette.HAIRLINE_STRONG,
            selected_hover_color=Palette.MUTED_LIGHT, unselected_color=Palette.SURFACE_SUNKEN,
            unselected_hover_color=Palette.HAIRLINE, text_color=Palette.INK_SOFT,
        )
        self.console_tabs.set("日志")
        self.console_tabs.grid(row=0, column=0, sticky="w")
        self.console_count = self._label(tabs, "0 ISSUES", 9, "bold", mono=True, cjk=False, color=Palette.MUTED)
        self.console_count.grid(row=0, column=1, sticky="e")

        self.log_text = self._console_text()
        self.log_text.grid(row=1, column=0, sticky="nsew", padx=14, pady=(0, 8))
        self.log_text.tag_config("ERROR", foreground="#9E3B32")
        self.log_text.tag_config("WARNING", foreground=Palette.WARNING)
        self.log_text.tag_config("SUCCESS", foreground=Palette.SUCCESS)
        self.log_text.tag_config("INFO", foreground=Palette.CONSOLE_TEXT)

        self.error_text = self._console_text()
        self.error_text.grid(row=1, column=0, sticky="nsew", padx=14, pady=(0, 8))
        self.error_text.grid_remove()
        self.error_text.tag_config("blacklist", foreground=Palette.MUTED)
        self.error_text.tag_config("texture", foreground=Palette.WARNING)
        self.error_text.tag_config("ammo", foreground=Palette.DANGER)
        self.error_text.tag_config("firemode", foreground=Palette.SIGNAL_HOVER)
        self.error_text.tag_config("type", foreground=Palette.INFO)
        self.error_text.tag_config("multiple", foreground=Palette.DANGER)
        self.error_text.tag_config("duplicate", foreground=Palette.SIGNAL_HOVER)
        self.error_text.tag_config("supplement", foreground=Palette.INFO)
        self.error_text.tag_config("melee_blacklist", foreground=Palette.WARNING)

        footer = ctk.CTkFrame(body, fg_color="transparent", corner_radius=0)
        footer.grid(row=2, column=0, sticky="ew", padx=14, pady=(0, 14))
        footer.grid_columnconfigure(0, weight=1)
        self.console_hint = self._label(
            footer, "Ctrl + C 复制选中文本  ·  Esc 关闭", 9, mono=True, cjk=True,
            color=Palette.MUTED_LIGHT,
        )
        self.console_hint.grid(row=0, column=0, sticky="w")
        ctk.CTkButton(
            footer, text="清空", width=64, height=30, font=self.fonts.font(10, cjk=True),
            command=self.clear_log, **flat_button_kwargs("secondary"),
        ).grid(row=0, column=1)

    def _build_advanced_drawer(self):
        self.advanced_drawer = SlideDrawer(self.root, self.fonts, width=440, title="ADVANCED")
        body = self.advanced_drawer.body
        body.grid_columnconfigure(0, weight=1)
        body.grid_rowconfigure(2, weight=1)

        head = ctk.CTkFrame(body, fg_color="transparent", corner_radius=0)
        head.grid(row=0, column=0, sticky="ew", padx=18, pady=(18, 6))
        head.grid_columnconfigure(0, weight=1)
        ctk.CTkLabel(
            head, text="高级设置", anchor="w", height=28,
            font=self.fonts.font(20, "bold", cjk=True), text_color=Palette.INK,
        ).grid(row=0, column=0, sticky="w")
        ctk.CTkLabel(
            head, text="默认值已经适合大多数整合包。只在需要排错或自定义时调整。", anchor="w",
            height=18, font=self.fonts.font(10, cjk=True), text_color=Palette.MUTED,
        ).grid(row=1, column=0, sticky="w", pady=(1, 0))

        panel = ctk.CTkFrame(
            body, fg_color=Palette.SURFACE_ALT, border_width=1,
            border_color=Palette.HAIRLINE, corner_radius=RADIUS_MD,
        )
        panel.grid(row=1, column=0, sticky="ew", padx=18, pady=(10, 0))
        panel.grid_columnconfigure(1, weight=1)

        self._label(panel, "THREADS / 线程", 9, "bold", mono=True, height=20).grid(
            row=0, column=0, sticky="w", padx=(14, 12), pady=(14, 6)
        )
        self.thread_selector = ctk.CTkSegmentedButton(
            panel, values=["2", "4", "6", "8"], variable=self.thread_count_var,
            height=30, font=self.fonts.font(10, "bold", mono=True),
            fg_color=Palette.SURFACE_SUNKEN, selected_color=Palette.HAIRLINE_STRONG,
            selected_hover_color=Palette.MUTED_LIGHT, unselected_color=Palette.SURFACE_SUNKEN,
            unselected_hover_color=Palette.HAIRLINE, text_color=Palette.INK_SOFT,
        )
        self.thread_selector.grid(row=0, column=1, sticky="w", pady=(14, 6))

        self._label(panel, "BLACKLIST / 黑名单", 9, "bold", mono=True, height=20).grid(
            row=1, column=0, sticky="w", padx=(14, 12), pady=4
        )
        bl = ctk.CTkFrame(panel, fg_color="transparent", corner_radius=0)
        bl.grid(row=1, column=1, sticky="ew", padx=(0, 14), pady=4)
        bl.grid_columnconfigure(0, weight=1)
        self.blacklist_entry = ctk.CTkEntry(
            bl, textvariable=self.blacklist_file_var, height=30,
            font=self.fonts.font(9, mono=True, cjk=False),
            fg_color=Palette.SURFACE, border_color=Palette.HAIRLINE,
            text_color=Palette.INK_SOFT,
        )
        self.blacklist_entry.grid(row=0, column=0, sticky="ew", padx=(0, 6))
        ctk.CTkButton(
            bl, text="浏览", width=52, height=30, font=self.fonts.font(9, cjk=True),
            command=self.browse_blacklist_file, **flat_button_kwargs("secondary"),
        ).grid(row=0, column=1, padx=(0, 4))
        ctk.CTkButton(
            bl, text="重置", width=52, height=30, font=self.fonts.font(9, cjk=True),
            command=self.reset_blacklist_file, **flat_button_kwargs("ghost"),
        ).grid(row=0, column=2)

        self._label(panel, "BEHAVIOUR / 行为", 9, "bold", mono=True, height=20).grid(
            row=2, column=0, sticky="nw", padx=(14, 12), pady=(10, 14)
        )
        opts = ctk.CTkFrame(panel, fg_color="transparent", corner_radius=0)
        opts.grid(row=2, column=1, sticky="w", padx=(0, 14), pady=(10, 14))
        ctk.CTkSwitch(
            opts, text="lrtactical 适配", variable=self.lrtactical_var,
            font=self.fonts.font(10, cjk=True), progress_color=Palette.INK,
            fg_color=Palette.HAIRLINE_STRONG, button_color=Palette.SURFACE,
            text_color=Palette.INK_SOFT, width=130, height=24,
            switch_width=34, switch_height=18,
            border_width=1, border_color=Palette.HAIRLINE_STRONG,
        ).pack(anchor="w")
        ctk.CTkSwitch(
            opts, text="完成后打开主表", variable=self.open_files_var,
            font=self.fonts.font(10, cjk=True), progress_color=Palette.INK,
            fg_color=Palette.HAIRLINE_STRONG, button_color=Palette.SURFACE,
            text_color=Palette.INK_SOFT, width=150, height=24,
            switch_width=34, switch_height=18,
            border_width=1, border_color=Palette.HAIRLINE_STRONG,
        ).pack(anchor="w", pady=(8, 0))

        note = ctk.CTkFrame(
            body, fg_color=Palette.SURFACE_ALT, border_width=1,
            border_color=Palette.HAIRLINE, corner_radius=RADIUS_MD,
        )
        note.grid(row=2, column=0, sticky="nsew", padx=18, pady=(14, 0))
        note.grid_columnconfigure(0, weight=1)
        ctk.CTkLabel(
            note, text="SAFE BY DEFAULT", anchor="w", height=18,
            font=self.fonts.font(9, "bold", mono=True), text_color=Palette.SIGNAL,
        ).grid(row=0, column=0, sticky="w", padx=14, pady=(14, 2))
        ctk.CTkLabel(
            note, text="重复包检测只给出候选组，不自动删除源文件。\n旧解压兼容模式仅通过 CLI 暴露，避免误触。",
            anchor="w", justify="left", height=48,
            font=self.fonts.font(10, cjk=True), text_color=Palette.INK_SOFT,
        ).grid(row=1, column=0, sticky="w", padx=14, pady=(0, 12))

        footer = ctk.CTkFrame(body, fg_color="transparent", corner_radius=0)
        footer.grid(row=3, column=0, sticky="ew", padx=18, pady=16)
        footer.grid_columnconfigure(0, weight=1)
        ctk.CTkButton(
            footer, text="完成", width=110, height=38,
            font=self.fonts.font(11, "bold", cjk=True),
            command=self.advanced_drawer.close, **flat_button_kwargs("primary"),
        ).grid(row=0, column=1, sticky="e")

    def _build_inventory_drawer(self):
        self.inventory_drawer = SlideDrawer(self.root, self.fonts, width=520, title="PACKS")
        body = self.inventory_drawer.body
        body.grid_columnconfigure(0, weight=1)
        body.grid_rowconfigure(2, weight=1)

        head = ctk.CTkFrame(body, fg_color="transparent", corner_radius=0)
        head.grid(row=0, column=0, sticky="ew", padx=18, pady=(18, 6))
        head.grid_columnconfigure(0, weight=1)
        ctk.CTkLabel(
            head, text="枪包清单", anchor="w", height=28,
            font=self.fonts.font(20, "bold", cjk=True), text_color=Palette.INK,
        ).grid(row=0, column=0, sticky="w")
        self.inventory_summary = self._label(
            head, "尚未读取工作区", 10, mono=False, cjk=True, color=Palette.MUTED,
        )
        self.inventory_summary.grid(row=1, column=0, sticky="w", pady=(1, 0))

        toolbar = ctk.CTkFrame(body, fg_color="transparent", corner_radius=0)
        toolbar.grid(row=1, column=0, sticky="ew", padx=18, pady=(10, 0))
        toolbar.grid_columnconfigure(0, weight=1)
        self.inventory_scan_button = ctk.CTkButton(
            toolbar, text="扫描预检", width=104, height=34,
            font=self.fonts.font(10, "bold", cjk=True), command=self.scan_inventory,
            **flat_button_kwargs("primary"),
        )
        self.inventory_scan_button.grid(row=0, column=0, sticky="w")
        ctk.CTkButton(
            toolbar, text="刷新列表", width=92, height=34,
            font=self.fonts.font(10, cjk=True), command=self._refresh_inventory,
            **flat_button_kwargs("secondary"),
        ).grid(row=0, column=1, sticky="e", padx=(6, 0))

        self.inventory_text = ctk.CTkTextbox(
            body, fg_color=Palette.CONSOLE, border_width=1,
            border_color=Palette.HAIRLINE, corner_radius=RADIUS_SM,
            font=self.fonts.font(10, mono=True), text_color=Palette.CONSOLE_TEXT,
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
            font=self.fonts.font(9, cjk=True), text_color=Palette.MUTED,
        ).grid(row=0, column=0, sticky="w")
        ctk.CTkButton(
            footer, text="关闭", width=90, height=34,
            font=self.fonts.font(10, "bold", cjk=True),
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
        self.inventory_scan_button.configure(state="disabled", text="扫描中…")
        self.inventory_summary.configure(text="正在扫描枪包，不写入文件…")

        def work():
            try:
                summary = self.backend.scan(
                    threads=int(self.thread_count_var.get()),
                    lrtactical=self.lrtactical_var.get(),
                )
                self._ui(lambda: self._show_inventory_scan(summary))
            except Exception as exc:
                self._ui(lambda: self._inventory_scan_failed(str(exc)))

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

    def _console_text(self):
        return ctk.CTkTextbox(
            self.drawer.body, fg_color=Palette.CONSOLE, border_width=1,
            border_color=Palette.HAIRLINE, corner_radius=RADIUS_SM, font=self.fonts.font(9, mono=True),
            text_color=Palette.CONSOLE_TEXT,
            scrollbar_button_color=Palette.CONSOLE_LINE,
            scrollbar_button_hover_color="Palette.CONSOLE_LINE",
            wrap="word",
        )

    def _combo(self, master, variable, values, command):
        return ctk.CTkComboBox(
            master, variable=variable, values=values, command=command,
            height=36, font=self.fonts.font(11, cjk=True),
            fg_color=Palette.SURFACE_ALT, border_color=Palette.HAIRLINE,
            button_color=Palette.SURFACE_ALT, button_hover_color=Palette.SURFACE_SUNKEN,
            dropdown_fg_color=Palette.SURFACE, dropdown_hover_color=Palette.SURFACE_SUNKEN,
            dropdown_text_color=Palette.INK, text_color=Palette.INK,
            dropdown_font=self.fonts.font(11, cjk=True),
            state="readonly",
        )

    def _bind_shortcuts(self):
        self.root.bind("<Control-Return>", lambda _e: self.start_processing())
        self.root.bind("<Control-l>", lambda _e: self.open_console())
        self.root.bind("<Control-L>", lambda _e: self.open_console())
        def close_drawers(_event=None):
            if self.drawer.is_open:
                self.drawer.close()
            if self.advanced_drawer.is_open:
                self.advanced_drawer.close()

        self.root.bind("<Escape>", close_drawers)

    def _center_window(self):
        self.root.update_idletasks()
        screen_w = self.root.winfo_screenwidth()
        screen_h = self.root.winfo_screenheight()
        width = min(1200, max(1000, screen_w - 80))
        height = min(780, max(760, screen_h - 20))
        x = max(0, (screen_w - width) // 2)
        y = max(0, (screen_h - height) // 2)
        self.root.geometry(f"{width}x{height}+{x}+{y}")

    # ------------------------------------------------------------- feedback
    def _write_activity(self, line: str):
        self._preview_lines.append(line)
        self._preview_lines = self._preview_lines[-6:]
        text = "\n".join(self._preview_lines)
        self.activity_text.configure(state="normal")
        self.activity_text.delete("1.0", "end")
        self.activity_text.insert("1.0", text)
        self.activity_text.configure(state="disabled")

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

    def _set_header_state(self, state: str, color: str):
        try:
            self.header_status.configure(text=state)
            self.header_dot.configure(text_color=color)
            self.rail_dot.configure(text_color=color)
        except Exception:
            pass

    def _set_step(self, index: int):
        try:
            self.step_rail.set_active(index)
        except Exception:
            pass

    def _set_stage(self, text: str):
        try:
            self.stage_label.configure(text=text)
        except Exception:
            pass

    def _set_progress(self, done: int, total: int):
        self.total_processed = max(0, done)
        self.total_packages = max(0, total)
        value = (done / total) if total else 0
        try:
            self.progress_bar.set(min(1.0, max(0.0, value)))
            self.progress_value.configure(text=f"{int(round(value * 100))}%")
            self.package_label.configure(text=f"包 {done} / {total}")
        except Exception:
            pass

    def _set_metrics(self, guns: int, attachments: int, melee: int):
        try:
            self.metric_guns.set_value(guns)
            self.metric_attachments.set_value(attachments)
            self.metric_melee.set_value(melee)
        except Exception:
            pass

    def _start_pulse(self):
        self._pulse_token += 1
        token = self._pulse_token

        def tick():
            if token != self._pulse_token or not self.is_processing:
                return
            self._pulse_state = not self._pulse_state
            colour = Palette.SUCCESS if self._pulse_state else "#6F9A7D"
            try:
                self.command_dot.configure(text_color=colour)
                self.header_dot.configure(text_color=colour)
            except Exception:
                pass
            self.root.after(680, tick)

        tick()

    def _stop_pulse(self):
        self._pulse_token += 1
        try:
            self.command_dot.configure(text_color=Palette.SUCCESS)
            self.header_dot.configure(text_color=Palette.SUCCESS)
            self.rail_dot.configure(text_color=Palette.SUCCESS)
        except Exception:
            pass

    # ----------------------------------------------------------- data lists
    def _apply_nrg_settings(self, show_warning=False):
        saves = self.backend.list_saves()
        if "Summit" not in saves:
            self.nrg_var.set(False)
            self.nrg_mode = False
            try:
                self.nrg_hint.configure(text="未检测到 Summit，使用手动选择")
            except Exception:
                pass
            try:
                self.nrg_checkbox.configure(text="关闭", state="disabled")
            except Exception:
                pass
            if show_warning:
                self.notify("未找到 Summit 存档，NRG 适配已关闭", "WARNING")
            return
        self.current_save.set("Summit")
        datapacks = self.backend.list_datapacks("Summit")
        if "nrg_maincontrol" not in datapacks:
            self.nrg_var.set(False)
            self.nrg_mode = False
            try:
                self.nrg_hint.configure(text="未检测到 nrg_maincontrol")
            except Exception:
                pass
            try:
                self.nrg_checkbox.configure(text="关闭", state="disabled")
            except Exception:
                pass
            if show_warning:
                self.notify("未找到 nrg_maincontrol，NRG 适配已关闭", "WARNING")
            return
        self.current_datapack.set("nrg_maincontrol")
        try:
            self.nrg_hint.configure(text="Summit / nrg_maincontrol")
            self.nrg_checkbox.configure(text="开启", state="normal")
        except Exception:
            pass
        self.datapacks_list = datapacks
        saves_dir = self.backend.saves_root
        self.gun_main_output_dir = os.path.join(saves_dir, "Summit", "datapacks", "nrg_maincontrol", "data", "random_game", "loot_tables")
        self.gun_type_output_dir = os.path.join(saves_dir, "Summit", "datapacks", "nrg_maincontrol", "data", "firearms_loot_expansion", "loot_tables")
        self.attachment_output_dir = os.path.join(saves_dir, "Summit", "datapacks", "nrg_maincontrol", "data", "attachments_loot_expansion", "loot_tables")
        self.melee_output_dir = os.path.join(saves_dir, "Summit", "datapacks", "nrg_maincontrol", "data", "random_game", "loot_tables")
        self._set_stage("NRG / SUMMIT")
        self._set_header_state("READY / NRG", Palette.SUCCESS)

    def load_saves_list(self):
        self.saves_list = self.backend.list_saves()
        if not self.saves_list:
            self.save_combo.configure(values=[])
            self.current_save.set("")
            self._label_empty()
            self.start_button.configure(
                state="disabled", fg_color=Palette.SURFACE_SUNKEN,
                hover_color=Palette.SURFACE_SUNKEN, border_width=0,
                text_color=Palette.MUTED, text_color_disabled=Palette.MUTED,
            )
            self.log("未找到任何存档，请选择包含 saves/tacz 的整合包目录。", "WARNING")
            self.status_label.configure(text="未找到存档")
            self.command_status.configure(text="未找到存档")
            self.command_sub.configure(text="请选择包含 saves / tacz 的整合包目录")
            self.open_output_button.grid_remove()
            return
        self.start_button.configure(
            state="normal", fg_color=Palette.SIGNAL, hover_color=Palette.SIGNAL_HOVER,
            text_color=Palette.SURFACE,
        )
        self.save_combo.configure(values=self.saves_list)
        current = self.current_save.get()
        if current not in self.saves_list:
            current = self.saves_list[0]
            self.current_save.set(current)
        self.save_combo.set(current)
        self.load_datapacks_list(current)
        self.update_output_paths()

    def _label_empty(self):
        self.save_combo.set("未找到存档")
        self.datapack_combo.configure(values=[])
        self.datapack_combo.set("未找到数据包")
        self.output_path_label.configure(text="未发现 saves/，请检查运行目录。")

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
        self._set_step(0)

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
        else:
            self.datapack_create_mode = False
            self.create_frame.grid_remove()
            self.update_output_paths()

    def on_nrg_toggled(self):
        if self.nrg_var.get():
            self.nrg_mode = True
            self._apply_nrg_settings(show_warning=True)
            self.load_saves_list()
            self.notify("NRG 适配已开启", "SUCCESS")
        else:
            self.nrg_mode = False
            try:
                self.nrg_checkbox.configure(text="关闭")
            except Exception:
                pass
            self._set_header_state("READY / LOCAL", Palette.SUCCESS)
            self.notify("NRG 适配已关闭", "INFO")

    def choose_workspace(self):
        selected = filedialog.askdirectory(
            title="选择整合包目录（包含 saves / tacz）",
            initialdir=self.workspace_root,
        )
        if not selected:
            return
        tacz = os.path.join(selected, "tacz")
        saves = os.path.join(selected, "saves")
        if not os.path.isdir(tacz):
            self.notify("该目录下没有 tacz 文件夹", "ERROR")
            return
        self.workspace_root = selected
        self.source_dir = tacz
        try:
            workspace = self.backend.set_workspace(selected)
        except Exception as exc:
            self.notify(str(exc), "ERROR")
            return
        self.blacklist_file_path = self.backend.blacklist_path
        self.blacklist_file_var.set(self.blacklist_file_path)
        self.current_save.set("")
        self.current_datapack.set("")
        self.load_saves_list()
        self.update_output_paths()
        self.log(f"工作区已切换: {selected}", "SUCCESS")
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
        if not save_name:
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
        if save and datapack and datapack != CREATE_DATAPACK_LABEL:
            paths = self.backend.output_paths(save, datapack)
            self.gun_main_output_dir = paths["gun_main"]
            self.gun_type_output_dir = paths["gun_type"]
            self.attachment_output_dir = paths["attachment"]
            self.melee_output_dir = paths["melee"]
            path = self.gun_main_output_dir
            if len(path) <= 70:
                short = path
            else:
                parts = path.replace("\\", "/").split("/")
                short = "…/" + "/".join(parts[-5:])
            self.output_path_label.configure(text=f"OUT  {short}")
            self.command_sub.configure(text=f"{save} / {datapack}")
        elif save:
            self.output_path_label.configure(text="选择一个数据包，或创建一个新的。")

    # -------------------------------------------------------------- logging
    def log(self, message, level="INFO"):
        timestamp = datetime.now().strftime("%H:%M:%S")
        self.log_queue.put((f"[{timestamp}] {message}", level, None, message))
        if self._on_main_thread() and level in ("WARNING", "ERROR", "SUCCESS"):
            self._set_status(message, level)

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

    def _set_status(self, message, level="INFO"):
        clean = " ".join(str(message).split())
        if len(clean) > 74:
            clean = clean[:71] + "…"
        try:
            self.status_label.configure(text=clean)
            self.command_status.configure(text=clean)
        except Exception:
            pass
        if level == "ERROR":
            self._set_header_state("ERROR / CHECK LOG", Palette.DANGER)
            self.command_sub.configure(text="查看控制台中的错误详情")
        elif level == "WARNING":
            self._set_header_state("WARNING", Palette.WARNING)
        elif level == "SUCCESS":
            self._set_header_state("READY / LOCAL", Palette.SUCCESS)
        else:
            self.command_sub.configure(text=clean[:54])

    def add_error_entry(self, gun_id, error_types):
        text = f"{gun_id}   "
        tags = []
        if "黑名单过滤" in error_types:
            text += "黑名单过滤；"
            tags.append("blacklist")
        if "缺少贴图" in error_types:
            text += "贴图缺失；"
            tags.append("texture")
        if "弹药数据缺失" in error_types:
            text += "弹药数据缺失；"
            tags.append("ammo")
        if "弹药数异常" in error_types:
            text += "弹药数异常；"
            tags.append("ammo")
        if "开火模式检测失败" in error_types:
            text += "开火模式检测失败；"
            tags.append("firemode")
        if "类型数据缺失" in error_types:
            text += "类型数据缺失；"
            tags.append("type")
        if not tags:
            tags.append("multiple")
        self.log_queue.put((text, "ERROR_ENTRY", tags))

    def add_melee_blacklist_entry(self, melee_ids):
        for melee_id in melee_ids:
            self.log_queue.put((f"{melee_id}   近战武器/投掷物黑名单过滤；", "MELEE_BLACKLIST", ["melee_blacklist"]))

    def add_duplicate_entry(self, duplicate_info, supplement_packages):
        if duplicate_info:
            groups = sum(len(v) for v in duplicate_info.values())
            copies = sum(sum(len(dup_list) for _, dup_list in groups_) for groups_ in duplicate_info.values())
            self.log_queue.put((f"发现 {groups} 组重复枪包，共 {copies} 个重复副本；安全模式保留全部。", "DUPLICATE", ["duplicate"]))
            for namespace, groups_ in duplicate_info.items():
                for _main_pkg, dup_pkgs in groups_:
                    candidates = [_main_pkg] + list(dup_pkgs)
                    self.log_queue.put((f"  ◆ {namespace}: {len(candidates)} 个候选（未指定主包）", "DUPLICATE", ["duplicate"]))
                    for candidate in candidates:
                        self.log_queue.put((f"      · {os.path.basename(candidate)}", "DUPLICATE", ["duplicate"]))
        if supplement_packages:
            self.log_queue.put((f"发现 {len(supplement_packages)} 个补充包（正常处理）：", "SUPPLEMENT", ["supplement"]))
            for path in supplement_packages:
                self.log_queue.put((f"  ◇ {os.path.basename(path)}", "SUPPLEMENT", ["supplement"]))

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
                    if level in ("ERROR_ENTRY", "DUPLICATE", "SUPPLEMENT", "MELEE_BLACKLIST"):
                        self._add_error_message(message, tags)
                        self._error_count += 1
                        self.console_count.configure(text=f"{self._error_count} ISSUES")
                    else:
                        self._add_log_message(message, level)
                        if level in ("WARNING", "ERROR", "SUCCESS"):
                            self._set_header_state("READY / LOCAL", Palette.SUCCESS if level == "SUCCESS" else (Palette.WARNING if level == "WARNING" else Palette.DANGER))
            except Exception:
                pass
            finally:
                try:
                    self.root.after(80, poll)
                except Exception:
                    pass

        self.root.after(80, poll)

    def _add_log_message(self, message, level):
        self._append_text(self.log_text, message, (level,))
        compact = " ".join(message.split())
        body = re.sub(r"^\[\d{2}:\d{2}:\d{2}\]\s*", "", compact)
        if compact and not re.fullmatch(r"[-=_]{3,}", body):
            self._write_activity(compact)
        try:
            self.log_text.see("end")
        except Exception:
            pass

    def _add_error_message(self, message, tags):
        self._append_text(self.error_text, message, tuple(tags or ()))
        self._write_activity("! " + message)

    def _switch_console_tab(self, value):
        if value == "问题":
            self.log_text.grid_remove()
            self.error_text.grid()
            self.error_text.see("end")
            self.console_hint.configure(text="问题按颜色分类  ·  可复制后反馈")
        else:
            self.error_text.grid_remove()
            self.log_text.grid()
            self.log_text.see("end")
            self.console_hint.configure(text="Ctrl + C 复制选中文本  ·  Esc 关闭")

    def clear_error_entries(self):
        self._clear_text(self.error_text)
        self._error_count = 0
        try:
            self.console_count.configure(text="0 ISSUES")
        except Exception:
            pass

    def clear_log(self, notify=True):
        self._clear_text(self.log_text)
        self.clear_error_entries()
        self._preview_lines = []
        self._write_activity("日志已清空。")
        if notify:
            self.notify("日志已清空", "INFO")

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
            payload = {
                "nav": nav,
                "settings_open": bool(getattr(self, "_settings_open", False)),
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
        for label, button in getattr(self, "nav_buttons", {}).items():
            try:
                button.configure(
                    fg_color=Palette.SURFACE_SUNKEN if label == active else "transparent",
                    text_color=Palette.INK if label == active else Palette.INK_SOFT,
                )
            except Exception:
                pass

    def show_settings(self):
        if self.is_processing:
            self.notify("生成任务进行中，完成后再打开设置", "WARNING")
            return
        if self._settings_open:
            return
        self._settings_open = True
        self._set_nav_active("设置")
        try:
            self.drawer.close()
            self.advanced_drawer.close()
            self.inventory_drawer.close()
        except Exception:
            pass
        width = self._page_width()
        self.settings_page.place(x=width, y=0, relwidth=1, relheight=1)
        self.settings_page.lift()
        self._animate_page(0)
        self._publish_ui_probe()

    def show_workbench(self):
        self._set_nav_active("工作台")
        if not self._settings_open:
            return
        self._settings_open = False
        self._animate_page(self._page_width(), close=True)
        self._publish_ui_probe()

    def _animate_page(self, target_x: int, close: bool = False):
        self._page_anim_token += 1
        token = self._page_anim_token
        try:
            start_x = self.settings_page.winfo_x()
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
                self.settings_page.place_configure(x=x)
            except Exception:
                return
            if i < steps:
                self.root.after(14, lambda: tick(i + 1))
            elif close:
                self.settings_page.place_forget()

        tick()

    def _settings_row(self, parent, label_text: str):
        """One form row: fixed-width label on the left, control right after it.

        Using a horizontal row (instead of a two-column grid) keeps controls
        anchored next to their label even when the panel is very wide.
        """
        row = ctk.CTkFrame(parent, fg_color="transparent", corner_radius=0)
        row.pack(fill="x", pady=3)
        ctk.CTkLabel(
            row, text=label_text, anchor="w", width=112, height=20,
            font=self.fonts.font(10, "bold", cjk=True), text_color=Palette.INK_SOFT,
        ).pack(side="left")
        return row

    def _build_settings_page(self):
        self.settings_page = ctk.CTkFrame(self.page_host, fg_color=Palette.BG, corner_radius=0)
        self.settings_page.grid_columnconfigure(0, weight=1)
        self.settings_page.grid_rowconfigure(1, weight=1)

        header = ctk.CTkFrame(self.settings_page, fg_color="transparent", corner_radius=0)
        header.grid(row=0, column=0, sticky="ew", padx=28, pady=(22, 10))
        header.grid_columnconfigure(0, weight=1)
        ctk.CTkLabel(
            header, text="SETTINGS / 设置", anchor="w", height=30,
            font=self.fonts.font(22, "bold", mono=True), text_color=Palette.INK,
        ).grid(row=0, column=0, sticky="w")
        ctk.CTkLabel(
            header, text="外观、生成默认值与工作区。常用操作仍留在工作台。",
            anchor="w", height=18, font=self.fonts.font(10, cjk=True), text_color=Palette.MUTED,
        ).grid(row=1, column=0, sticky="w", pady=(2, 0))
        ctk.CTkButton(
            header, text="返回工作台  ←", width=126, height=34,
            font=self.fonts.font(10, "bold", cjk=True), command=self.show_workbench,
            **flat_button_kwargs("secondary"),
        ).grid(row=0, column=1, rowspan=2, sticky="e")

        scroll = ctk.CTkScrollableFrame(
            self.settings_page, fg_color=Palette.BG, corner_radius=0,
            scrollbar_button_color=Palette.HAIRLINE_STRONG,
            scrollbar_button_hover_color=Palette.MUTED,
        )
        scroll.grid(row=1, column=0, sticky="nsew", padx=22, pady=(0, 12))
        # One centred column keeps long settings pages readable on wide screens.
        scroll.grid_columnconfigure(0, weight=1)
        scroll.grid_columnconfigure(1, minsize=820)
        scroll.grid_columnconfigure(2, weight=1)
        self.settings_scroll = scroll

        # --- appearance -------------------------------------------------
        card = TechCard(scroll, self.fonts, padding=18)
        card.grid(row=0, column=1, sticky="ew", pady=(0, 12))
        inner = card.inner
        ctk.CTkLabel(
            inner, text="外观", anchor="w", height=24,
            font=self.fonts.font(17, "bold", cjk=True), text_color=Palette.INK,
        ).pack(anchor="w")
        ctk.CTkLabel(
            inner, text="白昼与夜间共用同一布局，只有色彩与对比度变化；自动模式跟随系统。",
            anchor="w", height=18, font=self.fonts.font(10, cjk=True), text_color=Palette.MUTED,
        ).pack(anchor="w", pady=(2, 10))

        mode_display = {"auto": "自动", "light": "白昼", "dark": "夜间"}
        self.theme_mode_display = ctk.StringVar(value=mode_display.get(self.theme_mode, "自动"))
        row = self._settings_row(inner, "主题模式")
        self.theme_mode_selector = ctk.CTkSegmentedButton(
            row, values=["自动", "白昼", "夜间"], variable=self.theme_mode_display,
            height=32, font=self.fonts.font(10, "bold", cjk=True),
            command=self._on_theme_mode_change,
            fg_color=Palette.SURFACE_SUNKEN, selected_color=Palette.HAIRLINE_STRONG,
            selected_hover_color=Palette.MUTED_LIGHT, unselected_color=Palette.SURFACE_SUNKEN,
            unselected_hover_color=Palette.HAIRLINE, text_color=Palette.INK_SOFT,
        )
        self.theme_mode_selector.pack(side="right")

        palette_display = {"ink": "水墨", "frost": "霜银", "celadon": "青瓷"}
        self.light_palette_display = ctk.StringVar(value=palette_display.get(self.light_palette, "水墨"))
        row = self._settings_row(inner, "白昼配色")
        self.light_palette_selector = ctk.CTkSegmentedButton(
            row, values=["水墨", "霜银", "青瓷"], variable=self.light_palette_display,
            height=32, font=self.fonts.font(10, "bold", cjk=True),
            command=self._on_light_palette_change,
            fg_color=Palette.SURFACE_SUNKEN, selected_color=Palette.HAIRLINE_STRONG,
            selected_hover_color=Palette.MUTED_LIGHT, unselected_color=Palette.SURFACE_SUNKEN,
            unselected_hover_color=Palette.HAIRLINE, text_color=Palette.INK_SOFT,
        )
        self.light_palette_selector.pack(side="right")
        ctk.CTkLabel(
            inner, text="夜间使用冷色深蓝纸面与冰蓝信号色；切换后界面会就地重新载入。",
            anchor="w", height=18, font=self.fonts.font(9, cjk=True), text_color=Palette.MUTED_LIGHT,
        ).pack(anchor="w", pady=(6, 0))

        # --- generation defaults ---------------------------------------
        card = TechCard(scroll, self.fonts, padding=18)
        card.grid(row=1, column=1, sticky="ew", pady=(0, 12))
        inner = card.inner
        ctk.CTkLabel(
            inner, text="生成默认值", anchor="w", height=24,
            font=self.fonts.font(17, "bold", cjk=True), text_color=Palette.INK,
        ).pack(anchor="w")
        ctk.CTkLabel(
            inner, text="这些选项不常改；工作台只保留本次生成需要的开关。",
            anchor="w", height=18, font=self.fonts.font(10, cjk=True), text_color=Palette.MUTED,
        ).pack(anchor="w", pady=(2, 10))

        row = self._settings_row(inner, "线程")
        self.settings_thread_selector = ctk.CTkSegmentedButton(
            row, values=["2", "4", "6", "8"], variable=self.thread_count_var,
            height=32, font=self.fonts.font(10, "bold", mono=True),
            command=lambda _value: self._save_settings(),
            fg_color=Palette.SURFACE_SUNKEN, selected_color=Palette.HAIRLINE_STRONG,
            selected_hover_color=Palette.MUTED_LIGHT, unselected_color=Palette.SURFACE_SUNKEN,
            unselected_hover_color=Palette.HAIRLINE, text_color=Palette.INK_SOFT,
        )
        self.settings_thread_selector.pack(side="right")

        row = self._settings_row(inner, "lrtactical")
        ctk.CTkSwitch(
            row, text="", variable=self.lrtactical_var,
            command=self._save_settings,
            progress_color=Palette.INK, fg_color=Palette.HAIRLINE_STRONG,
            button_color=Palette.SURFACE,
            width=34, height=24, switch_width=34, switch_height=18,
            border_width=1, border_color=Palette.HAIRLINE_STRONG,
        ).pack(side="right")
        ctk.CTkLabel(
            row, text="提取近战武器与投掷物", anchor="e", height=18,
            font=self.fonts.font(9, cjk=True), text_color=Palette.MUTED,
        ).pack(side="right", padx=(0, 10))

        row = self._settings_row(inner, "完成后打开主表")
        ctk.CTkSwitch(
            row, text="", variable=self.open_files_var,
            command=self._save_settings,
            progress_color=Palette.INK, fg_color=Palette.HAIRLINE_STRONG,
            button_color=Palette.SURFACE,
            width=34, height=24, switch_width=34, switch_height=18,
            border_width=1, border_color=Palette.HAIRLINE_STRONG,
        ).pack(side="right")
        ctk.CTkLabel(
            row, text="生成结束后自动打开 tacz_gun.json", anchor="e", height=18,
            font=self.fonts.font(9, cjk=True), text_color=Palette.MUTED,
        ).pack(side="right", padx=(0, 10))

        row = self._settings_row(inner, "黑名单")
        self.settings_blacklist_entry = ctk.CTkEntry(
            row, textvariable=self.blacklist_file_var, height=30,
            font=self.fonts.font(9, mono=True), fg_color=Palette.SURFACE_ALT,
            border_color=Palette.HAIRLINE, text_color=Palette.INK_SOFT,
        )
        self.settings_blacklist_entry.pack(side="left", fill="x", expand=True, padx=(0, 6))
        ctk.CTkButton(
            row, text="浏览", width=54, height=30, font=self.fonts.font(9, cjk=True),
            command=self._browse_settings_blacklist, **flat_button_kwargs("secondary"),
        ).pack(side="left", padx=(0, 4))
        ctk.CTkButton(
            row, text="重置", width=54, height=30, font=self.fonts.font(9, cjk=True),
            command=self._reset_settings_blacklist, **flat_button_kwargs("ghost"),
        ).pack(side="left")

        # --- workspace / about -----------------------------------------
        card = TechCard(scroll, self.fonts, padding=18)
        card.grid(row=2, column=1, sticky="ew", pady=(0, 12))
        inner = card.inner
        ctk.CTkLabel(
            inner, text="工作区与关于", anchor="w", height=24,
            font=self.fonts.font(17, "bold", cjk=True), text_color=Palette.INK,
        ).pack(anchor="w")
        ctk.CTkLabel(
            inner, text=f"Pulses Loom v{self.app_version}  ·  Pulses0 Studio  ·  本地运行，不上传任何数据",
            anchor="w", height=18, font=self.fonts.font(10, cjk=True), text_color=Palette.MUTED,
        ).pack(anchor="w", pady=(2, 6))
        ctk.CTkLabel(
            inner, text=f"运行目录  {self.runtime_path}", anchor="w", height=18,
            font=self.fonts.font(9, mono=True), text_color=Palette.MUTED_LIGHT,
        ).pack(anchor="w")
        ctk.CTkButton(
            inner, text="打开工作区目录", width=148, height=34,
            font=self.fonts.font(10, "bold", cjk=True), command=self._open_workspace,
            **flat_button_kwargs("secondary"),
        ).pack(anchor="w", pady=(10, 0))

        self.settings_status = self._label(
            self.settings_page, "", 9, mono=False, cjk=True, color=Palette.MUTED,
        )
        self.settings_status.grid(row=2, column=0, sticky="w", padx=28, pady=(0, 10))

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

    def _save_settings(self):
        if hasattr(self, "settings"):
            self.settings.update({
                "theme_mode": self.theme_mode,
                "light_palette": self.light_palette,
                "threads": self.thread_count_var.get(),
                "lrtactical": bool(self.lrtactical_var.get()),
                "open_files": bool(self.open_files_var.get()),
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

    def _console_snapshot(self, limit: int = 400) -> list[str]:
        """Copy current console text so a rebuild does not erase history."""
        try:
            content = self.log_text.get("1.0", "end-1c")
        except Exception:
            return []
        lines = [line for line in content.splitlines() if line.strip()]
        return lines[-limit:]

    def _restore_progress_view(self, state: dict) -> None:
        """Re-render the last result/step after a theme rebuild."""
        try:
            guns, attachments, melee = state.get("metrics", (0, 0, 0))
            done, total = state.get("packages", (0, 0))
            if state.get("completed"):
                self._set_step(3)
                self._set_stage("COMPLETE / OUTPUT READY")
                self._set_progress(total, total)
                self.status_label.configure(text="生成完成")
                self.current_label.configure(text="当前 · 输出已就绪")
                self._set_header_state("READY / LOCAL", Palette.SUCCESS)
                self.open_output_button.grid()
                self.start_button.configure(
                    text="再次生成", fg_color=Palette.SURFACE,
                    text_color=Palette.INK, border_color=Palette.HAIRLINE_STRONG,
                    border_width=1,
                )
            else:
                self._set_step(0)
            self._set_metrics(guns, attachments, melee)
            if total:
                self._set_progress(done, total)
            for line in state.get("activity", [])[-6:]:
                self._write_activity(line)
            for line in state.get("log_lines", []):
                self._append_text(self.log_text, line)
        except Exception:
            pass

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
        reopen_settings = self._settings_open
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
            "completed": bool(getattr(self, "gun_loot_table_path", None)),
            "activity": list(getattr(self, "_preview_lines", [])),
            "log_lines": self._console_snapshot(),
        }
        self.settings["theme_mode"] = self.theme_mode
        self.settings["light_palette"] = self.light_palette
        save_settings(self.core, self.settings)
        try:
            apply_theme(palette_name)
            self.theme_name = palette_name
            ctk.set_appearance_mode("dark" if palette_name == "midnight" else "light")
            self.root.configure(fg_color=Palette.BG)
            self._page_anim_token = getattr(self, "_page_anim_token", 0) + 1
            for child in list(self.root.winfo_children()):
                try:
                    child.destroy()
                except Exception:
                    pass
            self._settings_open = False
            self._logo_images = {}
            logo_resource = (
                "pulses-loom-mark-h56-light.png"
                if palette_name == "midnight"
                else "pulses-loom-mark-h56.png"
            )
            logo_path = _asset_path(self.core, logo_resource)
            if logo_path:
                try:
                    self._logo_images["header"] = tk.PhotoImage(file=logo_path)
                except Exception:
                    self._logo_images["header"] = None
            self._build_ui()
            self._install_compat_aliases()
            self._bind_shortcuts()
            self.start_log_updater()
            self._restore_state(state)
            self._restore_progress_view(state)
            self.root.update_idletasks()
            if reopen_settings:
                self.root.after(120, self.show_settings)
        except Exception as exc:
            print(f"主题切换失败: {exc}")

    def _poll_auto_theme(self):
        try:
            if self.theme_mode == "auto" and not self.is_processing:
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
        if getattr(self, "_settings_open", False):
            self.show_workbench()
        try:
            self.advanced_drawer.close()
            self.inventory_drawer.close()
        except Exception:
            pass
        self._set_nav_active("日志")
        self.drawer.open()
        self.console_tabs.set("日志")
        self._switch_console_tab("日志")

    def open_advanced(self):
        if getattr(self, "_settings_open", False):
            self.show_workbench()
        try:
            self.drawer.close()
            self.inventory_drawer.close()
        except Exception:
            pass
        self.advanced_drawer.open()

    def open_inventory(self):
        if getattr(self, "_settings_open", False):
            self.show_workbench()
        try:
            self.drawer.close()
            self.advanced_drawer.close()
        except Exception:
            pass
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
        self._set_stage(p["stage"])
        self.current_label.configure(text=f"当前 · {p['package']}")
        if p["stage"].startswith(("SCANNING", "READING", "PARSING", "PROCESSING")):
            self.status_label.configure(text="正在处理枪包")
        elif p["stage"].startswith("GENERATING"):
            self.status_label.configure(text="正在写入战利品表")
        self._set_metrics(p["guns"], p["attachments"], p["melee"])

    def _progress_tick(self):
        if not self.is_processing:
            return
        self._refresh_progress_ui()
        self.root.after(100, self._progress_tick)

    def start_processing(self):
        if self.is_processing:
            return
        save_name = self.current_save.get()
        datapack_name = self.current_datapack.get()
        if not save_name or save_name == "未找到存档":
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

        self.log("正在检测重复枪包…", "INFO")
        duplicate_info, supplement_packages = self.backend.raw_duplicates()
        if duplicate_info or supplement_packages:
            self.add_duplicate_entry(duplicate_info, supplement_packages)
        if duplicate_info:
            total = sum(len(copies) for groups in duplicate_info.values() for _, copies in groups)
            if not self._ask_yes_no(
                "发现重复枪包",
                f"检测到 {total} 个重复副本。\n\n"
                "安全模式：本界面不会自动选择主包或删除文件，将保留全部枪包继续。\n"
                "详细清单已写入控制台。",
                "保留全部并继续", "取消",
            ):
                return
            self.notify("重复包已保留，继续生成", "WARNING")

        all_package_paths = self.backend.list_packs()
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

        self.clear_error_entries()
        self.clear_log(notify=False)
        self._set_metrics(0, 0, 0)
        self._set_progress(0, len(all_package_paths))
        self._set_step(2)
        self._set_stage("PREPARING / 0%")
        self.status_label.configure(text="正在准备")
        self.current_label.configure(text="当前 · 正在准备")
        self.start_button.configure(state="disabled", text="正在生成…")
        self.open_output_button.grid_remove()
        self.stop_button.grid()
        self.stop_button.configure(state="normal", text="停止")
        self._set_header_state("RUNNING / LOCAL", Palette.SUCCESS)
        self._start_pulse()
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
        self.is_processing = False
        self.stop_requested = False
        self._ui(lambda: self._finish_processing_ui(success, message))

    def open_output_directory(self):
        path = self.gun_main_output_dir
        if path and os.path.isdir(path):
            self.backend.open_path(path)
            self.notify("已在文件管理器中打开输出目录", "INFO")
        else:
            self.notify("输出目录还不存在，请先生成一次", "WARNING")

    def _finish_processing_ui(self, success, message=None):
        self._stop_pulse()
        self.start_button.configure(state="normal", text="开始生成  ↗", fg_color=Palette.SIGNAL, text_color=Palette.SURFACE, border_width=0)
        self.stop_button.configure(state="disabled", text="停止")
        self.stop_button.grid_remove()
        if self._started_at is not None:
            elapsed = max(0.0, time.monotonic() - self._started_at)
            if elapsed < 60:
                self.elapsed_label.configure(text=f"ELAPSED {elapsed:04.1f}s")
            else:
                seconds = int(elapsed)
                self.elapsed_label.configure(text=f"ELAPSED {seconds // 60:02d}:{seconds % 60:02d}")
        if success:
            self.open_output_button.grid()
            self.start_button.configure(
                text="再次生成", fg_color=Palette.SURFACE, text_color=Palette.INK,
                border_color=Palette.HAIRLINE_STRONG, border_width=1,
            )
            self._set_step(3)
            self._set_stage("COMPLETE / OUTPUT READY")
            self._set_progress(self.total_packages, self.total_packages)
            self.status_label.configure(text="生成完成")
            self.current_label.configure(text="当前 · 输出已就绪")
            self._set_header_state("READY / LOCAL", Palette.SUCCESS)
            self.notify("生成完成，输出已就绪", "SUCCESS", 3000)
            self.log(f"✓ {message or '处理完成'}", "SUCCESS")
        else:
            self.open_output_button.grid_remove()
            self._set_step(1)
            self._set_stage("STOPPED / CHECK LOG")
            self.status_label.configure(text="处理未完成")
            self.current_label.configure(text="当前 · 查看控制台")
            self._set_header_state("ERROR / CHECK LOG", Palette.DANGER)
            self.notify(message or "处理失败", "ERROR", 3600)
            self.log(f"× {message or '处理失败'}", "ERROR")

    def _start_elapsed(self):
        self._elapsed_token = getattr(self, "_elapsed_token", 0) + 1
        token = self._elapsed_token

        def tick():
            if token != self._elapsed_token or not self.is_processing:
                return
            if self._started_at is not None:
                seconds = max(0, int(time.monotonic() - self._started_at))
                self.elapsed_label.configure(text=f"ELAPSED {seconds // 60:02d}:{seconds % 60:02d}")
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
            "3. 生成内容默认全开；侧边栏“设置”可改主题、线程与黑名单。\n"
            "4. 点击“开始生成”。控制台会显示完整日志与问题。\n\n"
            "快捷键：Ctrl+Enter 开始，Ctrl+` 打开控制台。"
        )
        self._ask_yes_no("快速指南", text, yes="知道了", no="关闭")
