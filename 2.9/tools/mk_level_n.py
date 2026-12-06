"""mk_level_n.py <N> — 生成 N 行全字段的 StageData_Main payload 并构建下发"""
import sys, json, zipfile, struct, os, subprocess
sys.path.insert(0, 'tools')
import fill29 as F

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ADB = r"C:/Program Files/MuMuPlayer/nx_main/adb.exe"
DEV = "127.0.0.1:7555"
IDS = ['900301', '900302', '900401', '900402']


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
            if ft == 'string': o[fn] = str(v)
            elif ft == 'int': o[fn] = int(v)
            elif ft == 'float': o[fn] = float(v)
            elif ft == 'bool': o[fn] = bool(v)
            elif ft.endswith('[]'):
                et = ft[:-2]
                if isinstance(v, list):
                    if et == 'int': o[fn] = [int(x) for x in v]
                    elif et == 'string': o[fn] = [str(x) for x in v]
                    else: o[fn] = v
                else:
                    o[fn] = []
        sel.append(o)
    buf = [struct.pack('<i', len(sel))]
    lens = []
    for o in sel:
        row = b''.join(F.pack_value(ft, o.get(fn)) for fn, ft, off in fields)
        pad = (4 - len(row) % 4) % 4
        lens.append((len(row), pad))
        buf.append(row + bytes(pad))
    print('每行长度/padding:', lens)
    payload = b''.join(buf)
    p = os.path.join(ROOT, 'work/level_n%d.bin' % n)
    open(p, 'wb').write(payload)
    print('rows', n, 'bytes', len(payload))
    r = sh('python tools/build_excel29.py --cls StageData_MainAsset --asset StageData_Main --payload-file %s' % p)
    m = [l for l in r.stdout.splitlines() if '"file"' in l]
    if not m:
        print('BUILD FAIL', r.stdout[-300:]); return
    fn = json.loads('{' + m[0].strip().rstrip(',') + '}')['file'].replace('\\\\', '\\').split('\\')[-1]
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
        import time; time.sleep(26)
        pid = sh('"%s" -s %s shell pidof com.miHoYo.bh3rdJP' % (ADB, DEV), 60).stdout.strip()
        f = sh('"%s" -s %s shell "logcat -d | grep -cE \'Fatal signal\'"' % (ADB, DEV), 60).stdout.strip()
        print('[rows=%d] run%d pid=[%s] fatal=%s' % (n, i, pid, f))


if __name__ == '__main__':
    main()
