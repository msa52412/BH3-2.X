"""bisect_level.py <group> [runs] — 生成指定字段组的 payload、构建、下发、启动 N 次并报告崩溃
用法: python tools/bisect_level.py intarr 2
"""
import sys, json, os, subprocess, time
sys.path.insert(0, 'tools')
import fill29 as F
import zipfile, struct

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ADB = r"C:/Program Files/MuMuPlayer/nx_main/adb.exe"
DEV = "127.0.0.1:7555"


def sh(cmd, timeout=120):
    return subprocess.run(cmd, shell=True, cwd=ROOT, capture_output=True, text=True, timeout=timeout)


def gen(group):
    fields = F.load_class('LevelMetaData')
    z = zipfile.ZipFile(r'D:/BH3/1.9/_probe/client-resources.zip')
    rows = json.loads(z.read('private/data/bh3-server19-metadata/_exceloutputasset/stagedata_main').decode('utf-8'))
    lid = getattr(sys.modules['__main__'], 'LEVEL_ID', '900301')
    src = [r for r in rows if str(r.get('levelId')) == lid][0]
    o = {'levelId': int(lid)}
    for n, t, off in fields:
        if n == 'levelId':
            continue
        if group == 'all':
            v = src.get(n)
            if v is None:
                continue
            if t == 'string': o[n] = str(v)
            elif t == 'int': o[n] = int(v)
            elif t == 'float': o[n] = float(v)
            elif t == 'bool': o[n] = bool(v)
            elif t.endswith('[]'):
                et = t[:-2]
                if isinstance(v, list):
                    if et in ('int',): o[n] = [int(x) for x in v]
                    elif et == 'string': o[n] = [str(x) for x in v]
                    else: o[n] = v
                else: o[n] = []
            continue
        if group == 'str' and t == 'string':
            o[n] = str(src.get(n, ''))
        elif group == 'intarr' and t == 'int[]':
            o[n] = [int(x) for x in (src.get(n) or [])]
        elif group == 'bool' and t == 'bool':
            o[n] = bool(src.get(n, False))
        elif group == 'float' and t == 'float':
            o[n] = float(src.get(n, 0))
        elif group == 'struct':
            if t.endswith('[]') and 'Node' in t:
                o[n] = src.get(n) or []
        elif group == 'nostr':
            if t == 'string':
                continue
            if t == 'int[]':
                o[n] = [int(x) for x in (src.get(n) or [])]
            elif t == 'bool':
                o[n] = bool(src.get(n, False))
            elif t == 'float':
                o[n] = float(src.get(n, 0))
            elif t.endswith('[]') and 'Node' in t:
                o[n] = src.get(n) or []
    buf = [struct.pack('<i', 1)]
    for n, t, off in fields:
        buf.append(F.pack_value(t, o.get(n)))
    payload = b''.join(buf)
    p = os.path.join(ROOT, 'work/bisect_%s.bin' % group)
    open(p, 'wb').write(payload)
    return p, len(payload)


def main():
    group = sys.argv[1]
    runs = int(sys.argv[2]) if len(sys.argv) > 2 else 2
    if len(sys.argv) > 3:
        globals()['LEVEL_ID'] = sys.argv[3]
    p, n = gen(group)
    print('payload %s %d bytes' % (os.path.basename(p), n))
    r = sh('python tools/build_excel29.py --cls StageData_MainAsset --asset StageData_Main --payload-file %s' % p, 300)
    m = [l for l in r.stdout.splitlines() if '"file"' in l]
    if not m:
        print('BUILD FAIL', r.stdout[-400:], r.stderr[-300:]); return
    fn = json.loads('{' + m[0].strip().rstrip(',') + '}')['file'].replace('\\\\', '\\').split('\\')[-1]
    print('built', fn)
    it = json.load(open(os.path.join(ROOT, 'work/all_items.json'), encoding='utf-8'))
    for x in it:
        if x['asset'] == 'StageData_Main':
            x['file'] = fn
            x['size'] = os.path.getsize(os.path.join(ROOT, 'dist', fn))
    json.dump(it, open(os.path.join(ROOT, 'work/all_items.json'), 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    sh('python tools/serve29_batch.py --seed 29 --baked work/baked_items_all.json --excel work/all_items.json', 300)
    for i in range(1, runs + 1):
        sh('"%s" -s %s shell "am force-stop com.miHoYo.bh3rdJP; logcat -c; monkey -p com.miHoYo.bh3rdJP -c android.intent.category.LAUNCHER 1"' % (ADB, DEV))
        time.sleep(26)
        pid = sh('"%s" -s %s shell pidof com.miHoYo.bh3rdJP' % (ADB, DEV)).stdout.strip()
        f = sh('"%s" -s %s shell "logcat -d | grep -cE \'Fatal signal\'"' % (ADB, DEV)).stdout.strip()
        nre = sh('"%s" -s %s shell "logcat -d | grep -c NullReferenceException"' % (ADB, DEV)).stdout.strip()
        print('[%s] run%d pid=[%s] fatal=%s nre=%s' % (group, i, pid, f, nre))


if __name__ == '__main__':
    main()
