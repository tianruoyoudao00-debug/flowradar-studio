import asyncio
import json
import os
import sqlite3
import uuid
from contextlib import asynccontextmanager
from typing import Literal
from urllib.parse import urlparse
from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException, UploadFile, File, Form, Request
from fastapi.responses import FileResponse, PlainTextResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field
from apscheduler.schedulers.asyncio import AsyncIOScheduler
from mutagen import File as MediaFile
from . import database as db
from . import ai_engine, scanner, exporter

load_dotenv(db.ROOT/'.env')
Module=Literal['pipeline','trending']
Status=Literal['candidate','scripted','audio_ready','ready_for_render','published','rejected']
tasks=set()
scheduler=AsyncIOScheduler(timezone='Asia/Shanghai')

def spawn(coro):
    task=asyncio.create_task(coro); tasks.add(task); task.add_done_callback(tasks.discard)

async def run_scan(module,jid):
    try:
        report=await scanner.scan(module); state='done'
    except Exception:
        report={'errors':['扫描异常，请稍后重试；检查网络与配置。']}; state='failed'
    with db.connect() as c: c.execute('UPDATE jobs SET state=?,report=?,updated_at=? WHERE id=?',(state,json.dumps(report,ensure_ascii=False),db.now(),jid))

async def start_scan(module):
    with db.connect() as c:
        running=c.execute("SELECT id FROM jobs WHERE state='running'").fetchone()
        if running: raise HTTPException(409,'已有扫描任务运行中，请等待完成')
        jid=uuid.uuid4().hex
        c.execute('INSERT INTO jobs VALUES (?,?,?,?,?,?)',(jid,module,'running','{}',db.now(),db.now()))
    spawn(run_scan(module,jid))
    return {'id':jid,'state':'running'}

async def daily_scan():
    for module in ('pipeline','trending'):
        job=await start_scan(module)
        while True:
            await asyncio.sleep(2)
            with db.connect() as c:
                if c.execute('SELECT state FROM jobs WHERE id=?',(job['id'],)).fetchone()['state']!='running': break

def schedule():
    scheduler.remove_all_jobs()
    s=db.settings()
    if s.get('schedule_enabled'):
        scheduler.add_job(daily_scan,'cron',hour=s.get('schedule_hour',9),minute=0,id='daily',max_instances=1,misfire_grace_time=3600)

@asynccontextmanager
async def lifespan(app):
    db.init()
    with db.connect() as c: c.execute("UPDATE jobs SET state='failed',report=? WHERE state='running'",(json.dumps({'errors':['服务重启，扫描已中断，请重试']},ensure_ascii=False),))
    scheduler.start(); schedule()
    yield
    scheduler.shutdown(wait=False)
    for t in tasks: t.cancel()
    if tasks: await asyncio.gather(*tasks,return_exceptions=True)

app=FastAPI(title='FlowRadar Studio',lifespan=lifespan)

@app.middleware('http')
async def local_only(request:Request,call_next):
    host=request.headers.get('host','').split(':')[0]
    origin=request.headers.get('origin')
    if host not in ('127.0.0.1','localhost','testserver') or (origin and urlparse(origin).netloc!=request.headers.get('host')):
        return PlainTextResponse('仅接受本机同源访问',status_code=403)
    return await call_next(request)

def project(pid):
    p=db.get(pid)
    if not p: raise HTTPException(404,'项目不存在')
    return p

@app.exception_handler(ValueError)
async def value_error(request,exc):
    from fastapi.responses import JSONResponse
    return JSONResponse({'detail':str(exc)},status_code=400)

@app.exception_handler(scanner.httpx.HTTPError)
async def upstream_error(request,exc):
    from fastapi.responses import JSONResponse
    return JSONResponse({'detail':'上游服务不可用或请求被拒绝，请检查网络、密钥、额度或限流后重试。'},status_code=502)

@app.get('/api/health')
def health(): return {'ok':True,'name':'FlowRadar Studio'}

@app.get('/api/projects')
def projects(module:Module='pipeline',include_rejected:bool=False):
    with db.connect() as c:
        rows=c.execute('SELECT * FROM projects WHERE module=? '+('' if include_rejected else "AND status!='rejected' ")+'ORDER BY score DESC,star_velocity DESC,id DESC',(module,)).fetchall()
    return [db.decode(r) for r in rows]

@app.get('/api/projects/{pid}')
def detail(pid:int): return project(pid)

@app.post('/api/scan/{module}',status_code=202)
async def scan(module:Module): return await start_scan(module)

@app.get('/api/jobs')
def jobs():
    with db.connect() as c: rows=[dict(r) for r in c.execute('SELECT * FROM jobs ORDER BY created_at DESC LIMIT 20')]
    for r in rows: r['report']=json.loads(r['report'])
    return rows

