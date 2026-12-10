"""
 Pulses Loom v1.0.0 · TaCZ 战利品表生成器（Tkinter 兼容入口）
 完整版 - 所有功能完整
 作者: NimShade & DeepSeek
 创作日期: 26.9.25
 版本号: Pulses Loom v1.0.0（由 NTLG Public v6.0.6 升级改名）
 v6.0.6 更新内容:
 1. 修复重复枪包误判：只按枪械命名空间 + 内容哈希比对
 2. 共享目录（lrtactical）与杂项文件（desktop.ini）不再参与判定
 v6 内容（保留）:
 1. 适配 TaCZ 1.2.0+ 新增的 dmr（射手步枪）枪械分类
 2. TYPE_MAPPING 增加 dmr / marksman_rifle 等别名
 3. 枪包扫描改为单次遍历，zip 直接内存解析（不再全量解压到磁盘）
 4. JSON 解析先走标准解析器，失败才回退到去注释清洗
 5. 并行结果按提交顺序合并，输出顺序可复现
 6. 新增无界面 CLI 模式（--headless），便于批量与自动化
 v5 内容（保留）:
 1. 精确到文件的重复校验
 2. 点击"否"时当成没有重复正常录入
 3. 点击"是"时删除到回收站
 4. 黑名单支持近战武器/投掷物ID
 5. 窗口大小900x700
 6. lrtactical 模组适配（默认开启）
"""

import os
import sys as _sys

# windowed（无控制台）打包时 stdout/stderr 为 None，CLI 模式下 print 会炸；这里兜底到空设备。
if _sys.stdout is None:
    _sys.stdout = open(os.devnull, 'w', encoding='utf-8')
if _sys.stderr is None:
    _sys.stderr = open(os.devnull, 'w', encoding='utf-8')

# Make local packages (tlg_ui, vendor) importable when this file is loaded by
# path (tests, importlib) rather than executed from the repository root.
_REPO_ROOT = os.path.dirname(os.path.abspath(__file__))
if _REPO_ROOT not in _sys.path:
    _sys.path.insert(0, _REPO_ROOT)

import hashlib
import json
import re
import zipfile
import shutil
import sys
import subprocess
import platform
import threading
import queue
import time
from datetime import datetime
from concurrent.futures import ThreadPoolExecutor, as_completed

# ==================== 产品信息 ====================
APP_NAME = "Pulses Loom"
APP_VERSION = "1.0.0"
APP_AUTHOR = "Pulses0 Studio"
APP_DESCRIPTION = "TaCZ loot table workbench"

# 旧环境变量名保留，避免已有脚本/文档失效。
PULSES_LOOM_LEGACY_EXTRACT = "PULSES_LOOM_LEGACY_EXTRACT"


# 尝试导入Tkinter
try:
    import tkinter as tk
    from tkinter import ttk, scrolledtext, messagebox, filedialog
    from tkinter import font as tkfont
    GUI_AVAILABLE = True
except ImportError:
    GUI_AVAILABLE = False
    print("警告: Tkinter不可用，将使用控制台版本")

# ==================== 常量定义 ====================

# TaCZ 1.2.0 起新增 dmr（Designated Marksman Rifle / 射手步枪）
GUN_TYPES = ["shotgun", "mg", "sniper", "rifle", "dmr", "pistol", "smg", "rpg"]
ATTACHMENT_TYPES = ["grip", "muzzle", "extended_mag", "laser", "stock", "scope"]
ATTACHMENT_ROLLS = {
    "scope": 9,
    "laser": 1,
    "grip": 2,
    "muzzle": 2,
    "extended_mag": 2,
    "stock": 2
}
TYPE_MAPPING = {
    "shotgun": "shotgun",
    "machinegun": "mg",
    "machine_gun": "mg",
    "sniper": "sniper",
    "sniper_rifle": "sniper",
    "rifle": "rifle",
    "assault_rifle": "rifle",
    "pistol": "pistol",
    "handgun": "pistol",
    "smg": "smg",
    "submachine_gun": "smg",
    "rpg": "rpg",
    "rocket_launcher": "rpg",
    "launcher": "rpg",
    # ---- TaCZ 1.2.0+ 射手步枪 ----
    "dmr": "dmr",
    "marksman": "dmr",
    "marksman_rifle": "dmr",
    "designated_marksman_rifle": "dmr",
    "designated_marksman": "dmr"
}

# 配件类型别名表：TaCZ 1.2.0 的 AttachmentType 只有 6 种（scope/muzzle/stock/grip/laser/extended_mag），
# 与 v5 的 ATTACHMENT_TYPES 完全一致，因此这里默认留空（保持 v5 行为）。
# 如果某个枪包自定义了写法（如 "sight"），可以在这里加映射；注意 TACZ 本体不认这些写法，
# 映射后生成的条目在游戏里可能无法正常加载，需自行确认。
ATTACHMENT_TYPE_ALIASES = {}


def normalize_attachment_type(value):
    """把配件 JSON 里的 type 归一化成 ATTACHMENT_TYPES 里的写法；未知类型原样返回。"""
    if not value:
        return None
    lowered = str(value).strip().lower()
    return ATTACHMENT_TYPE_ALIASES.get(lowered, lowered)

# ==================== 核心功能函数 ====================

def get_runtime_path():
    try:
        if getattr(sys, 'frozen', False):
            if hasattr(sys, '_MEIPASS'):
                bundle_dir = sys._MEIPASS
            else:
                bundle_dir = os.path.dirname(sys.executable)
            return os.path.dirname(sys.executable)
        else:
            return os.path.dirname(os.path.abspath(__file__))
    except Exception:
        return os.getcwd()

def get_relative_path(relative_path):
    runtime_dir = get_runtime_path()
    return os.path.join(runtime_dir, relative_path)

SAVES_ROOT_OVERRIDE = None


def get_saves_directory():
    if SAVES_ROOT_OVERRIDE:
        return SAVES_ROOT_OVERRIDE
    return get_relative_path("saves")

def get_saves_list():
    saves_dir = get_saves_directory()
    if not os.path.exists(saves_dir):
        return []
    saves = []
    for item in os.listdir(saves_dir):
        item_path = os.path.join(saves_dir, item)
        if os.path.isdir(item_path):
            saves.append(item)
    return sorted(saves)

def get_datapacks_list(save_name):
    saves_dir = get_saves_directory()
    datapacks_dir = os.path.join(saves_dir, save_name, "datapacks")
    if not os.path.exists(datapacks_dir):
        return []
    datapacks = []
    for item in os.listdir(datapacks_dir):
        item_path = os.path.join(datapacks_dir, item)
        if os.path.isdir(item_path):
            has_data = os.path.exists(os.path.join(item_path, "data"))
            has_pack_mcmeta = os.path.exists(os.path.join(item_path, "pack.mcmeta"))
            if has_data and has_pack_mcmeta:
                datapacks.append(item)
    return sorted(datapacks)

def create_datapack(save_name, datapack_name):
    saves_dir = get_saves_directory()
    datapack_path = os.path.join(saves_dir, save_name, "datapacks", datapack_name)
    try:
        os.makedirs(datapack_path, exist_ok=True)
        data_path = os.path.join(datapack_path, "data")
        os.makedirs(data_path, exist_ok=True)
        pack_mcmeta = {
            "pack": {
                "pack_format": 15,
                "description": f"Pulses Loom v{APP_VERSION} · TaCZ loot table"
            }
        }
        pack_mcmeta_path = os.path.join(datapack_path, "pack.mcmeta")
        with open(pack_mcmeta_path, 'w', encoding='utf-8') as f:
            json.dump(pack_mcmeta, f, indent=2, ensure_ascii=False)
        return True, f"成功创建数据包: {datapack_name}"
    except Exception as e:
        return False, f"创建数据包失败: {e}"

def load_blacklist_from_file(blacklist_path):
    entries = []
    try:
        if os.path.exists(blacklist_path):
            with open(blacklist_path, 'r', encoding='utf-8') as f:
                lines = f.readlines()
                for line in lines:
                    entry = line.strip()
                    if entry and not entry.startswith('#'):
                        entries.append(entry)
        return entries
    except Exception as e:
        print(f"加载黑名单文件失败: {e}")
        return []

def is_blacklisted(item_id, blacklist_entries):
    """
    检查任何ID（枪械/近战/投掷物/配件）是否在黑名单中
    支持：
    - 精确匹配：namespace:item
    - 命名空间通配符：namespace:*
    - 反选：!namespace:item（白名单）
    """
    if not blacklist_entries:
        return False
    if not item_id:
        return False
    # 先检查反选（白名单）
    for entry in blacklist_entries:
        if entry.startswith('!'):
            target = entry[1:]
            if target == item_id:
                return False
    # 再检查黑名单
    for entry in blacklist_entries:
        if entry.startswith('!'):
            continue
        if entry.endswith(':*'):
            namespace = entry[:-2]
            if item_id.startswith(f"{namespace}:"):
                return True
        else:
            if entry == item_id:
                return True
    return False

def get_loot_table_paths(save_name, datapack_name):
    saves_dir = get_saves_directory()
    base_path = os.path.join(saves_dir, save_name, "datapacks", datapack_name, "data")
    return {
        "gun_main": os.path.join(base_path, "random_game", "loot_tables"),
        "gun_type": os.path.join(base_path, "firearms_loot_expansion", "loot_tables"),
        "attachment": os.path.join(base_path, "attachments_loot_expansion", "loot_tables"),
        "melee": os.path.join(base_path, "random_game", "loot_tables")
    }

def parse_json_text(content):
    """先按标准 JSON 解析（绝大多数文件没有注释），失败再回退到去注释清洗。

    两条路径对“带注释的文件”结果一致；对“无注释文件”直接解析更快。
    """
    if content is None:
        return None
    try:
        return json.loads(content)
    except Exception:
        pass
    try:
        return json.loads(clean_json_content(content))
    except Exception:
        return None


def clean_json_content(content):
    lines = content.split('\n')
    cleaned_lines = []
    for line in lines:
        stripped_line = line.strip()
        if not stripped_line.startswith('//') and stripped_line != '':
            cleaned_lines.append(line)
    return '\n'.join(cleaned_lines)

def extract_ammo_data_from_content(content):
    try:
        extended_mag_value = None
        ammo_value = None
        bullet_value = None
        extended_mag_pattern = r'"extended_mag_ammo_amount"\s*:\s*\[\s*(\d+)'
        extended_mag_match = re.search(extended_mag_pattern, content)
        if extended_mag_match:
            extended_mag_value = int(extended_mag_match.group(1))
        ammo_pattern = r'"ammo_amount"\s*:\s*(\d+)'
        ammo_match = re.search(ammo_pattern, content)
        if ammo_match:
            ammo_value = int(ammo_match.group(1))
        if ammo_value is None:
            ammo_pattern2 = r'ammo_amount\s*:\s*(\d+)'
            ammo_match2 = re.search(ammo_pattern2, content)
            if ammo_match2:
                ammo_value = int(ammo_match2.group(1))
        final_ammo = None
        if extended_mag_value is not None and ammo_value is not None:
            final_ammo = min(extended_mag_value, ammo_value)
        elif extended_mag_value is not None:
            final_ammo = extended_mag_value
        elif ammo_value is not None:
            final_ammo = ammo_value
        if final_ammo is None:
            bullet_pattern = r'"bullet_amount"\s*:\s*(\d+)'
            bullet_match = re.search(bullet_pattern, content)
            if bullet_match:
                bullet_value = int(bullet_match.group(1))
                final_ammo = bullet_value
        if final_ammo is not None:
            if final_ammo > 9999 or final_ammo < 0:
                return 0, True
            else:
                return final_ammo, False
        return None, False
    except Exception:
        return None, False

def determine_fire_mode(content):
    cleaned_content = clean_json_content(content)
    content_upper = cleaned_content.upper()
    auto_pattern = r'"fire_mode"\s*:\s*\[[^\]]*"AUTO"[^\]]*\]'
    auto_match = re.search(auto_pattern, content_upper, re.IGNORECASE)
    if auto_match:
        return "AUTO", False
    burst_pattern = r'"fire_mode"\s*:\s*\[[^\]]*"BURST"[^\]]*\]'
    burst_match = re.search(burst_pattern, content_upper, re.IGNORECASE)
    if burst_match:
        return "BURST", False
    semi_pattern = r'"fire_mode"\s*:\s*\[[^\]]*"SEMI"[^\]]*\]'
    semi_match = re.search(semi_pattern, content_upper, re.IGNORECASE)
    if semi_match:
        return "SEMI", False
    has_fire_mode = '"fire_mode"' in cleaned_content
    if has_fire_mode:
        if 'AUTO' in content_upper:
            return "AUTO", False
        elif 'BURST' in content_upper:
            return "BURST", False
        elif 'SEMI' in content_upper:
            return "SEMI", False
        else:
            return "SEMI", True
    else:
        return "SEMI", True

def find_gun_data_files_in_folder(folder_path):
    gun_data_files_by_namespace = {}
    total_files = 0
    try:
        for root, dirs, files in os.walk(folder_path):
            path_parts = root.split(os.sep)
            if len(path_parts) >= 4 and path_parts[-2:] == ['data', 'guns']:
                namespace = path_parts[-3]
                if namespace not in gun_data_files_by_namespace:
                    gun_data_files_by_namespace[namespace] = []
                for file in files:
                    if file.endswith('_data.json'):
                        gun_id = file.replace('_data.json', '')
                        file_path = os.path.join(root, file)
                        gun_data_files_by_namespace[namespace].append((namespace, gun_id, file_path))
                        total_files += 1
        return gun_data_files_by_namespace, total_files, f"在 {os.path.basename(folder_path)} 中找到 {total_files} 个guns数据文件"
    except Exception as e:
        return {}, 0, f"查找guns数据文件时发生错误: {e}"

# ========== 修改：近战武器支持黑名单过滤 ==========
def find_melee_files_in_folder(folder_path, blacklist_entries=None):
    """
    查找所有近战武器/投掷物的index文件
    支持黑名单过滤（黑名单中的近战武器/投掷物会被剔除）
    """
    melee_items = []
    filtered_melee = []
    if blacklist_entries is None:
        blacklist_entries = []
    try:
        for root, dirs, files in os.walk(folder_path):
            path_parts = root.split(os.sep)
            if len(path_parts) >= 5 and path_parts[-2:] == ['index', 'melee']:
                namespace = path_parts[-3]
                for file in files:
                    if file.endswith('.json'):
                        melee_id = file.replace('.json', '')
                        full_melee_id = f"{namespace}:{melee_id}"
                        # 检查黑名单
                        if is_blacklisted(full_melee_id, blacklist_entries):
                            filtered_melee.append(full_melee_id)
                            continue
                        file_path = os.path.join(root, file)
                        melee_items.append({
                            'id': full_melee_id,
                            'namespace': namespace,
                            'melee_id': melee_id,
                            'file_path': file_path
                        })
        msg = f"在 {os.path.basename(folder_path)} 中找到 {len(melee_items)} 个近战武器/投掷物项目"
        if filtered_melee:
            msg += f"（黑名单过滤 {len(filtered_melee)} 个）"
        return melee_items, filtered_melee, msg
    except Exception as e:
        return [], [], f"查找近战武器文件时发生错误: {e}"

