import io
import json
import wave
import zipfile
import pytest
from fastapi.testclient import TestClient
from backend import database as db, ai_engine, scanner
from backend.main import app

@pytest.fixture
def client(tmp_path,monkeypatch):
    monkeypatch.setattr(db,'WORKSPACE',tmp_path)
    with TestClient(app) as c: yield c

def make_project():
    return db.insert({'module':'pipeline','full_name':'test/workflow','source_type':'manual_url','url':'https://github.com/test/workflow','readme_excerpt':'说明'*400,'workflow_json':{'eligible':True}})

def script():
    lines=['开源工具也能帮你省下重复劳动','传统流程总让你困在无尽的复制','每次手动搬运都在浪费宝贵时间','把工作流程想成厨房里的传送带','每个步骤都有自己负责的小任务','前面完成后就会把结果交给后面','遇到异常还要留下人工检查入口','先从重复的小事开始验证实际价值']
    return {'scenes':[{'act':a,'voiceover_clean':line,'subtitle_text':'验证真实价值','visual_cue':'项目真实演示图','duration_seconds':5} for a,line in zip([1,2,2,3,3,3,3,4],lines)],'exploration':{'pain':'重复劳动','analogy':'传送带','conclusion':'从小事验证'},'titles':['标题一','标题二','标题三']}

def wav():
    data=io.BytesIO()
    with wave.open(data,'wb') as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(8000); w.writeframes(b'\x00\x00'*8000)
    return data.getvalue()

def test_full_workflow_and_package(client):
    p=make_project(); base=f"/api/projects/{p['id']}"
    assert client.patch(base+'/status',json={'status':'published'}).status_code==409
    saved=client.put(base+'/script',json=script())
    assert saved.status_code==200 and saved.json()['qa_warnings_json']==[]
    assert '开源工具' in client.get(base+'/voiceover').text
    assert client.post(base+'/audio',files={'file':('fake.mp3',b'fake','audio/mpeg')}).status_code==400
    uploaded=client.post(base+'/audio',files={'file':('full.wav',wav(),'audio/wav')})
    assert uploaded.status_code==200,uploaded.text
    assert uploaded.json()['status']=='audio_ready'
    assert client.put(base+'/script',json=script()).status_code==409
    assert client.post(base+'/package').status_code==200
    z=zipfile.ZipFile(io.BytesIO(client.get(base+'/package').content))
    assert {'package.json','voiceover_clean.txt','publish_copy.md'}<=set(z.namelist())
    manifest=json.loads(z.read('package.json'))
    assert len(manifest['sentence_timing'])==8
    assert manifest['sentence_timing'][-1]['end_seconds']==1
    assert manifest['audio'][0]['path'] in z.namelist()
    assert client.patch(base+'/status',json={'status':'published','published_url':'javascript:alert(1)'}).status_code==400
    assert client.patch(base+'/status',json={'status':'published','published_url':'https://example.com/video','review_notes':'首发'}).json()['status']=='published'
    assert client.patch(base+'/status',json={'status':'rejected'}).status_code==200
    assert client.get('/api/projects').json()==[]
    assert len(client.get('/api/projects?include_rejected=true').json())==1

def test_qa_blocks_audio(client):
    p=make_project(); body=script(); body['scenes'][0]['voiceover_clean']='大家好今天介绍AI 2026'
    r=client.put(f"/api/projects/{p['id']}/script",json=body)
    assert len(r.json()['qa_warnings_json'])>=2
    assert client.post(f"/api/projects/{p['id']}/audio",files={'file':('x.wav',wav())}).status_code==409

def test_settings_redact_and_validate(client):
    assert client.put('/api/settings',json={'deepseek_key':'test-secret'}).status_code==200
    assert 'test-secret' not in client.get('/api/settings').text
    assert client.get('/api/settings').json()['deepseek_configured'] is True
    assert client.put('/api/settings',json={'weights_pipeline':[1,2,3,4]}).status_code==400
    assert client.put('/api/settings',json={'weights_pipeline':[35.5,25,25,14.5]}).status_code==422

