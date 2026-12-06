"""NTLG v6 交付前自检：回归 / CLI / GUI / 旧解压模式 四条流程全过才 PASS。"""
import importlib.util
import json
import os
import shutil
import subprocess
import sys
import threading

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
WORK = os.path.join(HERE, 'verify_work')
DISPLAY = os.environ.get('DISPLAY', ':99')


def load(path, name):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def read_tree(root):
    out = {}
    for base, _dirs, names in os.walk(root):
        for name in names:
            if not name.endswith('.json') or name == 'pack.mcmeta' or name == 'report.json':
                continue
            path = os.path.join(base, name)
            payload = json.load(open(path, encoding='utf-8'))
            entries = payload['pools'][0]['entries']
            out[os.path.relpath(path, root)] = sorted(
                entry['functions'][0]['tag'] if entry.get('functions') else entry.get('name', '') for entry in entries)
    return out


def run_cli(source, saves_root, extra=()):
    cmd = [sys.executable, os.path.join(ROOT, 'ntlg_lootgen.py'), '--headless',
           '--source', source, '--save', 'Summit', '--datapack', 'nrg_maincontrol',
           '--saves-root', saves_root, '--blacklist', os.path.join(source, 'blacklist.txt'),
           '--quiet', *extra]
    result = subprocess.run(cmd, capture_output=True, text=True)
    if result.returncode != 0:
        print(result.stdout, result.stderr)
    return result.returncode


def run_gui(source, saves_root):
    os.environ.setdefault('DISPLAY', DISPLAY)
    module = load(os.path.join(ROOT, 'ntlg_lootgen.py'), 'ntlg_gui_verify')
    module.SAVES_ROOT_OVERRIDE = saves_root
    os.makedirs(os.path.join(saves_root, 'Summit', 'datapacks', 'nrg_maincontrol', 'data'), exist_ok=True)
    with open(os.path.join(saves_root, 'Summit', 'datapacks', 'nrg_maincontrol', 'pack.mcmeta'), 'w') as handle:
        handle.write('{"pack":{"pack_format":15,"description":"verify"}}')
    app = module.LootTableGeneratorGUI()
    app.source_dir = source
    app.blacklist_file_path = os.path.join(source, 'blacklist.txt')
    app.current_save.set('Summit')
    app.current_datapack.set('nrg_maincontrol')
    app.update_output_paths()
    packages = module._enumerate_packages(source)
    state = {}

    def check(thread):
        if thread.is_alive():
            app.root.after(200, lambda: check(thread))
            return
        state['guns'] = len(app.all_gun_results)
        state['attachments'] = len(app.all_attachment_items)
        state['types'] = sorted((app.type_loot_tables or {}).keys())
        state['errors'] = app.log_text.get('1.0', 'end').count('❌')
        app.root.after(100, app.root.destroy)

    def task():
        thread = threading.Thread(target=lambda: app.run_processing(4, packages), daemon=True)
        thread.start()
        app.root.after(300, lambda: check(thread))

    app.root.after(200, task)
    app.root.mainloop()
    return state


def main():
    failures = []

    # 1) 生成 fixture
    subprocess.run([sys.executable, os.path.join(HERE, 'make_fixture.py')], check=True)
    source = os.path.join(HERE, 'fixture', 'tacz')

    # 1b) 重复包检测回归
    result = subprocess.run([sys.executable, os.path.join(HERE, 'dup_repro.py')], capture_output=True, text=True)
    print('重复检测:', (result.stdout.strip().splitlines() or ['(no output)'])[-1])
    if result.returncode != 0:
        failures.append('重复包误判未修复')

    # 2) v5 vs v6 回归
    result = subprocess.run([sys.executable, os.path.join(HERE, 'run_regression.py')], capture_output=True, text=True)
    print(result.stdout.strip().splitlines()[-1] if result.stdout.strip() else result.stderr[-400:])
    if result.returncode != 0:
        failures.append('v5/v6 回归失败')

    # 3) CLI 快路径 vs 旧解压路径
    shutil.rmtree(WORK, ignore_errors=True)
    cli_fast = os.path.join(WORK, 'cli_fast')
    cli_legacy = os.path.join(WORK, 'cli_legacy')
    gui_root = os.path.join(WORK, 'gui')
    for path in (cli_fast, cli_legacy, gui_root):
        os.makedirs(path, exist_ok=True)
    if run_cli(source, cli_fast) != 0:
        failures.append('CLI 快路径失败')
    if run_cli(source, cli_legacy, ('--legacy-extract',)) != 0:
        failures.append('CLI 旧解压模式失败')
    fast_tree = read_tree(cli_fast)
    legacy_tree = read_tree(cli_legacy)
    print('CLI 快路径/旧解压一致:', fast_tree == legacy_tree, f'({len(fast_tree)} 文件)')
    if fast_tree != legacy_tree:
        failures.append('CLI 两种模式输出不一致')

    # 4) GUI 全流程，与 CLI 输出比对
    state = run_gui(source, gui_root)
    gui_tree = read_tree(gui_root)
    print('GUI 结果:', state)
    print('GUI 输出文件数:', len(gui_tree), '与 CLB 一致:', gui_tree == fast_tree)
    if state.get('errors'):
        failures.append('GUI 日志出现错误行')
    if 'dmr' not in state.get('types', []):
        failures.append('GUI 未生成 dmr 附表')
    if gui_tree != fast_tree:
        failures.append('GUI 与 CLI 输出不一致')

    print()
    if failures:
        print('RESULT FAIL:', '; '.join(failures))
        return 1
    print('RESULT PASS: 回归 / CLI / GUI / 旧解压 四条流程全部一致')
    return 0


if __name__ == '__main__':
    sys.exit(main())
