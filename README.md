# NTLG Public v6 · Minecraft x TaCZ 战利品表生成器

把 TaCZ（永恒枪械工坊：零）枪包扫描成**战利品表**数据包：枪械主表 + 按枪种附表 + 配件副表 + 近战武器表。
原作者：NimShade & DeepSeek。本仓库为 v6（独立项目，含回归测试与无界面模式）。

## v6 变更（相对 v5）

### 1. 适配 TaCZ 1.2.0 新增枪种 `dmr`（射手步枪 / Marksman Rifle）

TaCZ 1.2.0 把 **MK14、Tactical SKS、SPR-15HB**（以及默认包里的 `m1866`、`scar_mk20`）划入新的
**Marksman Rifle** 分类，枪械 index JSON 里的 `type` 是 **`dmr`**（已从 `tacz-forge-1.20.1-1.2.0.jar`
的默认枪包逐个核对：`m1866 / mk14 / scar_mk20 / sks_tactical / spr15hb` 共 5 把）。

v5 的 `GUN_TYPES` 没有 `dmr`，这些枪会被判成「无有效类型」——主表里仍然有，但**不会进入任何枪种附表**。
v6 的处理：

| 位置 | 变更 |
| --- | --- |
| `GUN_TYPES` | 新增 `dmr`（顺序：`shotgun, mg, sniper, rifle, dmr, pistol, smg, rpg`） |
| `TYPE_MAPPING` | 新增 `dmr / marksman / marksman_rifle / designated_marksman_rifle / designated_marksman → dmr` |
| 产物 | 新增 `data/firearms_loot_expansion/loot_tables/dmr.json`（结构与其它枪种表一致，`rolls=1`） |

配件：核对 1.2.0 的 `AttachmentType` 枚举只有 **SCOPE / MUZZLE / STOCK / GRIP / LASER / EXTENDED_MAG**（+NONE），
与 v5 的 `ATTACHMENT_TYPES` 一致，**没有新增分类**；`ATTACHMENT_ROLLS` 权重不变。
代码里预留了 `ATTACHMENT_TYPE_ALIASES`（默认为空，保持 v5 行为），将来出现写法差异可在那里加映射。

### 2. 处理效率

| 优化 | 说明 |
| --- | --- |
| zip 内存解析 | 不再把整包解压到磁盘，直接读 zip 成员；`NTLG_LEGACY_EXTRACT=1`（或 `--legacy-extract`）可回退 v5 行为 |
| 单次遍历 | 原来 4 个 `os.walk`（guns / index / melee / attachments）合并为一次遍历 |
| JSON 解析快路径 | 先 `json.loads`，失败才回退「去注释再解析」；结果与 v5 一致 |
| 黑名单预编译 | `BlacklistIndex`（精确集合 + 通配前缀 + 反选集合），语义与 `is_blacklisted` 完全相同 |
| 结果保序 | 并行处理仍多线程，但按提交顺序合并，输出顺序可复现 |

实测（`tests/bench.py`，30 个 zip 包 × 40 枪 + 20 配件，共 1200 枪 / 600 配件，4 线程）：

```
v5: 1.33s   v6: 0.29s   加速 4.6x
```

纯文件夹枪包（无 zip）时约 1.7x（省掉重复遍历与多余 JSON 清洗）。真实整合包里枪包更大、zip 更多，差距会更明显。

### 3. 修复重复枪包误判（v6.0.6）

旧逻辑（v5 起就有）会把任意 `data/<名字>/` 当作命名空间、只比文件路径列表，于是：

* 两个无关枪包只要都带 `data/lrtactical/index/melee/*.json` → 被判成“主包 + 副本”；
* 包里夹带的 `desktop.ini` / `Thumbs.db` / `.DS_Store` → 造出假命名空间；
* 路径相同但内容不同（不同版本的同名包）→ 也被算作重复。

现在只按**枪械命名空间**（含 `index/guns/` 或 `data/guns/`）识别包，先比路径、**只有路径一致才读内容算 sha256**，
内容不同即归为“补充包”；共享命名空间与杂项文件不参与判定。回归用例：`tests/dup_repro.py`。

### 4. 无界面模式（新增）

