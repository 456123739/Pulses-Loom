"""Named workbench snapshots. Loading a draft never creates a datapack."""
from __future__ import annotations

from dataclasses import asdict, dataclass
from datetime import datetime
import json
import os
from pathlib import Path
from tempfile import NamedTemporaryFile
from tkinter import filedialog

import customtkinter as ctk

from .components import ChoiceDialog
from .settings_store import settings_path
from .theme import Palette, flat_button_kwargs


_OPTIONS = {
    "guns": "generate_guns_var",
    "types": "generate_type_tables_var",
    "attachments": "generate_attachment_var",
    "melee": "generate_melee_var",
}


@dataclass(frozen=True)
class Draft:
    name: str
    saved_at: str
    workspace: str
    save: str
    datapack: str
    create: bool
    nrg: bool
    options: dict[str, bool]

    def __post_init__(self):
        strings = (self.name, self.saved_at, self.workspace, self.save, self.datapack)
        if not all(isinstance(s, str) and "\0" not in s for s in strings):
            raise ValueError("草稿格式无效")
        if not self.name.strip() or len(self.name) > 48:
            raise ValueError("请输入 1 至 48 个字符的草稿名称")
        if not isinstance(self.options, dict) or self.options.keys() != _OPTIONS.keys():
            raise ValueError("草稿选项不完整")
        if not all(isinstance(v, bool) for v in (self.nrg, self.create, *self.options.values())):
            raise ValueError("草稿选项无效")
        if self.save:
            if not Path(self.workspace).is_absolute():
                raise ValueError("草稿目录无效")
            for part in (self.save, self.datapack):
                if part in {"", ".", ".."} or any(ch in part for ch in "/\\:"):
                    raise ValueError("草稿目标无效")
        elif self.datapack or self.create:
            raise ValueError("草稿缺少存档")
        if self.nrg and (self.save != "Summit" or self.datapack != "nrg_maincontrol" or self.create):
            raise ValueError("NRG 目标不匹配")


def _path(core) -> Path:
    settings = settings_path(core)
    drafts = settings.with_name("pulses_loom_drafts.json")
    if settings == drafts:
        raise ValueError("草稿文件与设置文件同名，请检查设置路径")
    return drafts


def read_drafts(core) -> list[Draft]:
    try:
        items = json.loads(_path(core).read_text(encoding="utf-8"))
        if not isinstance(items, list):
            raise ValueError
        return [Draft(**item) for item in items]
    except FileNotFoundError:
        return []
    except (TypeError, ValueError) as exc:
        raise ValueError("草稿文件格式异常，已保留原文件") from exc


def _write_drafts(core, drafts: list[Draft]) -> None:
    path = _path(core)
    data = json.dumps([asdict(d) for d in drafts], ensure_ascii=False, indent=2)
    path.parent.mkdir(parents=True, exist_ok=True)
    _write_json(path, data)


def _write_json(path: Path, data: str) -> None:
    temp = NamedTemporaryFile(mode="w", encoding="utf-8", dir=path.parent, delete=False)
    try:
        with temp:
            temp.write(data)
        os.replace(temp.name, path)
    finally:
        Path(temp.name).unlink(missing_ok=True)


def _selection(app) -> dict:
    # An empty workbench can still be used to save a set of switches.
    save = app.current_save.get()
    if save not in app.saves_list:
        save = ""
    create = bool(save and app.datapack_create_mode)
    pack = app.custom_datapack_name.get().strip() if create else app.current_datapack.get()
    if create:
        error = app._validate_datapack_name(pack)
        if error:
            raise ValueError(error)
    return {
        "workspace": os.path.abspath(app.workspace_root) if save else "",
        "save": save, "datapack": pack if save else "", "create": create,
        "nrg": bool(save and app.nrg_var.get()),
        "options": {key: bool(getattr(app, attr).get()) for key, attr in _OPTIONS.items()},
    }


def configuration_json(app) -> str:
    """The portable HTML format omits absolute paths and private draft metadata."""
    selected = _selection(app)
    return json.dumps({
        "directory": Path(selected["workspace"]).name,
        "save": selected["save"],
        "datapack": selected["datapack"],
        "nrg": selected["nrg"],
        "tables": [key for key, enabled in selected["options"].items() if enabled],
    }, ensure_ascii=False, indent=2)


def save_draft(app, name: str) -> Draft:
    draft = Draft(name.strip(), datetime.now().strftime("%Y-%m-%d %H:%M:%S"), **_selection(app))
    _write_drafts(app.core, [draft, *read_drafts(app.core)])
    return draft


def delete_draft(core, draft: Draft) -> None:
    drafts = read_drafts(core)
    if draft not in drafts:
        raise ValueError("草稿列表已更新，请重新打开草稿箱")
    drafts.remove(draft)
    _write_drafts(core, drafts)


