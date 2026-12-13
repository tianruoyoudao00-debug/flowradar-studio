import asyncio
import base64
import ipaddress
import os
import re
import socket
from datetime import datetime, timezone, timedelta
from urllib.parse import urljoin, urlparse
import httpx
from . import database as db
from . import ai_engine, workflows

def client(github=False):
    headers={'User-Agent':'FlowRadar-Studio/1.0'}
    if github:
        token=db.settings().get('github_token') or os.getenv('GITHUB_TOKEN')
        if token: headers['Authorization']='Bearer '+token
    return httpx.AsyncClient(headers=headers,timeout=25,follow_redirects=False)

async def public_url(url):
    p=urlparse(url)
    if p.scheme!='https' or not p.hostname or p.username or p.password or p.port not in (None,443):
        raise ValueError('仅支持公开 HTTPS 资源')
    infos=await asyncio.to_thread(socket.getaddrinfo,p.hostname,443)
    if not infos or any(not ipaddress.ip_address(i[4][0]).is_global for i in infos):
        raise ValueError('禁止访问本地或私有网络')
    return url

async def fetch_public(url, limit=8*1024*1024):
    for _ in range(4):
        await public_url(url)
        async with client() as c:
            async with c.stream('GET',url) as r:
                if r.is_redirect:
                    url=urljoin(url,r.headers['location']); continue
                r.raise_for_status()
                chunks=[]; size=0
                async for chunk in r.aiter_bytes():
                    size+=len(chunk)
                    if size>limit: raise ValueError('远程资源超过大小限制')
                    chunks.append(chunk)
                return b''.join(chunks),r.headers.get('content-type','')
    raise ValueError('资源重定向次数过多')

async def heat(readme,name):
    links=list(dict.fromkeys(re.findall(r'https?://(?:www\.)?(?:youtube\.com|youtu\.be|bilibili\.com|tiktok\.com|douyin\.com)[^\s<>\)\]\"\']+',readme)))[:8]
    result={'links':links,'videos':[],'max_views':0,'search_status':'unknown','errors':[]}
    async with client() as c:
        for link in links:
            try:
                bv=re.search(r'BV[0-9A-Za-z]+',link)
                if bv:
                    r=await c.get('https://api.bilibili.com/x/web-interface/view',params={'bvid':bv.group()}); r.raise_for_status()
                    body=r.json()
                    if body.get('code')!=0: raise ValueError('平台未返回可用数据')
                    d=body['data']; result['videos'].append({'url':link,'title':d['title'],'views':d['stat']['view'],'likes':d['stat']['like'],'favorites':d['stat']['favorite']})
                elif 'youtu' in link:
                    content,_=await fetch_public(link)
                    page=content.decode('utf-8',errors='replace')
                    match=re.search(r'"viewCount"\s*:\s*"(\d+)"',page)
                    title=re.search(r'<title>(.*?)</title>',page,re.S)
                    if match: result['videos'].append({'url':link,'views':int(match.group(1)),'title':title.group(1) if title else ''})
                    else: result['errors'].append('YouTube 未公开可解析的播放量')
            except Exception:
                result['errors'].append('直链热度暂不可用：'+link)
        try:
            r=await c.get('https://api.bilibili.com/x/web-interface/search/type',params={'search_type':'video','keyword':name,'page':1}); r.raise_for_status()
            body=r.json()
            if body.get('code')!=0: raise ValueError('搜索被平台限制')
            data=body.get('data',{}); result['related_count']=data.get('numResults',0)
            for v in data.get('result',[])[:10]:
                play=str(v.get('play',0)); views=int(float(play.replace('万',''))*(10000 if '万' in play else 1))
                result['videos'].append({'url':v.get('arcurl',''),'title':re.sub('<[^>]+>','',v.get('title','')),'views':views})
            result['search_status']='ok'
        except Exception:
            result['errors'].append('B站搜索受限或不可用，蓝海判断待验证')
    result['max_views']=max([v['views'] for v in result['videos']] or [0])
    return result

