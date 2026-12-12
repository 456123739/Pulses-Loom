# Pulses Loom v6.0.6 行为契约

本文档冻结 Pulses Loom 当前**游戏可见**的行为，供后续拆模块、换 UI、加 API 时做等价性验证。

范围：

- 输入目录与枪包结构
- 枪械/配件/近战的分类规则
- 黑名单与重复包规则
- 输出路径、JSON 结构、NBT、权重、rolls
- GUI 默认值与 CLI 参数
- 当前已知缺陷（不作为“应保留行为”，但必须知道）

---

## 1. 运行目录

非打包运行（`python ntlg_lootgen.py`）：

```
<repo>/saves/
<repo>/tacz/
<repo>/mods/
```

PyInstaller onefile 运行：

```
<exe所在目录>/saves/
<exe所在目录>/tacz/
<exe所在目录>/mods/
```

`get_runtime_path()` 在 frozen 时返回 exe 所在目录，不使用 `_MEIPASS`；这是为了让 `saves/tacz` 留在 exe 旁边。升级后必须保持这个“绿色版”语义，除非显式提供“选择整合包目录”。

`get_saves_directory()` 可被 `SAVES_ROOT_OVERRIDE`（CLI `--saves-root`）覆盖；测试依赖此入口。

---

## 2. 输入枚举

### 2.1 枪包

`source_dir` 下：

1. 文件名以 `.zip` 结尾的普通文件；
2. 不以 `.` 开头、且有 `data/` 子目录的文件夹；
3. `tacz_default_gun/`（无论是否已被第 2 条收录，最多一次）。

`tacz_default_gun` 参与处理；缺失时 GUI 会警告并允许继续，CLI 不警告。

**现状缺陷**：`.ZIP` 大小写不匹配；GUI 枚举未排序。

### 2.2 枪包内部四类文件

扫描器按“文件所在目录的最后两段 + 文件名”分类：

| 类型 | 相对路径模式 | 文件名 |
| --- | --- | --- |
| 枪械 index | `.../index/guns/` | `*.json`，ID 为去 `.json` |
| 枪械 data | `.../data/guns/` | `*_data.json`，ID 为去 `_data.json` |
| 近战 index | `.../index/melee/` | `*.json` |
| 配件 index | `.../index/attachments/` | `*.json` |

`...` 前缀不影响匹配，所以 zip 内可有顶层文件夹。命名空间取 `index/guns` 等的上一级目录名。

### 2.3 JSON 解析

1. 先 `json.loads(content)`；
2. 失败后删除**整行**以 `//` 开头的行和空行，再 `json.loads`；
3. 再失败返回 `None`。

不处理 BOM、行尾 `//`、`/* */`、非 UTF-8。读取统一 `encoding='utf-8'`。

---

## 3. 分类规则

### 3.1 枪械类型

有效类型集合与顺序：

```python
["shotgun", "mg", "sniper", "rifle", "dmr", "pistol", "smg", "rpg"]
```

别名映射：

| 输入（小写） | 归一化 |
| --- | --- |
| `shotgun` | `shotgun` |
| `machinegun`, `machine_gun` | `mg` |
| `sniper`, `sniper_rifle` | `sniper` |
| `rifle`, `assault_rifle` | `rifle` |
| `dmr`, `marksman`, `marksman_rifle`, `designated_marksman_rifle`, `designated_marksman` | `dmr` |
| `pistol`, `handgun` | `pistol` |
| `smg`, `submachine_gun` | `smg` |
| `rpg`, `rocket_launcher`, `launcher` | `rpg` |

不在表内的类型 → `None`，进入主表但**不进入任何类型附表**。

### 3.2 配件类型

有效类型与顺序：

```python
["grip", "muzzle", "extended_mag", "laser", "stock", "scope"]
```

`ATTACHMENT_TYPE_ALIASES` 默认为空；`normalize_attachment_type` 只做 `strip().lower()`。未知类型 → `None`，不进入任何附表。

### 3.3 近战

`index/melee/*.json` 的每个文件就是一个近战/投掷物 ID，不读取内容、没有类型字段。输出物品固定为 `lrtactical:melee`。

`lrtactical` 适配另外从 `source_dir` 同级的 `mods/` 找文件名含 `lrtactical` 的 `.jar`，解压后扫描 `index/melee`。当前取第一个匹配 jar。

---

## 4. 弹药与开火模式

### 4.1 弹药

对 `*_data.json` 的**原始文本**做正则：

1. `extended_mag_ammo_amount` 数组的第一个整数；
2. `ammo_amount` 的第一个整数；
3. 二者都有 → `min(extended, ammo)`；
4. 只有其一 → 用它；
5. 都没有 → 尝试 `bullet_amount`；
6. 都没有 → `None`（缺失）。

