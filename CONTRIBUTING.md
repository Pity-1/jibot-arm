# 参与贡献

## 报告问题

请先搜索已有 Issue，再使用[问题表单](.github/ISSUE_TEMPLATE/)说明所属模块、版本或 commit、最小复现步骤、预期和实际结果。固件问题请补充板卡、舵机类型、供电、工具链版本和串口日志。上位机问题请补充操作系统、Python、浏览器、`pyserial` 版本和报错信息。

请删除串口号、本机路径、截图中的个人信息及设备备份。涉及误动作、停止失效等安全问题时，请按[安全策略](SECURITY.md)私密报告。

## 固件

- 开发环境和上电注意事项见[固件说明](firmware/README.md)。使用 Keil MDK 和 Arm Compiler 5 全量编译 `firmware/MDK-ARM/JibotHAL.uvprojx`，记录错误和警告数。在仓库根目录运行 `python firmware/tests/run_tests.py`。
- 应用层代码放在 `firmware/App/Inc` 和 `firmware/App/Src`，沿用 `app_*.c` 和 `app_*.h` 命名。将新增源文件加入 Keil 的 `Application/User/App` 分组。中断里避免耗时操作，主循环任务保持非阻塞。
- 在 `Core/` 里只改 `USER CODE` 区。修改外设初始化时检查 `JibotHAL.ioc`，保留 `Drivers/` 的上游源码及许可。重新生成后请核对工程分组、引用路径和实际需要的驱动。
- 行为变更请在条件允许时按[安全须知](firmware/README.md#安全须知)上板验证。未验证的内容请明确列出。请勿在负载下或无人值守时测试自动夹取。

## 上位机

- 按[上位机说明](desktop/README.md)安装依赖，保持两个模块同级。按[离线回归](README.md#离线回归)运行验证，改动网页时请重新生成 `desktop/preview.html` 并运行界面检查。
- 本地 HTTP 服务和页面都在 `desktop/jibot_controller.py` 中。前端无需构建。读写 INI 时保持原有行序、`[group]` 中的大写 `GROUP=` 以及未知段和字段，确保 Zide 可以继续读取。
- 下装只发送前 6 轴，每帧 97 字节，固件每组占 256 字节。改动指令或回复时请核对上下位机兼容性、回复串口和测试断言，同步更新[协议](firmware/docs/protocol.md)、[架构说明](firmware/docs/architecture.md)及[上位机说明](desktop/README.md)。

## 提交 Pull Request

请说明改动原因、关联 Issue、验证命令及结果、实机验证范围与风险。一次提交聚焦一个问题，避免无关格式化。请勿提交编译产物、个人调试配置、截图报告或设备备份。提交 PR 表示同意以本仓库的 [MIT + NO CLAUDE（MITNC-1.0）](LICENSE) 发布贡献，并确认有权发布所提交的内容。