def find_attachment_files_in_folder(folder_path):
    attachment_items = []
    try:
        for root, dirs, files in os.walk(folder_path):
            path_parts = root.split(os.sep)
            if len(path_parts) >= 5 and path_parts[-2:] == ['index', 'attachments']:
                namespace = path_parts[-3]
                for file in files:
                    if file.endswith('.json'):
                        attachment_id = file.replace('.json', '')
                        full_attachment_id = f"{namespace}:{attachment_id}"
                        file_path = os.path.join(root, file)
                        try:
                            with open(file_path, 'r', encoding='utf-8') as f:
                                content = f.read()
                            data = parse_json_text(content)
                            attachment_type = normalize_attachment_type(
                                data.get('type', '') if isinstance(data, dict) else '')
                            if attachment_type in ATTACHMENT_TYPES:
                                attachment_items.append({
                                    'id': full_attachment_id,
                                    'type': attachment_type,
                                    'namespace': namespace,
                                    'attachment_id': attachment_id,
                                    'file_path': file_path
                                })
                            else:
                                attachment_items.append({
                                    'id': full_attachment_id,
                                    'type': None,
                                    'namespace': namespace,
                                    'attachment_id': attachment_id,
                                    'file_path': file_path
                                })
                        except (json.JSONDecodeError, Exception):
                            attachment_items.append({
                                'id': full_attachment_id,
                                'type': None,
                                'namespace': namespace,
                                'attachment_id': attachment_id,
                                'file_path': file_path
                            })
        type_stats = {}
        for item in attachment_items:
            if item['type']:
                type_stats[item['type']] = type_stats.get(item['type'], 0) + 1
        stats_message = f"在 {os.path.basename(folder_path)} 中找到 {len(attachment_items)} 个配件项目"
        if type_stats:
            stats_message += "，其中:"
            for att_type in ATTACHMENT_TYPES:
                count = type_stats.get(att_type, 0)
                if count > 0:
                    stats_message += f"\n  {att_type}: {count} 个"
        no_type_count = len([item for item in attachment_items if item['type'] is None])
        if no_type_count > 0:
            stats_message += f"\n  无有效类型: {no_type_count} 个"
        return attachment_items, stats_message
    except Exception as e:
        return [], f"查找配件文件时发生错误: {e}"

def load_index_files_from_folder(folder_path):
    index_gun_types = {}
    no_type_guns = []
    total_count = 0
    try:
        for root, dirs, files in os.walk(folder_path):
            path_parts = root.split(os.sep)
            if len(path_parts) >= 4 and path_parts[-2:] == ['index', 'guns']:
                namespace = path_parts[-3]
                if namespace not in index_gun_types:
                    index_gun_types[namespace] = {}
                for file in files:
                    if file.endswith('.json'):
                        gun_id = file.replace('.json', '')
                        full_gun_id = f"{namespace}:{gun_id}"
                        file_path = os.path.join(root, file)
                        try:
                            with open(file_path, 'r', encoding='utf-8') as f:
                                content = f.read()
                            try:
                                data = parse_json_text(content)
                                if not isinstance(data, dict):
                                    raise ValueError('not a json object')
                                gun_type = str(data.get('type', '')).lower()
                                gun_type = TYPE_MAPPING.get(gun_type, gun_type)
                                if gun_type in GUN_TYPES:
                                    index_gun_types[namespace][full_gun_id] = gun_type
                                else:
                                    no_type_guns.append(full_gun_id)
                                    index_gun_types[namespace][full_gun_id] = None
                            except json.JSONDecodeError:
                                no_type_guns.append(full_gun_id)
                                index_gun_types[namespace][full_gun_id] = None
                        except Exception:
                            no_type_guns.append(full_gun_id)
                            index_gun_types[namespace][full_gun_id] = None
                        total_count += 1
        type_stats = {}
        for namespace in index_gun_types:
            for gun_id, gun_type in index_gun_types[namespace].items():
                if gun_type:
                    type_stats[gun_type] = type_stats.get(gun_type, 0) + 1
        stats_message = f"从 {os.path.basename(folder_path)} 加载了 {total_count} 个有效枪械ID"
        if type_stats:
            stats_message += "，其中:"
            for gun_type in GUN_TYPES:
                count = type_stats.get(gun_type, 0)
                if count > 0:
                    stats_message += f"\n  {gun_type}: {count} 个"
        if no_type_guns:
            stats_message += f"\n  无有效类型: {len(no_type_guns)} 个"
        return index_gun_types, no_type_guns, stats_message
    except Exception as e:
        return {}, [], f"加载index文件时发生错误: {e}"

# ==================== 枪包扫描（v6：单次遍历 / zip 内存解析） ====================

class BlacklistIndex:
    """黑名单的预编译形式：语义与 is_blacklisted(list) 完全一致，但每次匹配是 O(1) 查表。"""

    __slots__ = ('exact', 'wildcards', 'negations')

    def __init__(self, entries):
        self.exact = set()
        self.wildcards = []
        self.negations = set()
        for entry in entries or []:
            if not entry:
                continue
            if entry.startswith('!'):
                self.negations.add(entry[1:])
            elif entry.endswith(':*'):
                self.wildcards.append(entry[:-2])
            else:
                self.exact.add(entry)

    def matches(self, item_id):
        if not item_id:
            return False
        if item_id in self.negations:
            return False
        if item_id in self.exact:
            return True
        for namespace in self.wildcards:
            if item_id.startswith(namespace + ':'):
                return True
        return False


def compile_blacklist(entries):
    if isinstance(entries, BlacklistIndex):
        return entries
    return BlacklistIndex(entries)


def _classify_pack_entry(dir_parts, filename):
    """按所在目录 + 文件名判断条目类型。

    dir_parts 是“文件所在目录”的路径分段；folder 模式来自 os.walk(root)，
    zip 模式来自 namelist 去掉文件名。分类规则与原版 4 个 os.walk 的条件等价。
    """
    if len(dir_parts) < 3:
        return None
    tail = dir_parts[-2:]
    if tail == ['index', 'guns'] and filename.endswith('.json'):
        return 'gun_index', dir_parts[-3], filename[:-5]
    if tail == ['data', 'guns'] and filename.endswith('_data.json'):
        return 'gun_data', dir_parts[-3], filename[:-len('_data.json')]
    if tail == ['index', 'melee'] and filename.endswith('.json'):
        return 'melee', dir_parts[-3], filename[:-5]
    if tail == ['index', 'attachments'] and filename.endswith('.json'):
        return 'attachments', dir_parts[-3], filename[:-5]
    return None


def scan_pack(package_path):
    """单次遍历读取枪包（文件夹或 zip），返回四类条目：

    {'gun_index': [(ns, id, content)], 'gun_data': [...], 'melee': [(ns, id, None)], 'attachments': [...]}

    顺序 = 遍历顺序（文件夹为 os.walk，zip 为 namelist），与原版各分类的收集顺序一致。
    """
    scanned = {'gun_index': [], 'gun_data': [], 'melee': [], 'attachments': []}
    if package_path.lower().endswith('.zip'):
        with zipfile.ZipFile(package_path, 'r') as zf:
            for name in zf.namelist():
                if name.endswith('/'):
                    continue
                parts = name.split('/')
                if len(parts) < 2:
                    continue
                kind = _classify_pack_entry(parts[:-1], parts[-1])
                if kind is None:
                    continue
                entry_type, namespace, item_id = kind
                content = None
                if entry_type != 'melee':
                    try:
                        content = zf.read(name).decode('utf-8')
                    except Exception:
                        content = None
                scanned[entry_type].append((namespace, item_id, content))
    else:
        for root, dirs, files in os.walk(package_path):
            dir_parts = root.split(os.sep)
            for filename in files:
                kind = _classify_pack_entry(dir_parts, filename)
                if kind is None:
                    continue
                entry_type, namespace, item_id = kind
                content = None
                if entry_type != 'melee':
                    try:
                        with open(os.path.join(root, filename), 'r', encoding='utf-8') as handle:
                            content = handle.read()
                    except Exception:
                        content = None
                scanned[entry_type].append((namespace, item_id, content))
    return scanned


def _describe_index(scanned, index_gun_types, no_type_guns, folder_basename):
    total_count = sum(len(entries) for entries in scanned['gun_index'])
    type_stats = {}
    for namespace in index_gun_types:
        for gun_type in index_gun_types[namespace].values():
            if gun_type:
                type_stats[gun_type] = type_stats.get(gun_type, 0) + 1
    message = f"从 {folder_basename} 加载了 {total_count} 个有效枪械ID"
    if type_stats:
        message += "，其中:"
        for gun_type in GUN_TYPES:
            count = type_stats.get(gun_type, 0)
            if count > 0:
                message += f"\n  {gun_type}: {count} 个"
    if no_type_guns:
        message += f"\n  无有效类型: {len(no_type_guns)} 个"
    return message


def process_scanned_data(scanned, blacklist_entries, folder_name, folder_path=None):
    """与 v5 的 process_folder_data 结果完全等价，只是数据来自 scan_pack（不再重复走盘/解压）。"""
    blacklist = compile_blacklist(blacklist_entries)
    gun_results = []
    filtered_guns = []
    missing_texture_guns = []
    error_entries = []
    no_type_guns = []
    melee_items = []
    filtered_melee = []
    attachment_items = []

    # ---- index ----
    index_gun_types = {}
    for namespace, gun_id, content in scanned['gun_index']:
        full_gun_id = f"{namespace}:{gun_id}"
        index_gun_types.setdefault(namespace, {})
        data = parse_json_text(content)
        gun_type = None
        if isinstance(data, dict):
            raw_type = data.get('type', '')
            gun_type = TYPE_MAPPING.get(str(raw_type).lower(), str(raw_type).lower())
            if gun_type not in GUN_TYPES:
                gun_type = None
        if gun_type is None:
            no_type_guns.append(full_gun_id)
        index_gun_types[namespace][full_gun_id] = gun_type

    # ---- gun data ----
    gun_data_by_namespace = {}
    for namespace, gun_id, content in scanned['gun_data']:
        gun_data_by_namespace.setdefault(namespace, []).append((namespace, gun_id, content))
    total_gun_files = sum(len(items) for items in gun_data_by_namespace.values())

    for namespace, file_list in gun_data_by_namespace.items():
        for namespace_inner, gun_id, content in file_list:
            full_gun_id = f"{namespace_inner}:{gun_id}"
            if blacklist.matches(full_gun_id):
                filtered_guns.append(full_gun_id)
                continue
            gun_type = None
            if namespace_inner in index_gun_types:
                if full_gun_id in index_gun_types[namespace_inner]:
                    gun_type = index_gun_types[namespace_inner][full_gun_id]
                else:
                    missing_texture_guns.append(full_gun_id)
                    continue
            if gun_type is None and namespace_inner in index_gun_types:
                no_type_guns.append(full_gun_id)
            ammo_amount, ammo_error = extract_ammo_data_from_content(content or '')
            fire_mode, fire_mode_error = determine_fire_mode(content or '')
            if ammo_error and ammo_amount == 0:
                gun_results.append((full_gun_id, 0, fire_mode, gun_type))
            else:
                gun_results.append((full_gun_id, ammo_amount, fire_mode, gun_type))
            if ammo_amount is None or fire_mode_error or ammo_error:
                error_info = {
                    'gun_id': full_gun_id,
                    'error_type': [],
                    'ammo_missing': ammo_amount is None,
                    'ammo_error': ammo_error,
                    'fire_mode_error': fire_mode_error,
                    'fire_mode': fire_mode,
                    'final_ammo': 0 if ammo_error and ammo_amount == 0 else ammo_amount,
                    'gun_type': gun_type
                }
                if ammo_amount is None:
                    error_info['error_type'].append('弹药数据缺失')
                if ammo_error:
                    error_info['error_type'].append('弹药数异常')
                if fire_mode_error:
                    error_info['error_type'].append('开火模式检测失败')
                if gun_type is None and namespace_inner in index_gun_types:
                    error_info['error_type'].append('类型数据缺失')
                error_entries.append(error_info)

    # ---- melee ----
    for namespace, melee_id, _content in scanned['melee']:
        full_melee_id = f"{namespace}:{melee_id}"
        if blacklist.matches(full_melee_id):
            filtered_melee.append(full_melee_id)
            continue
        melee_items.append({
            'id': full_melee_id,
            'namespace': namespace,
            'melee_id': melee_id,
            'file_path': None
        })

    # ---- attachments ----
    for namespace, attachment_id, content in scanned['attachments']:
        full_attachment_id = f"{namespace}:{attachment_id}"
        data = parse_json_text(content)
        attachment_type = None
        if isinstance(data, dict):
            normalized = normalize_attachment_type(data.get('type', ''))
            if normalized in ATTACHMENT_TYPES:
                attachment_type = normalized
        attachment_items.append({
            'id': full_attachment_id,
            'type': attachment_type,
            'namespace': namespace,
            'attachment_id': attachment_id,
            'file_path': None
        })

    folder_basename = folder_name if folder_name else os.path.basename(folder_path or '')
    index_msg = _describe_index(scanned, index_gun_types, no_type_guns, folder_basename)
    gun_msg = f"在 {folder_basename} 中找到 {total_gun_files} 个guns数据文件"

    melee_msg = None
    if melee_items or filtered_melee:
        melee_msg = f"在 {folder_basename} 中找到 {len(melee_items)} 个近战武器/投掷物项目"
        if filtered_melee:
            melee_msg += f"（黑名单过滤 {len(filtered_melee)} 个）"

    attachment_msg = None
    if attachment_items:
        type_stats = {}
        for item in attachment_items:
            if item['type']:
                type_stats[item['type']] = type_stats.get(item['type'], 0) + 1
        attachment_msg = f"在 {folder_basename} 中找到 {len(attachment_items)} 个配件项目"
        if type_stats:
            attachment_msg += "，其中:"
            for att_type in ATTACHMENT_TYPES:
                count = type_stats.get(att_type, 0)
                if count > 0:
                    attachment_msg += f"\n  {att_type}: {count} 个"
        no_type_count = len([item for item in attachment_items if item['type'] is None])
        if no_type_count > 0:
            attachment_msg += f"\n  无有效类型: {no_type_count} 个"

    return {
        'folder_name': folder_name,
        'folder_path': folder_path,
        'gun_results': gun_results,
        'filtered_guns': filtered_guns,
        'missing_texture_guns': missing_texture_guns,
        'error_entries': error_entries,
        'no_type_guns': no_type_guns,
        'melee_items': melee_items,
        'filtered_melee': filtered_melee,
        'attachment_items': attachment_items,
        'gun_data_files_count': total_gun_files,
        'messages': {
            'index': index_msg,
            'gun': gun_msg,
            'melee': melee_msg,
            'attachment': attachment_msg
        }
    }


