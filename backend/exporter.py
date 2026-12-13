import hashlib
import json
import zipfile
from pathlib import Path
from . import database as db
from .scanner import fetch_public

def folder(p):
    path=db.WORKSPACE/'packages'/('project_'+str(p['id']))
    path.mkdir(parents=True,exist_ok=True)
    return path

def voiceover(p):
    return '\n'.join(s['voiceover_clean'] for s in p['script_json'])+'\n'

async def export(p):
    path=folder(p); (path/'media_assets').mkdir(exist_ok=True); (path/'audio').mkdir(exist_ok=True)
    assets=[]; failures=[]
    for url in p['media_urls_json']:
        try:
            content,ct=await fetch_public(url)
            ext={'image/png':'.png','image/jpeg':'.jpg','image/gif':'.gif','image/webp':'.webp'}.get(ct.split(';')[0])
            if not ext: raise ValueError('不是支持的图片格式')
            name=hashlib.sha256(url.encode()).hexdigest()[:16]+ext
            (path/'media_assets'/name).write_bytes(content)
            assets.append({'source':url,'path':'media_assets/'+name})
        except Exception: failures.append(url)
    duration=sum(a['duration_seconds'] for a in p['audio_json'])
    lengths=[max(1,len(s['voiceover_clean'])) for s in p['script_json']]
    timeline=[]; elapsed=0
    for i,(scene,length) in enumerate(zip(p['script_json'],lengths)):
        track=next((a for a in p['audio_json'] if a.get('scene_index')==i),None)
        end=elapsed+(track['duration_seconds'] if track else duration*length/sum(lengths))
        timeline.append({'scene_index':i,'start_seconds':round(elapsed,3),'end_seconds':round(end,3),'timing_source':'uploaded_scene_audio' if track else 'estimated_by_text_length','requires_manual_alignment':not bool(track)})
        elapsed=end
    data={'schema_version':'1.0','project_id':p['id'],'project':p['full_name'],'source_url':p['url'],'module':p['module'],'generated_at':db.now(),'status':'ready_for_render','exploration':p['exploration_json'],'scenes':p['script_json'],'sentence_timing':timeline,'titles':p['titles_json'],'score':p['score_breakdown'],'video_heat':p['video_heat_json'],'assets':assets,'asset_download_failures':failures,'audio':p['audio_json'],'render_targets':[{'aspect_ratio':'16:9','width':1920,'height':1080},{'aspect_ratio':'9:16','width':1080,'height':1920}],'render_note':'下游渲染器尚未接入；请核验素材授权。'}
    (path/'package.json').write_text(json.dumps(data,ensure_ascii=False,indent=2),encoding='utf-8')
    (path/'voiceover_clean.txt').write_text(voiceover(p),encoding='utf-8')
    copy='\n'.join('# '+t for t in p['titles_json'])+'\n\n## 简介\n'+p['hook']+'\n\n来源：'+p['url']+'\n\n## 置顶评论\n项目链接见简介，请先核对部署成本与开源许可。\n'
    (path/'publish_copy.md').write_text(copy,encoding='utf-8')
    archive=path.parent/(path.name+'.zip')
    with zipfile.ZipFile(archive,'w',zipfile.ZIP_DEFLATED) as z:
        for f in path.rglob('*'):
            relative=f.relative_to(path).as_posix()
            if relative.startswith('audio/') and relative not in {a['path'] for a in p['audio_json']}: continue
            if relative.startswith('media_assets/') and relative not in {a['path'] for a in assets}: continue
            if f.is_file(): z.write(f,f.relative_to(path))
    return archive, failures
