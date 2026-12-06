"""mock29.py — 2.9 通用简单服务端 + 代理（参考 2.4 mock24.py 缩小版）。

角色:
  :80    HTTP   —— 全路径 200 + 记录请求（JSON 优先）
  :443   HTTPS  —— 自签证书 + 记录请求
  :8899  HTTP 代理 —— CONNECT 做 TLS 中间人，记录真实域名/明文请求，全 200
  :21019 GAME   —— 只记录前 256B 帧头，暂不回包（登录握手留到下一步）

所有请求写入 mock29.log；未知路径一律 200 `{"retcode":0}`，先看客户端到底问什么。
用法: python mock29.py [--no-game]
"""
import argparse
import json
import os
import socket
import ssl
import struct
import zlib
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

HERE = Path(__file__).resolve().parent
LOG = HERE / "mock29.log"
CERT = HERE / "cert29b.pem"
KEY = HERE / "key29b.pem"
CFG = HERE / "config29.json"
BODY = b'{"retcode":0,"data":{}}'

_lock = threading.Lock()


VIDEO_DIR = HERE / "video"


def video_file(path):
    """path 形如 /Video/start.mp4 或 /video/Video/start.mp4 -> 本地 video/ 下同名文件"""
    i = path.find("/Video/")
    if i < 0:
        return None
    rel = path[i + 1:]
    f = VIDEO_DIR / rel
    return f if f.is_file() else None


def special_response(path):
    try:
        cfg = json.loads(CFG.read_text(encoding="utf-8")) if CFG.exists() else {}
    except Exception:
        cfg = {}
    if "/asset_bundle/" in path:
        rel = path.split("/asset_bundle/", 1)[1].split("?", 1)[0]
        f = HERE / "ab" / rel
        if f.is_file():
            log("AB hit %s -> %d bytes" % (rel, f.stat().st_size))
            return f.read_bytes()
        log("AB miss %s" % rel)
    vf = video_file(path)
    if vf is not None:
        log("VIDEO hit %s -> %d bytes" % (path[:60], vf.stat().st_size))
        return vf.read_bytes()
    if "query_dispatch" in path:
        return json.dumps(cfg.get("dispatch", {})).encode()
    if "res_version" in path:
        p = HERE / "res_version"
        if p.exists():
            return p.read_bytes()
    if "query_gateway" in path:
        gw = json.loads(json.dumps(cfg.get("gateway", {}))
                        .replace("{host}", "global1.houkai3rd.com")
                        .replace("{game_port}", "21019").replace("{http_port}", "80"))
        return json.dumps(gw).encode()
    return BODY


def log(msg):
    line = "[%s] %s" % (time.strftime("%H:%M:%S"), msg)
    with _lock:
        print(line, flush=True)
        with LOG.open("a", encoding="utf-8", errors="replace") as f:
            f.write(line + "\n")


class H(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, fmt, *a):
        pass

    def _reply(self):
        return special_response(self.path)

    def _do(self):
        n = int(self.headers.get("Content-Length") or 0)
        body = self.rfile.read(n) if n else b""
        log("%s %s %s host=%s len=%d body=%s" %
            (self.command, self.path, self.request_version,
             self.headers.get("Host", "-"), n, body[:160].decode("utf-8", "replace").replace("\n", " ")))
        try:
            reply = self._reply()
            self.send_response(200)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(reply)))
            self.send_header("Connection", "close")
            self.end_headers()
            self.wfile.write(reply)
            self.wfile.flush()
            log("HTTP sent ok %s %d bytes" % (self.path[:60], len(reply)))
        except Exception as e:
            log("HTTP send fail %s %r (body %d)" % (self.path[:60], e, len(reply)))

    do_GET = do_POST = do_HEAD = do_PUT = do_DELETE = _do


def serve_http(port, tls=False):
    srv = ThreadingHTTPServer(("0.0.0.0", port), H)
    if tls:
        ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        ctx.load_cert_chain(str(CERT), str(KEY))
        srv.socket = ctx.wrap_socket(srv.socket, server_side=True)
    log("HTTP%s listening :%d" % ("S" if tls else "", port))
    srv.serve_forever()


