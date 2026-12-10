# 真实枪包测试记录

日期：2026-12-10

## 输入

工作区现有真实枪包：

```
/home/admin/NS/tmp-dl/realpack/tacz/Valorant_gunpack_v0.1.7.zip
```

来源：前序测试会话 `session-61b074ed-35c0-4678-812f-a493560c01e7` 的共享工作区。只读使用，不修改原文件。

## CLI 结果

```bash
python ntlg_lootgen.py --headless \
  --source /home/admin/NS/tmp-dl/realpack/tacz \
  --save Summit --datapack nrg_maincontrol \
  --saves-root /tmp/tlg_real \
  --report /tmp/tlg_real/report.json \
  --no-lrtactical --quiet
```

结果：

- 枪包：1
- 枪械：10
- 配件：4
- 近战：0
- 枪械类型：pistol 4、sniper 2、rifle 2、shotgun 1、mg 1
- 配件类型：scope 2、muzzle 1、extended_mag 1
- 错误：0
- 产物：5 张类型表 + 主表 = 6 个 JSON（另有 `pack.mcmeta`）

## GUI 结果

用 `tests/modern_ui_smoke.py` 的同一套 `start_processing` 路径，附加一个最小 `tacz_default_gun`：

- 枪械：11（真实包 10 + 默认包 1）
- 配件：4
- 类型表：mg / pistol / rifle / shotgun / sniper
- 输出：9 个文件
- 状态：处理完成
- 截图：`audit/gui-real-pack-v2.png`

## 结论

真实包扫描、分类、附件表生成、GUI 主流程和输出写入均正常；关闭了 lrtactical 以免依赖模组 jar。正式发布前建议再用用户实际整合包（含 lrtactical 与多版本枪包）做一次只读回归。

## 重复运行

```bash
python tests/real_pack_smoke.py
```

该脚本在真实枪包目录不存在时会自动 SKIP，不阻断 CI。