class Manual(BaseModel):
    module:Module='pipeline'
    text:str=Field(min_length=5,max_length=25000)

@app.post('/api/projects/manual',status_code=201)
async def manual(body:Manual):
    import re
    match=re.fullmatch(r'https://github\.com/([A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+?)(?:\.git)?/?',body.text.strip())
    if match:
        try: p=await scanner.repository(match.group(1),body.module)
        except sqlite3.IntegrityError: raise HTTPException(409,'该项目已收录（包含已淘汰历史）')
        if not p: raise HTTPException(409,'该仓库已收录（包含已淘汰历史）')
        return p
    if body.text.startswith('https://github.com'): raise ValueError('请填写 GitHub 仓库首页地址')
    text=body.text.strip(); url=''
    if text.startswith(('https://','http://')) and '\n' not in text:
        content,ctype=await scanner.fetch_public(text,limit=2*1024*1024)
        if not any(t in ctype for t in ('text/','json','xml')): raise ValueError('论文 PDF 请粘贴摘要文本，或提供摘要页链接')
        from html import unescape
        text=unescape(re.sub('<[^>]+>',' ',content.decode('utf-8',errors='replace')))[:22000]; url=body.text
    key='idea/'+__import__('hashlib').sha256(body.text.strip().encode()).hexdigest()[:16]
    try: return db.insert(dict(module=body.module,source_type='manual_url',source_channel='技术文本 / 论文',full_name=key,url=url,readme_excerpt=text,hook=text[:100],cons_warning='手动输入内容，尚未完成事实核验与智能评估。'))
    except sqlite3.IntegrityError: raise HTTPException(409,'该文本或链接已收录')

@app.post('/api/projects/{pid}/score')
async def score(pid:int): return db.update(pid,**await ai_engine.score(project(pid)))

@app.post('/api/projects/{pid}/script')
async def script(pid:int):
    p=project(pid)
    if p['status'] not in ('candidate','scripted'): raise HTTPException(409,'请先退回剧本待审后再重新生成')
    return db.update(pid,**await ai_engine.script(p))

class Scene(BaseModel):
    act:int=Field(ge=1,le=4)
    voiceover_clean:str=Field(max_length=2000)
    subtitle_text:str=Field(max_length=2000)
    visual_cue:str=Field(max_length=4000)
    duration_seconds:float=Field(default=5,gt=0,le=600)

class Script(BaseModel):
    scenes:list[Scene]=Field(min_length=1,max_length=30)
    exploration:dict[str,str]
    titles:list[str]=Field(min_length=3,max_length=3)

@app.put('/api/projects/{pid}/script')
def save_script(pid:int,body:Script):
    p=project(pid)
    if p['status'] not in ('candidate','scripted'): raise HTTPException(409,'请先退回剧本待审再编辑；修改后需重新上传配音')
    scenes=[s.model_dump() for s in body.scenes]
    return db.update(pid,script_json=scenes,exploration_json=body.exploration,titles_json=body.titles,qa_warnings_json=ai_engine.qa(scenes),status='scripted')

@app.get('/api/projects/{pid}/voiceover')
def voiceover(pid:int):
    p=project(pid)
    if not p['script_json']: raise HTTPException(409,'请先生成剧本')
    return PlainTextResponse(exporter.voiceover(p),headers={'Content-Disposition':'attachment; filename="voiceover_clean.txt"'})

@app.post('/api/projects/{pid}/audio')
async def audio(pid:int,file:UploadFile=File(...),scene_index:int|None=Form(default=None)):
    p=project(pid)
    if p['status'] not in ('scripted','audio_ready'): raise HTTPException(409,'请先完成剧本审阅')
    if p['qa_warnings_json']: raise HTTPException(409,'请先修正剧本质检问题')
    if scene_index is not None and not 0<=scene_index<len(p['script_json']): raise ValueError('分镜编号无效')
    ext=__import__('pathlib').Path(file.filename or '').suffix.lower()
    if ext not in ('.mp3','.wav','.m4a','.ogg','.flac'): raise ValueError('支持 MP3/WAV/M4A/OGG/FLAC 音频')
    directory=exporter.folder(p)/'audio'; directory.mkdir(exist_ok=True)
    name=uuid.uuid4().hex+ext; target=directory/name; total=0
    try:
        with target.open('wb') as f:
            while chunk:=await file.read(1024*1024):
                total+=len(chunk)
                if total>100*1024*1024: raise ValueError('音频不能超过一百兆')
                f.write(chunk)
        try: media=MediaFile(target)
        except Exception: media=None
        if media is None or not media.info or media.info.length<=0: raise ValueError('音频文件无效或无法读取时长')
        info={'name':name,'original_name':file.filename,'path':'audio/'+name,'duration_seconds':round(media.info.length,3),'bytes':total,'scene_index':scene_index}
        tracks=[] if scene_index is None else [a for a in p['audio_json'] if a.get('scene_index') is not None and a.get('scene_index')!=scene_index]
        tracks.append(info)
        retained={a['name'] for a in tracks}
        for old in directory.iterdir():
            if old.name not in retained and old.is_file(): old.unlink()
        complete=scene_index is None or len(tracks)==len(p['script_json'])
        return db.update(pid,audio_json=tracks,status='audio_ready' if complete else 'scripted')
    except Exception:
        target.unlink(missing_ok=True); raise
    finally: await file.close()

