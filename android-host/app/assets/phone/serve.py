"""双栈监听启动器。

Android 内核默认 net.ipv6.bindv6only=1：uvicorn 只绑 :: 时，127.0.0.1 和
局域网 IPv4 都连不进来（App 就绪检测、本机 WebView、电脑访问全部失败）。
这里同时绑定 0.0.0.0 与 [::] 两个套接字交给 uvicorn，手机本地界面、
局域网 IPv4 与公网 IPv6 均可访问。
"""
import asyncio
import os
import socket
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import uvicorn

# 手机本地版：App 内（本机回环）访问面板免密；局域网 / 公网访问仍需密码。
os.environ.setdefault("SPARKFIRE_LOCAL_TRUST", "1")

from server.api import app

PORT = 8899


def make_socket(family, addr, v6only=None):
    s = socket.socket(family, socket.SOCK_STREAM)
    s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    if family == socket.AF_INET6 and v6only is not None:
        s.setsockopt(socket.IPPROTO_IPV6, socket.IPV6_V6ONLY, v6only)
    s.bind(addr)
    s.setblocking(False)
    return s


def main():
    socks = []
    try:
        socks.append(make_socket(socket.AF_INET, ("0.0.0.0", PORT)))
    except OSError as e:
        print("[serve] IPv4 bind 失败:", e, flush=True)
    try:
        socks.append(make_socket(socket.AF_INET6, ("::", PORT), v6only=1))
    except OSError as e:
        print("[serve] IPv6 bind 失败:", e, flush=True)
    if not socks:
        print("[serve] 没有任何可监听的套接字，退出", flush=True)
        sys.exit(1)
    print("[serve] 已监听 %d 个套接字（IPv4 + IPv6，端口 %d）" % (len(socks), PORT), flush=True)
    server = uvicorn.Server(uvicorn.Config(app, host="0.0.0.0", port=PORT, log_level="info"))
    try:
        server.run(sockets=socks)
    except TypeError:
        asyncio.run(server.serve(sockets=socks))


if __name__ == "__main__":
    main()
