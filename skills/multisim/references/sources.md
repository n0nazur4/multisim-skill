# 实际绘图时如何参考示例

## 连接与分区

- [NI 的连接器示例](https://forums.ni.com/t5/Example-Code/Using-the-New-Multisim-11-Connectors/ta-p/4183371) 和 [NI 的网络系统说明](https://knowledge.ni.com/KnowledgeArticleDetails?id=kA03q000000YGurCAG) 展示了如何用同页连接器减少长线。[NI 运放教程](https://knowledge.ni.com/KnowledgeArticleDetails?id=kA03q000000YH7MCAW) 用 +V、−V 同名端点连接电源。[NI 论坛中的原理图分区讨论](https://forums.ni.com/t5/Multisim-and-Ultiboard/Multisim-Schematic-Capture/td-p/3126242) 涉及跨模块连接。当前生成器只支持单页。修改后检查每个同名端点和实际连接。
- 本机 14.3 的 samples 目录中，LowPassFilter.ms14 有 6 个 CVirtualConnector，Non-InvertingOpAmp.ms14 有 7 个。参考其原生端口、连接类型和同名网络机制实现了 `.port`。先画主链和反馈环，再为远距离的时钟、控制和分支选择同页连接器。检查同名组的所有去向。
- Getting Started Final.ms14 在多个位置放置了 VCC。用 `.rail` 重复同一个已定义的供电符号，避免长电源母线。每个负载的实际网名都要从连接表回读。

## 运放与电源

- [TI µA741 数据手册](https://www.ti.com/lit/ds/symlink/ua741.pdf) 第 4 节将 7 脚和 4 脚标为 VCC+ 和 VCC−，1 和 5 脚的定义则须按封装核查。Skill 中 741 的电源引脚名是 VS+ 和 VS−。本工作流优先使用 VDD、VSS 作为供电网络与原生符号。双电源示例选 ±12 V，单电源须按具体器件允许范围、偏置和输出摆幅设计。图纸中的通用 741 模型不能作为某个厂牌实物的保证。
- [NI 关于模拟和数字混合仿真的说明](https://www.ni.com/en/support/documentation/supplemental/07/simulation-fundamentals--cosimulation-in-ni-multisim.html) 讨论了供电和引脚接口对仿真的影响。混合电路要先检查数字器件的电源映射，防止 5 V 逻辑误接模拟 ±12 V 电源。参考 [NI 论坛关于 VCC 接法的讨论](https://forums.ni.com/t5/Multisim-and-Ultiboard/Connecting-power-supply-to-VCC/m-p/2456864)，区分供电源与同名连接器。
- 离线对照 [09priyamgupta 的公开运放实验](https://github.com/09priyamgupta/data-acquisition-opamp-lab-designs-ni-multisim) 中的反相、同相、低通和带通四份 ms14。实验 7 用 RC 接同相端及电阻反馈。内置 active_lowpass 重新选用 10 kΩ、10 nF、通带增益 2、200 mV 峰值输入，加 10 kΩ 负载，在约 1591.55 Hz 验证 RC 衰减和闭环增益。该示例只覆盖一个频点。如需幅频曲线应另测多个频点。外部工程仅作结构参考，不在 Skill 内分发。

## 仿真问题

- [NI 对 Time Step Too Small 的说明](https://knowledge.ni.com/KnowledgeArticleDetails?id=kA00Z0000019SEISA2&l=en-US) 和 [仿真报错排查](https://knowledge.ni.com/KnowledgeArticleDetails?id=kA00Z0000019RqVSAU&l=en-US) 都值得在改求解参数前阅读。先检查连接、悬空、参考地和元件参数，记录任何求解设置变更及复测结果。
- [NI 关于仿真运行后失真的说明](https://knowledge.ni.com/KnowledgeArticleDetails?id=kA00Z000001DbgTSAS&l=en-US) 提到收敛异常可能无弹窗。要读取实际波形，按预期量程、稳态、增益、极性和周期判断。仅凭成功打开、探针就绪或无错误提示无法确认正确。

## 本项目的取舍

单条连线最多三次转弯、直线段不超过对应图框边长的 64% 或 54 格、平均每条线最多 1.2 个拐点等均为本项目的保守排版规则。它们不代表 NI 规范。对老图的文字宽度和交点判断可能误报或漏报。发现误差要核对原生截图和网络，必要时在工作副本修正检测方法。