@app.get('/api/projects/{pid}/audio/{name}')
def get_audio(pid:int,name:str):
    p=project(pid)
    if name not in [a['name'] for a in p['audio_json']]: raise HTTPException(404)
    return FileResponse(exporter.folder(p)/'audio'/name)

@app.post('/api/projects/{pid}/package')
async def package(pid:int):
    p=project(pid)
    if p['status'] not in ('audio_ready','ready_for_render'): raise HTTPException(409,'请先上传配音')
    if p['qa_warnings_json'] or not p['audio_json']: raise HTTPException(409,'剧本质检或音频不完整')
    archive,failures=await exporter.export(p)
    db.update(pid,status='ready_for_render')
    return {'download':f'/api/projects/{pid}/package','directory':str(archive.parent/archive.stem),'asset_failures':failures}

@app.get('/api/projects/{pid}/package')
def download_package(pid:int):
    p=project(pid)
    if p['status'] not in ('ready_for_render','published'): raise HTTPException(409,'请先重新打包')
    path=exporter.folder(p).with_suffix('.zip')
    if not path.exists(): raise HTTPException(404,'尚未打包')
    return FileResponse(path,filename=f'flowradar-{pid}.zip')

class Transition(BaseModel):
    status:Status
    published_url:str=''
    review_notes:str=''

@app.patch('/api/projects/{pid}/status')
def transition(pid:int,body:Transition):
    p=project(pid); target=body.status
    allowed={'candidate':{'rejected'},'scripted':{'candidate','rejected'},'audio_ready':{'scripted','rejected'},'ready_for_render':{'audio_ready','scripted','published','rejected'},'published':{'ready_for_render','rejected'},'rejected':{'candidate'}}
    if target not in allowed[p['status']]: raise HTTPException(409,'不允许跳过生产阶段，请使用对应操作')
    if target=='published' and (urlparse(body.published_url).scheme not in ('http','https') or not urlparse(body.published_url).netloc): raise ValueError('请填写有效发布链接')
    fields=dict(status=target)
    if target=='published': fields.update(published_url=body.published_url,review_notes=body.review_notes)
    if target in ('scripted','candidate'): fields['audio_json']=[]
    return db.update(pid,**fields)

class Settings(BaseModel):
    provider:Literal['deepseek','soclaas']='deepseek'
    deepseek_key:str|None=None
    soclaas_key:str|None=None
    github_token:str|None=None
    model:str|None=Field(default=None,min_length=1,max_length=100)
    pipeline_queries:list[str]=Field(default_factory=list,max_length=12)
    weights_pipeline:list[int]=Field(default=[35,25,25,15],min_length=4,max_length=4)
    weights_trending:list[int]=Field(default=[35,30,20,15],min_length=4,max_length=4)
    schedule_enabled:bool=False
    schedule_hour:int=Field(default=9,ge=0,le=23)
    scan_limit:int=Field(default=8,ge=1,le=30)

@app.get('/api/settings')
def settings():
    s=db.settings(); secrets={'deepseek_key','soclaas_key','github_token'}
    safe={k:v for k,v in s.items() if k not in secrets}
    active=ai_engine.connection()
    return {**Settings().model_dump(exclude=secrets),**safe,'model':active['model'],
        'base_url':active['base_url'],'ai_configured':bool(active['key']),
        'deepseek_configured':bool(s.get('deepseek_key') or ai_engine.environment_key('DEEPSEEK_API_KEY')),
        'soclaas_configured':bool(s.get('soclaas_key') or ai_engine.environment_key('SOCLAAS_API_KEY')),
        'github_configured':bool(s.get('github_token') or os.getenv('GITHUB_TOKEN'))}

@app.put('/api/settings')
def save_settings(body:Settings):
    data=body.model_dump(exclude_none=True)
    if not body.model and body.provider!=db.settings().get('provider','deepseek'):
        data['model']=ai_engine.PROVIDERS[body.provider]['model']
    for key in ('weights_pipeline','weights_trending'):
        if sum(data[key])!=100 or min(data[key])<0: raise ValueError('四项权重必须为非负整数且总和为一百')
    db.save_settings(data); schedule(); return settings()

@app.get('/')
def index(): return FileResponse(db.ROOT/'frontend'/'index.html')

app.mount('/static',StaticFiles(directory=db.ROOT/'frontend'),name='static')
