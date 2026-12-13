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
    return db.insert({'module':'pipeline','full_name':'test/workflow','source_type':'manual_url','url':'https://github.com/test/workflow','readme_excerpt':'说明'*400})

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