def process_folder_data(folder_path, blacklist_entries, folder_name=None):
    """v6：改为单次遍历（结果与 v5 完全一致）。"""
    if folder_name is None:
        folder_name = os.path.basename(folder_path)
    try:
        scanned = scan_pack(folder_path)
        return process_scanned_data(scanned, blacklist_entries, folder_name, folder_path)
    except Exception as e:
        return {
            'folder_name': folder_name,
            'folder_path': folder_path,
            'gun_results': [],
            'filtered_guns': [],
            'missing_texture_guns': [],
            'error_entries': [],
            'no_type_guns': [],
            'melee_items': [],
            'filtered_melee': [],
            'attachment_items': [],
            'gun_data_files_count': 0,
            'messages': {
                'index': f"处理index文件时发生错误: {e}",
                'gun': "",
                'melee': "",
                'attachment': ""
            }
        }


# ========== 获取枪包中指定命名空间下的所有文件结构和内容 ==========
def get_namespace_file_structure(package_path, namespace):
    """
    获取枪包中指定命名空间下的所有文件路径（相对路径），用于精确比较
    """
    files = set()
    prefix = f"data/{namespace}/"
    
    if package_path.lower().endswith('.zip'):
        try:
            with zipfile.ZipFile(package_path, 'r') as zf:
                for name in zf.namelist():
                    if name.startswith(prefix) and not name.endswith('/'):
                        rel_path = name[len(prefix):]
                        files.add(rel_path)
        except Exception:
            pass
    else:
        namespace_path = os.path.join(package_path, "data", namespace)
        if os.path.isdir(namespace_path):
            try:
                for root, dirs, file_list in os.walk(namespace_path):
                    rel_root = os.path.relpath(root, namespace_path)
                    if rel_root == '.':
                        rel_root = ''
                    for file in file_list:
                        if rel_root:
                            rel_path = os.path.join(rel_root, file)
                        else:
                            rel_path = file
                        files.add(rel_path)
            except Exception:
                pass
    return files

# ========== 获取枪包命名空间信息 ==========
def get_package_namespaces(package_path):
    """
    提取枪包的命名空间列表（data/下的第一级子目录）
    排除 "tacz" 命名空间
    """
    namespaces = []
    if package_path.lower().endswith('.zip'):
        try:
            with zipfile.ZipFile(package_path, 'r') as zf:
                for name in zf.namelist():
                    parts = name.split('/')
                    if len(parts) >= 2 and parts[0] == 'data':
                        namespace = parts[1]
                        if namespace and namespace not in namespaces and namespace != 'tacz':
                            namespaces.append(namespace)
        except Exception:
            pass
    else:
        data_path = os.path.join(package_path, 'data')
        if os.path.isdir(data_path):
            try:
                for item in os.listdir(data_path):
                    item_path = os.path.join(data_path, item)
                    if os.path.isdir(item_path) and item != 'tacz':
                        namespaces.append(item)
            except Exception:
                pass
    return namespaces

# ========== 精确检测重复枪包 ==========
JUNK_FILES = {'desktop.ini', 'thumbs.db', '.ds_store'}
# A pack is identified by its gun namespaces only. Attachment/melee-only namespaces are
# shared helpers in many packs (for example data/lrtactical) and must never pair two packs.
CONTENT_PREFIXES = ('index/guns/', 'data/guns/')
SHARED_NAMESPACES = {'lrtactical', 'tacz', 'minecraft', 'forge'}


def _is_junk(relative_path):
    return os.path.basename(relative_path).lower() in JUNK_FILES


def _read_pack_paths(package_path):
    """Cheap first pass: {namespace: set(relative paths)} without reading file contents."""
    index = {}
    is_zip = package_path.lower().endswith('.zip')

    def add(relative):
        if _is_junk(relative):
            return
        parts = relative.split('/')
        if len(parts) < 2:
            return
        index.setdefault(parts[0], set()).add('/'.join(parts[1:]))

    if is_zip:
        try:
            with zipfile.ZipFile(package_path, 'r') as zf:
                for name in zf.namelist():
                    if name.endswith('/') or not name.startswith('data/'):
                        continue
                    add(name[len('data/'):])
        except Exception:
            return {}
    else:
        base = os.path.join(package_path, 'data')
        if not os.path.isdir(base):
            return {}
        for root, _dirs, files in os.walk(base):
            for name in files:
                add(os.path.relpath(os.path.join(root, name), base).replace(os.sep, '/'))
    return index


def _hash_namespace(package_path, namespace, relatives):
    """Second pass, only for packs that already share an identical file list."""
    digests = {}
    prefix = f'data/{namespace}/'
    if package_path.lower().endswith('.zip'):
        try:
            with zipfile.ZipFile(package_path, 'r') as zf:
                for relative in relatives:
                    try:
                        digests[relative] = hashlib.sha256(zf.read(prefix + relative)).hexdigest()
                    except Exception:
                        digests[relative] = None
        except Exception:
            return None
    else:
        base = os.path.join(package_path, 'data', namespace)
        for relative in relatives:
            try:
                with open(os.path.join(base, relative.replace('/', os.sep)), 'rb') as handle:
                    digests[relative] = hashlib.sha256(handle.read()).hexdigest()
            except Exception:
                digests[relative] = None
    return tuple(sorted(digests.get(relative) for relative in relatives))


def _content_namespaces(index):
    """Gun namespaces only; shared helper namespaces never identify a pack."""
    result = {}
    for namespace, files in index.items():
        if not namespace or namespace in SHARED_NAMESPACES:
            continue
        if any(relative.startswith(CONTENT_PREFIXES) for relative in files):
            result[namespace] = files
    return result


def find_duplicate_packages(source_dir):
    """Detect true duplicate gun packs.

    A pack is only compared on its gun-content namespaces, and two packs are duplicates
    only when the namespace file list AND every file hash match. Shared helper namespaces
    (for example data/lrtactical) and stray files can no longer pair unrelated packs.
    """
    if not os.path.exists(source_dir):
        return {}, []

    all_packages = []
    for file in sorted(os.listdir(source_dir)):
        if file.endswith('.zip'):
            all_packages.append(os.path.join(source_dir, file))
    for item in sorted(os.listdir(source_dir)):
        item_path = os.path.join(source_dir, item)
        if os.path.isdir(item_path) and not item.startswith('.') and item != 'tacz_default_gun':
            if os.path.exists(os.path.join(item_path, 'data')):
                all_packages.append(item_path)
    default_path = os.path.join(source_dir, 'tacz_default_gun')
    if os.path.isdir(default_path) and default_path not in all_packages:
        all_packages.append(default_path)

    paths = {p: _read_pack_paths(p) for p in all_packages}
    content = {p: _content_namespaces(paths[p]) for p in all_packages}
    pack_namespaces = {p: set(ns) for p, ns in content.items() if ns}

    duplicate_info = {}
    seen = set()
    supplement = set()

    for namespace in sorted({ns for namespaces in pack_namespaces.values() for ns in namespaces}):
        owners = [p for p in all_packages if namespace in content.get(p, {})]
        if len(owners) <= 1:
            continue
        supplement.update(owners)
        by_structure = {}
        for p in owners:
            by_structure.setdefault(tuple(sorted(content[p][namespace])), []).append(p)

        for signature, group in by_structure.items():
            if len(group) <= 1:
                continue
            by_content = {}
            for p in group:
                digests = _hash_namespace(p, namespace, signature)
                by_content.setdefault(digests, []).append(p)
            for identical in by_content.values():
                if len(identical) <= 1:
                    continue
                identical = sorted(identical)
                main_pkg, copies = identical[0], identical[1:]
                if main_pkg in seen:
                    continue
                duplicate_info.setdefault(namespace, []).append((main_pkg, copies))
                seen.update(identical)

    # A "supplement" is a pack that shares a namespace with another pack but differs in
    # structure or content. Packs with unique namespaces are simply normal packs (as in v5).
    supplement_packages = sorted(p for p in supplement if p not in seen and p != default_path)
    return duplicate_info, supplement_packages


# ========== 删除文件到回收站 ==========
def delete_to_recycle_bin(file_path):
    """
    将文件删除到回收站（跨平台）
    """
    try:
        if platform.system() == "Windows":
            try:
                import winshell
                winshell.recycle_bin().delete(file_path)
                return True
            except ImportError:
                try:
                    import ctypes
                    from ctypes import wintypes
                    
                    class SHFILEOPSTRUCT(ctypes.Structure):
                        _fields_ = [
                            ('hwnd', wintypes.HWND),
                            ('wFunc', wintypes.UINT),
                            ('pFrom', wintypes.LPCWSTR),
                            ('pTo', wintypes.LPCWSTR),
                            ('fFlags', wintypes.WORD),
                            ('fAnyOperationsAborted', wintypes.BOOL),
                            ('hNameMappings', ctypes.c_void_p),
                            ('lpszProgressTitle', wintypes.LPCWSTR),
                        ]
                    
                    FO_DELETE = 0x0003
                    FOF_ALLOWUNDO = 0x0040
                    FOF_NOCONFIRMATION = 0x0010
                    
                    path_buffer = file_path + '\0\0'
                    
                    op = SHFILEOPSTRUCT()
                    op.wFunc = FO_DELETE
                    op.pFrom = path_buffer
                    op.fFlags = FOF_ALLOWUNDO | FOF_NOCONFIRMATION
                    
                    result = ctypes.windll.shell32.SHFileOperationW(ctypes.byref(op))
                    return result == 0
                except Exception:
                    if os.path.isfile(file_path):
                        os.remove(file_path)
                    elif os.path.isdir(file_path):
                        shutil.rmtree(file_path, ignore_errors=True)
                    return True
        elif platform.system() == "Darwin":
            try:
                script = f'tell application "Finder" to delete POSIX file "{file_path}"'
                subprocess.run(['osascript', '-e', script], capture_output=True, check=False)
                return True
            except Exception:
                if os.path.isfile(file_path):
                    os.remove(file_path)
                elif os.path.isdir(file_path):
                    shutil.rmtree(file_path, ignore_errors=True)
                return True
        else:
            try:
                subprocess.run(['trash-put', file_path], capture_output=True, check=False)
                return True
            except:
                try:
                    subprocess.run(['gio', 'trash', file_path], capture_output=True, check=False)
                    return True
                except:
                    if os.path.isfile(file_path):
                        os.remove(file_path)
                    elif os.path.isdir(file_path):
                        shutil.rmtree(file_path, ignore_errors=True)
                    return True
    except Exception:
        try:
            if os.path.isfile(file_path):
                os.remove(file_path)
            elif os.path.isdir(file_path):
                shutil.rmtree(file_path, ignore_errors=True)
            return True
        except:
            return False

LEGACY_EXTRACT_ENABLED = (os.environ.get('PULSES_LOOM_LEGACY_EXTRACT', os.environ.get('NTLG_LEGACY_EXTRACT', '0')) not in ('', '0', 'false', 'False'))


def process_zip_by_extracting(package_path, package_name, package_dir, blacklist_entries,
                              progress_callback, total_packages, current_package_index):
    """兼容路径：解压到临时目录后按文件夹处理（v5 行为）。"""
    extract_folder_name = os.path.splitext(package_name)[0]
    extract_folder = os.path.join(package_dir, extract_folder_name)
    if os.path.exists(extract_folder):
        try:
            shutil.rmtree(extract_folder)
        except Exception:
            pass
    progress_callback('log', f"开始解压: {package_name}")
    with zipfile.ZipFile(package_path, 'r') as zip_ref:
        zip_ref.extractall(extract_folder)
    progress_callback('log', f"  ✓ 解压完成: {package_name}")
    folder_data = process_folder_data(extract_folder, blacklist_entries, extract_folder_name)
    try:
        shutil.rmtree(extract_folder, ignore_errors=True)
        progress_callback('log', f"  已删除临时文件夹: {extract_folder_name}")
    except Exception as e:
        progress_callback('log', f"  ⚠️ 无法删除临时文件夹 {extract_folder_name}: {e}")
    return folder_data