def proxy_conn(c, addr):
    """HTTP 代理: CONNECT 后 MITM，记录明文。"""
    try:
        c.settimeout(15)
        buf = b""
        while b"\r\n\r\n" not in buf:
            x = c.recv(4096)
            if not x:
                return
            buf += x
        head = buf.split(b"\r\n\r\n")[0].decode("latin1")
        lines = head.split("\r\n")
        first = lines[0]
        log("PROXY %s <- %s" % (first, addr[0]))
        if first.startswith("CONNECT "):
            host = first.split()[1]
            c.sendall(b"HTTP/1.1 200 Connection Established\r\n\r\n")
            ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
            ctx.load_cert_chain(str(CERT), str(KEY))
            sc = ctx.wrap_socket(c, server_side=True)
            req = b""
            try:
                sc.settimeout(10)
                while b"\r\n\r\n" not in req:
                    x = sc.recv(4096)
                    if not x:
                        return
                    req += x
                txt = req.decode("latin1")
                log("MITM %s :: %s" % (host, txt.split("\r\n")[0]))
                mpath = txt.split("\r\n")[0].split()[1] if len(txt.split("\r\n")[0].split()) > 1 else "/"
                reply = special_response(mpath)
                body = (b"HTTP/1.1 200 OK\r\nContent-Type: application/json\r\n"
                        b"Content-Length: %d\r\nConnection: close\r\n\r\n%s" % (len(reply), reply))
                try:
                    sc.sendall(body)
                    log("MITM sent ok %s %d bytes" % (host, len(body)))
                    # 判别 (c)：发完之后对端是否立刻关闭
                    try:
                        sc.settimeout(2.0)
                        tail = sc.recv(1)
                        log("MITM peer %s %s" % (host, "closed" if tail == b"" else "kept-open"))
                    except Exception as te:
                        log("MITM peer %s %s" % (host, type(te).__name__))
                except Exception as se:
                    log("MITM send fail %s %r (body %d)" % (host, se, len(body)))
                    raise
            except Exception as e:
                log("MITM err %s: %s" % (host, type(e).__name__))
            finally:
                sc.close()
        else:
            path = first.split()[1] if len(first.split()) > 1 else "/"
            reply = special_response(path)
            log("PROXY reply %s -> %d bytes" % (path[:70], len(reply)))
            c.sendall((b"HTTP/1.1 200 OK\r\nContent-Type: application/json\r\n"
                       b"Content-Length: %d\r\nConnection: close\r\n\r\n%s" % (len(reply), reply)))
    except Exception as e:
        log("proxy err %s" % e)
    finally:
        try:
            c.close()
        except Exception:
            pass


def serve_proxy(port):
    s = socket.socket()
    s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    s.bind(("0.0.0.0", port))
    s.listen(8)
    log("PROXY listening :%d" % port)
    while True:
        c, a = s.accept()
        threading.Thread(target=proxy_conn, args=(c, a), daemon=True).start()


HEAD_MAGIC = 0x01234567
TAIL_MAGIC = 0x89ABCDEF
HEADER = struct.Struct("!IHHIIIIIHIHI")
HEADER_SIZE = 40
CRC32_SEED = 0xF0E1D2C3

# cmd 编号来自 tools/cmdid29.py 从 dump.cs 抽出（server29/cmdid29.json）
_GAME = {}
try:
    _GAME = json.loads((HERE / "cmdid29.json").read_text(encoding="utf-8"))
except Exception:
    pass

# 账号 JSON 层（参考 1.9 account fixture）：目前只接管 11/25 两个已验证消息，
# 其余仍是下面的常量。模块缺失时退回纯常量模式，不影响启动。
try:
    import acct29
except Exception as _e:  # pragma: no cover
    acct29 = None
    print("acct29 unavailable: %r" % (_e,), flush=True)

GAME_REQ2RSP = {int(k): v for k, v in _GAME.get("req_to_rsp", {}).items()}
GAME_NOTIFY = {int(x) for x in _GAME.get("notify", [])}
GAME_RSP_NAME = {int(k): v for k, v in _GAME.get("by_id", {}).items()}

# 空 body 会被反序列化成 null ⇒ OnXxxRsp NRE。DEFAULT_MSG = field999 varint0，
# protobuf-net 跳过未知字段并给出默认实例（2.4 RULING-56）。
DEFAULT_MSG = bytes.fromhex("B83E00")