def test_manual_text_dedup_and_xss_storage(client):
    payload={'module':'trending','text':'<script>alert(1)</script>技术摘要'}
    assert client.post('/api/projects/manual',json=payload).status_code==201
    assert client.post('/api/projects/manual',json=payload).status_code==409
    assert len(client.get('/api/projects?module=trending').json())==1

def test_same_origin_guard(client):
    assert client.post('/api/scan/pipeline',headers={'origin':'https://evil.example'}).status_code==403
    assert client.get('/api/health',headers={'host':'evil.example'}).status_code==403
    assert client.get('/api/health').json()['ok']

def test_missing_key(client,monkeypatch):
    monkeypatch.delenv('DEEPSEEK_API_KEY',raising=False)
    monkeypatch.setattr(ai_engine,'environment_key',lambda name:'')
    p=make_project()
    r=client.post(f"/api/projects/{p['id']}/script")
    assert r.status_code==400 and 'DeepSeek' in r.json()['detail']

@pytest.mark.parametrize('url',['http://127.0.0.1','https://127.0.0.1','https://[::1]','https://localhost','https://user:pw@example.com','https://example.com:8080'])
def test_private_fetch_rejected(url):
    import asyncio
    with pytest.raises(ValueError): asyncio.run(scanner.public_url(url))

def test_ai_mock_contract(client,monkeypatch):
    async def complete(system,payload):
        result=script()
        return {'scenes':result['scenes'],'exploration':result['exploration'],'titles':result['titles']}
    monkeypatch.setattr(ai_engine,'complete',complete)
    p=make_project(); r=client.post(f"/api/projects/{p['id']}/script")
    assert r.status_code==200 and r.json()['status']=='scripted'

def test_scene_tracks_require_complete_set(client):
    p=make_project(); base=f"/api/projects/{p['id']}"
    client.put(base+'/script',json=script())
    for i in range(8):
        r=client.post(base+'/audio',data={'scene_index':str(i)},files={'file':(f'{i:02}.wav',wav(),'audio/wav')})
        assert r.status_code==200,r.text
        assert r.json()['status']==('audio_ready' if i==7 else 'scripted')
    assert client.post(base+'/package').status_code==200
    z=zipfile.ZipFile(io.BytesIO(client.get(base+'/package').content))
    m=json.loads(z.read('package.json'))
    assert m['sentence_timing'][-1]['end_seconds']==8
    assert all(not t['requires_manual_alignment'] for t in m['sentence_timing'])

def test_soclaas_key_isolated_and_redacted(client,monkeypatch):
    monkeypatch.setattr(ai_engine,'environment_key',lambda name:'school-environment-secret' if name=='SOCLAAS_API_KEY' else '')
    db.save_settings({'provider':'soclaas','model':'deepseek-v4.1-flash','deepseek_key':'official-secret'})
    c=ai_engine.connection()
    assert c['key']=='school-environment-secret'
    assert c['base_url']=='https://soclaas-api.comp.nus.edu.sg/v1'
    response=client.get('/api/settings')
    assert response.json()['ai_configured']
    assert 'school-environment-secret' not in response.text
    assert 'official-secret' not in response.text
    response=client.put('/api/settings',json={'provider':'soclaas','model':'qwen4:35b','soclaas_key':'school-saved-secret'})
    assert response.status_code==200 and 'school-saved-secret' not in response.text
    assert ai_engine.connection()['key']=='school-saved-secret'
    assert client.put('/api/settings',json={'provider':'deepseek'}).json()['model']=='deepseek-chat'
    assert client.put('/api/settings',json={'provider':'soclaas'}).json()['model']=='deepseek-v4.1-flash'

@pytest.mark.parametrize('provider',['deepseek','soclaas'])
def test_provider_routing(client,monkeypatch,provider):
    import asyncio
    import httpx
    db.save_settings({'provider':provider,'model':'test-model','deepseek_key':'official-secret','soclaas_key':'school-secret'})
    real_client=httpx.AsyncClient
    def handle(request):
        assert str(request.url)==ai_engine.PROVIDERS[provider]['base_url']+'/chat/completions'
        assert request.headers['authorization']=='Bearer '+('school-secret' if provider=='soclaas' else 'official-secret')
        payload=json.loads(request.content)
        assert payload['model']=='test-model'
        assert payload['response_format']=={'type':'json_object'}
        return httpx.Response(200,json={'choices':[{'finish_reason':'stop','message':{'content':'{"ok":true}'}}]})
    monkeypatch.setattr(ai_engine.httpx,'AsyncClient',lambda **kwargs:real_client(transport=httpx.MockTransport(handle),**kwargs))
    assert asyncio.run(ai_engine.complete('return JSON',{'text':'中文正常'}))=={'ok':True}