# ========== 处理单个枪包（解压 + 处理） ==========
def extract_and_process_single_package(package_path, blacklist_entries, progress_callback, total_packages, current_package_index):
    try:
        package_name = os.path.basename(package_path)
        package_dir = os.path.dirname(package_path)
        is_zip = package_path.lower().endswith('.zip')
        # v6：zip 默认直接在内存里解析（不再解压到磁盘）；遇到异常自动回退到解压流程。
        # 需要旧行为时设环境变量 NTLG_LEGACY_EXTRACT=1。
        if is_zip and not LEGACY_EXTRACT_ENABLED:
            folder_name = os.path.splitext(package_name)[0]
            progress_callback('progress', ('extract_start', package_name, total_packages, current_package_index))
            progress_callback('progress', ('extract_done', package_name, total_packages, current_package_index))
            progress_callback('log', f"开始解析: {package_name}（内存模式）")
            progress_callback('progress', ('parse_start', folder_name, total_packages, current_package_index))
            try:
                scanned = scan_pack(package_path)
                folder_data = process_scanned_data(scanned, blacklist_entries, folder_name, None)
            except Exception as fast_error:
                progress_callback('log', f"  ⚠️ 内存解析失败({fast_error})，回退到解压模式")
                folder_data = process_zip_by_extracting(package_path, package_name, package_dir, blacklist_entries,
                                                        progress_callback, total_packages, current_package_index)
            progress_callback('progress', ('parse_done', package_name, total_packages, current_package_index, len(folder_data['gun_results'])))
            if folder_data['messages']['index']:
                progress_callback('log', f"  {folder_data['messages']['index']}")
            if folder_data['messages']['gun']:
                progress_callback('log', f"  {folder_data['messages']['gun']}")
            if folder_data['messages']['melee']:
                progress_callback('log', f"  {folder_data['messages']['melee']}")
            if folder_data['messages']['attachment']:
                progress_callback('log', f"  {folder_data['messages']['attachment']}")
            return True, package_name, folder_data
        if is_zip:
            extract_folder_name = os.path.splitext(package_name)[0]
            extract_folder = os.path.join(package_dir, extract_folder_name)
            if os.path.exists(extract_folder):
                try:
                    shutil.rmtree(extract_folder)
                except:
                    pass
            progress_callback('log', f"开始解压: {package_name}")
            progress_callback('progress', ('extract_start', package_name, total_packages, current_package_index))
            with zipfile.ZipFile(package_path, 'r') as zip_ref:
                zip_ref.extractall(extract_folder)
            progress_callback('log', f"  ✓ 解压完成: {package_name}")
            progress_callback('progress', ('extract_done', package_name, total_packages, current_package_index))
            progress_callback('log', f"  开始解析: {extract_folder_name}")
            progress_callback('progress', ('parse_start', extract_folder_name, total_packages, current_package_index))
            folder_data = process_folder_data(extract_folder, blacklist_entries, extract_folder_name)
            try:
                shutil.rmtree(extract_folder, ignore_errors=True)
                progress_callback('log', f"  已删除临时文件夹: {extract_folder_name}")
            except Exception as e:
                progress_callback('log', f"  ⚠️ 无法删除临时文件夹 {extract_folder_name}: {e}")
        else:
            progress_callback('log', f"处理文件夹: {package_name}")
            progress_callback('progress', ('process_start', package_name, total_packages, current_package_index))
            folder_data = process_folder_data(package_path, blacklist_entries, package_name)
        progress_callback('progress', ('parse_done', package_name, total_packages, current_package_index, len(folder_data['gun_results'])))
        if folder_data['messages']['index']:
            progress_callback('log', f"  {folder_data['messages']['index']}")
        if folder_data['messages']['gun']:
            progress_callback('log', f"  {folder_data['messages']['gun']}")
        if folder_data['messages']['melee']:
            progress_callback('log', f"  {folder_data['messages']['melee']}")
        if folder_data['messages']['attachment']:
            progress_callback('log', f"  {folder_data['messages']['attachment']}")
        return True, package_name, folder_data
    except zipfile.BadZipFile:
        progress_callback('log', f"  ❌ {package_name} 不是有效的zip文件或已损坏")
        return False, package_name, None
    except Exception as e:
        progress_callback('log', f"  ❌ 处理 {package_name} 失败: {e}")
        return False, package_name, None

# ========== 处理 lrtactical 模组 ==========
def process_lrtactical_mod(source_dir, blacklist_entries, progress_callback):
    """
    扫描 mods 文件夹，找到 lrtactical 模组 jar，解压并提取近战武器
    支持黑名单过滤
    """
    mods_dir = os.path.join(os.path.dirname(source_dir), "mods")
    if not os.path.exists(mods_dir):
        progress_callback('log', "mods 文件夹不存在，跳过 lrtactical 适配")
        return [], []
    
    jar_files = [f for f in os.listdir(mods_dir) if f.lower().endswith('.jar') and 'lrtactical' in f.lower()]
    if not jar_files:
        progress_callback('log', "未找到 lrtactical 模组文件，跳过")
        return [], []
    
    jar_path = os.path.join(mods_dir, jar_files[0])
    progress_callback('log', f"找到 lrtactical 模组: {jar_files[0]}")
    
    extract_folder = os.path.join(mods_dir, "_lrtactical_temp_" + datetime.now().strftime("%H%M%S"))
    try:
        os.makedirs(extract_folder, exist_ok=True)
        progress_callback('log', f"  解压 lrtactical 模组...")
        with zipfile.ZipFile(jar_path, 'r') as zip_ref:
            zip_ref.extractall(extract_folder)
        
        melee_path = os.path.join(extract_folder, "data", "lrtactical", "index", "melee")
        if os.path.exists(melee_path):
            progress_callback('log', f"  提取 lrtactical 近战武器...")
            melee_items, filtered_melee, msg = find_melee_files_in_folder(extract_folder, blacklist_entries)
            progress_callback('log', f"  {msg}")
        else:
            melee_items = []
            filtered_melee = []
            progress_callback('log', f"  未找到 lrtactical 近战武器路径")
        
        try:
            shutil.rmtree(extract_folder, ignore_errors=True)
            progress_callback('log', f"  已删除临时解压文件夹")
        except:
            pass
        
        return melee_items, filtered_melee
    except Exception as e:
        progress_callback('log', f"  ❌ 处理 lrtactical 模组失败: {e}")
        try:
            shutil.rmtree(extract_folder, ignore_errors=True)
        except:
            pass
        return [], []

# ========== 并行处理主函数 ==========
def parallel_extract_and_process(source_dir, packages, blacklist_entries, max_workers=4, progress_callback=None, enable_lrtactical=True, cancel_check=None):
    """
    处理给定的包列表，并处理 lrtactical（如果启用）
    """
    try:
        all_gun_results = []
        all_filtered_guns = []
        all_missing_texture_guns = []
        all_error_entries = []
        all_no_type_guns = []
        all_melee_items = []
        all_filtered_melee = []  # 新增：被黑名单过滤的近战武器
        all_attachment_items = []
        processed_packages = set()
        
        if not packages:
            progress_callback('log', "⚠️ 未提供任何枪包")
            return {
                'gun_results': all_gun_results,
                'filtered_guns': all_filtered_guns,
                'missing_texture_guns': all_missing_texture_guns,
                'error_entries': all_error_entries,
                'no_type_guns': all_no_type_guns,
                'melee_items': all_melee_items,
                'filtered_melee': all_filtered_melee,
                'attachment_items': all_attachment_items,
                'processed_packages': processed_packages
            }, f"处理完成，共处理 {len(all_gun_results)} 个枪械数据"
        
        total_packages = len(packages)
        current_package_index = 0
        completed_count = 0
        
        with ThreadPoolExecutor(max_workers=max_workers) as executor:
            future_to_package = {}
            for package_path in packages:
                if cancel_check is not None and cancel_check():
                    break
                current_package_index += 1
                future = executor.submit(
                    extract_and_process_single_package,
                    package_path,
                    blacklist_entries,
                    progress_callback,
                    total_packages,
                    current_package_index
                )
                future_to_package[future] = package_path
            # v6：按提交顺序收集（执行仍然是并行的），输出顺序可复现。
            # On stop, cancel queued futures; already-running workers finish
            # their current package (at most max_workers).
            for future in list(future_to_package):
                if cancel_check is not None and cancel_check():
                    for pending in list(future_to_package):
                        if not pending.done():
                            pending.cancel()
                    break
                try:
                    success, package_name, folder_data = future.result()
                    if success and folder_data:
                        all_gun_results.extend(folder_data['gun_results'])
                        all_filtered_guns.extend(folder_data['filtered_guns'])
                        all_missing_texture_guns.extend(folder_data['missing_texture_guns'])
                        all_error_entries.extend(folder_data['error_entries'])
                        all_no_type_guns.extend(folder_data['no_type_guns'])
                        all_melee_items.extend(folder_data['melee_items'])
                        all_filtered_melee.extend(folder_data.get('filtered_melee', []))
                        all_attachment_items.extend(folder_data['attachment_items'])
                        processed_packages.add(folder_data['folder_name'])
                        # UI can show live aggregate counts without changing the
                        # final result or its ordering.
                        progress_callback('progress', (
                            'partial',
                            len(all_gun_results),
                            len(all_attachment_items),
                            len(all_melee_items),
                        ))
                    completed_count += 1
                    progress_callback('progress', ('overall', completed_count, total_packages))
                except Exception as e:
                    package_path = future_to_package[future]
                    progress_callback('log', f"❌ 处理任务异常 {os.path.basename(package_path)}: {e}")
        
        # 处理 lrtactical
        if enable_lrtactical:
            progress_callback('log', "\n处理 lrtactical 模组近战武器...")
            lrtactical_melee, lrtactical_filtered = process_lrtactical_mod(source_dir, blacklist_entries, progress_callback)
            if lrtactical_melee:
                all_melee_items.extend(lrtactical_melee)
                progress_callback('log', f"✓ lrtactical 模组提取到 {len(lrtactical_melee)} 个近战武器", "SUCCESS")
            else:
                progress_callback('log', "lrtactical 模组未提取到近战武器或未找到")
            if lrtactical_filtered:
                all_filtered_melee.extend(lrtactical_filtered)
        else:
            progress_callback('log', "lrtactical 适配已关闭，跳过")
        
        total_message = f"处理完成: 共处理 {len(processed_packages)} 个枪包"
        total_message += f"，提取 {len(all_gun_results)} 个枪械数据"
        total_message += f"，{len(all_melee_items)} 个近战武器/投掷物"
        total_message += f"，{len(all_attachment_items)} 个配件"
        if all_filtered_guns:
            total_message += f"，过滤 {len(all_filtered_guns)} 个枪械"
        if all_filtered_melee:
            total_message += f"，过滤 {len(all_filtered_melee)} 个近战武器/投掷物"
        if all_missing_texture_guns:
            total_message += f"，{len(all_missing_texture_guns)} 个缺少贴图"
        if all_error_entries:
            total_message += f"，{len(all_error_entries)} 个错误条目"
        if all_no_type_guns:
            total_message += f"，{len(all_no_type_guns)} 个无类型枪械"
        
        return {
            'gun_results': all_gun_results,
            'filtered_guns': all_filtered_guns,
            'missing_texture_guns': all_missing_texture_guns,
            'error_entries': all_error_entries,
            'no_type_guns': all_no_type_guns,
            'melee_items': all_melee_items,
            'filtered_melee': all_filtered_melee,
            'attachment_items': all_attachment_items,
            'processed_packages': processed_packages
        }, total_message
    except Exception as e:
        progress_callback('log', f"❌ 并行处理过程中发生错误: {e}")
        return {
            'gun_results': [],
            'filtered_guns': [],
            'missing_texture_guns': [],
            'error_entries': [],
            'no_type_guns': [],
            'melee_items': [],
            'filtered_melee': [],
            'attachment_items': [],
            'processed_packages': set()
        }, f"处理失败: {e}"

# ==================== 生成战利品表函数 ====================

def generate_loot_table_entry(full_gun_id, ammo_amount, fire_mode):
    if ammo_amount is not None:
        nbt_tag = f"{{GunCurrentAmmoCount:{ammo_amount},GunFireMode:'{fire_mode}',GunId:'{full_gun_id}',HasBulletInBarrel:1b}}"
    else:
        nbt_tag = f"{{GunFireMode:'{fire_mode}',GunId:'{full_gun_id}',HasBulletInBarrel:1b}}"
    return {
        "type": "minecraft:item",
        "name": "tacz:modern_kinetic_gun",
        "weight": 1,
        "functions": [
            {"function": "minecraft:set_nbt", "tag": nbt_tag}
        ]
    }

def generate_attachment_entry(attachment_id):
    return {
        "type": "minecraft:item",
        "name": "tacz:attachment",
        "weight": 1,
        "functions": [
            {"function": "minecraft:set_nbt", "tag": f"{{AttachmentId:'{attachment_id}'}}"}
        ]
    }

def generate_combined_loot_table(all_results):
    entries = []
    for full_gun_id, ammo_amount, fire_mode, _ in all_results:
        entry = generate_loot_table_entry(full_gun_id, ammo_amount, fire_mode)
        entries.append(entry)
    loot_table = {
        "type": "minecraft:generic",
        "pools": [{"rolls": 1, "entries": entries}]
    }
    return loot_table

def generate_type_loot_tables(all_results, type_output_dir):
    if not all_results:
        return {}, "没有枪械数据，无法生成附表"
    type_groups = {gun_type: [] for gun_type in GUN_TYPES}
    typed_guns = 0
    untyped_guns = 0
    for full_gun_id, ammo_amount, fire_mode, gun_type in all_results:
        if gun_type and gun_type in GUN_TYPES:
            type_groups[gun_type].append((full_gun_id, ammo_amount, fire_mode))
            typed_guns += 1
        else:
            untyped_guns += 1
    if not os.path.exists(type_output_dir):
        os.makedirs(type_output_dir)
    type_files = {}
    for gun_type in GUN_TYPES:
        guns_in_type = type_groups[gun_type]
        if not guns_in_type:
            continue
        entries = []
        for full_gun_id, ammo_amount, fire_mode in guns_in_type:
            entry = generate_loot_table_entry(full_gun_id, ammo_amount, fire_mode)
            entries.append(entry)
        loot_table = {
            "type": "minecraft:generic",
            "pools": [{"rolls": 1, "entries": entries}]
        }
        type_file_path = os.path.join(type_output_dir, f"{gun_type}.json")
        with open(type_file_path, 'w', encoding='utf-8') as f:
            json.dump(loot_table, f, indent=2, ensure_ascii=False)
        type_files[gun_type] = {'path': type_file_path, 'count': len(guns_in_type)}
    stats_message = f"枪械类型附表生成完成:\n  总枪械数: {len(all_results)} 个\n  已分类枪械: {typed_guns} 个\n  未分类枪械: {untyped_guns} 个\n"
    for gun_type in GUN_TYPES:
        if gun_type in type_files:
            stats_message += f"  {gun_type}: {type_files[gun_type]['count']} 个枪械\n"
    return type_files, stats_message

def generate_attachment_loot_tables(attachment_items, attachment_output_dir):
    if not attachment_items:
        return {}, "没有配件数据，无法生成配件副表"
    type_groups = {att_type: [] for att_type in ATTACHMENT_TYPES}
    typed_attachments = 0
    untyped_attachments = 0
    for item in attachment_items:
        if item['type'] and item['type'] in ATTACHMENT_TYPES:
            type_groups[item['type']].append(item['id'])
            typed_attachments += 1
        else:
            untyped_attachments += 1
    if not os.path.exists(attachment_output_dir):
        os.makedirs(attachment_output_dir)
    attachment_files = {}
    for att_type in ATTACHMENT_TYPES:
        attachments_in_type = type_groups[att_type]
        if not attachments_in_type:
            continue
        entries = []
        for attachment_id in attachments_in_type:
            entry = generate_attachment_entry(attachment_id)
            entries.append(entry)
        rolls_value = ATTACHMENT_ROLLS.get(att_type, 2)
        loot_table = {
            "type": "minecraft:generic",
            "pools": [{"rolls": rolls_value, "entries": entries}]
        }
        attachment_file_path = os.path.join(attachment_output_dir, f"{att_type}.json")
        with open(attachment_file_path, 'w', encoding='utf-8') as f:
            json.dump(loot_table, f, indent=2, ensure_ascii=False)
        attachment_files[att_type] = {
            'path': attachment_file_path,
            'count': len(attachments_in_type),
            'rolls': rolls_value
        }
    stats_message = f"配件副表生成完成:\n  总配件数: {len(attachment_items)} 个\n  已分类配件: {typed_attachments} 个\n  未分类配件: {untyped_attachments} 个\n"
    for att_type in ATTACHMENT_TYPES:
        if att_type in attachment_files:
            stats_message += f"  {att_type}: {attachment_files[att_type]['count']} 个配件 (rolls={attachment_files[att_type]['rolls']})\n"
    return attachment_files, stats_message

