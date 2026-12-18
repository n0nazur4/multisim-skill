# 外部组件与使用范围

本工具独立开发，与 National Instruments 无隶属关系。NI Multisim 及各器件商标归各自权利人。安装包不含 Multisim 软件、许可、原厂示例工程、器件记录或仿真模型。请使用已获授权的本机安装和图纸，遵守所用软件与模型的使用条款。

## 压缩编解码器

`scripts/codec/bridge.c` 通过 C 接口封装下列组件。第三方 C 源码来自 [dclimplode 0.0.1.0](https://pypi.org/project/dclimplode/0.0.1.0/) 源码发行包，保留原始版权和许可说明。

- Mark Adler 的 [blast](https://github.com/madler/zlib/tree/develop/contrib/blast)，版本 1.3。见 [blast.h 原始许可](../scripts/codec/blast.h) 及 [blast.c](../scripts/codec/blast.c)。
- Ladislav Zezula 的 [StormLib pklib](https://github.com/ladislav-zezula/StormLib/tree/master/src/pklib)。适用 [MIT 许可原文](../scripts/codec/StormLib-LICENSE.txt)，包含 implode.c、explode.c 和 pklib.h。

附带的 Windows x64 dcl.dll 由上述源码编译，供本工具读写 .ms14 文件。需要时，在源码副本的 `scripts/codec` 目录中使用 x64 MinGW-w64 GCC 重建。

```powershell
gcc -O2 -s '-Wl,--no-insert-timestamp' -shared -o dcl.dll bridge.c blast.c implode.c explode.c
```

Python、lxml、matplotlib 和 pywin32 均由运行者另行安装。第三方许可只适用于各自组件。
