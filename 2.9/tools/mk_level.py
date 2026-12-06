"""mk_level.py <group> — 按字段组生成最小 StageData_Main payload
group: str | intarr | struct | bool | float
"""
import sys,json,zipfile,struct
sys.path.insert(0,'tools')
import fill29 as F
group=sys.argv[1]
fields=F.load_class('LevelMetaData')
z=zipfile.ZipFile(r'D:/BH3/1.9/_probe/client-resources.zip')
rows=json.loads(z.read('private/data/bh3-server19-metadata/_exceloutputasset/stagedata_main').decode('utf-8'))
src=[r for r in rows if str(r.get('levelId'))=='900301'][0]
o={'levelId':900301}
for n,t,off in fields:
    if n=='levelId': continue
    if group=='str' and t=='string': o[n]=str(src.get(n,''))
    if group=='intarr' and t=='int[]': o[n]=[int(x) for x in (src.get(n) or [])]
    if group=='struct' and t.endswith('[]') and 'Node' in t: o[n]=[]
    if group=='bool' and t=='bool': o[n]=bool(src.get(n,False))
    if group=='float' and t=='float': o[n]=float(src.get(n,0))
buf=[struct.pack('<i',1)]
for n,t,off in fields: buf.append(F.pack_value(t,o.get(n)))
payload=b''.join(buf)
out='work/level_%s_payload.bin'%group
open(out,'wb').write(payload)
print(out,len(payload),'filled',len(o))
