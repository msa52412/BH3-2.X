"""mk_level_b4.py <N> [runs] — 2.9 LevelMetaData，bool 按 int32(4B) 打包，N 行"""
import sys, json, zipfile, struct, os, subprocess, time
sys.path.insert(0, 'tools')
import fill29 as F

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ADB = r"C:/Program Files/MuMuPlayer/nx_main/adb.exe"
DEV = "127.0.0.1:7555"
IDS = ['900301', '900302', '900401', '900402']
_orig = F.pack_value


def pack4(t, v, depth=0):
    tt = t.strip()
    if tt == 'bool':
        return struct.pack('<i', 1 if v else 0)
    if tt.endswith('[]'):
        et = tt[:-2]
        seq = v or []
        out = struct.pack('<i', len(seq))
        for e in seq:
            out += pack4(et, e, depth + 1)
        return out
    return _orig(t, v, depth)


def sh(cmd, t=300):
    return subprocess.run(cmd, shell=True, cwd=ROOT, capture_output=True, text=True, timeout=t)


def main():
    n = int(sys.argv[1])
    runs = int(sys.argv[2]) if len(sys.argv) > 2 else 2
    fields = F.load_class('LevelMetaData')
    z = zipfile.ZipFile(r'D:/BH3/1.9/_probe/client-resources.zip')
    rows = json.loads(z.read('private/data/bh3-server19-metadata/_exceloutputasset/stagedata_main').decode('utf-8'))
    sel = []
    for lid in IDS[:n]:
        src = [r for r in rows if str(r.get('levelId')) == lid][0]
        o = {}
        for fn, ft, off in fields:
            v = src.get(fn)
            if v is None:
                continue
            if ft == 'string':
                o[fn] = str(v)
            elif ft == 'int':
                o[fn] = int(v)
            elif ft == 'float':
                o[fn] = float(v)
            elif ft == 'bool':
                o[fn] = bool(v)
            elif ft.endswith('[]'):
                et = ft[:-2]
                if isinstance(v, list):
                    if et == 'int':
                        o[fn] = [int(x) for x in v]
                    elif et == 'string':
                        o[fn] = [str(x) for x in v]
                    else:
                        o[fn] = v
                else:
                    o[fn] = []
        sel.append(o)
    buf = [struct.pack('<i', len(sel))]
    for o in sel:
        for fn, ft, off in fields:
            buf.append(pack4(ft, o.get(fn)))
    payload = b''.join(buf)
    p = os.path.join(ROOT, 'work/level_b4_%d.bin' % n)
    open(p, 'wb').write(payload)
    print('rows', n, 'bytes', len(payload))
    r = sh('python tools/build_excel29.py --cls StageData_MainAsset --asset StageData_Main --payload-file %s' % p)
    m = [l for l in r.stdout.splitlines() if '"file"' in l]
    if not m:
        print('BUILD FAIL', r.stdout[-300:])
        return
    fn = os.path.basename(json.loads('{' + m[0].strip().rstrip(',') + '}')['file'])
    it = json.load(open(os.path.join(ROOT, 'work/all_items.json'), encoding='utf-8'))
    for x in it:
        if x['asset'] == 'StageData_Main':
            x['file'] = fn
            x['size'] = os.path.getsize(os.path.join(ROOT, 'dist', fn))
    json.dump(it, open(os.path.join(ROOT, 'work/all_items.json'), 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    sh('python tools/serve29_batch.py --seed 29 --baked work/baked_items_all.json --excel work/all_items.json')
    print('built', fn)
    for i in range(1, runs + 1):
        sh('"%s" -s %s shell "am force-stop com.miHoYo.bh3rdJP; logcat -c; monkey -p com.miHoYo.bh3rdJP -c android.intent.category.LAUNCHER 1"' % (ADB, DEV), 120)
        time.sleep(26)
        pid = sh('"%s" -s %s shell pidof com.miHoYo.bh3rdJP' % (ADB, DEV), 60).stdout.strip()
        f = sh('"%s" -s %s shell "logcat -d | grep -cE \'Fatal signal\'"' % (ADB, DEV), 60).stdout.strip()
        nre = sh('"%s" -s %s shell "logcat -d | grep -c NullReferenceException"' % (ADB, DEV), 60).stdout.strip()
        print('[b4 rows=%d] run%d pid=[%s] fatal=%s nre=%s' % (n, i, pid, f, nre))


if __name__ == '__main__':
    main()
