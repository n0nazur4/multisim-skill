# 旧图检查和局部重排

在当前任务工作区使用新的结果文件夹。脚本会把输入复制到临时目录。保留原件，不在用户打开的原件上启动仿真。依赖外部文件、层次模块或库的电路需先核实依赖。

```powershell
$ms = Join-Path $HOME '.codex\skills\multisim\scripts\multisim.py'
python $ms audit "旧图.ms14"
python $ms inspect "旧图.ms14" -o work/before
python $ms simulate "旧图.ms14" --duration 2 --samples 4000 -o work/before
```

`audit` 离线读取图纸。若发现独立 SPICE 行为块或虚设电阻，即使其它检查良好，也只作诊断。先找实际电路资料与器件图，再按真实逻辑重画。不要直接删除承担电气功能的模块。确认需要诊断且图纸来源可信后才执行后续回读。先读 `native.png`、`nets.csv` 和 `readback.json`。`inspect` 只做原生回读，不启动瞬态。`simulate` 需要图中已有可枚举的电压探针。时长按任务选，示例中的 2 秒仅用于短时对照。原图中的行为源、SPICE 块、型号与实际仿真模型可能不一致，须披露。COM 显示名可能和内部位号不同。

## 重排已有原生符号

若有对应 `.mai`，优先编辑描述后再生成。若只有旧图，`scripts/relayout.py` 提供单页 R/C/D 和一个地符号的 Python 重排接口。含独立 SPICE 块的工程会在导出前被拦截。适合逐图定制坐标，不支持任意旧图自动美化。不要把旧图模型替换成新图库的同名器件。用 `PYTHONPATH` 指向 Skill 的 scripts 目录，在工作区写临时 Python 脚本。先查看 `Reflow(src,w,h).syms`、`.ports`、`.probe_syms`。`.syms` 使用原生 LocalName，`.ports` 按 PortID 查询网络。连接表和探针以原图为准。

例如单个接地电阻与并联接地电容的布局可按下列接口编写，实际文件的其他器件要一同放好。

```python
from relayout import Reflow
d = Reflow("source.ms14", 110, 80)
d.place("0", 50, 62)
d.place("R1", 36, 30, "v")
d.place("C1", 64, 30, "v")
d.wire_path("out", (36,30), (36,20), (64,20), (64,30))
d.wire_path("0", (36,35), (36,49), (64,49), (64,35))
d.wire_path("0", (50,49), (50,62))
# 根据源图逐一补齐器件及网络。仅有原探针时可指定位置。
# d.hints["out"] = (54,20)
print(d.finish("rearranged.ms14"))
```

`place` 锚点和方向同 .mai，额外参数 label 是绝对标签坐标，width 为预留格数。`finish` 拒绝覆盖已有文件，检查原生电气记录有无变化。导出后重新运行 `simulate` 或 `inspect`，对比以下项目。

- 按行比较前后 `nets.csv` 的网络、位号与端子。顺序不同则排序保留重复项。比较元件、探针与编号映射，复查原生截图。
- 仿真时长、采样点数和初始条件相同，逐列比较时间轴与电压，记录最大误差。独立检查所有用户要求的工作状态。仅验证短时一致性就写清测试时间。
- 遇到重复位号、多页、仪器、布局对象不支持或模型变化时，不交付未经核实的重排。可基于可用的器件记录单独重画，保持用户要求的精度和型号，明确未能还原的部分。

只有确认截图清晰、模型符合要求且回读一致后，才用 `python $ms export <结果目录> --reviewed -o outputs/<新目录>` 导出。若诊断与重画的模型不同，说明变化并独立验证，不声称等效。
