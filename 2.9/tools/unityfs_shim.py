"""unityfs_shim.py — 借用 2.4 的只读 UnityFS 解析器（D:\\BH3\\2.4\\BH2024\\tools\\unityfs.py）。

只加路径、只读，不改 2.4。
"""
import sys

T24 = r"D:\BH3\2.4\BH2024\tools"
if T24 not in sys.path:
    sys.path.insert(0, T24)

from unityfs import parse as uf_parse  # noqa: E402
from unityfs import read_body as uf_read_body  # noqa: E402


def read_body(data):
    return uf_read_body(data, uf_parse(data))