def _restore_target(app, draft: Draft) -> None:
    from .modern_gui import CREATE_DATAPACK_LABEL

    # Validate before set_workspace: the legacy service also changes the
    # process-wide saves directory. Never fall back to a different save.
    root = Path(draft.workspace)
    save = root / "saves" / draft.save
    pack = save / "datapacks" / draft.datapack
    if not (root / "tacz").is_dir() or not save.is_dir():
        raise ValueError("原整合包或存档已移动，请检查目录")
    if draft.create:
        error = app._validate_datapack_name(draft.datapack)
        if error:
            raise ValueError(error)
        if pack.exists():
            raise ValueError("同名数据包已存在，请在工作台直接选择")
    elif not (pack / "pack.mcmeta").is_file() or not (pack / "data").is_dir():
        raise ValueError("原数据包已移动或不完整，请检查目录")

    if Path(app.workspace_root) != root:
        app.backend.set_workspace(str(root))
        app.workspace_root = str(root)
        app.source_dir = app.backend.source_dir
        app.blacklist_file_path = app.backend.blacklist_path
        app.blacklist_file_var.set(app.blacklist_file_path)
    app.nrg_var.set(draft.nrg)
    app.nrg_mode = draft.nrg
    app.current_save.set(draft.save)
    app.current_datapack.set(CREATE_DATAPACK_LABEL if draft.create else draft.datapack)
    app.load_saves_list()
    if draft.create:
        app.on_datapack_selected(CREATE_DATAPACK_LABEL)
        app.custom_datapack_name.set(draft.datapack)
    elif draft.nrg:
        app._apply_nrg_settings()
    app.update_output_paths()


def restore_draft(app, draft: Draft) -> None:
    if app.is_processing:
        raise ValueError("生成中，请完成后再载入草稿")
    if draft.save:
        _restore_target(app, draft)
    for key, attr in _OPTIONS.items():
        getattr(app, attr).set(draft.options[key])
    app.sync_workbench()


def _dialog(app, title: str):
    window = ctk.CTkToplevel(app.root, fg_color=Palette.SURFACE)
    window.title(title)
    window.transient(app.root)
    window.resizable(False, False)
    window.bind("<Escape>", lambda _event: window.destroy())
    window.grid_columnconfigure(0, weight=1)
    ctk.CTkLabel(
        window, text=title, text_color=Palette.INK, font=app.fonts.font(18, "bold", cjk=True),
    ).grid(row=0, column=0, sticky="w", padx=24, pady=(18, 12))
    error = ctk.CTkLabel(
        window, text="", text_color=Palette.DANGER, font=app.fonts.font(12, cjk=True),
        anchor="w", justify="left", height=20, wraplength=396,
    )
    error.grid(row=2, column=0, sticky="ew", padx=24, pady=4)
    actions = ctk.CTkFrame(window, fg_color="transparent")
    actions.grid(row=3, column=0, sticky="e", padx=24, pady=(0, 20))
    return window, error, actions


def _present(app, window):
    window.update_idletasks()
    root = app.root
    x = root.winfo_rootx() + (root.winfo_width() - window.winfo_reqwidth()) // 2
    y = root.winfo_rooty() + (root.winfo_height() - window.winfo_reqheight()) // 2
    window.geometry(f"+{max(x, 0)}+{max(y, 0)}")
    window.grab_set()
    window.lift()


