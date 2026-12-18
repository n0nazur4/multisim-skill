# 运行和诊断

请先按 [安装步骤](install.md) 初始化。使用 Windows x64、64 位 Python 3.12 和 lxml。波形 PNG 还需 matplotlib 和中文字体。脚本自带 x64 的 `scripts/codec/dcl.dll`，仅加载脚本同目录的编解码器。Multisim 14.3 使用单独的 32 位 Python 进程与 pywin32。可用 `MULTISIM_PY32` 环境变量指定该解释器。`doctor` 只检查 COM 注册、Python、编解码器、绘图依赖和本地元件清单。实机验证要另跑 `run`。

命令标准输出是 JSON，进度写入标准错误。默认结果父目录为工作区的 `work/multisim-runs`，`-o` 可更改，每次新建子目录。示例名、UTF-8 .mai 文件都可用于 check、build、inspect、run。现有 .ms14 使用 inspect 或 simulate。`--no-plot` 省略波形图片，`--rails` 为已放置的全局电源添加探针。

| 状态 | 含义 |
|---|---|
| checked | 离线检查连接、布局和测点通过 |
| built | 已写出并验证压缩往返 |
| inspected | Multisim 打开副本并导出连接表及截图。新图额外核对元件清单、逐脚接线和阻容值 |
| sampled | 瞬态返回全部有限采样、时间轴正常，没有指定自动指标 |
| verified | 采样通过，另有 checks 中逐条列出的指标通过。注意识别是否只检查了电源 |
| failed | 检查失败。保留诊断信息，修正后重跑 |

先读错误及 `result.json`，再看 `multisim.log`、`request.json`、`readback.json` 和 `nets.csv`。静态语法或布局错误在启动 Multisim 前返回，不会产生仿真目录。不要将旧运行的成功结果套用到新图。单次桥接超时默认 300 秒，可设置 MULTISIM_TIMEOUT 为 60 至 3600 的整数秒，探针等待时间比它少 45 秒。脚本使用互斥锁，多个仿真串行执行。超时后先检查仿真时长、激励、反馈、浮空、电源、是否有弹窗或外部依赖，保留用户的 Multisim 实例和未保存工作。旧图没有输出时先查探针类型。

## 质量检查和交付

`audit 文件.ms14` 做单页几何检查，禁止项返回退出码 2。新图生成时直接检查。旧图可以在副本上诊断。几何报告中的 `blocked` 优先于仿真状态。每张图都要打开 `native.png` 核对文字、接点、引脚、探针和裁切。对于三极管、二极管和有方向的电容，逐个核对器件方向。不要跳过肉眼检查。

`export <结果目录> --reviewed -o <新目录>` 仅适用于已回读、状态正常、图像已检查的结果。命令重新读取原生图并核对图纸、截图、连接表、波形和源文件的 SHA-256。文件改动后须重跑。仅 inspected 的项目不能声称已做瞬态仿真。`--reviewed` 是操作者实际看过图的声明。不要迭代尝试绕过检查。

遇到仿真不收敛，依次核对模拟地、开路和直流通路、电源极性与理想电源环路、模型及偏置、初始条件，再在副本上调整求解参数。新图断开电容后检查图连通性，半导体按端口相连近似处理，不能代替直流工作点分析。禁止通过塞入虚设电阻或放宽验收范围掩盖失败。对时钟或稳定性任务复跑并比较相同输入、初态、采样区间下的波形。若目标包括长时漂移或异常边沿，要按目标扩充工况。

## 扩展

在工作区副本中扩展。核实原生器件、封装和模型，从用户有权使用的 .ms14 文件提取。`relayout.parse` 可保留属性内的 SPICE 换行。不要使用普通 XML 属性换行折叠后的结果。

- 用 CiComponent 的 CiID 找 CIITSymbolComp、CiPort 和 Model 对应的 CiModel。按符号、组件、各端口、模型的顺序将完整父 Item 放入 parts 根元素，用 scripts/parts.py 保存至本地私有缓存。保留器件库原始参数和模型身份。确认符号局部坐标、引脚名、编号和引脚坐标。
- 同步更新 `design.py` 的 PIN、解析、参数、占位和方向，`native.py` 的锚点、ID 关联及模型处理。不能只改显示文字。以真实回读确认单位、引脚和极性，制作独立最小测试，再复跑已有示例。
- 文件格式适配当前本机版本，跨版本先验证。编解码器由 bridge.c 调用 blast 和 StormLib 的 pklib，取自 dclimplode 0.0.1.0 源码。保留源码中的许可与 StormLib-LICENSE.txt。详见 [第三方说明](third-party.md)。可在 codec 目录用 x64 MinGW GCC 重编译 `gcc -O2 -shared -o dcl.dll bridge.c blast.c implode.c explode.c`。

## 回归检查

运行 python -B scripts/test_preflight.py 复核所有示例及异常输入。离线测试不启动仿真。改变符号、引脚、模型、压缩和仿真桥接后，必须再用本机 Multisim 重新验证。
