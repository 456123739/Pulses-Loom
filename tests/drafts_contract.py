"""Portable workbench drafts, using an isolated directory and no display."""
from __future__ import annotations

import json
import os
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import tkinter as tk
import unittest
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import ntlg_lootgen as core
from tlg.service import LootService
from tlg_ui.drafts import (
    _write_json, configuration_json, delete_draft, read_drafts, restore_draft, save_draft,
)


class DraftTests(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.settings = self.root / "settings.json"
        self.settings.write_text('{"threads": "8"}', encoding="utf-8")
        env = patch.dict(os.environ, PULSES_LOOM_SETTINGS=str(self.settings))
        env.start()
        self.addCleanup(env.stop)
        self.addCleanup(setattr, core, "SAVES_ROOT_OVERRIDE", core.SAVES_ROOT_OVERRIDE)

        self.pack = self.root / "saves" / "Summit" / "datapacks" / "nrg_maincontrol"
        (self.pack / "data").mkdir(parents=True)
        (self.pack / "pack.mcmeta").write_text("{}", encoding="utf-8")
        (self.root / "tacz").mkdir()

        tcl = tk.Tcl()
        app = self.app = Mock()
        app.core = core
        app.backend = LootService(core, source_dir=str(self.root / "tacz"), saves_root=str(self.root / "saves"))
        app.workspace_root = str(self.root)
        app.saves_list = app.backend.list_saves()
        app.is_processing = app.datapack_create_mode = False
        app.current_save = tk.StringVar(tcl, "Summit")
        app.current_datapack = tk.StringVar(tcl, "nrg_maincontrol")
        app.custom_datapack_name = tk.StringVar(tcl, "新建数据包")
        app._validate_datapack_name.return_value = None
        app.nrg_var = tk.BooleanVar(tcl, True)
        app.generate_guns_var = tk.BooleanVar(tcl, True)
        app.generate_type_tables_var = tk.BooleanVar(tcl, False)
        app.generate_melee_var = tk.BooleanVar(tcl, False)
        app.generate_attachment_var = tk.BooleanVar(tcl, True)

    def test_round_trip(self):
        app = self.app
        draft = save_draft(app, "  预设  ")
        other = save_draft(app, "新草稿")
        self.assertEqual(read_drafts(core), [other, draft])
        self.assertEqual(draft.name, "预设")
        app.workspace_root = str(self.root / "other")
        (self.root / "other" / "tacz").mkdir(parents=True)
        app.backend.set_workspace(app.workspace_root)
        app.current_save.set("")
        app.current_datapack.set("")
        app.nrg_var.set(False)
        app.generate_guns_var.set(False)
        app.generate_type_tables_var.set(True)
        restore_draft(app, read_drafts(core)[1])
        self.assertEqual(Path(app.backend.saves_root), self.root / "saves")
        self.assertEqual((app.current_save.get(), app.current_datapack.get()), ("Summit", "nrg_maincontrol"))
        self.assertTrue(app.nrg_var.get() and app.nrg_mode and app.generate_guns_var.get())
        self.assertFalse(app.generate_type_tables_var.get())
        app.sync_workbench.assert_called_once()
        delete_draft(core, other)
        self.assertEqual(read_drafts(core), [draft])
        self.assertEqual(self.settings.read_text(encoding="utf-8"), '{"threads": "8"}')

    def test_stale_target_and_running_job_do_not_change_selection(self):
        app = self.app
        draft = save_draft(app, "原存档")
        app.current_save.set("另一存档")
        app.generate_guns_var.set(False)
        app.is_processing = True
        with self.assertRaisesRegex(ValueError, "生成中"):
            restore_draft(app, draft)
        app.is_processing = False
        (self.pack / "pack.mcmeta").unlink()
        with self.assertRaisesRegex(ValueError, "数据包"):
            restore_draft(app, draft)
        self.assertEqual(app.current_save.get(), "另一存档")
        self.assertFalse(app.generate_guns_var.get())
        app.sync_workbench.assert_not_called()

    def test_pending_datapack_is_only_an_input(self):
        app = self.app
        app.nrg_var.set(False)
        app.datapack_create_mode = True
        draft = save_draft(app, "准备新建")
        app.custom_datapack_name.set("其他名称")
        restore_draft(app, draft)
        self.assertEqual(app.custom_datapack_name.get(), "新建数据包")
        self.assertFalse((self.pack.parent / "新建数据包").exists())

    def test_configuration_export_is_portable_and_does_not_save_a_draft(self):
        app = self.app
        original = self.settings.read_bytes()
        data = configuration_json(app)
        self.assertEqual(json.loads(data), {
            "directory": self.root.name, "save": "Summit", "datapack": "nrg_maincontrol",
            "nrg": True, "tables": ["guns", "attachments"],
        })
        app.nrg_var.set(False)
        app.datapack_create_mode = True
        app.generate_melee_var.set(True)
        data = configuration_json(app)
        with TemporaryDirectory() as output:
            path = Path(output) / "pulses-loom.json"
            _write_json(path, data)
            actual = path.read_text(encoding="utf-8")
            self.assertEqual(actual, data)
            self.assertIn("新建数据包", actual)
            self.assertFalse(json.loads(actual)["nrg"])
            self.assertEqual(json.loads(actual)["tables"], ["guns", "attachments", "melee"])
        self.assertFalse((self.pack.parent / "新建数据包").exists())
        self.assertEqual(read_drafts(core), [])
        self.assertEqual(self.settings.read_bytes(), original)

    def test_options_only_and_malformed_file(self):
        app = self.app
        app.saves_list = []
        draft = save_draft(app, "仅选项")
        app.generate_guns_var.set(False)
        restore_draft(app, draft)
        self.assertTrue(app.generate_guns_var.get())
        app.load_saves_list.assert_not_called()
        with self.assertRaises(ValueError):
            save_draft(app, " ")
        path = self.root / "pulses_loom_drafts.json"
        path.write_text("[{", encoding="utf-8")
        with self.assertRaises(ValueError):
            save_draft(app, "不可覆盖损坏的文件")
        self.assertEqual(path.read_text(encoding="utf-8"), "[{")


if __name__ == "__main__":
    unittest.main()
