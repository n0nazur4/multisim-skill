# 在 Windows x64 上安装

## 环境前提

- **操作系统**：Windows x64
- **仿真软件**：已安装并激活的 **NI Multisim 14.3**（保留随附的 `samples` 目录；只处理可信的本地图纸）
- **双 Python 架构**（先用 `py -0p` 检查本机已安装的解释器）：
  - **64 位 Python 3.12**：运行主程序与 `dcl.dll` 编解码器，需安装 `lxml` 和 `matplotlib`
  - **32 位 Python 3.12**：专用于通过 `pywin32` 调用 Multisim 14.3 的 32 位 COM 接口

## 1. 安装 Skill 到你的 AI Agent

本 Skill 遵循开放的 **Agent Skills** 目录规范（`multisim/SKILL.md`），兼容 Claude Code、Antigravity、Codex、Cursor、OpenCode 等主流工具：

- **方式 A（推荐，CLI 一键安装）**：
  ```powershell
  npx skills add n0nazur4/multisim-skill
  ```
- **方式 B（手动安装）**：从 GitHub Releases 下载 ZIP 包解压出 `multisim` 文件夹（或直接复制仓库中的 `skills/multisim`），放到对应 Agent 的 skills 目录中，确保 `multisim/SKILL.md` 恰好位于下一层（已有同名目录请先备份），然后重启或刷新 Agent：

| AI Agent / 工具 | 常见 Skill 目录 |
| --- | --- |
| Claude Code | `%USERPROFILE%\.claude\skills\multisim` |
| Antigravity | `%USERPROFILE%\.gemini\antigravity\skills\multisim` 或工作区 `.agents\skills\multisim` |
| Codex | `%USERPROFILE%\.codex\skills\multisim` |
| Cursor / 通用工作区 | `<项目根目录>\.cursor\skills\multisim` 或 `<项目根目录>\.agents\skills\multisim` |

## 2. 配置依赖并初始化

在 PowerShell 中把 `<SKILL_DIR>` 替换为上面实际的 `multisim` 目录路径（示例假定 `python` 指向 64 位 3.12，`py -3.12-32` 可找到 32 位解释器）：

```powershell
$skill = '<SKILL_DIR>'
$ms = Join-Path $skill 'scripts\multisim.py'
$env:PYTHONUTF8 = '1'

# 1) 核对 64 位 Python 并安装主依赖
python -c "import struct,sys; print(sys.executable, struct.calcsize('P')*8)"
python -m pip install lxml matplotlib

# 2) 在 Skill 目录内创建 32 位虚拟环境并安装 pywin32（推荐：桌面端 Agent 无需额外配环境变量）
py -3.12-32 -m venv (Join-Path $skill '.venv32')
& (Join-Path $skill '.venv32\Scripts\python.exe') -m pip install pywin32

# 3) 环境自检、初始化本机元件缓存并运行示例验证
python $ms doctor
python $ms setup
python $ms run inverting
```

**32 位 Python 发现优先级**：脚本依次检查 `MULTISIM_PY32` 环境变量 → `<SKILL_DIR>\.venv32\Scripts\python.exe` → 默认 `Python312-32` 路径 → `py -0p` 注册列表。
如果 `py -3.12-32` 找不到 32 位解释器，可直接用实际 32 位 `python.exe` 绝对路径创建 `.venv32`，或在系统的用户环境变量中设置 `MULTISIM_PY32` 后重启 Agent。位数不匹配会导致 DLL 或 COM 加载失败。

## 本机元件

首次 `setup` 调用 COM 新建临时空白工程，解析 NI 14.3 示例并将所需器件记录放到 `%LOCALAPPDATA%\multisim-skill\14.3\parts-v1`。可用 `MULTISIM_PARTS` 指向单独的私有目录。重复运行保留已有基础记录。需要重新初始化时选择新的缓存目录。库记录只在本机使用，不要提交到 Git。

- 默认从公共文档的 `National Instruments\Circuit Design Suite 14.3\samples` 读取，目录迁移时用 `python $ms setup --samples "自定义 samples 路径"`。如需自行提供空白单页，附加 `--empty "empty.ms14"`。
- `doctor` 的 `parts.missing` 是缺失的基础记录，首次安装前列出它们属正常现象。初始化后该列表应为空。`optional` 是尚未导入的可选项。基础示例依赖 NI 示例内容，不同发行版可能有差异。
- 如果要用 `timer` 和 `fanout`，在 Multisim 里放一个标准 **LMC555CN** 并保存为本地 .ms14。可在同一文件放置 **LM324AD** 的 A 单元和完整 14 脚的 **74LS74D**。使用原生库元件、标准符号和默认引脚，文件中无需包含完整电路。仅导入自己有权使用的模型。

```powershell
python $ms setup --source ".\器件.ms14"
python $ms doctor
python -B "$skill\scripts\test_preflight.py"
python $ms run timer
```

`T` 对应 LMC555CN。`LM324AJ` 通常来自 NI 的 Non-InvertingOpAmp 示例。缺少时也可用 `--source` 指定含该型号 A 单元的图纸。可选器件未提供时，离线回归会标记相关用例跳过。导入自定义元件后应再做原生回读，检查器件数据、引脚、显示和波形。

## 多单元与数字器件

`scripts/ic_demo.py` 是独立 Python 示例。它调用 `Drawing.part`，不会扩展 .mai 语法。先读示例里的引脚映射，再按实际电路放置、接线和加探针。运行命令时选用新的输出文件名。

```powershell
python -B "$skill\scripts\ic_demo.py" LM324AJ work/followers.ms14
python $ms simulate work/followers.ms14 --duration 2m --samples 600
python -B "$skill\scripts\ic_demo.py" 74LS74D work/latch.ms14
python $ms simulate work/latch.ms14 --duration 2m --samples 600
```

四个跟随器共用 U1 的 4 脚 +5 V 和 11 脚地。按 A 至 D 顺序，输入分别为 0.5、1、1.5、2 V。每路负载 10 kΩ，输出应接近输入。可用 LM324AD 替换示例命令中的 LM324AJ，以对应的实际模型重测。数字示例保留 TTL 接收、驱动模型，用异步置位和复位检查两路 Q 一高一低，反相输出开路。时钟、建立保持时间和传播延时要另外测试。此处 `simulate` 只采样，核对 `nets.csv`、`native.png` 和各探针数值后再下结论。