@pytest.mark.parametrize('case',['html','empty','truncated','invalid_json'])
def test_gateway_invalid_output(client,monkeypatch,case):
    import asyncio
    import httpx
    db.save_settings({'provider':'soclaas','soclaas_key':'school-secret'})
    real_client=httpx.AsyncClient
    def handle(request):
        if case=='html': return httpx.Response(200,text='<html>portal</html>',headers={'content-type':'text/html'})
        return httpx.Response(200,json={'choices':[{'finish_reason':'length' if case=='truncated' else 'stop','message':{'content':None if case=='empty' else 'not JSON'}}]})
    monkeypatch.setattr(ai_engine.httpx,'AsyncClient',lambda **kwargs:real_client(transport=httpx.MockTransport(handle),**kwargs))
    with pytest.raises(ValueError): asyncio.run(ai_engine.complete('return JSON',{}))

def wait_daily(client):
    import time
    for _ in range(100):
        daily=[j for j in client.get('/api/jobs').json() if j['module']=='daily']
        if daily and daily[0]['state']!='running': return daily[0]
        time.sleep(.02)
    raise AssertionError('每日更新任务未完成')

def fake_script_data():
    body=script()
    return {'script_json':body['scenes'],'exploration_json':body['exploration'],'titles_json':body['titles'],'qa_warnings_json':[],'status':'scripted'}

def test_daily_round_scans_both_and_only_scripts_high_candidates(client,monkeypatch):
    db.save_settings({'auto_script':True})
    calls=[]; written=[]
    existing=make_project(); db.update(existing['id'],score=99,**fake_script_data())
    db.insert({'module':'pipeline','full_name':'test/low','url':'','score':79,'score_breakdown':{'value':79}})
    async def scan(module):
        calls.append(module)
        db.insert({'module':module,'full_name':'new/'+module,'url':'','score':85,'score_breakdown':{'value':85}})
        return {'added':1,'skipped':0,'errors':[]}
    async def generate(p):
        written.append(p['full_name']); return fake_script_data()
    monkeypatch.setattr(scanner,'scan',scan)
    monkeypatch.setattr(ai_engine,'config',lambda:('test','model'))
    monkeypatch.setattr(ai_engine,'script',generate)
    assert client.post('/api/scan-all').status_code==202
    result=wait_daily(client)
    assert calls==['pipeline','trending']
    assert set(written)=={'new/pipeline','new/trending'}
    assert len(result['report']['scripts'])==2
    assert db.get(existing['id'])['score']==99

def test_real_scheduler_invokes_daily_round(client,monkeypatch):
    from datetime import datetime,timedelta,timezone
    from backend.main import scheduler,daily_scan
    calls=[]
    async def scan(module):
        calls.append(module); return {'added':0,'skipped':0,'errors':[]}
    monkeypatch.setattr(scanner,'scan',scan)
    monkeypatch.setattr(ai_engine,'config',lambda:('test','model'))
    enabled=client.put('/api/settings',json={'schedule_enabled':True,'schedule_hour':9,'auto_script':True,'score_threshold':80})
    assert enabled.status_code==200 and enabled.json()['next_scan_at'].endswith('+08:00')
    scheduler.remove_job('daily')
    scheduler.add_job(daily_scan,'date',run_date=datetime.now(timezone.utc)+timedelta(seconds=.05),id='daily')
    assert wait_daily(client)['state']=='done'
    assert calls==['pipeline','trending']

