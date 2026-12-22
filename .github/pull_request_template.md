## 改了什么

<!-- 简述改动内容、涉及的模块（firmware / desktop）与关联 Issue -->

## 为什么

<!-- 问题背景、期望行为、对协议 / 硬件安全的影响 -->

## 如何验证

- [ ] 固件：Keil MDK + Arm Compiler 5 编译结果（Error / Warning 数：____）
- [ ] 固件：已在真实硬件验证（板卡 / 舵机类型 / 指令 / 结果：____）；未上板的原因：____
- [ ] 上位机：在 `desktop/` 中运行 `python -m unittest test_control test_cli` 和 `python selftest.py` 通过（____ / 292）
- [ ] 上位机：改界面已重新生成 `desktop/preview.html` 并运行 `desktop/ui_check.py`
- [ ] 文档已同步（`firmware/docs/protocol.md` 等）

## 提交前检查

- [ ] 未包含 `__pycache__`、`_edge_tmp*`、`actions-backup-*.txt`、`firmware/MDK-ARM/JibotHAL/`、`FlyMcuConfig.ini` 等临时/本机文件
- [ ] 未包含密钥、个人路径、串口号等敏感信息
- [ ] 改动范围尽量聚焦，没有无关格式化
- [ ] 我同意按仓库根目录 `LICENSE` 中的 MIT + NO CLAUDE（MITNC-1.0）许可发布我的贡献，并确认有权发布所提交的内容
