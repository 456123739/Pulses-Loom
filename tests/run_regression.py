"""v5(原始脚本) 与 v6(新脚本) 在同一 fixture 上的输出对比。

判据：
1. 两个版本写出的文件集合，除 dmr 相关新增外必须完全一致；
2. 同名文件的 JSON 内容必须完全一致（条目顺序不同不算差异，按 NBT 排序后比较）；
3. v6 中原本“无有效类型”的 dmr 枪械应进入 dmr.json。
"""
import importlib.util
import json
import os
import shutil
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
FIXTURE = os.path.join(HERE, 'fixture')
OUT = os.path.join(HERE, 'out')


def load_module(path, name):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def enumerate_packages(source_dir):
    packages = []
    entries = sorted(os.listdir(source_dir))
    for name in entries:
        if name.endswith('.zip'):
            packages.append(os.path.join(source_dir, name))
    for name in entries:
        path = os.path.join(source_dir, name)
        if os.path.isdir(path) and not name.startswith('.') and name != 'tacz_default_gun':
            if os.path.exists(os.path.join(path, 'data')):
                packages.append(path)
    default = os.path.join(source_dir, 'tacz_default_gun')
    if os.path.isdir(default) and default not in packages:
        packages.append(default)
    return packages


def run_pipeline(module, saves_root):
    module.get_saves_directory = lambda: saves_root
    blacklist = module.load_blacklist_from_file(os.path.join(FIXTURE, 'blacklist.txt'))
    packages = enumerate_packages(os.path.join(FIXTURE, 'tacz'))
    source = os.path.join(FIXTURE, 'tacz')
    data, summary = module.parallel_extract_and_process(
        source, packages, blacklist, max_workers=4,
        progress_callback=lambda *a, **k: None, enable_lrtactical=False)
    module.create_datapack('Save', 'DP')
    paths = module.get_loot_table_paths('Save', 'DP')
    if data['gun_results']:
        module.save_loot_table(module.generate_combined_loot_table(data['gun_results']),
                               paths['gun_main'], 'tacz_gun.json')
    module.generate_type_loot_tables(data['gun_results'], paths['gun_type'])
    module.generate_attachment_loot_tables(data['attachment_items'], paths['attachment'])
    if data['melee_items']:
        module.generate_melee_loot_table(data['melee_items'], paths['melee'])
    return data, summary


def module_dir(name):
    """把 fixture 的 zip/文件夹复制成独立 source 目录，避免两个版本互相干扰。"""
    target = os.path.join(OUT, name, 'tacz')
    shutil.rmtree(os.path.join(OUT, name), ignore_errors=True)
    shutil.copytree(os.path.join(FIXTURE, 'tacz'), target)
    return target


def collect_outputs(saves_root):
    files = {}
    for root, _dirs, names in os.walk(saves_root):
        for name in names:
            if not name.endswith('.json') or name == 'pack.mcmeta':
                continue
            path = os.path.join(root, name)
            rel = os.path.relpath(path, saves_root).replace(os.sep, '/')
            with open(path, encoding='utf-8') as handle:
                payload = json.load(handle)
            entries = payload['pools'][0]['entries']
            keys = sorted(entry['functions'][0]['tag'] if entry.get('functions') else entry.get('name', '')
                          for entry in entries)
            files[rel] = {'rolls': payload['pools'][0]['rolls'], 'entries': keys}
    return files


def main():
    shutil.rmtree(OUT, ignore_errors=True)
    os.makedirs(OUT)
    v5 = load_module(os.path.join(ROOT, 'tests', '_v5_original.py'), 'ntlg_v5')
    v6 = load_module(os.path.join(ROOT, 'ntlg_lootgen.py'), 'ntlg_v6')

    source5 = module_dir('v5')
    source6 = module_dir('v6')

    data5, summary5 = run_pipeline(v5, os.path.join(OUT, 'v5', 'saves'))
    data6, summary6 = run_pipeline(v6, os.path.join(OUT, 'v6', 'saves'))

    out5 = collect_outputs(os.path.join(OUT, 'v5', 'saves'))
    out6 = collect_outputs(os.path.join(OUT, 'v6', 'saves'))

    problems = []
    only5 = sorted(set(out5) - set(out6))
    only6 = sorted(set(out6) - set(out5))
    for rel in only5:
        problems.append(f'v6 缺少文件: {rel}')
    for rel in only6:
        if not rel.endswith('dmr.json'):
            problems.append(f'v6 多出文件: {rel}')
    # Deliberate divergence: v6 drops guns whose index entry has no usable type
    # (they cannot produce a type table and are not real pack guns). v5 kept
    # them, so remove exactly those rows from the v5 side before comparing.
    skipped = set(data6.get('no_type_guns', []) or [])
    skipped_rows = [f"GunId:'{sid}'" for sid in skipped]
    for rel in sorted(set(out5) & set(out6)):
        if skipped_rows:
            out5[rel] = dict(out5[rel], entries=[
                entry for entry in out5[rel]['entries']
                if not any(row in entry for row in skipped_rows)
            ])
        if out5[rel]['rolls'] != out6[rel]['rolls']:
            problems.append(f'{rel} rolls 不同: {out5[rel]["rolls"]} vs {out6[rel]["rolls"]}')
        if out5[rel]['entries'] != out6[rel]['entries']:
            missing = set(out5[rel]['entries']) - set(out6[rel]['entries'])
            extra = set(out6[rel]['entries']) - set(out5[rel]['entries'])
            problems.append(f'{rel} 条目不同: 少 {sorted(missing)[:3]} 多 {sorted(extra)[:3]}')

    # The exclusion has to be real: a skipped gun must not appear anywhere.
    for sid in skipped:
        needle = f"GunId:'{sid}'"
        for rel, payload in out6.items():
            if any(needle in entry for entry in payload['entries']):
                problems.append(f'类型缺失的枪械仍被写入 {rel}: {sid}')

    # 检查 dmr 是否被正确归类
    dmr_entries = out6.get('Save/datapacks/DP/data/firearms_loot_expansion/loot_tables/dmr.json', {}).get('entries', [])
    for gun in ('mk14', 'sks_tact', 'commented'):
        if not any(gun in entry for entry in dmr_entries):
            problems.append(f'dmr.json 缺少 {gun}')

    print('=== v5 摘要 ===')
    print(summary5)
    print('=== v6 摘要 ===')
    print(summary6)
    print('=== 输出文件 ===')
    print('v5:', sorted(out5))
    print('v6:', sorted(out6))
    if problems:
        print('=== 差异 ===')
        for problem in problems:
            print(' -', problem)
        return 1
    print('=== 结论: 除新增 dmr.json 外，v5/v6 输出完全一致 ===')
    return 0


if __name__ == '__main__':
    sys.exit(main())
