"""复现用户反馈：两个无关枪包因共享 data/lrtactical 或 data/desktop.ini 被判成主包/副本。"""
import json, os, shutil, sys, zipfile
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
import importlib.util
spec = importlib.util.spec_from_file_location('v6', os.path.join(ROOT, 'ntlg_lootgen.py'))
m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m)

OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'dup_work')

def pack(path, files):
    with zipfile.ZipFile(path, 'w') as z:
        for name, payload in files.items():
            z.writestr(name, payload)

def gun(ns, gid):
    return {f'data/{ns}/index/guns/{gid}.json': json.dumps({'type': 'rifle'}),
            f'data/{ns}/data/guns/{gid}_data.json': json.dumps({'ammo_amount': 30})}

def melee(mod):
    return {f'data/{mod}/index/melee/knife.json': json.dumps({'name': 'k'})}

def build():
    shutil.rmtree(OUT, ignore_errors=True); os.makedirs(OUT)
    # 两个完全无关的枪包，只是都带了 lrtactical 的近战文件（内容相同）
    pack(os.path.join(OUT, 'A_cod.zip'), {**gun('alpha', 'a1'), **melee('lrtactical')})
    pack(os.path.join(OUT, 'B_battlefield.zip'), {**gun('beta', 'b1'), **melee('lrtactical')})
    # 带 desktop.ini 的包
    pack(os.path.join(OUT, 'C_skin.zip'), {'data/desktop.ini': '[.ShellClassInfo]',
                                           **gun('gamma', 'g1')})
    # 真正的重复：同命名空间、同路径、同内容
    pack(os.path.join(OUT, 'D_main.zip'), gun('delta', 'd1'))
    pack(os.path.join(OUT, 'E_copy.zip'), gun('delta', 'd1'))
    # 同命名空间、同路径、内容不同 → 不是重复
    pack(os.path.join(OUT, 'F_variant.zip'), {f'data/delta/index/guns/d1.json': json.dumps({'type': 'pistol'}),
                                             f'data/delta/data/guns/d1_data.json': json.dumps({'ammo_amount': 99})})

def main():
    build()
    dup, sup = m.find_duplicate_packages(OUT)
    flat = {}
    for ns, groups in dup.items():
        for main, copies in groups:
            flat.setdefault(os.path.basename(main), []).extend(os.path.basename(c) for c in copies)
    print('重复组:', flat)
    problems = []
    names = {os.path.basename(p) for p in os.listdir(OUT)}
    for a in ('A_cod.zip', 'B_battlefield.zip', 'C_skin.zip'):
        if a in flat or any(a in v for v in flat.values()):
            problems.append(f'{a} 被误判为重复')
    if 'desktop.ini' in dup:
        problems.append('出现了 desktop.ini 命名空间组')
    if 'lrtactical' in dup:
        problems.append('出现了 lrtactical 命名空间组（公共目录不应作为重复依据）')
    if not ('D_main.zip' in flat and 'E_copy.zip' in flat.get('D_main.zip', [])):
        problems.append('真正的重复包 D/E 未被识别')
    for main, copies in flat.items():
        if 'F_variant.zip' in copies or main == 'F_variant.zip':
            problems.append('同路径不同内容的 F 被误判为重复')
    print('问题:', problems or '无')
    return 1 if problems else 0

if __name__ == '__main__':
    sys.exit(main())