# 不回包的 rsp：这些 handler 在没有真实数据时会越界/NRE（回包本身只会把客户端往错路径上推）
#   1054 GetOpenworldMapRsp: NewOpenWorldModule.CheckInfoInit 0x215B58E 对 dict[1054] 的 List<uint>
#        直接 get_Item(0)，空列表即 ArgumentOutOfRangeException（2.9 没有 openworld 地图表可填）
NO_REPLY_RSP = {1054}

# 仅覆盖登录最早的两条；其余走 DEFAULT_MSG
GAME_OVERRIDES = {
    5: bytes.fromhex("0800" "10914E" "1A12" + b"mock29-local-token".hex()
                     + "2001" "2A05" + b"10001".hex() + "3000"
                     + "7A00" "800100" "880100" "900100" "980100"),
    7: bytes.fromhex("0800" "1200" "2001" "2800" "32026F73"),
    # GetAvatarDataRsp: retcode=0, avatar_list=[Avatar{id=101,star=1,level=1}], is_all=1
    25: bytes.fromhex("0800" "1206" "0865" "1001" "1801" "1801"),
    # GetPlayerCardRsp: retcode=0, avatar_id_list=[101,0,0], medal_id_list=[0,0,0]
    # 依据 OnGetPlayerCardRsp 的 do{ get_Item(n); }while(n<3)：两个列表各需 >=3 项
    581: bytes.fromhex("0800" "1A03" "650000" "2203" "000000" "3200"),  # +msg_data(field6)=empty
    # ---- InitRequest 有效性判据：is_all / is_whole_data 门 ----
    # 各模块 IsPacketValidForInitRequestData 的判据（IDA 实测）：
    #   MissionModule(113)  -> is_all            PlayerModule(11)   -> is_all
    #   StorageModule(27)   -> is_all            AvatarModule(25)   -> is_all(已带)
    #   LevelModule(126)    -> is_whole_data     MPModule            -> retcode==0 && data_type==0
    # 缺这些字段时，BaseModule 的 CD 计时器每 3s 重发该 cmd，永不收敛。
    113: bytes.fromhex("0800" "3801"),          # is_all  = field 7
    11:  bytes.fromhex("0800" "E00101"),        # is_all  = field 28（声明序第 28）
    27:  bytes.fromhex("0800" "2801"),          # is_all  = field 5
    126: bytes.fromhex("0800" "1801"),          # is_whole_data = field 3
    # ---- R90z_36：GetStageDataRsp(cmd 42) 只下发 10101，用于打通 IsStigmataUnlock 开关 ----
    #   08 00            retcode=0
    #   12 03            stage_list 长度 3 → 1 个 Stage
    #     08 F5 4E       Stage.id = 10101（varint 0x4EF5）
    #   28 01            is_all = 1（LevelModule 的 InitRequest 有效性判据，缺则每 3s 重发）
    #   注：首包 _isFirstStageDataRsp=1 跳过 ActData 段；本包只有一个关卡，不触发第四条。
    42: bytes.fromhex("0800" "1203" "08F54E" "2801"),
    # ---- R90z_37：DressEquipmentRsp(cmd 40) 只有 retcode 字段 ----
    #   DEFAULT_MSG(B83E00) 是"未知字段 999"，客户端把它当无效回包，3s 后重发 DressEquipmentReq；
    #   显式给 retcode=SUCC(0) 才能让穿戴落定。
    40: bytes.fromhex("0800"),
    # ---- 回包缺字段导致的在派发线程内 NRE（IDA 实测入口判据）----
    # TowerChallengeModule.OnGetTowerRaidActivityRsp 0x38F0EE0: retcode!=0 -> 直接 return false
    #   （retcode==0 才进 TowerChallengeData.RefreshData，那里 schedule_id 查不到表就 raise NRE）
    1936: bytes.fromhex("0801"),
    # MechModule.OnGetMechDefenceRsp 0x32974F1: retcode!=0 -> return false
    #   （retcode==0 且 mecha_defense 缺席 -> raise NRE）
    1636: bytes.fromhex("0801"),
    # ---- B4：1956 GetEquipmentForgeDataRsp 必须显式 retcode=0 ----
    # EquipForgeSubModule.OnGetEquipmentForgeDataRsp(0x28474FE) 判据：
    #   a2!=0 && get_retcode(a2)!=0 -> UIUtil.ShowNetworkErrorHintDialog(retcode)
    #   （登录时弹 "proto.GetEquipmentForgeDataRsp+RetcodeFAIL"）。
    # DEFAULT_MSG(B83E00 = 未知字段999) 会让 get_retcode 得到非 0 值 → 必弹窗。
    # retcode==0 之后：schedule_id 取默认 0；has_forge_list/forge_list 是 protobuf-net
    # 的非空空 List，AddRange(空) 安全；遍历空列表立即结束 → 静态确认无 NRE。
    1956: bytes.fromhex("0800"),
    # NewOpenWorldModule.OnGetNewOpenworldRsp 0x215B9CC: retcode!=0 -> 整段跳过
    #   （retcode==0 才会 InitAllOWInfoList，把 map_list 灌进 _initAllOWInfoDict[1054]；
    #     空 map_list 会让 CheckInfoInit 0x215B58E 对空 List 做 get_Item(0) -> AOOR）
    1052: bytes.fromhex("0801"),
    # MPModule.OnMpGetTeamRsp 0x1B7BE06:
    #   retcode==0 且 _pendingTeamRsp(+0x38) 置位时，team_data(+0xC) 为 null -> LABEL_59 raise
    #   => retcode=0 + 空 MPMainInfo/team_data 子消息（field 2，tag 0x12 len 0），
    #      与 PlayerCard 的 msg_data 用空子消息同一手法
    347: bytes.fromhex("08001200"),
    # GetMainDataRsp：顶栏 PlayerStatusWidgetContext.SetupView 需要真实玩家字段
    #   声明序号即 tag：retcode(1) nickname(2) hcoin(5) scoin(6) stamina(7)
    #   stamina_recover_left_time(8) stamina_recover_config_time(9) skill_point(10)
    #   skill_point_limit(13) assistant_avatar_id(19) is_all(28) mcoin(29)
    #   level(3)=1 / exp(4)=0 已加回：SetupView 的 v44=PlayerDataItem[0x1C4]=_metaData
    #   （PlayerLevelMetaData），Slider 取 _metaData.exp(+0xC) + teamExp(0x1C)。
    #   _metaData 由 playerleveldata 查表得来；OnLevelChange 侧需要 cabinleveldata。
    #   两张表均已灌（S2：1.9 借用的 2.4 兼容数据，非 2.9 真值）。
    11: bytes.fromhex(
        "0800" "1801" "2000" "12074361707461696E" "28C0843D" "30C0843D"
        "3864" "4000" "48E802" "500A" "680A" "980165" "E00101" "E801AAD828"
    ),
}