async def repository(full_name,module,source='manual_url',channel='手动投喂'):
    if not re.fullmatch(r'[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+',full_name): raise ValueError('GitHub 仓库地址无效')
    with db.connect() as con:
        if con.execute('SELECT 1 FROM projects WHERE full_name=?',(full_name,)).fetchone(): return None
    if re.search(r'awesome-|roadmap|interview',full_name,re.I): raise ValueError('已过滤纯文档合集')
    assessment={}
    async with client(True) as c:
        r=await c.get('https://api.github.com/repos/'+full_name); r.raise_for_status(); repo=r.json()
        r=await c.get('https://api.github.com/repos/'+full_name+'/readme'); r.raise_for_status()
        readme=base64.b64decode(r.json()['content']).decode('utf-8',errors='replace')
        if module=='pipeline':
            files=[]
            if full_name.lower() not in workflows.PLATFORMS:
                r=await c.get('https://api.github.com/repos/'+full_name+'/git/trees/'+repo['default_branch'],params={'recursive':'1'}); r.raise_for_status()
                files=workflows.relevant_files(r.json())
            assessment=await workflows.assess(repo,readme,files)
            if assessment['eligible']:
                assessment=await workflows.verify_files(c,repo,assessment)
            if not assessment['eligible']:
                if assessment.get('kind') in ('platform','framework','component'):
                    module='tools'
                else: raise ValueError('不符合完整工作流标准：'+assessment.get('reason','证据不足'))
    if len(readme)<400: raise ValueError('README 少于四百字符，已过滤空壳项目')
    urls=re.findall(r'!\[[^\]]*\]\(([^\s)]+)',readme)+re.findall(r'<img[^>]+src=[\"\']([^\"\']+)',readme,re.I)
    raw='https://raw.githubusercontent.com/'+full_name+'/'+repo['default_branch']+'/'
    media=[urljoin(raw,u) if not u.startswith('http') else u.replace('github.com/','raw.githubusercontent.com/').replace('/blob/','/') for u in urls]
    video=await heat(readme,repo['name'])
    age=max(1,(datetime.now(timezone.utc)-datetime.fromisoformat(repo['created_at'].replace('Z','+00:00'))).days)
    project=dict(module=module,source_type=source,source_channel=channel,full_name=full_name,url=repo['html_url'],stars=repo['stargazers_count'],star_velocity=round(repo['stargazers_count']/age,2),readme_excerpt=readme[:22000],media_urls_json=list(dict.fromkeys(media))[:12],has_video_platform=int(bool(video['links'])),video_max_views=video['max_views'],video_heat_json=video,hook=repo.get('description') or '待评估',cons_warning='尚未进行智能评估，请核对部署成本与许可。')
    project['homepage']=repo.get('homepage') or ''
    project['workflow_json']=assessment
    if ai_engine.config()[0]:
        try: project.update(await ai_engine.score(project))
        except Exception: project['cons_warning']='智能评分未完成，可在项目中重试；请核对部署成本与许可。'
    return db.insert(project)

async def scan(module):
    s=db.settings(); names=[]; errors=[]
    async with client(True) as c:
        if module=='trending':
            for since in ('daily','weekly'):
                try:
                    async with client() as web:
                        r=await web.get('https://github.com/trending',params={'since':since}); r.raise_for_status()
                    for article in re.findall(r'<article\b[^>]*>(.*?)</article>',r.text,re.S):
                        heading=re.search(r'<h2\b[^>]*>(.*?)</h2>',article,re.S)
                        match=re.search(r'href="/([A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+)"',heading.group(1)) if heading else None
                        if match: names.append((match.group(1),'Trending '+since))
                except Exception: errors.append('Trending '+since+' 抓取失败')
            date=(datetime.now(timezone.utc)-timedelta(days=30)).date().isoformat()
            queries=['created:>'+date+' stars:>200 archived:false']
        else:
            queries=s.get('pipeline_queries') or workflows.QUERIES
        for q in queries:
            try:
                r=await c.get('https://api.github.com/search/repositories',params={'q':q,'sort':'stars','per_page':8}); r.raise_for_status()
                names += [(x['full_name'],'Search: '+q) for x in r.json()['items']]
            except Exception: errors.append('GitHub 搜索失败（可能达到限流）：'+q)
    added=0; skipped=0; tools_added=0; reviewed=0; seen=set()
    limit=s.get('scan_limit',8)
    for name,channel in names:
        if name in seen: continue
        seen.add(name)
        with db.connect() as con:
            known=con.execute('SELECT 1 FROM projects WHERE full_name=?',(name,)).fetchone()
        if known:
            skipped+=1
            continue
        if added>=limit or reviewed>=max(16,limit*3): break
        reviewed+=1
        try:
            item=await repository(name,module,'auto_radar',channel)
            if item and item.get('module',module)==module: added+=1
            elif item: tools_added+=1
            else: skipped+=1
        except ValueError: skipped+=1
        except Exception: errors.append('仓库读取失败：'+name)
    return {'added':added,'skipped':skipped,'tools_added':tools_added,'reviewed':reviewed,'errors':errors}