若结果 `< 0` 或 `> 9999` → 视为异常，最终弹药 `0`，并标记 `弹药数异常`。

**注意**：负数因正则 `\d+` 不匹配，实际会被当作“缺失”；对象/字符串形式不识别。当前行为见 `FINDINGS.md` M-06。

### 4.2 开火模式

先看 `fire_mode` 数组：

1. 含 `AUTO` → `AUTO`；
2. 否则含 `BURST` → `BURST`；
3. 否则含 `SEMI` → `SEMI`；
4. 有 `fire_mode` 字段但都不匹配 → `SEMI` + `开火模式检测失败`；
5. 完全没有 `fire_mode` → `SEMI` + `开火模式检测失败`。

匹配对大小写不敏感，但关键字在整段文本中出现也可能被命中（见 M-05）。

---

## 5. 黑名单

文件格式：每行一个条目，`strip()` 后忽略空行和以 `#` 开头的行。

支持的语义（当前实现）：

| 写法 | 含义 |
| --- | --- |
| `namespace:item` | 精确匹配 |
| `namespace:*` | 该命名空间全部 |
| `!namespace:item` | 反选：该精确 ID 即使命中黑名单也保留 |
| `!namespace:*` | **当前不生效**（不支持的已知缺陷） |

匹配顺序：先看反选精确集合，命中则返回不黑名单；再看精确集合；最后看 `namespace:*` 前缀列表。

应用范围：

- 枪械：应用；
- 近战/投掷物：应用；
- 配件：**不应用**（已知缺陷 H-02）。

---

## 6. 重复包检测

只比较**枪械命名空间**（包含 `index/guns/` 或 `data/guns/` 的 namespace），并排除共享命名空间：

```python
SHARED_NAMESPACES = {"lrtactical", "tacz", "minecraft", "forge"}
```

流程：

1. 读取每个包的 `data/<namespace>/*` 路径集合，忽略 `desktop.ini`、`Thumbs.db`、`.DS_Store`；
2. 只保留含枪械内容的命名空间；
3. 同一 namespace 的多个包：
   - 路径集合不同 → 补充包（不删除，正常处理）；
   - 路径集合相同 → 对每个文件算 SHA256；
   - 所有文件哈希相同 → 重复组；
4. 每个重复组按完整路径排序，第一个为 `main`，其余为 `copies`。

**已知缺陷**：排序不等于“原始包”，副本可能被选为主包（C-01）。这个规则不能被新 UI 继承；新 UI 必须让用户选择。

---

## 7. 输出契约

### 7.1 目录

```
saves/<save>/datapacks/<datapack>/
├── pack.mcmeta
└── data/
    ├── random_game/loot_tables/tacz_gun.json
    ├── random_game/loot_tables/melee.json
    ├── firearms_loot_expansion/loot_tables/<gun_type>.json
    └── attachments_loot_expansion/loot_tables/<attachment_type>.json
```

### 7.2 `pack.mcmeta`

新建数据包时写入：

```json
{
  "pack": {
    "pack_format": 15,
    "description": "Pulses Loom v1.2.1 · TaCZ loot table"
  }
}
```

`pack_format=15` 对应 Minecraft 1.20.1；v1.2.1 起 description 使用 Pulses Loom 品牌（显式品牌变更）。当前对已存在文件也会覆盖（C-06）。

### 7.3 枪械主表 `tacz_gun.json`

```json
{
  "type": "minecraft:generic",
  "pools": [
    {
      "rolls": 1,
      "entries": [
        {
          "type": "minecraft:item",
          "name": "tacz:modern_kinetic_gun",
          "weight": 1,
          "functions": [
            {
              "function": "minecraft:set_nbt",
              "tag": "{GunCurrentAmmoCount:30,GunFireMode:'AUTO',GunId:'ns:ak',HasBulletInBarrel:1b}"
            }
          ]
        }
      ]
    }
  ]
}
```

弹药为 `None` 时，tag 中省略 `GunCurrentAmmoCount:<n>,`，其余不变。

### 7.4 枪械类型附表

每个非空类型一个文件，文件名 `<type>.json`，结构同主表，`rolls=1`，只包含该类型枪械。无数据的类型不创建文件（但旧文件不会删除）。

### 7.5 配件附表

每个非空类型一个文件，条目：

```json
{
  "type": "minecraft:item",
  "name": "tacz:attachment",
  "weight": 1,
  "functions": [
    {
      "function": "minecraft:set_nbt",
      "tag": "{AttachmentId:'ns:scope_acog'}"
    }
  ]
}
```

`rolls`：

| 类型 | rolls |
| --- | ---: |
| scope | 9 |
| laser | 1 |
| grip | 2 |
| muzzle | 2 |
| extended_mag | 2 |
| stock | 2 |