```bash
python ntlg_lootgen.py --headless \
  --source  <整合包>/tacz \
  --save    Summit --datapack nrg_maincontrol \
  [--saves-root <自定义 saves 目录>] [--threads 4] \
  [--blacklist 黑名单.txt] [--no-lrtactical] [--legacy-extract] \
  [--report report.json] [--quiet]
```

GUI 行为、日志文案、产物路径与 v5 完全一致（除版本号与新增 `dmr` 相关内容）。

## 下载（单文件 exe）

最新发布：**v6.0.5** → [`NTLG-v6.exe`](https://github.com/456123739/ntlg-tacz-lootgen/releases/latest)
（Windows x64，构建产物以 Release 页为准，sha256 `19c4c5c294442db1cd0789d4425c5d90b72e3b02d695b670d52730f988def485`，
由 GitHub Actions 在 `windows-latest` 上构建，并**在 CI 里真实运行 exe 跑完整流程**后上传）。

国内网络直连 GitHub 经常超时，可用加速前缀（详见 [docs/GITHUB-ACCEL.md](docs/GITHUB-ACCEL.md)）：

```bash
# 公开仓库：直接拼前缀
curl -L -o NTLG-v6.exe \
  "https://v4.gh-proxy.org/https://github.com/456123739/ntlg-tacz-lootgen/releases/download/v6.0.5/NTLG-v6.exe"

# 私有仓库：走资产 API + token（本项目当前为私有）
TOKEN=$(gh auth token)
ASSET_ID=$(gh api repos/456123739/ntlg-tacz-lootgen/releases/tags/v6.0.5 \
             --jq '.assets[] | select(.name=="NTLG-v6.exe") | .id')
curl -L --retry 2 -o NTLG-v6.exe \
  -H "Authorization: token $TOKEN" -H "Accept: application/octet-stream" \
  "https://v4.gh-proxy.org/https://api.github.com/repos/456123739/ntlg-tacz-lootgen/releases/assets/$ASSET_ID"
```

工作区里还有现成脚本 `tools/ghfetch.sh`（自动带 token、校验大小、打印 sha256）。

## 打包成单文件可执行程序

仓库自带 `NTLG-v6.spec`（onefile + windowed + tkinter hidden imports），已在本机用
PyInstaller 6.22.3 验证可成功构建（Linux 侧产物 13 MB 单文件，`--headless` 跑通完整流程）。

* **Windows**：双击 `build_exe.bat` → 自动 `pip install pyinstaller` 并产出 `NTLG-v6.exe`
  （单文件、无控制台、免安装；exe 与 `saves/`、`tacz/` 同级即可用）。
* **Linux/macOS**：`./build_exe.sh` → `dist/NTLG-v6`。

> 为什么不能直接给 Windows 的 exe：PyInstaller 只能为「当前操作系统」生成引导器（PE 引导器
> 是 Windows 二进制），Linux 上无法交叉编译出 Windows exe。spec 与脚本已就绪，
> 在 Windows 上双击一次即得同样的单文件程序。

## 使用方法（GUI）

1. 把程序放在整合包目录旁，确保 `saves/` 与 `tacz/` 在其运行目录下（`tacz/` 里放枪包 zip/文件夹与 `tacz_default_gun`）；
2. 启动 `python ntlg_lootgen.py`；
3. 选择存档与数据包（或点「创建新数据包」），勾选要生成的内容；
4. 点开始。产物写入
   `saves/<存档>/datapacks/<数据包>/data/{random_game,firearms_loot_expansion,attachments_loot_expansion}/loot_tables/`。

黑名单支持：`namespace:item`、`namespace:*`、`!namespace:item`（反选白名单）。

## 测试

```bash
python tests/make_fixture.py      # 生成合成枪包（含 dmr / 未知类型 / 缺弹药 / 超限弹药 / 注释 JSON）
python tests/run_regression.py    # v5 vs v6 输出对比：除新增 dmr.json 外必须完全一致
python tests/bench.py             # 处理耗时对比
```

`tests/_v5_original.py` 是 v5 原始脚本（只读对照用）。

## 目录

```
ntlg_lootgen.py       主程序（GUI + CLI）
tests/make_fixture.py 合成枪包生成器
tests/run_regression.py  v5/v6 回归对比
tests/bench.py        性能对比
tests/_v5_original.py v5 原始脚本（对照基线）
```