def encode_game(cmd, body=b""):
    return (HEADER.pack(HEAD_MAGIC, 1, 0, 0, 0, 0, 0, 0, cmd, len(body), 0,
                        zlib.crc32(body, CRC32_SEED) & 0xFFFFFFFF)
            + body + struct.pack("!I", TAIL_MAGIC))


def pb_varint_fields(body):
    """极简 protobuf 取字段：本处只需要 varint 字段（cmd 39 三个字段都是 varint）。"""
    out, i = {}, 0
    while i < len(body):
        b = body[i]
        i += 1
        field, wire = b >> 3, b & 7
        if wire == 0:
            v, shift = 0, 0
            while i < len(body):
                x = body[i]
                i += 1
                v |= (x & 0x7F) << shift
                shift += 7
                if not x & 0x80:
                    break
            out[field] = v
        elif wire == 2:
            if i >= len(body):
                break
            n = body[i]
            i += 1 + n
        else:
            break
    return out


def handle_dress(c, uid, body):
    """cmd 39 DressEquipmentReq：改槽 -> 回 40 -> 推 avatar/equipment 快照。"""
    f = pb_varint_fields(body)
    avatar_id, slot, unique_id = f.get(1, 0), f.get(2, 0), f.get(3, 0)
    retcode, changed = acct29.dress(uid, avatar_id, slot, unique_id) if acct29 else (1, None)
    payload = acct29.varint(retcode) if acct29 else b"\x01"
    pkt = encode_game(40, b"\x08" + payload)
    c.sendall(pkt)
    log("GAME dress avatar=%s slot=%s uid=%s -> retcode=%s %d bytes"
        % (avatar_id, slot, unique_id, retcode, len(pkt)))
    if retcode == 0 and acct29 is not None:
        for cmd, b in acct29.dress_notifications(uid):
            p = encode_game(cmd, b)
            c.sendall(p)
            log("GAME push %d(%s) %d bytes after dress"
                % (cmd, GAME_RSP_NAME.get(cmd, "?"), len(p)))