def test_daily_does_not_overwrite_concurrent_manual_edit(client,monkeypatch):
    db.save_settings({'auto_script':True})
    p=make_project(); db.update(p['id'],score=90,score_breakdown={'value':90})
    async def scan(module): return {'added':0,'skipped':0,'errors':[]}
    async def generate(project):
        result=fake_script_data(); result['titles_json']=['人工审阅标题']*3
        db.update(project['id'],**result)
        return fake_script_data()
    monkeypatch.setattr(scanner,'scan',scan)
    monkeypatch.setattr(ai_engine,'config',lambda:('test','model'))
    monkeypatch.setattr(ai_engine,'script',generate)
    client.post('/api/scan-all'); wait_daily(client)
    assert db.get(p['id'])['titles_json']==['人工审阅标题']*3

def test_daily_continues_after_one_scan_fails(client,monkeypatch):
    calls=[]
    async def scan(module):
        calls.append(module)
        if module=='pipeline': raise RuntimeError('upstream unavailable')
        return {'added':0,'skipped':0,'errors':[]}
    monkeypatch.setattr(scanner,'scan',scan)
    monkeypatch.setattr(ai_engine,'config',lambda:('test','model'))
    client.post('/api/scan-all'); result=wait_daily(client)
    assert calls==['pipeline','trending']
    assert result['report']['errors'][0]['module']=='pipeline'

def test_trending_ignores_navigation_links(client,monkeypatch):
    import asyncio
    import httpx
    html='<h2>Navigation</h2><a href="/sponsors/explore">Sponsors</a><article class="Box-row"><h2><a href="/owner/real-repo">Real repo</a></h2></article>'
    real_client=httpx.AsyncClient
    def handle(request):
        if request.url.host=='github.com': return httpx.Response(200,text=html)
        return httpx.Response(200,json={'items':[]})
    def mocked_client(github=False): return real_client(transport=httpx.MockTransport(handle))
    seen=[]
    async def repository(name,module,source,channel):
        seen.append(name); return {'full_name':name}
    monkeypatch.setattr(scanner,'client',mocked_client)
    monkeypatch.setattr(scanner,'repository',repository)
    result=asyncio.run(scanner.scan('trending'))
    assert seen==['owner/real-repo']
    assert result['added']==1 and result['errors']==[]

def mock_model_service(monkeypatch,handler):
    import httpx
    real_client=httpx.AsyncClient
    monkeypatch.setattr(ai_engine.httpx,'AsyncClient',lambda **kwargs:real_client(transport=httpx.MockTransport(handler),**kwargs))

def test_available_models_filters_and_redacts(client,monkeypatch):
    import httpx
    db.save_settings({'provider':'soclaas','soclaas_key':'school-secret','deepseek_key':'official-secret','model':'qwen4:35b'})
    def handle(request):
        assert str(request.url)=='https://soclaas-api.comp.nus.edu.sg/v1/models'
        assert request.headers['authorization']=='Bearer school-secret'
        return httpx.Response(200,json={'data':[
            {'id':'qwen4:35b','context_window':1048576,'soclaas':{'display_name':'Qwen 4','capabilities':['chat']}},
            {'id':'whisper','soclaas':{'capabilities':['audio-transcription']}},
            {'id':'image','soclaas':{'capabilities':['image']}},
            {'id':'reranker','soclaas':{'capabilities':['rerank']}},
            {'id':'embedding','soclaas':{'capabilities':['embedding']}},
            {'id':'unknown'}, {'id':'','soclaas':{'capabilities':['chat']}}
        ],'secret':'school-secret'})
    mock_model_service(monkeypatch,handle)
    response=client.get('/api/models')
    assert response.status_code==200
    assert response.json()=={'provider':'soclaas','models':[{'id':'qwen4:35b','name':'Qwen 4','context_window':1048576}]}
    assert 'secret' not in response.text
    assert client.get('/api/settings').json()['model']=='qwen4:35b'

def test_unsaved_model_key_preview_isolated(client,monkeypatch):
    import httpx
    db.save_settings({'provider':'soclaas','soclaas_key':'saved-school-key','deepseek_key':'saved-official-key','model':'deepseek-v4.1-flash'})
    def handle(request):
        assert str(request.url)=='https://api.deepseek.com/models'
        assert request.headers['authorization']=='Bearer preview-key'
        return httpx.Response(200,json={'data':[{'id':'deepseek-chat'}]})
    mock_model_service(monkeypatch,handle)
    response=client.post('/api/models',json={'provider':'deepseek','api_key':'preview-key'})
    assert response.status_code==200
    assert response.json()['models'][0]['id']=='deepseek-chat'
    assert db.settings()['provider']=='soclaas'
    assert db.settings()['deepseek_key']=='saved-official-key'
    assert 'preview-key' not in str(db.settings())