def save_loot_table(loot_table, output_dir, filename="tacz_gun.json"):
    try:
        if not os.path.exists(output_dir):
            os.makedirs(output_dir)
        output_path = os.path.join(output_dir, filename)
        with open(output_path, 'w', encoding='utf-8') as f:
            json.dump(loot_table, f, indent=2, ensure_ascii=False)
        return output_path, f"✓ 战利品表已保存到: {output_path}\n✓ 包含 {len(loot_table['pools'][0]['entries'])} 个条目"
    except Exception as e:
        return None, f"❌ 保存战利品表时发生错误: {e}"

def generate_melee_loot_table(melee_items, output_dir):
    try:
        if not melee_items:
            return None, "没有找到近战武器数据，无法生成战利品表"
        entries = []
        for item in melee_items:
            entry = {
                "type": "minecraft:item",
                "name": "lrtactical:melee",
                "weight": 6,
                "functions": [
                    {"function": "minecraft:set_nbt", "tag": f'{{MeleeWeaponId:"{item["id"]}"}}'}
                ]
            }
            entries.append(entry)
        loot_table = {
            "type": "minecraft:generic",
            "pools": [{"rolls": 1, "entries": entries}]
        }
        output_path = os.path.join(output_dir, "melee.json")
        with open(output_path, 'w', encoding='utf-8') as f:
            json.dump(loot_table, f, indent=2, ensure_ascii=False)
        example_text = ""
        if melee_items:
            example_text = "\n近战武器示例（前10个）:\n"
            for i, item in enumerate(melee_items[:10], 1):
                example_text += f"  {i:2d}. {item['id']}\n"
            if len(melee_items) > 10:
                example_text += f"  ... 以及另外 {len(melee_items) - 10} 个近战武器\n"
        return output_path, f"✓ 近战武器战利品表已保存到: {output_path}\n✓ 包含 {len(entries)} 个近战武器条目\n" + example_text
    except Exception as e:
        return None, f"❌ 生成近战武器战利品表时发生错误: {e}"

def open_file_in_explorer(file_path):
    try:
        if platform.system() == "Windows":
            os.startfile(file_path)
        elif platform.system() == "Darwin":
            subprocess.run(["open", file_path])
        else:
            subprocess.run(["xdg-open", file_path])
        return True
    except Exception as e:
        print(f"❌ 无法打开文件: {e}")
        return False

# ==================== GUI类 ====================

