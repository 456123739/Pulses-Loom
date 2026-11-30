"""v5 vs v6 处理耗时对比（同一批大枪包，串行执行，取多次最小值）。"""
import importlib.util
import json
import os
import random
import shutil
import sys
import time
import zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
WORK = os.path.join(HERE, 'bench_work')

TYPES = ['rifle', 'dmr', 'sniper', 'smg', 'shotgun', 'mg', 'pistol', 'rpg']


def load_module(path, name):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def build_source(target, packs=30, guns_per_pack=40, attachments_per_pack=20):
    shutil.rmtree(target, ignore_errors=True)
    os.makedirs(target)
    random.seed(7)
    for pack in range(packs):
        ns = f'ns{pack}'
        tmp = os.path.join(target, f'_tmp{pack}')
        for gun in range(guns_per_pack):
            gid = f'gun{gun}'
            index_dir = os.path.join(tmp, 'data', ns, 'index', 'guns')
            data_dir = os.path.join(tmp, 'data', ns, 'data', 'guns')
            os.makedirs(index_dir, exist_ok=True)
            os.makedirs(data_dir, exist_ok=True)
            gtype = TYPES[(pack + gun) % len(TYPES)]
            with open(os.path.join(index_dir, f'{gid}.json'), 'w', encoding='utf-8') as f:
                f.write('{\n  // 注释行\n  "type": "%s",\n  "name": "%s"\n}\n' % (gtype, gid))
            with open(os.path.join(data_dir, f'{gid}_data.json'), 'w', encoding='utf-8') as f:
                json.dump({'ammo_amount': 20 + gun, 'extended_mag_ammo_amount': [30, 35],
                           'fire_mode': ['AUTO', 'SEMI'], 'reload_time': 2.0}, f)
        att_dir = os.path.join(tmp, 'data', ns, 'index', 'attachments')
        os.makedirs(att_dir, exist_ok=True)
        for att in range(attachments_per_pack):
            with open(os.path.join(att_dir, f'att{att}.json'), 'w', encoding='utf-8') as f:
                json.dump({'type': ['scope', 'muzzle', 'grip', 'stock', 'laser', 'extended_mag'][att % 6]}, f)
        with zipfile.ZipFile(os.path.join(target, f'pack{pack}.zip'), 'w', zipfile.ZIP_DEFLATED) as zf:
            for root, _dirs, files in os.walk(tmp):
                for name in files:
                    full = os.path.join(root, name)
                    zf.write(full, os.path.relpath(full, tmp).replace(os.sep, '/'))
        shutil.rmtree(tmp)


def time_run(module, source, rounds=3):
    best = None
    for _ in range(rounds):
        packages = sorted(os.path.join(source, name) for name in os.listdir(source) if name.endswith('.zip'))
        start = time.perf_counter()
        data, _summary = module.parallel_extract_and_process(
            source, packages, [], max_workers=4,
            progress_callback=lambda *a, **k: None, enable_lrtactical=False)
        elapsed = time.perf_counter() - start
        best = elapsed if best is None else min(best, elapsed)
    return best, len(data['gun_results'])


def main():
    source_v5 = os.path.join(WORK, 'src_v5')
    source_v6 = os.path.join(WORK, 'src_v6')
    build_source(source_v5)
    shutil.copytree(source_v5, source_v6)

    v5 = load_module(os.path.join(ROOT, 'tests', '_v5_original.py'), 'ntlg_v5_bench')
    v6 = load_module(os.path.join(ROOT, 'ntlg_lootgen.py'), 'ntlg_v6_bench')

    t5, n5 = time_run(v5, source_v5)
    t6, n6 = time_run(v6, source_v6)
    print(f'v5: {t5:.2f}s（{n5} 枪械）')
    print(f'v6: {t6:.2f}s（{n6} 枪械）')
    print(f'加速: {t5 / t6:.2f}x')
    return 0 if n5 == n6 else 1


if __name__ == '__main__':
    sys.exit(main())