def save_draft_dialog(app):
    try:
        count = len(read_drafts(app.core))
    except (OSError, ValueError) as exc:
        app.notify(str(exc), "ERROR")
        return
    window, error, actions = _dialog(app, "保存草稿")
    body = ctk.CTkFrame(window, fg_color="transparent")
    body.grid(row=1, column=0, padx=24, sticky="ew")
    entry = ctk.CTkEntry(
        body, width=396, height=42, placeholder_text="草稿名称", font=app.fonts.font(14, cjk=True),
        fg_color=Palette.SURFACE, text_color=Palette.INK, border_color=Palette.HAIRLINE_STRONG,
        border_width=1, corner_radius=8,
    )
    entry.pack(fill="x")
    save = app.current_save.get()
    entry.insert(0, save[:48] if save in app.saves_list else f"草稿 {count + 1}")
    entry.select_range(0, "end")

    def submit(_event=None):
        try:
            draft = save_draft(app, entry.get())
        except (OSError, ValueError) as exc:
            error.configure(text=str(exc), text_color=Palette.DANGER)
            return
        window.destroy()
        app.log(f"已保存草稿 · {draft.name}")
        app.notify("草稿已保存", "SUCCESS")

    preview = ctk.CTkTextbox(
        body, width=396, height=220, wrap="char", corner_radius=8,
        font=app.fonts.font(13, mono=True), fg_color=Palette.SURFACE_ALT,
        text_color=Palette.INK, scrollbar_button_color=Palette.HAIRLINE_STRONG,
        scrollbar_button_hover_color=Palette.MUTED,
    )

    def export():
        path = filedialog.asksaveasfilename(
            parent=window, title="另存为 JSON", initialfile="pulses-loom.json",
            initialdir=str(Path.home()), defaultextension=".json", filetypes=[("JSON", "*.json")],
        )
        if not path:
            return
        try:
            _write_json(Path(path), preview.get("1.0", "end-1c"))
        except OSError as exc:
            error.configure(text=str(exc), text_color=Palette.DANGER)
            return
        error.configure(text="配置已导出", text_color=Palette.SUCCESS)
        app.log("已导出配置 · " + Path(path).name)

    def toggle_preview():
        error.configure(text="", text_color=Palette.DANGER)
        if preview.winfo_manager():
            preview.pack_forget()
            export_button.pack_forget()
            toggle.configure(text="预览配置")
        else:
            try:
                data = configuration_json(app)
            except ValueError as exc:
                error.configure(text=str(exc))
                return
            preview.configure(state="normal")
            preview.delete("1.0", "end")
            preview.insert("1.0", data)
            preview.configure(state="disabled")
            preview.pack(fill="x", pady=(12, 0))
            export_button.pack(side="left", before=toggle, padx=(0, 8))
            toggle.configure(text="收起预览")
        _present(app, window)

    entry.bind("<Return>", submit)
    toggle = ctk.CTkButton(
        actions, text="预览配置", command=toggle_preview, width=84, height=36,
        font=app.fonts.font(13, cjk=True), **flat_button_kwargs("ghost"),
    )
    toggle.pack(side="left")
    export_button = ctk.CTkButton(
        actions, text="另存为 JSON", command=export, width=104, height=36,
        font=app.fonts.font(13, cjk=True), **flat_button_kwargs("secondary"),
    )
    for label, command, style in (("取消", window.destroy, "secondary"), ("保存", submit, "signal")):
        ctk.CTkButton(
            actions, text=label, command=command, width=82, height=36,
            font=app.fonts.font(13, "bold", cjk=True), **flat_button_kwargs(style),
        ).pack(side="left", padx=(10, 0))
    _present(app, window)
    entry.after(80, entry.focus_set)
    return window


def open_drafts_dialog(app):
    window, error, actions = _dialog(app, "草稿箱")
    listing = ctk.CTkScrollableFrame(
        window, width=408, height=250, fg_color=Palette.SURFACE,
        scrollbar_button_color=Palette.HAIRLINE_STRONG, scrollbar_button_hover_color=Palette.MUTED,
    )
    listing.grid(row=1, column=0, padx=16, sticky="ew")
    listing.grid_columnconfigure(0, weight=1)

    def load(draft):
        try:
            restore_draft(app, draft)
        except (OSError, RuntimeError, ValueError) as exc:
            error.configure(text=str(exc))
            return
        window.destroy()
        app.log(f"已载入草稿 · {draft.name}")
        app.notify("草稿已载入" if draft.save else "已载入生成选项", "SUCCESS")

    def remove(draft):
        confirm = ChoiceDialog(
            window, app.fonts, "删除草稿", f"确定删除「{draft.name}」吗？",
            yes="删除", no="取消", danger=True,
        )
        window.wait_window(confirm)
        window.grab_set()
        if confirm.result:
            try:
                delete_draft(app.core, draft)
            except (OSError, ValueError) as exc:
                error.configure(text=str(exc))
                return
            refresh()

    def refresh():
        error.configure(text="")
        for child in listing.winfo_children():
            child.destroy()
        try:
            drafts = read_drafts(app.core)
        except (OSError, ValueError) as exc:
            error.configure(text=str(exc))
            return
        if not drafts:
            ctk.CTkLabel(
                listing, text="暂无草稿", text_color=Palette.MUTED, font=app.fonts.font(14, cjk=True),
            ).grid(row=0, column=0, pady=90)
        for i, draft in enumerate(drafts):
            text = ctk.CTkFrame(listing, fg_color="transparent")
            text.grid(row=i, column=0, sticky="w", padx=5, pady=6)
            ctk.CTkLabel(
                text, text=draft.name, height=22, wraplength=240, justify="left",
                font=app.fonts.font(14, "bold", cjk=True), text_color=Palette.INK,
            ).pack(anchor="w")
            ctk.CTkLabel(
                text, text=draft.saved_at, height=20, font=app.fonts.font(12), text_color=Palette.MUTED,
            ).pack(anchor="w")
            for col, (label, command, style) in enumerate(
                (("载入", load, "secondary"), ("删除", remove, "ghost")), 1
            ):
                ctk.CTkButton(
                    listing, text=label, command=lambda d=draft, fn=command: fn(d),
                    width=64, height=32, font=app.fonts.font(13, cjk=True), **flat_button_kwargs(style),
                ).grid(row=i, column=col, padx=3)

    ctk.CTkButton(
        actions, text="关闭", command=window.destroy, width=82, height=36,
        font=app.fonts.font(13, cjk=True), **flat_button_kwargs("secondary"),
    ).pack()
    refresh()
    _present(app, window)
    return window