class LootTableGeneratorGUI:
    def __init__(self):
        if not GUI_AVAILABLE:
            print("错误: Tkinter不可用，无法启动GUI")
            sys.exit(1)
        
        self.root = tk.Tk()
        self.root.title("Pulses Loom - TaCZ 战利品表生成器")
        
        self.root.geometry("900x700")
        self.root.minsize(900, 700)
        
        self.set_window_icon()
        self.default_font = tkfont.nametofont("TkDefaultFont")
        self.default_font.configure(size=9)
        
        self.log_queue = queue.Queue()
        self.ui_queue = queue.Queue()
        self.is_processing = False
        self.stop_requested = False
        self.datapack_create_mode = False
        self.custom_datapack_name = tk.StringVar(value="ntlg_tacz_loottable")
        
        self.runtime_path = get_runtime_path()
        self.source_dir = get_relative_path("tacz")
        
        self.current_save = tk.StringVar()
        self.current_datapack = tk.StringVar()
        self.saves_list = []
        self.datapacks_list = []
        
        self.gun_main_output_dir = ""
        self.gun_type_output_dir = ""
        self.attachment_output_dir = ""
        self.melee_output_dir = ""
        
        self.nrg_var = tk.BooleanVar(value=True)
        self.nrg_mode = True
        
        self.lrtactical_var = tk.BooleanVar(value=True)
        
        self.blacklist_file_path = os.path.join(self.source_dir, "blacklist.txt")
        self.blacklist_file_var = tk.StringVar(value=self.blacklist_file_path)
        
        self.gun_loot_table_path = None
        self.melee_loot_table_path = None
        self.type_loot_tables = {}
        self.attachment_loot_tables = {}
        self.all_gun_results = []
        self.all_filtered_guns = []
        self.all_missing_texture_guns = []
        self.all_error_entries = []
        self.all_no_type_guns = []
        self.all_melee_items = []
        self.all_filtered_melee = []
        self.all_attachment_items = []
        
        self.total_packages = 0
        self.current_package_index = 0
        self.total_processed = 0
        
        self.create_widgets()
        self.start_log_updater()
        
        if self.nrg_var.get():
            self._apply_nrg_settings(show_warning=True)
        self.load_saves_list()
        self.root.protocol("WM_DELETE_WINDOW", self.on_closing)
        
        self.log("=" * 60)
        self.log("Pulses Loom - TaCZ 战利品表生成器")
        self.log("作者: NimShade & DeepSeek")
        self.log("创作日期: 26.9.25")
        self.log(f"程序运行目录: {self.runtime_path}")
        self.log("=" * 60)
        self.log("新特性: 黑名单支持近战武器/投掷物ID")
        self.log("=" * 60)

    def set_window_icon(self):
        try:
            icon_path = os.path.join(self.runtime_path, "icon.ico")
            if os.path.exists(icon_path):
                self.root.iconbitmap(icon_path)
        except:
            pass

    def create_widgets(self):
        self.root.grid_rowconfigure(0, weight=0)
        self.root.grid_rowconfigure(1, weight=0)
        self.root.grid_rowconfigure(2, weight=0)
        self.root.grid_rowconfigure(3, weight=0)
        self.root.grid_rowconfigure(4, weight=1)
        self.root.grid_rowconfigure(5, weight=0)
        self.root.grid_columnconfigure(0, weight=1)
        
        self.create_title_section()
        self.create_selection_section()
        self.create_options_section()
        self.create_status_section()
        self.create_log_section()
        
        self.status_bar = ttk.Label(self.root, text="就绪", relief=tk.SUNKEN, anchor=tk.W, padding=2)
        self.status_bar.grid(row=5, column=0, sticky=(tk.W, tk.E), padx=8, pady=(2, 5))

    def create_title_section(self):
        title_frame = ttk.Frame(self.root, padding="5")
        title_frame.grid(row=0, column=0, sticky=(tk.W, tk.E), padx=8, pady=(5, 2))
        title_frame.grid_columnconfigure(0, weight=1)
        title_label = ttk.Label(title_frame, text="Pulses Loom - 战利品表生成器",
                                font=("Arial", 14, "bold"), foreground="#2c3e50")
        title_label.grid(row=0, column=0, sticky=tk.W)
        subtitle_label = ttk.Label(title_frame,
                                   text="多存档支持 · 自定义黑名单(枪/近战) · 反选 · lrtactical适配 · 精确重复检测",
                                   font=("Arial", 9), foreground="#5ee5f7")
        subtitle_label.grid(row=1, column=0, sticky=tk.W, pady=(1, 0))

    def create_selection_section(self):
        selection_frame = ttk.LabelFrame(self.root, text="🎮 存档与数据包配置", padding="8")
        selection_frame.grid(row=1, column=0, sticky=(tk.W, tk.E), padx=8, pady=3)
        selection_frame.grid_columnconfigure(0, weight=0)
        selection_frame.grid_columnconfigure(1, weight=1)
        selection_frame.grid_columnconfigure(2, weight=0)
        selection_frame.grid_columnconfigure(3, weight=1)
        
        ttk.Label(selection_frame, text="选择存档:", font=("Arial", 9, "bold")).grid(row=0, column=0, sticky=tk.W, padx=(0, 8))
        self.save_combo = ttk.Combobox(selection_frame, textvariable=self.current_save, state="readonly", width=25)
        self.save_combo.grid(row=0, column=1, sticky=tk.W, padx=(0, 15))
        self.save_combo.bind('<<ComboboxSelected>>', self.on_save_selected)
        
        ttk.Label(selection_frame, text="选择数据包:", font=("Arial", 9, "bold")).grid(row=0, column=2, sticky=tk.W, padx=(0, 8))
        self.datapack_combo = ttk.Combobox(selection_frame, textvariable=self.current_datapack, state="readonly", width=25)
        self.datapack_combo.grid(row=0, column=3, sticky=tk.W)
        self.datapack_combo.bind('<<ComboboxSelected>>', self.on_datapack_selected)
        
        self.create_frame = ttk.Frame(selection_frame)
        self.create_frame.grid(row=1, column=0, columnspan=4, sticky=(tk.W, tk.E), pady=(5, 0))
        self.create_frame.grid_columnconfigure(1, weight=1)
        ttk.Label(self.create_frame, text="数据包名称:", font=("Arial", 9)).grid(row=0, column=0, sticky=tk.W, padx=(0, 8))
        self.datapack_name_entry = ttk.Entry(self.create_frame, textvariable=self.custom_datapack_name, width=40)
        self.datapack_name_entry.grid(row=0, column=1, sticky=tk.W, padx=(0, 10))
        ttk.Button(self.create_frame, text="✓ 创建数据包", command=self.create_new_datapack, width=12).grid(row=0, column=2, sticky=tk.W)
        self.create_frame.grid_remove()
        
        self.nrg_checkbox = ttk.Checkbutton(selection_frame, text="NRG适配模式", variable=self.nrg_var, command=self.on_nrg_toggled)
        self.nrg_checkbox.grid(row=0, column=4, sticky=tk.W, padx=(15, 0))

    def create_options_section(self):
        options_frame = ttk.LabelFrame(self.root, text="⚙️ 处理选项", padding="8")
        options_frame.grid(row=2, column=0, sticky=(tk.W, tk.E), padx=8, pady=3)
        options_frame.grid_columnconfigure(0, weight=1)
        options_frame.grid_columnconfigure(1, weight=1)
        options_frame.grid_columnconfigure(2, weight=1)
        
        left_frame = ttk.Frame(options_frame)
        left_frame.grid(row=0, column=0, sticky=tk.W)
        ttk.Label(left_frame, text="线程数:", font=("Arial", 8, "bold")).grid(row=0, column=0, sticky=tk.W, pady=2)
        self.thread_count_var = tk.StringVar(value="4")
        thread_frame = ttk.Frame(left_frame)
        thread_frame.grid(row=0, column=1, sticky=tk.W, padx=(5, 0))
        for count in ["2", "4", "6", "8"]:
            rb = ttk.Radiobutton(thread_frame, text=count, variable=self.thread_count_var, value=count)
            rb.pack(side=tk.LEFT, padx=2)
        self.generate_guns_var = tk.BooleanVar(value=True)
        ttk.Checkbutton(left_frame, text="🔫 生成枪械主表", variable=self.generate_guns_var).grid(row=1, column=0, columnspan=2, sticky=tk.W, pady=2)
        self.generate_type_tables_var = tk.BooleanVar(value=True)
        ttk.Checkbutton(left_frame, text="📊 生成枪械类型附表", variable=self.generate_type_tables_var).grid(row=2, column=0, columnspan=2, sticky=tk.W, pady=2)
        
        mid_frame = ttk.Frame(options_frame)
        mid_frame.grid(row=0, column=1, sticky=tk.W)
        self.generate_melee_var = tk.BooleanVar(value=True)
        ttk.Checkbutton(mid_frame, text="⚔️ 生成近战武器表", variable=self.generate_melee_var).grid(row=0, column=0, sticky=tk.W, pady=2)
        self.generate_attachment_var = tk.BooleanVar(value=True)
        ttk.Checkbutton(mid_frame, text="🎯 生成配件副表", variable=self.generate_attachment_var).grid(row=1, column=0, sticky=tk.W, pady=2)
        self.open_files_var = tk.BooleanVar(value=False)
        ttk.Checkbutton(mid_frame, text="📂 完成后打开主表", variable=self.open_files_var).grid(row=2, column=0, sticky=tk.W, pady=2)
        self.lrtactical_checkbox = ttk.Checkbutton(mid_frame, text="🎯 lrtactical适配", variable=self.lrtactical_var)
        self.lrtactical_checkbox.grid(row=3, column=0, sticky=tk.W, pady=2)
        
        right_frame = ttk.Frame(options_frame)
        right_frame.grid(row=0, column=2, sticky=tk.E)
        
        # 黑名单控制
        blacklist_frame = ttk.LabelFrame(right_frame, text="📋 黑名单文件", padding="5")
        blacklist_frame.pack(pady=3, fill=tk.X)
        path_frame = ttk.Frame(blacklist_frame)
        path_frame.pack(fill=tk.X, pady=2)
        ttk.Label(path_frame, text="文件:", font=("Arial", 8)).pack(side=tk.LEFT)
        self.blacklist_path_label = ttk.Label(path_frame, textvariable=self.blacklist_file_var, 
                                              font=("Consolas", 7), foreground="gray", 
                                              wraplength=180)
        self.blacklist_path_label.pack(side=tk.LEFT, padx=(5, 0), fill=tk.X, expand=True)
        btn_frame = ttk.Frame(blacklist_frame)
        btn_frame.pack(fill=tk.X, pady=2)
        ttk.Button(btn_frame, text="浏览...", command=self.browse_blacklist_file, width=8).pack(side=tk.LEFT, padx=2)
        ttk.Button(btn_frame, text="重置默认", command=self.reset_blacklist_file, width=8).pack(side=tk.LEFT, padx=2)
        
        self.start_button = ttk.Button(right_frame, text="▶️ 开始处理", command=self.start_processing, width=12, style="Accent.TButton")
        self.start_button.pack(pady=3)
        self.stop_button = ttk.Button(right_frame, text="⏹️ 停止处理", command=self.stop_processing, state=tk.DISABLED, width=12)
        self.stop_button.pack(pady=3)
        ttk.Button(right_frame, text="🗑️ 清空日志", command=self.clear_log, width=12).pack(pady=3)

    def create_status_section(self):
        status_frame = ttk.LabelFrame(self.root, text="📊 实时状态", padding="8")
        status_frame.grid(row=3, column=0, sticky=(tk.W, tk.E), padx=8, pady=3)
        status_frame.grid_columnconfigure(0, weight=1)
        status_frame.grid_columnconfigure(1, weight=1)
        
        left_status = ttk.Frame(status_frame)
        left_status.grid(row=0, column=0, sticky=tk.W)
        self.status_label = ttk.Label(left_status, text="等待开始...", font=("Arial", 10))
        self.status_label.pack(anchor=tk.W, pady=2)
        self.package_label = ttk.Label(left_status, text="包进度: 0/0", font=("Arial", 8), foreground="#7f8c8d")
        self.package_label.pack(anchor=tk.W, pady=2)
        self.current_label = ttk.Label(left_status, text="当前: 无", font=("Arial", 8), foreground="#95a5a6")
        self.current_label.pack(anchor=tk.W, pady=2)
        
        right_status = ttk.Frame(status_frame)
        right_status.grid(row=0, column=1, sticky=tk.E)
        stats_frame = ttk.LabelFrame(right_status, text="📈 统计信息", padding="5")
        stats_frame.pack(fill=tk.X, pady=(0, 0))
        self.guns_total = ttk.Label(stats_frame, text="🔫 枪械: 0", font=("Arial", 9, "bold"), foreground="#2980b9")
        self.guns_total.pack(anchor=tk.W, pady=1)
        self.attachments_total = ttk.Label(stats_frame, text="🎯 配件: 0", font=("Arial", 9, "bold"), foreground="#27ae60")
        self.attachments_total.pack(anchor=tk.W, pady=1)
        self.melee_total = ttk.Label(stats_frame, text="⚔️ 近战: 0", font=("Arial", 9, "bold"), foreground="#e67e22")
        self.melee_total.pack(anchor=tk.W, pady=1)

    def create_log_section(self):
        log_frame = ttk.Frame(self.root)
        log_frame.grid(row=4, column=0, sticky=(tk.W, tk.E, tk.N, tk.S), padx=8, pady=3)
        log_frame.grid_columnconfigure(0, weight=2)
        log_frame.grid_columnconfigure(1, weight=1)
        log_frame.grid_rowconfigure(0, weight=1)
        
        log_left = ttk.LabelFrame(log_frame, text="📝 处理日志", padding="5")
        log_left.grid(row=0, column=0, sticky=(tk.W, tk.E, tk.N, tk.S), padx=(0, 3))
        log_left.grid_columnconfigure(0, weight=1)
        log_left.grid_rowconfigure(0, weight=1)
        self.log_text = scrolledtext.ScrolledText(log_left, wrap=tk.WORD, font=("Consolas", 8), background="#f8f9fa")
        self.log_text.grid(row=0, column=0, sticky=(tk.W, tk.E, tk.N, tk.S))
        self.log_text.tag_config("ERROR", foreground="#e74c3c")
        self.log_text.tag_config("WARNING", foreground="#f39c12")
        self.log_text.tag_config("SUCCESS", foreground="#27ae60")
        self.log_text.tag_config("INFO", foreground="#2c3e50")
        
        error_right = ttk.LabelFrame(log_frame, text="❌ 错误条目", padding="5")
        error_right.grid(row=0, column=1, sticky=(tk.W, tk.E, tk.N, tk.S))
        error_right.grid_columnconfigure(0, weight=1)
        error_right.grid_rowconfigure(0, weight=1)
        self.error_text = scrolledtext.ScrolledText(error_right, wrap=tk.WORD, font=("Consolas", 8), background="#f8f9fa")
        self.error_text.grid(row=0, column=0, sticky=(tk.W, tk.E, tk.N, tk.S))
        # 标签颜色
        self.error_text.tag_config("blacklist", foreground="#7f8c8d")
        self.error_text.tag_config("texture", foreground="#e67e22")
        self.error_text.tag_config("ammo", foreground="#e74c3c")
        self.error_text.tag_config("firemode", foreground="#9b59b6")
        self.error_text.tag_config("type", foreground="#3498db")
        self.error_text.tag_config("multiple", foreground="#c0392b")
        self.error_text.tag_config("duplicate", foreground="#9B59B6")   # 紫色
        self.error_text.tag_config("supplement", foreground="#2980b9")  # 蓝色 - 补充包
        self.error_text.tag_config("melee_blacklist", foreground="#e67e22")  # 橙色 - 近战黑名单

    # ==================== 黑名单文件管理 ====================
    def browse_blacklist_file(self):
        file_path = filedialog.askopenfilename(
            title="选择黑名单文件",
            filetypes=[("文本文件", "*.txt"), ("所有文件", "*.*")],
            initialdir=os.path.dirname(self.blacklist_file_path)
        )
        if file_path:
            self.blacklist_file_path = file_path
            self.blacklist_file_var.set(file_path)
            self.log(f"黑名单文件已设置为: {file_path}", "INFO")
            self.status_bar.config(text=f"黑名单文件: {os.path.basename(file_path)}")

    def reset_blacklist_file(self):
        default_path = os.path.join(self.source_dir, "blacklist.txt")
        self.blacklist_file_path = default_path
        self.blacklist_file_var.set(default_path)
        self.log("黑名单文件已重置为默认路径", "INFO")
        self.status_bar.config(text="黑名单文件已重置为默认")

    # ==================== NRG 定位 ====================
    def _apply_nrg_settings(self, show_warning=False):
        saves = get_saves_list()
        if "Summit" not in saves:
            if show_warning:
                messagebox.showwarning("NRG适配失败", "未找到存档 'Summit'，NRG适配模式已自动关闭。")
            self.nrg_var.set(False)
            self.nrg_mode = False
            return
        self.current_save.set("Summit")
        datapacks = get_datapacks_list("Summit")
        if "nrg_maincontrol" not in datapacks:
            if show_warning:
                messagebox.showwarning("NRG适配失败", "未找到数据包 'nrg_maincontrol'，NRG适配模式已自动关闭。")
            self.nrg_var.set(False)
            self.nrg_mode = False
            return
        self.current_datapack.set("nrg_maincontrol")
        self.datapacks_list = datapacks
        saves_dir = get_saves_directory()
        self.gun_main_output_dir = os.path.join(saves_dir, "Summit", "datapacks", "nrg_maincontrol", "data", "random_game", "loot_tables")
        self.gun_type_output_dir = os.path.join(saves_dir, "Summit", "datapacks", "nrg_maincontrol", "data", "firearms_loot_expansion", "loot_tables")
        self.attachment_output_dir = os.path.join(saves_dir, "Summit", "datapacks", "nrg_maincontrol", "data", "attachments_loot_expansion", "loot_tables")
        self.melee_output_dir = os.path.join(saves_dir, "Summit", "datapacks", "nrg_maincontrol", "data", "random_game", "loot_tables")
        self.status_bar.config(text="✅ NRG适配模式已启用 - 已定向到 Summit/nrg_maincontrol")
        self.log("✅ NRG适配模式已启用，定位到 Summit/nrg_maincontrol", "SUCCESS")

    # ==================== 存档/数据包加载 ====================
    def load_saves_list(self):
        self.saves_list = get_saves_list()
        if not self.saves_list:
            self.save_combo['values'] = []
            self.current_save.set("未找到存档")
            self.log("⚠️ 未找到任何存档，请确保saves文件夹中存在存档", "WARNING")
            return
        self.save_combo['values'] = self.saves_list
        current_save_name = self.current_save.get()
        if current_save_name in self.saves_list:
            self.save_combo.set(current_save_name)
        else:
            self.current_save.set(self.saves_list[0])
            self.save_combo.set(self.saves_list[0])
        self.load_datapacks_list(self.current_save.get())
        self.update_output_paths()

    def load_datapacks_list(self, save_name):
        self.datapacks_list = get_datapacks_list(save_name)
        values = self.datapacks_list.copy()
        values.append("✨ 创建新数据包")
        self.datapack_combo['values'] = values
        current_dp = self.current_datapack.get()
        if current_dp and current_dp in values:
            self.datapack_combo.set(current_dp)
            self.datapack_create_mode = False
            self.create_frame.grid_remove()
        else:
            if self.datapacks_list:
                self.current_datapack.set(self.datapacks_list[0])
                self.datapack_combo.set(self.datapacks_list[0])
                self.datapack_create_mode = False
                self.create_frame.grid_remove()
            else:
                self.current_datapack.set("✨ 创建新数据包")
                self.datapack_combo.set("✨ 创建新数据包")
                self.datapack_create_mode = True
                self.create_frame.grid()
        self.update_output_paths()

    def on_save_selected(self, event=None):
        if self.nrg_mode:
            result = messagebox.askyesno("NRG适配模式", 
                "当前处于NRG适配模式，修改存档将禁用该模式。\n是否继续？")
            if result:
                self.nrg_var.set(False)
                self.nrg_mode = False
                self._do_save_selected()
            else:
                if "Summit" in self.saves_list:
                    self.save_combo.set("Summit")
                    self.current_save.set("Summit")
                    self.load_datapacks_list("Summit")
                    if "nrg_maincontrol" in self.datapacks_list:
                        self.datapack_combo.set("nrg_maincontrol")
                        self.current_datapack.set("nrg_maincontrol")
                        self.update_output_paths()
            return
        self._do_save_selected()

    def _do_save_selected(self):
        save_name = self.current_save.get()
        if save_name and save_name != "未找到存档":
            self.load_datapacks_list(save_name)
            self.update_output_paths()

    def on_datapack_selected(self, event=None):
        if self.nrg_mode:
            result = messagebox.askyesno("NRG适配模式", 
                "当前处于NRG适配模式，修改数据包将禁用该模式。\n是否继续？")
            if result:
                self.nrg_var.set(False)
                self.nrg_mode = False
                self._do_datapack_selected()
            else:
                if "nrg_maincontrol" in self.datapacks_list:
                    self.datapack_combo.set("nrg_maincontrol")
                    self.current_datapack.set("nrg_maincontrol")
                    self.update_output_paths()
            return
        self._do_datapack_selected()

    def _do_datapack_selected(self):
        selected = self.current_datapack.get()
        if selected == "✨ 创建新数据包":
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
        else:
            self.nrg_mode = False
            self.status_bar.config(text="NRG适配模式已禁用")

    def create_new_datapack(self):
        save_name = self.current_save.get()
        if not save_name or save_name == "未找到存档":
            messagebox.showerror("错误", "请先选择一个有效的存档")
            return
        datapack_name = self.custom_datapack_name.get().strip()
        if not datapack_name:
            messagebox.showerror("错误", "请输入数据包名称")
            return
        success, message = create_datapack(save_name, datapack_name)
        if success:
            self.log(f"✓ {message}", "SUCCESS")
            self.load_datapacks_list(save_name)
            self.current_datapack.set(datapack_name)
            self.datapack_create_mode = False
            self.create_frame.grid_remove()
            self.update_output_paths()
            messagebox.showinfo("成功", f"数据包 '{datapack_name}' 创建成功！")
        else:
            self.log(f"❌ {message}", "ERROR")
            messagebox.showerror("错误", f"创建数据包失败: {message}")

    def update_output_paths(self):
        save_name = self.current_save.get()
        datapack_name = self.current_datapack.get()
        if save_name and save_name != "未找到存档" and datapack_name and datapack_name != "✨ 创建新数据包":
            paths = get_loot_table_paths(save_name, datapack_name)
            self.gun_main_output_dir = paths["gun_main"]
            self.gun_type_output_dir = paths["gun_type"]
            self.attachment_output_dir = paths["attachment"]
            self.melee_output_dir = paths["melee"]
            self.status_bar.config(text=f"📁 输出路径: {save_name}/{datapack_name}")

    # ==================== 日志与错误处理 ====================
    def log(self, message, level="INFO"):
        timestamp = datetime.now().strftime("%H:%M:%S")
        formatted_message = f"[{timestamp}] {message}"
        # 队列由主线程的轮询器消费；状态栏文案也随队列走，
        # 这样 worker 线程永远不会直接调用 Tk（避免跨线程 after 死锁）。
        self.log_queue.put((formatted_message, level, None, message))
        if self._on_main_thread():
            self._set_status(message, level)

    def add_error_entry(self, gun_id, error_types):
        error_text = f"{gun_id}   "
        tags = []
        if '黑名单过滤' in error_types:
            error_text += "黑名单过滤；"
            tags.append("blacklist")
        if '缺少贴图' in error_types:
            error_text += "贴图缺失；"
            tags.append("texture")
        if '弹药数据缺失' in error_types:
            error_text += "弹药数据缺失；"
            tags.append("ammo")
        if '弹药数异常' in error_types:
            error_text += "弹药数异常；"
            tags.append("ammo")
        if '开火模式检测失败' in error_types:
            error_text += "开火模式检测失败；"
            tags.append("firemode")
        if '类型数据缺失' in error_types:
            error_text += "类型数据缺失；"
            tags.append("type")
        if not tags:
            tags.append("multiple")
        self.log_queue.put((error_text, "ERROR_ENTRY", tags))

    def add_melee_blacklist_entry(self, melee_ids):
        """添加被黑名单过滤的近战武器/投掷物到错误栏"""
        for melee_id in melee_ids:
            error_text = f"{melee_id}   近战武器/投掷物黑名单过滤；"
            self.log_queue.put((error_text, "MELEE_BLACKLIST", ["melee_blacklist"]))

    def add_duplicate_entry(self, duplicate_info, supplement_packages):
        if duplicate_info:
            total_dup_groups = sum(len(groups) for groups in duplicate_info.values())
            total_dup_files = sum(sum(len(dup_list) for _, dup_list in groups) for groups in duplicate_info.values())
            msg = f"发现 {total_dup_groups} 组重复枪包，共 {total_dup_files} 个重复副本："
            self.log_queue.put((msg, "DUPLICATE", ["duplicate"]))
            for ns, groups in duplicate_info.items():
                for main_pkg, dup_pkgs in groups:
                    main_name = os.path.basename(main_pkg)
                    msg2 = f"  🟣 {ns}: 主包 {main_name}，副本 {len(dup_pkgs)} 个"
                    self.log_queue.put((msg2, "DUPLICATE", ["duplicate"]))
                    for dup_pkg in dup_pkgs:
                        msg3 = f"     副本: {os.path.basename(dup_pkg)}"
                        self.log_queue.put((msg3, "DUPLICATE", ["duplicate"]))
        
        if supplement_packages:
            msg = f"\n发现 {len(supplement_packages)} 个补充包（与同命名空间包结构不同，正常处理）："
            self.log_queue.put((msg, "SUPPLEMENT", ["supplement"]))
            for p in supplement_packages:
                msg2 = f"  🔵 {os.path.basename(p)}"
                self.log_queue.put((msg2, "SUPPLEMENT", ["supplement"]))

    def clear_error_entries(self):
        self._ui(lambda: self.error_text.delete(1.0, tk.END))

    def clear_log(self):
        self.log_text.delete(1.0, tk.END)
        self.clear_error_entries()
        self.log("日志已清空")

    def update_totals(self):
        guns = len(self.all_gun_results)
        attachments = len(self.all_attachment_items)
        melee = len(self.all_melee_items)
        self._ui(lambda: self.guns_total.config(text=f"🔫 枪械: {guns}"))
        self._ui(lambda: self.attachments_total.config(text=f"🎯 配件: {attachments}"))
        self._ui(lambda: self.melee_total.config(text=f"⚔️ 近战: {melee}"))

    def _ui(self, action):
        """把 UI 操作投递到主线程执行（worker 线程绝不直接碰 Tk）。"""
        if self._on_main_thread():
            try:
                action()
            except Exception as exc:
                print(f"UI 更新错误: {exc}")
        else:
            self.ui_queue.put(action)

    def _on_main_thread(self):
        import threading as _threading
        return _threading.current_thread() is _threading.main_thread()

    def _set_status(self, message, level="INFO"):
        if level == "ERROR":
            self.status_bar.config(text=f"错误: {message}", foreground="#e74c3c")
        elif level == "WARNING":
            self.status_bar.config(text=f"警告: {message}", foreground="#f39c12")
        elif level == "SUCCESS":
            self.status_bar.config(text=f"成功: {message}", foreground="#27ae60")
        else:
            self.status_bar.config(text=message, foreground="#2c3e50")

    def start_log_updater(self):
        """在主线程上用 after() 轮询日志队列（v6：不再起后台线程直接调 Tk）。"""
        def poll():
            try:
                for _ in range(200):
                    try:
                        action = self.ui_queue.get_nowait()
                    except queue.Empty:
                        break
                    try:
                        action()
                    except Exception as exc:
                        print(f"UI 更新错误: {exc}")
                for _ in range(200):
                    try:
                        item = self.log_queue.get_nowait()
                    except queue.Empty:
                        break
                    if len(item) >= 4:
                        message, level, tags, plain = item[0], item[1], item[2], item[3]
                    else:
                        message, level, tags = item[0], item[1], item[2]
                        plain = message
                    if level in ("ERROR_ENTRY", "DUPLICATE", "SUPPLEMENT", "MELEE_BLACKLIST"):
                        self._add_error_message(message, tags)
                        self.error_text.see(tk.END)
                    else:
                        self._add_log_message(message, level)
                        self._set_status(plain, level)
                        self.log_text.see(tk.END)
            except Exception as exc:
                try:
                    print(f"日志更新错误: {exc}")
                except Exception:
                    pass
            finally:
                try:
                    self.root.after(80, poll)
                except Exception:
                    pass

        self.root.after(80, poll)

    # ==================== 开始处理（含预处理） ====================
    def _add_log_message(self, message, level):
        self.log_text.insert(tk.END, message + "\n", level)

    def _add_error_message(self, message, tags):
        self.error_text.insert(tk.END, message + "\n", tuple(tags))

    def update_progress(self, progress_type, *args):
        # The progress callback passes a single event tuple in some paths.
        if isinstance(progress_type, (tuple, list)):
            if not progress_type:
                return
            progress_type, *inner = progress_type
            args = tuple(inner) + tuple(args)
        if progress_type == 'extract_start':
            package_name, total_packages, current_index = args[0], args[1], args[2]
            self.total_packages = total_packages
            self._ui(lambda: self.current_label.config(text=f"解压: {package_name}"))
            self._ui(lambda: self.status_label.config(text=f"正在解压枪包 ({current_index}/{total_packages})"))
            self._ui(lambda: self.package_label.config(text=f"包进度: {self.total_processed}/{self.total_packages}"))
        elif progress_type == 'extract_done':
            package_name, total_packages, current_index = args[0], args[1], args[2]
            self.total_processed += 1
            self._ui(lambda: self.current_label.config(text=f"解压完成: {package_name}"))
            self._ui(lambda: self.package_label.config(text=f"包进度: {self.total_processed}/{self.total_packages}"))
        elif progress_type == 'parse_start':
            package_name, total_packages, current_index = args[0], args[1], args[2]
            self._ui(lambda: self.current_label.config(text=f"解析: {package_name}"))
        elif progress_type == 'parse_done':
            package_name, total_packages, current_index, gun_count = args[0], args[1], args[2], args[3]
            self._ui(lambda: self.current_label.config(text=f"解析完成: {package_name}"))
            self.update_totals()
        elif progress_type == 'process_start':
            package_name, total_packages, current_index = args[0], args[1], args[2]
            self._ui(lambda: self.current_label.config(text=f"处理: {package_name}"))
            self._ui(lambda: self.package_label.config(text=f"包进度: {self.total_processed}/{self.total_packages}"))
        elif progress_type == 'process_done':
            package_name, total_packages, current_index, gun_count = args[0], args[1], args[2], args[3]
            self.total_processed += 1
            self._ui(lambda: self.current_label.config(text=f"处理完成: {package_name}"))
            self._ui(lambda: self.package_label.config(text=f"包进度: {self.total_processed}/{self.total_packages}"))
            self.update_totals()
        elif progress_type == 'overall':
            completed, total = args[0], args[1]
            if total > 0:
                self.total_processed = completed
                self._ui(lambda: self.package_label.config(text=f"包进度: {self.total_processed}/{self.total_packages}"))

    def start_processing(self):
        if self.is_processing:
            return
        save_name = self.current_save.get()
        datapack_name = self.current_datapack.get()
        if not save_name or save_name == "未找到存档":
            messagebox.showwarning("警告", "请先选择一个存档！")
            return
        if not datapack_name or datapack_name == "✨ 创建新数据包":
            result = messagebox.askyesno("提示", "请先选择一个数据包或创建新的数据包！\n\n是否立即创建新数据包？")
            if result:
                self.create_new_datapack()
                if self.current_datapack.get() and self.current_datapack.get() != "✨ 创建新数据包":
                    pass
                else:
                    return
            else:
                return
        if not os.path.exists(self.source_dir):
            messagebox.showerror("错误", f"源目录不存在:\n{self.source_dir}\n\n请确保tacz文件夹存在。")
            self.log(f"❌ 源目录不存在: {self.source_dir}", "ERROR")
            return

        # ---- 预处理阶段 ----
        default_gun_path = os.path.join(self.source_dir, "tacz_default_gun")
        if not os.path.exists(default_gun_path):
            resp = messagebox.askyesno("tacz_default_gun 缺失", 
                "未找到 tacz_default_gun 文件夹，这通常表示整合包尚未启动过。\n\n"
                "是否仍要继续处理？（不推荐，可能导致数据缺失）")
            if not resp:
                self.log("用户取消处理（tacz_default_gun 缺失）", "WARNING")
                return

        self.log("精确检测重复枪包...", "INFO")
        duplicate_info, supplement_packages = find_duplicate_packages(self.source_dir)
        
        if duplicate_info or supplement_packages:
            self.add_duplicate_entry(duplicate_info, supplement_packages)
        
        all_package_paths = []
        
        all_packages = []
        for file in os.listdir(self.source_dir):
            if file.endswith('.zip'):
                all_packages.append(os.path.join(self.source_dir, file))
        for item in os.listdir(self.source_dir):
            item_path = os.path.join(self.source_dir, item)
            if os.path.isdir(item_path) and not item.startswith('.') and item != 'tacz_default_gun':
                data_path = os.path.join(item_path, 'data')
                if os.path.exists(data_path):
                    all_packages.append(item_path)
        default_path = os.path.join(self.source_dir, 'tacz_default_gun')
        if os.path.exists(default_path) and os.path.isdir(default_path):
            if default_path not in all_packages:
                all_packages.append(default_path)
        
        if duplicate_info:
            dup_names = []
            for ns, groups in duplicate_info.items():
                for main_pkg, dup_pkgs in groups:
                    for dup_pkg in dup_pkgs:
                        dup_names.append(os.path.basename(dup_pkg))
            
            dup_list_text = "\n".join(f"  • {name}" for name in dup_names[:10])
            if len(dup_names) > 10:
                dup_list_text += f"\n  ... 以及另外 {len(dup_names) - 10} 个"
            
            ans = messagebox.askyesnocancel("重复枪包检测", 
                f"发现 {len(dup_names)} 个重复枪包副本（请查看日志区域紫色信息）。\n"
                f"重复的副本文件：\n{dup_list_text}\n\n"
                "是否将这些重复枪包移动到回收站？\n"
                "点击'是'移动到回收站，'否'则保留所有枪包正常处理，'取消'终止处理。")
            
            if ans is None:
                self.log("用户取消处理（重复枪包）", "WARNING")
                return
            elif ans:
                moved = 0
                for ns, groups in duplicate_info.items():
                    for main_pkg, dup_pkgs in groups:
                        for p in dup_pkgs:
                            try:
                                if delete_to_recycle_bin(p):
                                    moved += 1
                                else:
                                    self.log(f"移动到回收站失败，尝试直接删除: {p}", "WARNING")
                                    if os.path.isfile(p):
                                        os.remove(p)
                                    elif os.path.isdir(p):
                                        shutil.rmtree(p, ignore_errors=True)
                                    moved += 1
                            except Exception as e:
                                self.log(f"删除失败 {p}: {e}", "ERROR")
                self.log(f"已删除 {moved} 个重复枪包副本（已移动到回收站）", "SUCCESS")
                all_package_paths = []
                for p in all_packages:
                    if os.path.exists(p):
                        all_package_paths.append(p)
            else:
                all_package_paths = all_packages
        else:
            self.log("未发现重复枪包", "SUCCESS")
            all_package_paths = all_packages

        self.log(f"准备处理 {len(all_package_paths)} 个枪包", "INFO")

        if self.blacklist_file_path == os.path.join(self.source_dir, "blacklist.txt"):
            if not os.path.exists(self.blacklist_file_path):
                try:
                    with open(self.blacklist_file_path, 'w', encoding='utf-8') as f:
                        f.write("# 黑名单文件\n")
                        f.write("# 支持格式：\n")
                        f.write("#   namespace:gun            枪械精确匹配\n")
                        f.write("#   namespace:*              命名空间通配符\n")
                        f.write("#   namespace:melee          近战武器/投掷物精确匹配\n")
                        f.write("#   !namespace:gun           反选（白名单）\n")
                except:
                    pass

        # ---- 开始处理 ----
        self.is_processing = True
        self.stop_requested = False
        self.all_gun_results = []
        self.all_filtered_guns = []
        self.all_missing_texture_guns = []
        self.all_error_entries = []
        self.all_no_type_guns = []
        self.all_melee_items = []
        self.all_filtered_melee = []
        self.all_attachment_items = []
        self.total_packages = 0
        self.current_package_index = 0
        self.total_processed = 0

        self.clear_error_entries()
        self._ui(lambda: self.guns_total.config(text="🔫 枪械: 0"))
        self._ui(lambda: self.attachments_total.config(text="🎯 配件: 0"))
        self._ui(lambda: self.melee_total.config(text="⚔️ 近战: 0"))
        self.start_button.config(state=tk.DISABLED)
        self.stop_button.config(state=tk.NORMAL)

        self.log_text.delete(1.0, tk.END)
        self.log("=" * 60)
        self.log("开始处理流程 - Pulses Loom v1.0.0")
        self.log("=" * 60)
        self.log(f"程序运行目录: {self.runtime_path}")
        self.log(f"源目录: {self.source_dir}")
        self.log(f"黑名单文件: {self.blacklist_file_path}")
        self.log(f"存档: {save_name}")
        self.log(f"数据包: {datapack_name}")
        self.log(f"枪械主表输出: {self.gun_main_output_dir}")
        self.log(f"类型附表输出: {self.gun_type_output_dir}")
        self.log(f"配件副表输出: {self.attachment_output_dir}")
        self.log(f"lrtactical适配: {'开启' if self.lrtactical_var.get() else '关闭'}")
        self.log(f"将处理 {len(all_package_paths)} 个枪包", "INFO")
        thread_count = int(self.thread_count_var.get())
        self.log(f"处理线程数: {thread_count}")
        self.log("=" * 60)

        self._ui(lambda: self.status_label.config(text="正在准备处理..."))
        self._ui(lambda: self.current_label.config(text="当前: 无"))
        self._ui(lambda: self.package_label.config(text="包进度: 0/0"))

        process_thread = threading.Thread(target=self.run_processing, args=(thread_count, all_package_paths), daemon=True)
        process_thread.start()

    def stop_processing(self):
        if self.is_processing:
            self.stop_requested = True
            self.log("正在停止处理...", "WARNING")
            self._ui(lambda: self.status_label.config(text="正在停止处理..."))

    def run_processing(self, thread_count=4, package_paths=None):
        try:
            self.log("\n" + "=" * 60)
            self.log("阶段1: 加载黑名单")
            self.log("=" * 60)
            if self.stop_requested:
                self.log("处理已停止", "WARNING")
                self.finish_processing(False, "用户停止")
                return
            self._ui(lambda: self.status_label.config(text="正在加载黑名单..."))
            blacklist_entries = load_blacklist_from_file(self.blacklist_file_path)
            total = len(blacklist_entries)
            wildcard = sum(1 for e in blacklist_entries if e.endswith(':*') and not e.startswith('!'))
            exact = sum(1 for e in blacklist_entries if not e.endswith(':*') and not e.startswith('!'))
            negate = sum(1 for e in blacklist_entries if e.startswith('!'))
            msg = f"已加载黑名单，共 {total} 条（通配符: {wildcard}，精确: {exact}，反选: {negate}）"
            self.log(msg, "SUCCESS")
            if self.stop_requested:
                self.log("处理已停止", "WARNING")
                self.finish_processing(False, "用户停止")
                return

            self.log("\n" + "=" * 60)
            self.log("阶段2: 并行处理所有枪包")
            self.log("=" * 60)
            self._ui(lambda: self.status_label.config(text="正在处理枪包..."))

            def progress_callback(callback_type, *args):
                if callback_type == 'log':
                    self.log(args[0], args[1] if len(args) > 1 else "INFO")
                elif callback_type == 'progress':
                    # New UI: update a thread-safe progress model on the worker
                    # and let its main-thread tick render it.  Legacy UI keeps
                    # the original queued call.
                    handler = getattr(self, 'handle_progress_event', None)
                    if handler is not None:
                        handler(*args)
                    else:
                        self._ui(lambda: self.update_progress(*args))

            result_data, total_message = parallel_extract_and_process(
                self.source_dir, package_paths, blacklist_entries, 
                max_workers=thread_count,
                progress_callback=progress_callback,
                enable_lrtactical=self.lrtactical_var.get(),
                cancel_check=lambda: bool(self.stop_requested),
            )

            self.all_gun_results = result_data['gun_results']
            self.all_filtered_guns = result_data['filtered_guns']
            self.all_missing_texture_guns = result_data['missing_texture_guns']
            self.all_error_entries = result_data['error_entries']
            self.all_no_type_guns = result_data['no_type_guns']
            self.all_melee_items = result_data['melee_items']
            self.all_filtered_melee = result_data.get('filtered_melee', [])
            self.all_attachment_items = result_data['attachment_items']
            self.log(total_message, "SUCCESS")
            self.update_totals()

            self.log("在错误统计区显示错误条目...")
            for gun_id in self.all_filtered_guns:
                self.add_error_entry(gun_id, ['黑名单过滤'])
            for error in self.all_error_entries:
                self.add_error_entry(error['gun_id'], error['error_type'])
            # 显示被黑名单过滤的近战武器
            if self.all_filtered_melee:
                self.add_melee_blacklist_entry(self.all_filtered_melee)
            for gun_id in self.all_no_type_guns:
                if gun_id not in self.all_filtered_guns and gun_id not in self.all_missing_texture_guns:
                    is_in_errors = any(error['gun_id'] == gun_id for error in self.all_error_entries)
                    if not is_in_errors:
                        self.add_error_entry(gun_id, ['类型数据缺失'])

            if self.stop_requested:
                self.log("处理已停止", "WARNING")
                self.finish_processing(False, "用户停止")
                return

            self.log("\n" + "=" * 60)
            self.log("阶段3: 生成战利品表")
            self.log("=" * 60)
            self._ui(lambda: self.status_label.config(text="正在生成战利品表..."))

            if self.generate_guns_var.get() and self.all_gun_results:
                self.log(f"生成枪械主战利品表中...")
                loot_table = generate_combined_loot_table(self.all_gun_results)
                self.gun_loot_table_path, message = save_loot_table(loot_table, self.gun_main_output_dir, "tacz_gun.json")
                for line in message.split('\n'):
                    if line:
                        self.log(line, "SUCCESS" if '✓' in line else "ERROR" if '❌' in line else "INFO")
            else:
                if not self.generate_guns_var.get():
                    self.log("跳过生成枪械主战利品表", "INFO")
                elif not self.all_gun_results:
                    self.log("没有提取到任何枪械数据，无法生成战利品表", "WARNING")

            if self.generate_type_tables_var.get() and self.all_gun_results:
                self.log(f"生成枪械类型附表中...")
                self.type_loot_tables, type_stats = generate_type_loot_tables(self.all_gun_results, self.gun_type_output_dir)
                for line in type_stats.split('\n'):
                    if line:
                        self.log(line, "SUCCESS" if '完成' in line or '总枪械数' in line else "INFO")
                if self.type_loot_tables:
                    self.log("生成的枪械类型附表文件:", "SUCCESS")
                    for gun_type, info in self.type_loot_tables.items():
                        self.log(f"  ✓ {gun_type}.json: {info['count']} 个枪械", "SUCCESS")
            else:
                if not self.generate_type_tables_var.get():
                    self.log("跳过生成枪械类型附表", "INFO")
                elif not self.all_gun_results:
                    self.log("没有提取到任何枪械数据，无法生成附表", "WARNING")

            if self.generate_melee_var.get() and self.all_melee_items:
                self.log(f"生成近战武器战利品表中...")
                self.melee_loot_table_path, message = generate_melee_loot_table(self.all_melee_items, self.melee_output_dir)
                for line in message.split('\n'):
                    if line:
                        self.log(line, "SUCCESS" if '✓' in line else "ERROR" if '❌' in line else "INFO")
            else:
                if not self.generate_melee_var.get():
                    self.log("跳过生成近战武器战利品表", "INFO")
                elif not self.all_melee_items:
                    self.log("没有找到近战武器数据", "WARNING")

            if self.generate_attachment_var.get() and self.all_attachment_items:
                self.log(f"生成配件副表中...")
                self.attachment_loot_tables, attachment_stats = generate_attachment_loot_tables(
                    self.all_attachment_items, self.attachment_output_dir
                )
                for line in attachment_stats.split('\n'):
                    if line:
                        self.log(line, "SUCCESS" if '完成' in line or '总配件数' in line else "INFO")
                if self.attachment_loot_tables:
                    self.log("生成的配件副表文件:", "SUCCESS")
                    for att_type, info in self.attachment_loot_tables.items():
                        self.log(f"  ✓ {att_type}.json: {info['count']} 个配件 (rolls={info['rolls']})", "SUCCESS")
            else:
                if not self.generate_attachment_var.get():
                    self.log("跳过生成配件副表", "INFO")
                elif not self.all_attachment_items:
                    self.log("没有找到配件数据", "WARNING")

            if self.open_files_var.get() and self.gun_loot_table_path and os.path.exists(self.gun_loot_table_path):
                self.log(f"正在打开枪械主战利品表...")
                open_file_in_explorer(self.gun_loot_table_path)

            self.log("\n" + "=" * 60)
            self.log("最终处理总结")
            self.log("=" * 60)
            self.log(f"程序执行完成", "SUCCESS")
            self.log(f"存档: {self.current_save.get()}")
            self.log(f"数据包: {self.current_datapack.get()}")
            self.log("生成的文件:")
            if self.gun_loot_table_path:
                self.log(f"  ✓ tacz_gun.json (枪械主战利品表)", "SUCCESS")
            if self.type_loot_tables:
                self.log(f"  ✓ 枪械类型附表 ({len(self.type_loot_tables)} 个文件)", "SUCCESS")
            if self.attachment_loot_tables:
                self.log(f"  ✓ 配件副表 ({len(self.attachment_loot_tables)} 个文件)", "SUCCESS")
            if self.melee_loot_table_path:
                self.log(f"  ✓ melee.json (近战武器战利品表)", "SUCCESS")
            self.log("\n" + "=" * 60)
            self.log("Pulses Loom v1.0.0 运行完成", "SUCCESS")
            self.log("Pulses0 Studio · Pulses Loom", "SUCCESS")
            self.log("=" * 60)
            self.finish_processing(True, "处理完成")
        except Exception as e:
            self.log(f"❌ 处理过程中发生错误: {e}", "ERROR")
            import traceback
            traceback_str = traceback.format_exc()
            for line in traceback_str.split('\n'):
                if line.strip():
                    self.log(line, "ERROR")
            self.finish_processing(False, f"处理错误: {str(e)}")

    def finish_processing(self, success, message=None):
        self.is_processing = False
        self.stop_requested = False
        self._ui(lambda: self.start_button.config(state=tk.NORMAL))
        self._ui(lambda: self.stop_button.config(state=tk.DISABLED))
        if success:
            self._ui(lambda: self.status_label.config(text="处理完成"))
            self._ui(lambda: self.status_bar.config(text="处理完成", foreground="#27ae60"))
            self.log(f"✓ {message if message else '处理完成'}", "SUCCESS")
        else:
            self._ui(lambda: self.status_label.config(text="处理失败"))
            self._ui(lambda: self.status_bar.config(text=message if message else "处理失败", foreground="#e74c3c"))
            self.log(f"❌ {message if message else '处理失败'}", "ERROR")

    def on_closing(self):
        if self.is_processing:
            if messagebox.askyesno("确认", "处理正在进行中，确定要退出吗？"):
                self.is_processing = False
                self.stop_requested = True
                time.sleep(0.5)
                self.root.destroy()
        else:
            self.root.destroy()

    def run(self):
        style = ttk.Style()
        style.configure("Accent.TButton", font=("Arial", 9, "bold"))
        self.root.mainloop()

