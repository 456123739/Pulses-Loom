"""生成一个合成枪包 fixture：zip + 文件夹 + tacz_default_gun，覆盖各种类型与边界情况。"""
import json
import os
import sys
import zipfile

ROOT = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(ROOT, 'fixture', 'tacz')

GUNS = {
    # id: (type, ammo_amount, extended_mag, fire_mode, extra_comment)
    'ak':        ('rifle', 30, [34, 37, 40], ['AUTO', 'SEMI'], None),
    'mk14':      ('dmr', 20, None, ['SEMI'], None),
    'sks_tact':  ('dmr', 10, None, ['SEMI'], None),
    'awp':       ('sniper', 5, None, ['SEMI'], None),
    'mp5':       ('smg', 30, [35], ['AUTO'], None),
    'aa12':      ('shotgun', 8, None, ['AUTO'], None),
    'fn':        ('mg', 100, None, ['AUTO'], None),
    'rpg7':      ('rpg', 1, None, ['SEMI'], None),
    'laser_gun': ('laser_gun', 12, None, ['AUTO'], None),
    'no_ammo':   ('rifle', None, None, ['SEMI'], '// 没有 ammo_amount'),
    'huge_ammo': ('rifle', 20000, None, ['AUTO'], None),
    'blacklisted': ('rifle', 30, None, ['AUTO'], None),
    'commented': ('dmr', 15, None, ['SEMI'], '// 带注释的 index'),
}

ATTACHMENTS = {
    'scope_acog': 'scope',
    'muzzle_supp': 'muzzle',
    'grip_vert': 'grip',
    'stock_heavy': 'stock',
    'laser_compact': 'laser',
    'mag_ext': 'extended_mag',
    'mystery_att': 'unknown_kind',
}


def gun_index(gid):
    gtype, _ammo, _mag, _fire, comment = GUNS[gid]
    body = {'name': f'tacz.gun.{gid}.name', 'type': gtype, 'sort': 1}
    lines = ['{']
    if comment:
        lines.append(f'    {comment}')
    for key, value in body.items():
        lines.append(f'    "{key}": {json.dumps(value, ensure_ascii=False)},')
    lines.append('    "item_type": "modern_kinetic"')
    lines.append('}')
    return '\n'.join(lines)


def gun_data(gid):
    _t, ammo, mag, fire, _c = GUNS[gid]
    data = {}
    if ammo is not None:
        data['ammo_amount'] = ammo
    if mag:
        data['extended_mag_ammo_amount'] = mag
    data['fire_mode'] = fire
    data['reload_time'] = 2.0
    return json.dumps(data, indent=2, ensure_ascii=False)


def write_pack(base, namespace, ids, with_comments=False):
    for gid in ids:
        d = os.path.join(base, 'data', namespace, 'index', 'guns')
        os.makedirs(d, exist_ok=True)
        with open(os.path.join(d, f'{gid}.json'), 'w', encoding='utf-8') as f:
            f.write(gun_index(gid))
        d = os.path.join(base, 'data', namespace, 'data', 'guns')
        os.makedirs(d, exist_ok=True)
        with open(os.path.join(d, f'{gid}_data.json'), 'w', encoding='utf-8') as f:
            f.write(gun_data(gid))


def write_attachments(base, namespace):
    for aid, atype in ATTACHMENTS.items():
        d = os.path.join(base, 'data', namespace, 'index', 'attachments')
        os.makedirs(d, exist_ok=True)
        with open(os.path.join(d, f'{aid}.json'), 'w', encoding='utf-8') as f:
            json.dump({'name': f'tacz.attachment.{aid}', 'type': atype}, f)


def write_melee(base, namespace, ids=('knife1', 'axe2')):
    d = os.path.join(base, 'data', namespace, 'index', 'melee')
    os.makedirs(d, exist_ok=True)
    for mid in ids:
        with open(os.path.join(d, f'{mid}.json'), 'w', encoding='utf-8') as f:
            json.dump({'name': f'tacz.melee.{mid}'}, f)


def build():
    import shutil
    if os.path.isdir(OUT):
        shutil.rmtree(OUT)
    os.makedirs(OUT)
    # 1) zip 包
    tmp = os.path.join(OUT, '_tmp_packA')
    write_pack(tmp, 'packa', ['ak', 'mk14', 'awp', 'no_ammo', 'huge_ammo', 'blacklisted'])
    write_attachments(tmp, 'packa')
    write_melee(tmp, 'packa')
    with zipfile.ZipFile(os.path.join(OUT, 'packA.zip'), 'w', zipfile.ZIP_DEFLATED) as zf:
        for root, _dirs, files in os.walk(tmp):
            for name in files:
                full = os.path.join(root, name)
                zf.write(full, os.path.relpath(full, tmp).replace(os.sep, '/'))
    shutil.rmtree(tmp)
    # 2) 文件夹包
    write_pack(os.path.join(OUT, 'packB'), 'packb', ['mp5', 'sks_tact', 'laser_gun'])
    # 3) 默认枪包
    write_pack(os.path.join(OUT, 'tacz_default_gun'), 'tacz', ['aa12', 'fn', 'rpg7', 'commented'])
    with open(os.path.join(OUT, 'blacklist.txt'), 'w', encoding='utf-8') as f:
        f.write('# 测试黑名单\npacka:blacklisted\npackb:laser_gun\n!packb:mp5\n')
    print(f'fixture ready: {OUT}')


if __name__ == '__main__':
    build()
