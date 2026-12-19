# Multisim Skill

> 面向 AI 编程助手的通用 **Agent Skill**：用自然语言在本机生成**排版整洁、可编辑的 NI Multisim 14.3 原生原理图（`.ms14`）**，自动通过 COM 回读接线、运行瞬态仿真，并用实测波形与截图核对设计指标。

[![Platform](https://img.shields.io/badge/Platform-Windows%20x64-0078D6?logo=windows)](skills/multisim/references/install.md)
[![Multisim](https://img.shields.io/badge/NI%20Multisim-14.3-009B77)](skills/multisim/references/install.md)
[![Agent Skills](https://img.shields.io/badge/Agent%20Skills-Universal-6E56CF)](#1-安装-skill)
[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)
[![Release](https://img.shields.io/github/v/release/n0nazur4/multisim-skill)](https://github.com/n0nazur4/multisim-skill/releases/latest)

[效果预览](#效果预览) · [工作原理](#工作原理) · [快速开始](#快速开始) · [支持范围](#支持范围与内置示例) · [常用命令](#常用命令) · [详细文档](#文档索引)

---

## 为什么做这个 Skill？

让 AI 直接生成仿真原理图，常见痛点是：**只给文本网表无法直接打开**，或者硬生成的图纸**长线乱绕、标签压字、电源悬空、甚至用 SPICE 行为块替代真实元件**，看着像回事、一仿真就报错。

**Multisim Skill** 把“画图—检查—仿真—验收”做成了确定性的工程闭环：

- **原生可编辑 `.ms14`**：直接读写 Multisim 14.3 原生文档，用本机授权的真实器件模型建图，打开就能继续编辑。
- **硬性排版与电气预检**：离线拦截悬空节点、错误供电、无接点交叉、重线压字、虚设占位电阻和独立 SPICE 行为块；支持多级运放就近 `VDD`/`VSS` 供电与同页连接器。
- **本机 COM 回读与波形核验**：调用本机 Multisim 打开副本、导出真实连接表与原生截图，运行瞬态仿真并自动校验增益、幅值、频率、相位等指标。
- **跨 Agent 通用**：遵循开放的 [Agent Skills](https://agentskills.io/) 规范，兼容 **Claude Code、Antigravity、Codex、Cursor、OpenCode** 等主流 AI 编程助手。

---

## 效果预览

只需要向你的 AI 助手提出自然语言需求：

> 请帮我画一个两级 741 运放放大器，总增益 10。输入 1 kHz、100 mV 峰值正弦波，±12 V 供电，接 10 kΩ 负载。在 Multisim 中跑瞬态仿真，把输入、级间和输出波形放在一起，核对增益与相位。

### 1. 生成的原生原理图（Multisim 14.3 实机截图）

![两级 741 放大器原生原理图：各级就近放置 VDD/VSS，信号自左向右，反馈回路保持实线](docs/two-stage-native.png)

### 2. 自动导出的三路瞬态仿真波形

![输入、级间、输出三路瞬态电压波形及稳态区间统计](docs/two-stage-wave.png)

> 示例对应 [two_stage.mai](skills/multisim/assets/examples/two_stage.mai)：两级分别反相放大约 2 倍与 5 倍；仿真时长 8 ms、每路 4,000 点、取 2–8 ms 稳态区间统计。实测输入 `0.200 Vpp`、级间 `0.400 Vpp`、输出 `1.99985 Vpp`，总增益 `9.99925`，输出与输入同相。

---

## 工作原理

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/workflow-dark.svg">
  <source media="(prefers-color-scheme: light)" srcset="docs/workflow-light.svg">
  <img alt="Multisim Skill 端到端工作原理流程图" src="docs/workflow-light.svg">
</picture>

- **离线门禁（`check`）**：在启动 Multisim 前拦截拓扑与排版问题，避免反复等待 COM。
- **视觉门禁（`--reviewed`）**：`export` 会重新校验图纸布局与各产出文件的 SHA-256，要求操作者/AI 实际检查本轮 `native.png` 后才允许导出交付包。

---

## 快速开始

> **环境要求**：Windows x64 + 已安装并激活的 **NI Multisim 14.3** + **64 位 Python 3.12**。

### 方式一：直接把仓库发给 AI 自动配好（最推荐）

复制下面这句话发给你的 AI 助手（Claude Code、Antigravity、Codex、Cursor 等）：

```text
帮我安装并配置这个 Multisim Skill：https://github.com/n0nazur4/multisim-skill
```

<details>
<summary>给 AI 助手的自动配置指引（AI 读取本仓库时按此执行）</summary>

1. **安装 Skill 文件**：优先执行 `npx skills add n0nazur4/multisim-skill`；若环境无 Node/npm 或需指定目录，则下载最新 Release ZIP（或 `git clone` 后取 `skills/multisim`），放到当前 Agent 的 skills 目录（确保 `<SKILL_DIR>/SKILL.md` 存在）。
2. **一键初始化环境**：运行：
   ```powershell
   python "<SKILL_DIR>\scripts\multisim.py" init
   ```
   - 若提示缺少 32 位 Python，先告知用户或直接附带 `--install-py32`（通过 `winget` 安装 Python 3.12 x86）；若本机 32 位 Python 在非默认路径，用 `--py32 "<绝对路径>"` 指定。
   - 若 NI `samples` 目录不在默认位置，用 `--samples "<路径>"` 指定。
3. **核验结果**：确认 `init` 输出 `status: "ready"` 且 `doctor.parts.missing` 为空；完成后告诉用户已就绪，并提醒可选的冒烟测试 `python "<SKILL_DIR>\scripts\multisim.py" run inverting`。不要覆盖用户已有的 `.ms14` 文件或手动写入系统环境变量。

</details>

### 方式二：手动两步安装

```powershell
# 1) 安装 Skill
npx skills add n0nazur4/multisim-skill

# 2) 一键装依赖、绑定 32 位 COM 桥、初始化元件缓存并体检
python "<SKILL_DIR>\scripts\multisim.py" init
```

- **无需手动配置环境变量**：`init` 会自动补装 `lxml`、`matplotlib`、`pywin32`，把 32 位 Python 路径持久化到 `%LOCALAPPDATA%\multisim-skill\py32.txt`，并从本机 NI `samples` 建立私有元件缓存。
- **缺少 32 位 Python**：加 `--install-py32` 自动通过 `winget` 安装。更多自定义路径与排错见 [安装指南](skills/multisim/references/install.md)。

<details>
<summary>手动下载 ZIP / 各 AI Agent 目录对照表</summary>

从 [GitHub Releases](https://github.com/n0nazur4/multisim-skill/releases/latest) 下载 ZIP 解压出 `multisim` 目录（或直接复制本仓库的 `skills/multisim`），放到对应目录后重启 Agent：

| AI Agent / 工具 | Skill 目录 |
| --- | --- |
| **Claude Code** | `%USERPROFILE%\.claude\skills\multisim` |
| **Antigravity** | `%USERPROFILE%\.agents\skills\multisim`（或工作区 `.agents\skills\multisim`） |
| **Codex** | `%USERPROFILE%\.codex\skills\multisim` |
| **Cursor / 通用工作区** | `<项目根目录>\.cursor\skills\multisim` 或 `<项目根目录>\.agents\skills\multisim` |

</details>

### 3. 直接开始使用

初始化通过后，直接在你的 AI 助手里用自然语言描述电路、附带电路照片，或指定已有 `.ms14` 旧图让它排查/仿真即可。如果想手动试跑自带示例：

```powershell
python "<SKILL_DIR>\scripts\multisim.py" run two_stage
```

---

## 支持范围与内置示例

已通过 **12 个 `.mai` 示例、39 项波形检查**实机验证：

| 类别 | 内置示例 / 脚本 | 说明与前置条件 |
| --- | --- | --- |
| **直流与无源滤波** | `divider`、`lowpass`、`highpass`、`cascade` | 开箱即用（基于 `setup` 初始化的基础器件） |
| **运放与模拟电路** | `inverting`、`noninverting`、`two_stage`、`active_lowpass`、`rectifier`、`ce` | 支持 `741`、`1N4148`、`2N2222A`、局部 `VDD`/`VSS` 就近供电 |
| **定时与多路分支** | `timer`、`fanout` | 需从本机原生图纸导入 `LMC555CN`（见 [安装指南](skills/multisim/references/install.md#本机元件)） |
| **多单元与数字器件** | [scripts/ic_demo.py](skills/multisim/scripts/ic_demo.py) | 演示 `LM324AJ`/`LM324AD` 四路跟随器与 `74LS74D` 异步置位/复位（后两者需本机导入，未测高速时序） |
| **已有 `.ms14` 旧图** | `audit` / `inspect` / `simulate` / `relayout.py` | 始终在副本上操作，绝不覆盖原图；详见 [旧图处理](skills/multisim/references/existing.md) |

---

## 常用命令

```powershell
python $ms init                                            # 一键装依赖、绑定 32 位 COM 桥、初始化元件缓存并体检
python $ms doctor                                          # 检查双 Python、COM 注册、编解码器与本地元件库
python $ms examples                                        # 列出全部内置 .mai 示例
python $ms check two_stage                                 # 离线语法、电气与几何布局预检
python $ms run two_stage --rails                           # 生成图纸、附加电源探针并运行瞬态仿真
python $ms audit .\original.ms14                           # 离线诊断已有图纸的布局与禁止项
python $ms simulate .\original.ms14 --duration 10m --samples 5000  # 在副本上运行已有图纸的瞬态仿真
python $ms export <运行结果目录> --reviewed -o outputs/demo  # 目检 native.png 后合规导出交付目录
```

---

## 文档索引

| 文档 | 内容 |
| --- | --- |
| [SKILL.md](skills/multisim/SKILL.md) | Agent 完整执行规范与质量红线 |
| [安装与本机元件](skills/multisim/references/install.md) | 双 Python 配置、本机器件缓存初始化、可选器件导入 |
| [电路描述与引脚坐标](skills/multisim/references/design.md) | `.mai` 语法、器件引脚偏移与布局约定 |
| [旧图检查与局部重排](skills/multisim/references/existing.md) | 诊断已有 `.ms14`、`Reflow` 局部重排与前后一致性核对 |
| [运行、诊断与扩展](skills/multisim/references/runtime.md) | 状态码说明、不收敛排查、扩展新原生器件流程 |
| [参考工程与论坛依据](skills/multisim/references/sources.md) | 布局规范与技术资料来源 |
| [第三方组件与合规说明](skills/multisim/references/third-party.md) | 编解码器来源与许可说明 |

---

## 本地测试与打包

```powershell
# 运行离线回归测试（需先执行 setup；未导入可选器件时相关用例会自动跳过）
python -B skills/multisim/scripts/test_preflight.py

# 从当前 Git 提交打包确定性单目录 ZIP 及 SHA-256 校验文件
python tools/package.py dist/multisim-skill.zip
```

---

## 开源协议与免责声明

- 本项目源码基于 [MIT License](LICENSE) 开源；附带的压缩编解码组件遵循各自上游许可（见 [第三方说明](skills/multisim/references/third-party.md) 与 [StormLib-LICENSE.txt](skills/multisim/scripts/codec/StormLib-LICENSE.txt)）。
- 本项目为独立开发工具，与 National Instruments 无隶属关系，**不包含** NI Multisim 软件、许可、原厂示例工程或器件模型。请在合法授权的本机环境中使用，仅在 Windows x64 + NI Multisim 14.3 上验证。