# ==================== 主程序入口 ====================

# 保留 v6 的 Tkinter 控制器用于无 UI 环境回退，也作为新界面的业务控制器。
_LegacyLootTableGeneratorGUI = LootTableGeneratorGUI

try:
    from tlg_ui.modern_gui import ModernLootTableGUI as _ModernLootTableGUI

    class LootTableGeneratorGUI(_ModernLootTableGUI):
        """CustomTkinter workbench; delegates processing to the legacy controller."""

        def __init__(self):
            # importlib-based tests may load this file without registering it
            # in sys.modules; fall back to a namespace over the module globals.
            core_module = sys.modules.get(__name__)
            if core_module is None:
                import types
                core_module = types.SimpleNamespace(**globals())
            super().__init__(core=core_module)
except Exception as _modern_gui_import_error:  # pragma: no cover - only on minimal systems
    # Keep the original Tkinter UI usable if the vendored UI dependency is
    # missing or the platform lacks a compatible Tk.
    _MODERN_GUI_IMPORT_ERROR = _modern_gui_import_error


# ==================== v6：无界面 CLI 模式 ====================

def _enumerate_packages(source_dir):
    """与 GUI 相同的枪包枚举规则（zip + 含 data/ 的文件夹 + tacz_default_gun），顺序稳定。"""
    packages = []
    try:
        entries = sorted(os.listdir(source_dir))
    except OSError:
        return packages
    for file in entries:
        if file.endswith('.zip'):
            packages.append(os.path.join(source_dir, file))
    for item in entries:
        item_path = os.path.join(source_dir, item)
        if os.path.isdir(item_path) and not item.startswith('.') and item != 'tacz_default_gun':
            if os.path.exists(os.path.join(item_path, 'data')):
                packages.append(item_path)
    default_path = os.path.join(source_dir, 'tacz_default_gun')
    if os.path.isdir(default_path) and default_path not in packages:
        packages.append(default_path)
    return packages


