# Multisim Skill

用自然语言描述电路，让 Codex 在本机画出可编辑的 **NI Multisim 14.3 原理图**，回读接线，运行瞬态仿真，再用实测波形核对设计指标。

[下载安装包](https://github.com/n0nazur4/multisim-skill/releases/latest) · [安装与元件导入](skills/multisim/references/install.md) · [电路示例](skills/multisim/assets/examples) · [故障排查](skills/multisim/references/runtime.md)

> $multisim 用两级 741 做一个总增益 10 的放大器。输入 1 kHz、100 mV 峰值的正弦波，用 ±12 V 供电，接 10 kΩ 负载。把输入、中间级和输出波形放在一起，帮我核对增益和相位。

![两级 741 放大器。各级就近放置 VDD 和 VSS，反馈环路保持实线](docs/two-stage-native.png)

上图来自 [two_stage.mai](skills/multisim/assets/examples/two_stage.mai) 的 Multisim 原生截图，裁去了外框。两级分别反相放大约 2 倍和 5 倍。仿真 8 ms，每路 4,000 点，取 2–8 ms 统计。输入 0.200 Vpp，级间 0.400 Vpp，输出 1.99985 Vpp，测得总增益 9.99925，输出与输入同相。

<details>
<summary>查看三路瞬态波形</summary>

![输入、级间、输出电压随时间变化](docs/two-stage-wave.png)

</details>

## 快速开始

需要 Windows x64、已安装并激活的 Multisim 14.3 及其 samples 目录。主程序使用 64 位 Python 3.12，COM 桥使用 32 位 Python 3.12。请先确认两种解释器都已安装。

1. 从 [Releases](https://github.com/n0nazur4/multisim-skill/releases/latest) 下载 `multisim-skill-v1.0.0.zip`。也可以从源码取出 [skills/multisim](skills/multisim)。
2. 把 `multisim` 文件夹放到 `%USERPROFILE%\.codex\skills\` 下。已有同名目录时先备份。重新启动 Codex。
3. 在 PowerShell 里运行以下命令。这里的 `python` 指向 64 位解释器。若 Python 启动器找不到 32 位版本，按 [安装说明](skills/multisim/references/install.md) 指定实际路径。

```powershell
$ms = Join-Path $HOME '.codex\skills\multisim\scripts\multisim.py'
$env:PYTHONUTF8 = '1'
python -m pip install lxml matplotlib
$env:MULTISIM_PY32 = (py -3.12-32 -c "import sys; print(sys.executable)")
& $env:MULTISIM_PY32 -m pip install pywin32
python $ms doctor
python $ms setup
python $ms run two_stage
```

`setup` 从本机 NI 示例建立私有元件缓存。首次安装后检查 `missing` 是否为空。`run` 输出的 `folder` 里有原生图纸、截图、连接表、波形 CSV、波形图和检查结果。确认能跑通后，在 Codex 中用 `$multisim` 描述下一张电路即可。

## 能画什么

| 类型 | 示例与限制 |
| --- | --- |
| 直流与滤波 | `divider`、`lowpass`、`highpass`、`cascade` |
| 模拟电路 | `inverting`、`noninverting`、`two_stage`、`active_lowpass`、`rectifier`、`ce` |
| 定时与分支 | `timer` 和 `fanout` 需要从本地图纸导入 LMC555CN |
| 多单元和逻辑 | [Python 示例](skills/multisim/scripts/ic_demo.py) 展示 LM324AJ、LM324AD 四路跟随器和 74LS74D 异步置位、复位。后两种型号需另行导入 |
| 已有图纸 | [旧图处理](skills/multisim/references/existing.md) 支持在副本上检查、回读和仿真。自动重排只覆盖部分单页电路 |

控制电路布局时，优先就近放置 VDD、VSS 或 VCC 和地。长距离分支可用原生同页连接器。预检查会拦截悬空节点、错误供电、导线交叉、占位电阻和独立 SPICE 行为块。复杂电路仍需核对模型、接线和原生截图。

## 怎么复核

```powershell
python $ms examples
python $ms check two_stage
python $ms run two_stage --rails
python $ms audit .\original.ms14
python $ms simulate .\original.ms14 --duration 10m --samples 5000
```

- `check` 和 `build` 是离线操作。`inspect` 用 Multisim 打开副本，导出截图和网络。新图额外核对元件、引脚及阻容值。
- `sampled` 表示已取得采样。`verified` 表示通过了本次列出的波形指标。已有图纸仿真需要可枚举的探针。
- 查看 `native.png` 后，才能用 `export --reviewed` 导出。导出时再次检查图纸布局和文件哈希。

参见 [电路描述与引脚](skills/multisim/references/design.md)、[技术资料与论坛示例](skills/multisim/references/sources.md)、[第三方组件](skills/multisim/references/third-party.md)。本项目独立开发，未附带 NI 软件、厂商器件模型或第三方工程。仅在 Windows x64 和 Multisim 14.3 上验证。

## 本地测试和打包

```powershell
python -B skills/multisim/scripts/test_preflight.py
python tools/package.py dist/multisim-skill-v1.0.0.zip
```

测试需要先运行 `setup`。缺少可选器件时相关测试会跳过。打包命令使用当前 Git 提交中的 Skill 文件，生成单目录 ZIP 和 SHA-256 校验文件。
