"""Project entry points explicitly supplied by GitHub metadata or README."""
import ipaddress
import re
from html import unescape
from urllib.parse import urljoin, urlparse

def safe_link(value):
    try:
        parsed=urlparse(unescape(value.strip()))
        if parsed.scheme not in ('http','https') or not parsed.hostname or parsed.username or parsed.password: return None
        if parsed.hostname.lower() in ('localhost','localhost.localdomain') or parsed.hostname.endswith(('.local','.internal')): return None
        try:
            if not ipaddress.ip_address(parsed.hostname).is_global: return None
        except ValueError: pass
        return parsed.geturl()
    except (ValueError,AttributeError): return None

def project_links(readme,repository,homepage=''):
    links=[]; seen=set()
    def add(label,url,kind):
        url=safe_link(url)
        if url and url not in seen:
            seen.add(url); links.append({'label':label,'url':url,'kind':kind})
    add('项目仓库' if 'github.com/' in repository else '项目来源',repository,'repository')
    if homepage: add('官方网站',homepage,'homepage')
    matches=list(re.finditer(r'(?<!!)\[([^\]\n]+)\]\(([^\s)]+)(?:\s+"[^"]*")?\)',readme or ''))
    matches+=list(re.finditer(r'\[\s*!\[([^\]]*)\]\([^)]*\)\s*\]\(([^\s)]+)\)',readme or ''))
    for match in matches:
        label,url=match.groups()
        if re.search(r'sponsor|affiliate|sponsored|discount|赞助|推广|优惠',label,re.I): continue
        if url.startswith('#'): continue
        if not url.startswith(('http://','https://')):
            if not repository.startswith('https://github.com/'): continue
            url=urljoin(repository.rstrip('/')+'/blob/HEAD/',url)
        host=urlparse(url).hostname or ''
        if re.search(r'\.(?:svg|png|jpe?g|gif|webp|ico)(?:$|[?#])',url,re.I): continue
        if re.search(r'vercel\.com/new|render\.com/deploy|railway\.(app|com)/(template|new)|replit\.com/github|gitpod\.io/#',url,re.I) or re.search(r'一键部署|deploy (?:to|on)|deploy now',label,re.I):
            add('部署入口',url,'deploy')
        elif re.search(r'live demo|try (?:it|now)|playground|在线体验|在线演示|立即体验|live preview',label,re.I):
            add('在线体验',url,'demo')
        elif re.search(r'^demo$|^website$|^homepage$|官方网站|项目主页',label,re.I):
            add('项目主页' if label.lower()!='demo' else '在线演示',url,'homepage' if label.lower()!='demo' else 'demo')
        elif re.search(r'quick.?start|getting started|installation|self.host|deployment|documentation|^docs$|部署|快速开始|使用文档',label,re.I):
            if sum(x['kind']=='docs' for x in links)<2: add('部署文档' if re.search(r'部署|install|self.host|deploy',label,re.I) else '使用文档',url,'docs')
        if len(links)>=7: break
    return links