def run_headless(argv):
    import argparse

    parser = argparse.ArgumentParser(
        prog='ntlg_lootgen.py --headless',
        description='Pulses Loom 无界面模式：扫描枪包并生成 TaCZ 战利品表。')
    parser.add_argument('--source', required=True, help='枪包目录（含 zip / 文件夹 / tacz_default_gun）')
    parser.add_argument('--save', required=True, help='存档名（saves/<name>）')
    parser.add_argument('--datapack', required=True, help='数据包名（datapacks/<name>）')
    parser.add_argument('--saves-root', default=None, help='覆盖 saves 根目录（默认：程序目录/saves）')
    parser.add_argument('--threads', type=int, default=4, help='并行线程数（默认 4）')
    parser.add_argument('--blacklist', default=None, help='黑名单文件路径')
    parser.add_argument('--no-lrtactical', action='store_true', help='跳过 lrtactical 近战武器提取')
    parser.add_argument('--legacy-extract', action='store_true', help='zip 先解压再处理（v5 行为，用于排错）')
    parser.add_argument('--report', default=None, help='把统计结果写成 JSON 文件')
    parser.add_argument('--quiet', action='store_true', help='只输出最终摘要')
    args = parser.parse_args(argv)

    global SAVES_ROOT_OVERRIDE, LEGACY_EXTRACT_ENABLED
    if args.saves_root:
        SAVES_ROOT_OVERRIDE = os.path.abspath(args.saves_root)
    if args.legacy_extract:
        LEGACY_EXTRACT_ENABLED = True

    def log(message, level='INFO', *unused):
        if not args.quiet:
            print(message)

    source_dir = os.path.abspath(args.source)
    if not os.path.isdir(source_dir):
        print(f'❌ 源目录不存在: {source_dir}')
        return 2

    blacklist_entries = load_blacklist_from_file(args.blacklist) if args.blacklist else []
    packages = _enumerate_packages(source_dir)
    print(f'[Pulses Loom] 枪包 {len(packages)} 个，黑名单 {len(blacklist_entries)} 条，线程 {args.threads}')

    data, summary = parallel_extract_and_process(
        source_dir, packages, blacklist_entries,
        max_workers=max(1, args.threads),
        progress_callback=lambda kind, *a: log(a[0]) if kind == 'log' and a else None,
        enable_lrtactical=not args.no_lrtactical)
    print(summary)

    # 确保数据包骨架存在
    datapack_path = os.path.join(get_saves_directory(), args.save, 'datapacks', args.datapack)
    if not os.path.isdir(datapack_path):
        ok, message = create_datapack(args.save, args.datapack)
        if not ok:
            print(f'❌ {message}')
            return 3

    paths = get_loot_table_paths(args.save, args.datapack)
    written = {}
    if data['gun_results']:
        table = generate_combined_loot_table(data['gun_results'])
        path, message = save_loot_table(table, paths['gun_main'], 'tacz_gun.json')
        written['gun_main'] = path
    type_files, type_stats = generate_type_loot_tables(data['gun_results'], paths['gun_type'])
    written['gun_types'] = sorted(type_files)
    attachment_files, attachment_stats = generate_attachment_loot_tables(data['attachment_items'], paths['attachment'])
    written['attachments'] = sorted(attachment_files)
    if data['melee_items']:
        path, message = generate_melee_loot_table(data['melee_items'], paths['melee'])
        written['melee'] = path

    if args.report:
        report = {
            'source': source_dir,
            'packages': len(packages),
            'guns': len(data['gun_results']),
            'guns_by_type': {},
            'untyped': len(data['no_type_guns']),
            'attachments': len(data['attachment_items']),
            'attachments_by_type': {},
            'melee': len(data['melee_items']),
            'errors': len(data['error_entries']),
            'files': written,
        }
        for entry in data['gun_results']:
            report['guns_by_type'][entry[3] or 'untyped'] = report['guns_by_type'].get(entry[3] or 'untyped', 0) + 1
        for item in data['attachment_items']:
            key = item['type'] or 'untyped'
            report['attachments_by_type'][key] = report['attachments_by_type'].get(key, 0) + 1
        with open(args.report, 'w', encoding='utf-8') as handle:
            json.dump(report, handle, indent=2, ensure_ascii=False)
        print(f'报告已写入: {args.report}')

    print(f"[Pulses Loom] 完成: 枪械 {len(data['gun_results'])}（未分类 {len(data['no_type_guns'])}），"
          f"配件 {len(data['attachment_items'])}，近战 {len(data['melee_items'])}，文件 {len(type_files)} 张类型表")
    return 0



def main():
    if any(flag in sys.argv[1:] for flag in ('--headless', '--cli')):
        sys.exit(run_headless([arg for arg in sys.argv[1:] if arg not in ('--headless', '--cli')]))
    if GUI_AVAILABLE:
        try:
            app = LootTableGeneratorGUI()
            app.run()
        except Exception as e:
            print(f"GUI启动失败: {e}")
            print("错误信息:", str(e))
            print("\n尝试使用控制台版本...")
            run_console_fallback()
    else:
        print("Tkinter不可用，请安装Tkinter或使用控制台版本")
        run_console_fallback()

def run_console_fallback():
    print("=" * 50)
    print("Pulses Loom - TaCZ 战利品表生成器")
    print("作者: NimShade & DeepSeek")
    print("创作日期: 26.9.25")
    print("=" * 50)
    print("\n提示: 此程序需要GUI支持，但当前环境无法启动GUI")
    print("请确保已安装Tkinter，或使用支持GUI的环境")
    print("=" * 50)
    input("按Enter键退出...")

if __name__ == "__main__":
    main()