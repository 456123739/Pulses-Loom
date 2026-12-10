"""真实 GUI 端到端：模拟用户截图场景，检查重复检测的分组结果。"""
import importlib.util, json, os, shutil, sys, zipfile, threading

HERE=os.path.dirname(os.path.abspath(__file__)); ROOT=os.path.dirname(HERE)
WORK=os.path.join(HERE,'e2e_dup'); TACZ=os.path.join(WORK,'tacz')
spec=importlib.util.spec_from_file_location('v6',os.path.join(ROOT,'ntlg_lootgen.py'))
m=importlib.util.module_from_spec(spec); spec.loader.exec_module(m)

def gun(ns,gid,ammo=30,type_='rifle'):
    return {f'data/{ns}/index/guns/{gid}.json':json.dumps({'type':type_}),
            f'data/{ns}/data/guns/{gid}_data.json':json.dumps({'ammo_amount':ammo})}
def lrt(shared=True):
    return {'data/lrtactical/index/melee/knife.json':json.dumps({'name':'knife'})} if shared else {}
def pack(name,files):
    with zipfile.ZipFile(os.path.join(TACZ,name),'w') as z:
        for k,v in files.items(): z.writestr(k,v)

def build():
    shutil.rmtree(WORK,ignore_errors=True); os.makedirs(TACZ)
    pack('COD现代战争枪包.zip',{**gun('anvil','m4'),**lrt()})
    pack('BF典藏皮肤包.zip',{**gun('bf','ak'),**lrt(),'data/desktop.ini':'[.ShellClassInfo]'})
    pack('战地皮肤包.zip',{**gun('bf2','m16'),**lrt(),'data/Thumbs.db':'x'})
    pack('沃芬军工集团枪包.zip',{**gun('fmic','xm1014'),**lrt()})
    pack('CIBR冲锋陷阵枪包.zip',{**gun('cib','vector'),**lrt()})
    # 真副本：同命名空间、同路径、同内容
    pack('三角洲枪包.zip',gun('wemql','ak12'))
    pack('三角洲枪包 - 副本.zip',gun('wemql','ak12'))
    # 同命名空间、同路径、内容不同 → 补充包
    pack('三角洲枪包 - 改版.zip',gun('wemql','ak12',ammo=99,type_='dmr'))
    os.makedirs(os.path.join(TACZ,'tacz_default_gun','data','tacz','index','guns'),exist_ok=True)
    with open(os.path.join(TACZ,'tacz_default_gun','data','tacz','index','guns','p.json'),'w') as f: f.write('{"type":"pistol"}')

def run_gui():
    module=m
    module.get_saves_directory=lambda: WORK
    os.makedirs(os.path.join(WORK,'Summit','datapacks','nrg_maincontrol','data'),exist_ok=True)
    open(os.path.join(WORK,'Summit','datapacks','nrg_maincontrol','pack.mcmeta'),'w').write('{"pack":{"pack_format":15,"description":"t"}}')
    app=module.LootTableGeneratorGUI()
    app.source_dir=TACZ
    app.current_save.set('Summit'); app.current_datapack.set('nrg_maincontrol'); app.update_output_paths()
    # 用真实检测函数 + 真实面板渲染
    dup, sup = module.find_duplicate_packages(TACZ)
    recorded={'dup':{ns:[(os.path.basename(a),[os.path.basename(b) for b in bs]) for a,bs in groups] for ns,groups in dup.items()},
              'sup':[os.path.basename(p) for p in sup]}
    app.add_duplicate_entry(dup, sup)
    for _ in range(20):
        app.root.update(); __import__('time').sleep(0.02)
    panel = app.error_text.get('1.0','end')
    state={}
    def check(t):
        if t.is_alive(): app.root.after(200,lambda:check(t)); return
        state['dup']=recorded.get('dup',{}); state['sup']=recorded.get('sup',[]); state['panel']=panel
        state['guns']=len(app.all_gun_results); state['types']=sorted((app.type_loot_tables or {}).keys())
        state['errors']=app.log_text.get('1.0','end').count('❌')
        app.root.destroy()
    def task():
        t=threading.Thread(target=lambda: app.run_processing(4, module._enumerate_packages(TACZ)),daemon=True); t.start()
        app.root.after(300,lambda:check(t))
    app.root.after(200,task); app.root.mainloop()
    return state

if __name__=='__main__':
    build()
    s=run_gui()
    print('重复组:',json.dumps(s['dup'],ensure_ascii=False))
    print('补充包:',s['sup'])
    print('面板内容:'); print('\n'.join(s['panel'].strip().splitlines()[:8]))
    print('提取枪械:',s['guns'],'类型表:',s['types'],'错误行:',s['errors'])
    bad=[]
    joined=json.dumps(s['dup'],ensure_ascii=False)
    if 'lrtactical' in s['dup']: bad.append('出现 lrtactical 组')
    if 'desktop.ini' in joined: bad.append('出现 desktop.ini')
    for name in ('COD','BF典藏','战地皮肤','沃芬','CIBR'):
        if name in joined: bad.append(f'{name} 被误判')
    copies=s['dup'].get('wemql',[])
    pair=set()
    if len(copies)==1:
        pair={copies[0][0],*copies[0][1]}
    if pair!={'三角洲枪包.zip','三角洲枪包 - 副本.zip'}:
        bad.append(f'真副本未正确识别: {copies}')
    if any('改版' in x for _,c in copies for x in c): bad.append('改版包被当成副本')
    print('问题:',bad or '无')
    sys.exit(1 if bad else 0)