### 7.6 近战表 `melee.json`

```json
{
  "type": "minecraft:generic",
  "pools": [
    {
      "rolls": 1,
      "entries": [
        {
          "type": "minecraft:item",
          "name": "lrtactical:melee",
          "weight": 6,
          "functions": [
            {
              "function": "minecraft:set_nbt",
              "tag": "{MeleeWeaponId:\"ns:knife\"}"
            }
          ]
        }
      ]
    }
  ]
}
```

注意近战 NBT 使用**双引号**，枪械/配件使用**单引号**；这是当前产物的一部分，不要“统一美化”。

### 7.7 顺序

- 枪械条目顺序：包处理顺序 + 包内文件遍历顺序；
- 类型附表：按 `GUN_TYPES` 顺序创建文件，文件内条目继承主表顺序；
- 配件附表：按 `ATTACHMENT_TYPES` 顺序；
- 近战：按扫描顺序；
- JSON 使用 `indent=2`、`ensure_ascii=False`，末尾无强制换行。

当前不保证跨平台字节级一致；语义基线比较排序后的条目。

---

## 8. GUI 默认值

| 控件 | 默认 |
| --- | --- |
| NRG 适配模式 | 开（要求 `Summit/nrg_maincontrol` 存在） |
| 线程数 | 4（可选 2/4/6/8） |
| 生成枪械主表 | 开 |
| 生成枪械类型附表 | 开 |
| 生成近战武器表 | 开 |
| 生成配件副表 | 开 |
| 完成后打开主表 | 关 |
| lrtactical 适配 | 开 |
| 黑名单 | `<runtime>/tacz/blacklist.txt` |
| 新数据包默认名 | `ntlg_tacz_loottable` |

NRG 模式会把存档/数据包强制设为 `Summit/nrg_maincontrol`；切换存档或数据包会询问是否关闭 NRG。没有 Summit 时启动会弹警告。

---

## 9. CLI 契约

```
python ntlg_lootgen.py --headless \
  --source <tacz目录> \
  --save <存档名> \
  --datapack <数据包名> \
  [--saves-root <saves根>] \
  [--threads 4] \
  [--blacklist <文件>] \
  [--no-lrtactical] \
  [--legacy-extract] \
  [--report <report.json>] \
  [--quiet]
```

行为：

- 不做重复包检测/删除；
- 不检查 `tacz_default_gun` 是否存在；
- 总是生成枪械主表/类型表/配件表（有数据时），近战有数据时生成；
- `--quiet` 仍打印 3 行（初始化/摘要/完成）；
- 退出码：源目录不存在 `2`；创建数据包失败 `3`；正常完成 `0`；未捕获异常为 Python 默认 `1`；
- 0 个枪包仍可能返回 `0` 并创建空数据包（H-11）。

### `--report` schema（v6）

```json
{
  "source": "<绝对路径>",
  "packages": 3,
  "guns": 11,
  "guns_by_type": {"rifle": 3, "dmr": 3, "...": 1},
  "untyped": 1,
  "attachments": 7,
  "attachments_by_type": {"scope": 1, "untyped": 1},
  "melee": 2,
  "errors": 2,
  "files": {
    "gun_main": "<path>",
    "gun_types": ["dmr", "mg"],
    "attachments": ["scope"],
    "melee": "<path>"
  }
}
```

报告不包含具体错误条目、过滤 ID、每个包的统计或重复包信息。新 API 应返回更完整的 `Report`，但 v6 字段在迁移期保留。

---

## 10. 兼容性红线

1. 不改变 7.1 的路径与文件名。
2. 不改变 7.3–7.6 的 `type/name/weight/functions.tag` 语义。
3. 不改变 `pack_format=15` 的默认新包行为。
4. 不改变类型/配件 `rolls` 表。
5. 不改变黑名单精确/`ns:*`/`!id` 语义（修复 `!ns:*` 属于显式行为变更）。
6. 不改变 `tacz_default_gun` 参与处理。
7. 旧 CLI 参数在 v7 迁移期保留。
8. 任何有意的行为变更必须更新 `audit/baseline/v6.0.6_cli_fixture.json` 并在变更说明中列出。

---

## 11. 非契约（可以改）

以下不属于游戏行为契约，可在 UI/架构升级中自由改：

- Tkinter 布局、字体、颜色、emoji；
- 日志文案、进度展示、弹窗；
- 内部函数名/模块划分；
- 线程数实现（只要结果一致）；
- GUI 与 CLI 的重复检测差异（应统一，但需先定义新行为）；
- 错误面板的呈现方式（但错误必须完整可见）；
- 配置文件位置/格式（需提供迁移）。