@pytest.mark.parametrize('case,status',[('html',400),('malformed',400),('empty',400),('denied',502)])
def test_model_list_failures_clear_errors(client,monkeypatch,case,status):
    import httpx
    db.save_settings({'provider':'soclaas','soclaas_key':'school-secret'})
    def handle(request):
        if case=='html': return httpx.Response(200,text='<html>portal</html>')
        if case=='malformed': return httpx.Response(200,json={'data':{}})
        if case=='denied': return httpx.Response(401,json={'error':'invalid Project'})
        return httpx.Response(200,json={'data':[]})
    mock_model_service(monkeypatch,handle)
    r=client.get('/api/models')
    assert r.status_code==status and 'school-secret' not in r.text

def test_models_missing_key_and_invalid_provider(client,monkeypatch):
    monkeypatch.setattr(ai_engine,'environment_key',lambda name:'')
    assert client.get('/api/models?provider=soclaas').status_code==400
    assert client.get('/api/models?provider=untrusted').status_code==422

def test_explicit_project_entry_links():
    from backend.access import project_links
    readme='''[Quick Start](docs/quickstart.md)
    [Live Demo](https://demo.example.com)
    [![Deploy with Vercel](https://vercel.com/button.svg)](https://vercel.com/new/clone?repository-url=https://github.com/owner/repo)
    [![Deploy to Render](https://render.com/images/deploy-to-render-button.svg)](https://render.com/deploy?repo=https://github.com/owner/repo)
    [Deploy now](javascript:alert)
    [Sponsor](https://donate.example.com)
    ![Screenshot](https://images.example.com/a.png)
    '''
    links=project_links(readme,'https://github.com/owner/repo','https://official.example.com')
    assert {link['kind'] for link in links}=={'repository','homepage','docs','demo','deploy'}
    assert any(l['url']=='https://github.com/owner/repo/blob/HEAD/docs/quickstart.md' for l in links)
    assert not any('donate' in l['url'] or 'images.' in l['url'] or l['url'].startswith('javascript:') for l in links)
    assert any(l['url'].startswith('https://render.com/deploy?') for l in links)
    assert not any(l['url'].endswith('.svg') for l in links)

def test_project_without_entry_does_not_invent_deploy_link():
    from backend.access import project_links
    assert project_links('No deployment links','https://github.com/owner/repo')==[{'label':'项目仓库','url':'https://github.com/owner/repo','kind':'repository'}]
    assert not project_links('[Live Demo](https://127.0.0.1)','javascript:alert(1)')

def test_saved_projects_persist_without_changing_production_state(client):
    p=make_project(); db.update(p['id'],**fake_script_data())
    saved=client.patch(f"/api/projects/{p['id']}/saved",json={'saved':True})
    assert saved.status_code==200 and saved.json()['is_saved']
    assert saved.json()['status']=='scripted' and len(saved.json()['script_json'])==8
    assert client.get('/api/projects').json()[0]['is_saved']
    assert not client.patch(f"/api/projects/{p['id']}/saved",json={'saved':False}).json()['is_saved']

def test_daily_discovery_does_not_generate_scripts_by_default(client,monkeypatch):
    p=make_project(); db.update(p['id'],score=90,score_breakdown={'value':90})
    async def scan(module): return {'added':0,'skipped':0,'errors':[]}
    async def forbidden(project): raise AssertionError('编剧不应自动执行')
    monkeypatch.setattr(scanner,'scan',scan); monkeypatch.setattr(ai_engine,'script',forbidden)
    client.post('/api/scan-all'); result=wait_daily(client)
    assert result['report']['scripts']==[] and result['report']['errors']==[]
    assert db.get(p['id'])['status']=='candidate'

@pytest.mark.parametrize('name',['n8n-io/n8n','ToolJet/ToolJet','langgenius/dify'])
def test_general_platforms_do_not_qualify_as_workflows(name):
    import asyncio
    from backend import workflows
    result=asyncio.run(workflows.assess({'full_name':name},'general automation platform',[]))
    assert result['eligible'] is False and result['kind']=='platform'

