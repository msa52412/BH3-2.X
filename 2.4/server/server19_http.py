"""Local dispatch/SDK HTTP endpoints for the 2.4 client.

Ported from the 1.9 server. 2.4's query_gateway still speaks the legacy schema
(asset_boundle_url with the original spelling, gateway{ip,port}, ext{...});
the field list below comes from the 2.4 client's own global-metadata.dat
string table, not from guessing.
"""
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlsplit, parse_qs
import json
import time
from pathlib import Path


def dispatch(host="127.0.0.1", http_port=21018, game_port=21019, *, local_recharge=False):
    base = f"http://{host}:{http_port}"
    # 调参用：存在 dispatch_override.json 就直接吐它的内容（改完不用重启）
    override = Path(__file__).with_name("dispatch_override.json")
    if override.exists():
        try:
            data = json.loads(override.read_text(encoding="utf-8"))
            raw = json.dumps(data)
            return json.loads(raw.replace("{host}", host)
                                 .replace("{http_port}", str(http_port))
                                 .replace("{game_port}", str(game_port)))
        except Exception:
            pass
    return {
        "retcode": 0,
        "gateway": {"ip": host, "port": game_port},
        "gameserver": {"ip": host, "port": game_port},
        "account_url": base + "/account",
        "account_url_backup": base + "/account",
        "asset_boundle_url": base + "/assets/",
        "is_data_ready": True,
        "server_cur_time": int(time.time()),
        "server_cur_timezone": 8,
        "ext": {
            "is_xxxx": 0,
            "forbid_new_user": False,
            "forbid_recharge": not local_recharge,
            "recharge_max_limit": 0,
            "data_use_asset_boundle": False,
            "res_use_asset_boundle": False,
            "show_version_text": True,
            "oaserver_url": base + "/account",
            "ex_res_server_url": base + "/assets/",
            "ex_res_filename": "",
            "ex_res_video_path": "",
            "ex_res_buff_size": 0,
            "ex_res_version_code": 0,
            "forbid_risk_data": 1,
            "forbid_report_net_err": 1,
            "update_streaming_asb": 0,
            "streaming_asb_check_crc": 0,
        },
    }


OBB_PATH = Path("D:/BH3/2.4/海外版/main.obb.zip")
_obb_zip = None


def _obb():
    global _obb_zip
    import zipfile
    if _obb_zip is None and OBB_PATH.exists():
        _obb_zip = zipfile.ZipFile(OBB_PATH)
    return _obb_zip


def _obb_candidates(path):
    """把客户端可能的各种前缀映射到 OBB 内的 assets/... 名字"""
    p = path.split("?")[0].lstrip("/")
    out = [p]
    # /asset_bundle/overseas01/1.1/xxx、/ex_resource/xxx、/com.miHoYo.bh3oversea/xxx
    for prefix in ("asset_bundle/", "ex_resource/", "com.miHoYo.bh3oversea/",
                   "com.miHoYo.bh3global/", "tmp/"):
        if p.startswith(prefix):
            rest = p[len(prefix):]
            parts = rest.split("/")
            # 去掉版本目录段（形如 overseas01/1.1）
            for cut in range(0, min(4, len(parts))):
                tail = "/".join(parts[cut:])
                out.append(tail)
                out.append("assets/" + tail)
    if not p.startswith("assets/"):
        out.append("assets/" + p)
    return out


def try_serve_asset(handler, path, event):
    prefixes = ("/assets/", "/asset_bundle/", "/ex_resource/",
                "/com.miHoYo.bh3oversea/", "/com.miHoYo.bh3global/")
    if not path.startswith(prefixes):
        return False
    z = _obb()
    if z is None:
        event("http_asset_noobb", path=path)
        handler.send_error(404)
        return True
    for name in _obb_candidates(path):
        try:
            info = z.getinfo(name)
        except KeyError:
            continue
        event("http_asset", path=path, obb_name=name, size=info.file_size,
              range=handler.headers.get("Range", ""))
        handler.send_response(200)
        handler.send_header("Content-Type", "application/octet-stream")
        handler.send_header("Content-Length", str(info.file_size))
        handler.send_header("Accept-Ranges", "bytes")
        handler.end_headers()
        with z.open(info) as f:
            while True:
                chunk = f.read(262144)
                if not chunk:
                    break
                handler.wfile.write(chunk)
        return True
    event("http_asset_miss", path=path)
    handler.send_error(404)
    return True


def make_handler(event, host="127.0.0.1", port=21018, game_port=21019, *, local_recharge=False,
                 account_name="server19-local"):
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, fmt, *args):
            pass

        def do_GET(self):
            self.respond()

        def do_POST(self):
            # Consume but do not log authentication values or personal fields.
            size = int(self.headers.get("Content-Length", "0"))
            if size > 1024 * 1024:
                self.send_error(413)
                return
            self.rfile.read(size)
            self.respond()

        def respond(self):
            path = urlsplit(self.path).path
            query_keys = sorted(parse_qs(urlsplit(self.path).query))
            event("http_request", method=self.command, path=path, query_keys=query_keys)
            base = f"http://{host}:{port}"
            if path == "/query_dispatch":
                data = {"retcode": 0, "region_list": [{"retcode": 0,
                        "dispatch_url": base + "/query_gateway", "name": "server19-local",
                        "title": "Local 1.9", "ext": {}}]}
            elif path == "/query_gateway":
                data = dispatch(host, port, game_port, local_recharge=local_recharge)
            elif path == "/health":
                data = {"status": "ok", "target": "2.4.0", "game_port": game_port}
            elif try_serve_asset(self, path, event):
                return
            elif path in ("/account/sdk/login", "/account/sdk/token_login",
                          "/account/sdk/get_user_info_by_token"):
                # OriginalAccountManager's native response fields, using only a
                # local development identity. Fictional bound account info for offline play.
                data = {"retcode": 0, "message": "OK", "data": {
                    "uid": "1024", "token": "server19-local-only",
                    "name": account_name, "email": "github.com/ClearwSea", "mobile": "123*******0",
                    "is_email_verify": 1, "is_mobile_verify": 1, "is_realname_verify": 1,
                    "realname": "琪亚娜", "identity_card": "110101199812071234"}}
            else:
                # Unknown SDK routes must be researched rather than falsely acknowledged.
                event("http_unknown", path=path)
                self.send_error(404)
                return
            payload = json.dumps(data, separators=(",", ":")).encode()
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(payload)))
            self.end_headers()
            self.wfile.write(payload)

    return Handler


def serve(event, bind="127.0.0.1", advertised_host="127.0.0.1", port=21018, game_port=21019, *, local_recharge=False):
    server = ThreadingHTTPServer((bind, port), make_handler(event, advertised_host, port, game_port,
                                                         local_recharge=local_recharge))
    event("http_listen", bind=bind, port=port)
    server.serve_forever()
