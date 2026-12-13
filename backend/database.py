import json
import os
import sqlite3
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
WORKSPACE = Path(os.environ.get('FLOWRADAR_WORKSPACE', ROOT / 'workspace'))
JSON_FIELDS = {'score_breakdown': {}, 'video_heat_json': {}, 'media_urls_json': [], 'exploration_json': {}, 'script_json': [], 'titles_json': [], 'qa_warnings_json': [], 'workflow_json': {}}

def now():
    return datetime.now(timezone.utc).isoformat()

def connect():
    WORKSPACE.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(WORKSPACE / 'studio.db', timeout=30)
    con.row_factory = sqlite3.Row
    con.execute('PRAGMA journal_mode=WAL')
    return con

def init():
    with connect() as c:
        c.executescript('''
        CREATE TABLE IF NOT EXISTS projects (
          id INTEGER PRIMARY KEY AUTOINCREMENT, module TEXT NOT NULL, source_type TEXT,
          full_name TEXT UNIQUE NOT NULL, url TEXT NOT NULL, source_channel TEXT,
          stars INTEGER DEFAULT 0, star_velocity REAL DEFAULT 0, deploy_level TEXT DEFAULT '',
          score INTEGER DEFAULT 0, score_breakdown TEXT DEFAULT '{}', hook TEXT DEFAULT '',
          monetization TEXT DEFAULT '', cons_warning TEXT DEFAULT '', has_video_platform INTEGER DEFAULT 0,
          video_max_views INTEGER DEFAULT 0, video_heat_json TEXT DEFAULT '{}', readme_excerpt TEXT,
          media_urls_json TEXT DEFAULT '[]', status TEXT DEFAULT 'candidate', exploration_json TEXT DEFAULT '{}',
          script_json TEXT DEFAULT '[]', titles_json TEXT DEFAULT '[]', qa_warnings_json TEXT DEFAULT '[]',
          published_url TEXT DEFAULT '', review_notes TEXT DEFAULT '', audio_json TEXT DEFAULT '[]',
          created_at TEXT, updated_at TEXT);
        CREATE TABLE IF NOT EXISTS settings (key TEXT PRIMARY KEY, value TEXT);
        CREATE TABLE IF NOT EXISTS jobs (id TEXT PRIMARY KEY, module TEXT, state TEXT, report TEXT,
          created_at TEXT, updated_at TEXT);
        ''')
        columns={row['name'] for row in c.execute('PRAGMA table_info(projects)')}
        for name,definition in (('homepage',"TEXT DEFAULT ''"),('is_saved','INTEGER DEFAULT 0'),('workflow_json',"TEXT DEFAULT '{}'")):
            if name not in columns: c.execute(f'ALTER TABLE projects ADD COLUMN {name} {definition}')

def decode(row):
    if row is None:
        return None
    d = dict(row)
    for key, default in {**JSON_FIELDS, 'audio_json': []}.items():
        d[key] = json.loads(d.get(key) or json.dumps(default))
    from .access import project_links
    d['access_links']=project_links(d.get('readme_excerpt') or '',d.get('url') or '',d.get('homepage') or '')
    from .access import safe_link
    workflow=d.get('workflow_json',{})
    for field,label,kind in (('deployment_url','部署说明','deploy_docs'),('run_entry_url','运行入口文件','run_file')):
        link=safe_link(workflow.get(field,''))
        if link and not any(x['url']==link for x in d['access_links']):
            d['access_links'].insert(1,{'label':label,'url':link,'kind':kind})
    d['is_saved']=bool(d.get('is_saved'))
    return d

def get(pid):
    with connect() as c:
        return decode(c.execute('SELECT * FROM projects WHERE id=?', (pid,)).fetchone())

def update(pid, **fields):
    fields['updated_at'] = now()
    for key in fields:
        if key in JSON_FIELDS or key == 'audio_json':
            fields[key] = json.dumps(fields[key], ensure_ascii=False)
    with connect() as c:
        c.execute('UPDATE projects SET '+','.join(k+'=?' for k in fields)+' WHERE id=?', [*fields.values(), pid])
    return get(pid)

def insert(data):
    data = {**data, 'created_at': now(), 'updated_at': now()}
    for key in data:
        if key in JSON_FIELDS:
            data[key] = json.dumps(data[key], ensure_ascii=False)
    with connect() as c:
        cur = c.execute('INSERT INTO projects ('+','.join(data)+') VALUES ('+','.join('?' for _ in data)+')', list(data.values()))
    return get(cur.lastrowid)

def settings():
    with connect() as c:
        return {r['key']: json.loads(r['value']) for r in c.execute('SELECT * FROM settings')}

def save_settings(data):
    with connect() as c:
        for k, v in data.items():
            c.execute('INSERT OR REPLACE INTO settings VALUES (?,?)', (k, json.dumps(v)))