def test_workflow_requires_actual_run_and_deploy_files(client,monkeypatch):
    import asyncio
    from backend import workflows
    async def complete(system,payload):
        return {'eligible':True,'kind':'workflow','reason':'已有完整链路','input':'RSS订阅','steps':['抓取并筛选文章','合成语音并发布'],'output':'播客RSS','run_entry':'docker-compose.yml','deployment_guide':'README.md'}
    monkeypatch.setattr(ai_engine,'complete',complete)
    repo={'full_name':'test/podcast','html_url':'https://github.com/test/podcast','default_branch':'main'}
    result=asyncio.run(workflows.assess(repo,'evidence',['docker-compose.yml','README.md']))
    assert result['deployment_url']=='https://github.com/test/podcast/blob/main/README.md'
    with pytest.raises(ValueError): asyncio.run(workflows.assess(repo,'no runtime file',['README.md']))

def test_platform_repository_routes_into_important_tools(client,monkeypatch):
    import base64,httpx
    repo={'full_name':'n8n-io/n8n','html_url':'https://github.com/n8n-io/n8n','default_branch':'main','name':'n8n','stargazers_count':1000,'created_at':'2025-01-01T00:00:00Z','description':'general workflow platform','homepage':'https://n8n.io'}
    real_client=httpx.AsyncClient
    def handle(request):
        if request.url.path.endswith('/readme'): return httpx.Response(200,json={'content':base64.b64encode(b'platform documentation '*40).decode()})
        assert '/git/trees/' not in request.url.path
        return httpx.Response(200,json=repo)
    monkeypatch.setattr(scanner,'client',lambda github=False:real_client(transport=httpx.MockTransport(handle)))
    async def heat(readme,name): return {'links':[],'max_views':0}
    monkeypatch.setattr(scanner,'heat',heat)
    monkeypatch.setattr(ai_engine,'config',lambda:('','model'))
    response=client.post('/api/projects/manual',json={'module':'pipeline','text':'https://github.com/n8n-io/n8n'})
    assert response.status_code==201 and response.json()['module']=='tools'
    assert client.get('/api/projects?module=pipeline').json()==[]
    assert len(client.get('/api/projects?module=tools').json())==1
    assert client.post('/api/scan/tools').status_code==422

def test_unverified_pipeline_hidden_and_tools_separate(client):
    db.insert({'module':'pipeline','full_name':'test/unverified','url':'https://github.com/test/unverified'})
    db.insert({'module':'tools','full_name':'test/platform','url':'https://github.com/test/platform'})
    assert client.get('/api/projects?module=pipeline').json()==[]
    assert len(client.get('/api/projects?module=tools').json())==1
    assert client.post('/api/projects/manual',json={'module':'pipeline','text':'a vague platform idea'}).status_code==400

def test_workflow_runtime_file_content_verified():
    import asyncio,base64,httpx
    from backend import workflows
    def handle(request):
        path=request.url.path.rsplit('/',1)[-1]
        content='services:\n  podcast:\n    image: example/podcast:latest\n' if path=='compose.yml' else '# Install\nClone this repository and run docker compose up -d.\n'
        return httpx.Response(200,json={'type':'file','content':base64.b64encode(content.encode()).decode(),'sha':'test-sha','size':len(content)})
    async def run():
        async with httpx.AsyncClient(transport=httpx.MockTransport(handle)) as client:
            return await workflows.verify_files(client,{'full_name':'test/workflow','default_branch':'main'}, {'run_entry':'compose.yml','deployment_guide':'README.md'})
    result=asyncio.run(run())
    assert len(result['evidence_files'])==2 and result['evidence_files'][0]['sha']=='test-sha'

def test_workflow_review_includes_implementation_not_only_entry_names():
    from backend.workflows import relevant_files
    files=['README.md','main.py','src/fetch.py','src/llm.py','.env.template','docker-compose.yml','tests/test_fetch.py']
    selected=relevant_files({'tree':[{'type':'blob','path':p} for p in files]})
    assert {'src/fetch.py','src/llm.py','.env.template','docker-compose.yml'}<=set(selected)
    assert 'tests/test_fetch.py' not in selected
