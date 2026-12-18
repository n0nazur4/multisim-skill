import ctypes as ct
import struct
from pathlib import Path
from threading import Lock

MAGIC = b"MSMCompressedElectronicsWorkbenchXML"
if not hasattr(ct, "WinDLL") or ct.sizeof(ct.c_void_p) != 8:
    raise RuntimeError(
        "请使用 Windows x64 的 64 位 Python 运行主脚本，仅 COM 桥需要 32 位 Python"
    )
codec = ct.CDLL(str(Path(__file__).resolve().parent / "codec" / "dcl.dll")).convert
codec.argtypes = [ct.c_int, ct.c_char_p, ct.c_uint, ct.c_void_p, ct.c_uint]
lock = Lock()


def block(b, size=None):
    out = ct.create_string_buffer(size or len(b) * 2 + 1024)
    with lock:
        count = codec(int(size is None), b, len(b), out, len(out))
    if count < 1 or (size and count != size):
        raise ValueError(f"Multisim 压缩块错误 {count}/{size}")
    return out.raw[:count]


def unpack(b):
    if not b.startswith(MAGIC):
        raise ValueError("需要压缩格式的 Multisim 14 文件")
    (size,) = struct.unpack_from("<Q", b, 36)
    if not 0 < size <= 64 * 1024 * 1024:
        raise ValueError("无效的图纸大小")
    p = 44
    data = bytearray()
    while p < len(b):
        n, c = struct.unpack_from("<II", b, p)
        p += 8
        if n > size - len(data) or c > len(b) - p or not n or not c:
            raise ValueError("文件不完整")
        data.extend(block(b[p : p + c], n))
        p += c
    if len(data) != size:
        raise ValueError("原理图解压长度异常")
    return bytes(data)


def pack(data):
    out = bytearray(MAGIC + struct.pack("<Q", len(data)))
    for p in range(0, len(data), 900000):
        b = data[p : p + 900000]
        c = block(b)
        out.extend(struct.pack("<II", len(b), len(c)) + c)
    return bytes(out)
