"""Duplicate-pack comparison and namespace inspection.

The rules are intentionally free of Tk/UI state.  The current implementation
reads zip and folder packs directly; a future infrastructure adapter can keep
the same public functions while swapping the storage layer.
"""
from __future__ import annotations

import hashlib
import os
import zipfile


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


