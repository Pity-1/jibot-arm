# 第三方组件说明

本仓库的源码、文档和配置数据（除下列依赖外）由项目作者编写，采用根目录的 [MIT + NO CLAUDE（MITNC-1.0）](../LICENSE)。

## 运行时依赖

| 组件 | 要求 | 许可证 | 说明 |
|---|---|---|---|
| [pyserial](https://github.com/pyserial/pyserial) | `pyserial>=3.5`（见 `requirements.txt`） | BSD-3-Clause | 串口通信库，通过 pip 安装，不随本仓库分发 |

前端页面写在 `jibot_controller.py` 内，只使用浏览器原生 API，不依赖外部 CDN 或 JavaScript 库。

## 可选测试工具

- `selftest.py` 可选调用 Node.js 做前端 JS 与 Python 的数值对比；没有 Node 时会跳过相关项。
- `ui_check.py` 可选调用本机安装的 Microsoft Edge 或 Google Chrome 做界面自查。

这些工具不随仓库分发，其许可证归各自权利人。

## 名称说明

`Zide`、`Jibot` 等名称属于各自权利人；本仓库与这些权利人没有隶属或背书关系，也不包含其软件。