def handle_set_dress(c, uid, body):
    """cmd 248 SetDressReq：(1 avatar_id, 2 dress_id) -> 249 retcode（语义照 1.9）。"""
    f = pb_varint_fields(body)
    avatar_id, dress_id = f.get(1, 0), f.get(2, 0)
    rc = acct29.set_dress(uid, avatar_id, dress_id) if acct29 else 1
    payload = acct29.varint(rc) if acct29 else b"\x01"
    pkt = encode_game(249, b"\x08" + payload)
    c.sendall(pkt)
    log("GAME set_dress avatar=%s dress=%s uid=%s -> retcode=%s %d bytes"
        % (avatar_id, dress_id, uid, rc, len(pkt)))


def game_reply_for(cmd, uid=0):
    if cmd in GAME_NOTIFY:
        return None
    rid = GAME_REQ2RSP.get(cmd)
    if rid is None:
        return None
    if rid in NO_REPLY_RSP:
        return None
    if acct29 is not None:
        body = acct29.body_for(rid, uid)
        if body is not None:
            return rid, encode_game(rid, body)
    body = GAME_OVERRIDES.get(rid, DEFAULT_MSG)
    return rid, encode_game(rid, body)


def handle_game(c, peer):
    """累积缓冲解析 NetPacketV1: 40B 头 + body + 4B 尾。"""
    buf = bytearray()
    c.settimeout(180)
    log("GAME connected <- %s" % (peer[0],))
    try:
        while True:
            d = c.recv(65536)
            if not d:
                break
            buf.extend(d)
            while len(buf) >= HEADER_SIZE:
                (magic, ver, cv, ts, uid, ip, sess, gw, cmd, blen,
                 st, sign) = HEADER.unpack_from(buf)
                if magic != HEAD_MAGIC:
                    log("GAME bad magic %08x, drop %d" % (magic, len(buf)))
                    buf.clear()
                    break
                total = HEADER_SIZE + blen + 4
                if len(buf) < total:
                    break
                body = bytes(buf[HEADER_SIZE:HEADER_SIZE + blen])
                tail = struct.unpack_from("!I", buf, HEADER_SIZE + blen)[0]
                log("GAME cmd=%d(%s) len=%d sign=%08x tail=%08x body=%s"
                    % (cmd, GAME_RSP_NAME.get(cmd, "?"), blen, sign, tail,
                       body[:64].hex()))
                del buf[:total]
                if cmd == 39:
                    handle_dress(c, uid, body)
                    continue
                if cmd == 248:
                    handle_set_dress(c, uid, body)
                    continue
                rep = game_reply_for(cmd, uid)
                if rep:
                    rid, pkt = rep
                    c.sendall(pkt)
                    log("GAME reply %d -> %d(%s) %d bytes"
                        % (cmd, rid, GAME_RSP_NAME.get(rid, "?"), len(pkt)))
    except Exception as e:
        log("GAME end %s: %s" % (peer[0], e))
    finally:
        try:
            c.close()
        except Exception:
            pass


def serve_game(port):
    s = socket.socket()
    s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    s.bind(("0.0.0.0", port))
    s.listen(8)
    log("GAME  listening :%d (buffered, log only)" % port)
    while True:
        c, a = s.accept()
        threading.Thread(target=handle_game, args=(c, a), daemon=True).start()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--no-game", action="store_true")
    ap.add_argument("--proxy-port", type=int, default=8899)
    a = ap.parse_args()
    for fn, port, tls in (("http", 80, False), ("https", 443, True), ("proxy", a.proxy_port, False)):
        threading.Thread(target=serve_http if fn != "proxy" else serve_proxy,
                         args=(port, tls) if fn != "proxy" else (port,), daemon=True).start()
    if not a.no_game:
        threading.Thread(target=serve_game, args=(21019,), daemon=True).start()
    log("ready")
    while True:
        time.sleep(3600)


main()