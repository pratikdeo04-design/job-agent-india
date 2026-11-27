import streamlit as st, sqlite3, json, re, os, hashlib, requests, csv
from datetime import datetime, date
from pathlib import Path
from io import BytesIO

BASE=Path(__file__).parent
DATA=BASE/'data'; DATA.mkdir(exist_ok=True)
DB=DATA/'job_agent.db'
UPLOAD=DATA/'uploads'; UPLOAD.mkdir(exist_ok=True)

TRACKS={
 'Legal':['legal associate','legal analyst','legal executive','legal intern','legal researcher','contract analyst','contract specialist','compliance associate','legal operations','corporate legal','contract management','paralegal','due diligence'],
 'IT & Software':['software developer','java developer','python developer','c++ developer','software engineer','technical support','it analyst','qa engineer','tester','application support','web developer','database trainee'],
 'Corporate & Operations':['operations associate','process associate','business analyst','administrative','documentation executive','project coordinator','business operations','hr operations','research analyst'],
 'Finance & Commerce':['accounts assistant','finance associate','accounting executive','tax associate','audit assistant','financial analyst','banking operations','accounts payable','accounts receivable']}
TRACK_KEYWORDS={k:v for k,v in TRACKS.items()}


def db():
 c=sqlite3.connect(DB); c.row_factory=sqlite3.Row; return c
with db() as c:
 c.execute('''CREATE TABLE IF NOT EXISTS jobs (id INTEGER PRIMARY KEY, title TEXT, company TEXT, location TEXT, url TEXT UNIQUE, description TEXT, source TEXT, posted TEXT, track TEXT, score INTEGER DEFAULT 0, status TEXT DEFAULT 'Discovered', notes TEXT DEFAULT '', created TEXT)''')
 c.execute('''CREATE TABLE IF NOT EXISTS profile (id INTEGER PRIMARY KEY CHECK(id=1), name TEXT, email TEXT, phone TEXT, location TEXT, linkedin TEXT, tracks TEXT, preferences TEXT, profile_text TEXT)''')
 c.execute('INSERT OR IGNORE INTO profile(id,name,email,phone,location,linkedin,tracks,preferences,profile_text) VALUES(1,"","","","","","Legal","{}","")')
 c.execute('''CREATE TABLE IF NOT EXISTS board_sources (id INTEGER PRIMARY KEY, platform TEXT, board TEXT UNIQUE, label TEXT)''')

def get_profile():
 with db() as c: return dict(c.execute('SELECT * FROM profile WHERE id=1').fetchone())
def save_profile(p):
 with db() as c: c.execute('UPDATE profile SET name=?,email=?,phone=?,location=?,linkedin=?,tracks=?,preferences=?,profile_text=? WHERE id=1',(p['name'],p['email'],p['phone'],p['location'],p['linkedin'],p['tracks'],p['preferences'],p['profile_text']))
def clean(s): return re.sub(r'\s+',' ',str(s or '')).strip()
def score_job(title,desc,tracks,profile_text):
 text=(title+' '+desc).lower(); pts=0; hits=[]
 for track in tracks:
  for kw in TRACKS.get(track,[]):
   if kw in text: pts+=4; hits.append(kw)
 pwords=set(re.findall(r'[a-z0-9+#.]{3,}',profile_text.lower()))
 jwords=set(re.findall(r'[a-z0-9+#.]{3,}',text))
 overlap=len(pwords&jwords)
 pts+=min(40,overlap*2)
 return min(100,pts),list(dict.fromkeys(hits))
def add_job(j):
 p=get_profile(); tracks=[x for x in p['tracks'].split(',') if x]; sc,_=score_job(j.get('title',''),j.get('description',''),tracks,p.get('profile_text',''))
 with db() as c:
  c.execute('INSERT OR IGNORE INTO jobs(title,company,location,url,description,source,posted,track,score,status,notes,created) VALUES(?,?,?,?,?,?,?,?,?,?,?,?)',(clean(j.get('title')),clean(j.get('company')),clean(j.get('location')),clean(j.get('url')),clean(j.get('description')),clean(j.get('source')),clean(j.get('posted')),','.join(tracks),sc,'Discovered','',datetime.now().isoformat()))
def fetch_greenhouse(board):
 r=requests.get(f'https://boards-api.greenhouse.io/v1/boards/{board}/jobs?content=true',timeout=20); r.raise_for_status(); data=r.json(); out=[]
 for x in data.get('jobs',[]): out.append({'title':x.get('title'),'company':board,'location':(x.get('location') or {}).get('name',''),'url':x.get('absolute_url'),'description':x.get('content',''),'source':'Greenhouse','posted':x.get('updated_at','')})
 return out
def fetch_lever(board):
 r=requests.get(f'https://api.lever.co/v0/postings/{board}?mode=json',timeout=20); r.raise_for_status(); out=[]
 for x in r.json(): out.append({'title':x.get('text'),'company':board,'location':(x.get('categories') or {}).get('location',''),'url':x.get('hostedUrl'),'description':x.get('descriptionPlain',''),'source':'Lever','posted':x.get('createdAt','')})
 return out
def fetch_free_feeds():
 out=[]; errors=[]
 # Arbeitnow public feed
 try:
  r=requests.get('https://www.arbeitnow.com/api/job-board-api',timeout=25,headers={'User-Agent':'JobAgentIndia/2.0'}); r.raise_for_status()
  for x in r.json().get('data',[]):
   out.append({'title':x.get('title'),'company':x.get('company_name'),'location':x.get('location',''),'url':x.get('url'),'description':x.get('description',''),'source':'Arbeitnow','posted':x.get('created_at','')})
 except Exception as e: errors.append('Arbeitnow: '+str(e))
 # Remotive public remote jobs feed
 try:
  r=requests.get('https://remotive.com/api/remote-jobs',params={'limit':100},timeout=25,headers={'User-Agent':'JobAgentIndia/2.0'}); r.raise_for_status()
  for x in r.json().get('jobs',[]):
   out.append({'title':x.get('title'),'company':x.get('company_name'),'location':x.get('candidate_required_location','Remote'),'url':x.get('url'),'description':x.get('description',''),'source':'Remotive','posted':x.get('publication_date','')})
 except Exception as e: errors.append('Remotive: '+str(e))
 return out,errors

st.set_page_config(page_title='Job Agent India',page_icon='🧭',layout='wide',initial_sidebar_state='collapsed')
st.markdown('''<style>
.block-container { padding-top: 1rem; padding-bottom: 5rem; padding-left: max(1rem, env(safe-area-inset-left)); padding-right: max(1rem, env(safe-area-inset-right)); max-width: 1200px; }
button, [role=button] { min-height: 44px !important; }
input, textarea, select { font-size: 16px !important; }
[data-testid="stDataFrame"] { overflow-x: auto; }
@media (max-width: 768px) {
 .block-container { padding-left: .8rem; padding-right: .8rem; padding-top: .7rem; }
 h1 { font-size: 1.65rem !important; } h2 { font-size: 1.35rem !important; } h3 { font-size: 1.15rem !important; }
 [data-testid="stHorizontalBlock"] { flex-wrap: wrap !important; gap: .6rem !important; }
 [data-testid="column"] { min-width: min(100%, 280px) !important; flex: 1 1 100% !important; }
 [data-testid="stMetric"] { padding: .5rem !important; }
 [data-testid="stDataFrame"] { font-size: .85rem; }
 [data-testid="stSidebar"] { width: 85vw !important; }
}
</style>''', unsafe_allow_html=True)
st.title('🧭 Job Agent India')
st.caption('Local-first job discovery, matching, document preparation and application tracking. Initial build: public Greenhouse/Lever boards + manual listings.')
nav=st.sidebar.radio('Navigation',['Dashboard','Candidate Profile','Job Sources','Discover Jobs','Job Tracker','Application Pack','Free Job Feeds','Settings & Safety'])
st.caption('Mobile-friendly layout • Use the menu ☰ to navigate on your phone')

if nav=='Candidate Profile':
 p=get_profile(); st.subheader('Candidate profile')
 with st.form('profile'):
  name=st.text_input('Full name',p['name']); email=st.text_input('Email',p['email']); phone=st.text_input('Phone',p['phone']); loc=st.text_input('Location',p['location']); linkedin=st.text_input('LinkedIn URL',p['linkedin'])
  track_options=list(TRACKS.keys()); selected=st.multiselect('Career tracks',track_options,[x for x in p['tracks'].split(',') if x in track_options])
  prefs=st.text_area('Job preferences (salary, cities, work mode, exclusions)',p['preferences'])
  proftext=st.text_area('Verified profile content: education, internships, skills, projects, experience',p['profile_text'],height=220)
  if st.form_submit_button('Save profile'):
   save_profile({'name':name,'email':email,'phone':phone,'location':loc,'linkedin':linkedin,'tracks':','.join(selected),'preferences':prefs,'profile_text':proftext}); st.success('Profile saved.')
 st.markdown('### Resume uploads')
 f=st.file_uploader('Upload master resume (PDF/DOCX/TXT)',type=['pdf','docx','txt'])
 if f:
  path=UPLOAD/f.name; path.write_bytes(f.getvalue()); st.success(f'Saved locally: {path.name}')
  st.caption('Upload storage is local to this project folder. This MVP does not transmit uploaded files to an AI provider.')

elif nav=='Job Sources':
 st.subheader('Add public ATS board sources')
 st.markdown('Add a **Greenhouse board slug** or **Lever company slug**. This does not search all companies automatically; it retrieves listings from the boards you add.')
 with st.form('source'):
  platform=st.selectbox('Platform',['Greenhouse','Lever']); board=st.text_input('Board / company slug',placeholder='e.g. stripe'); label=st.text_input('Display label (optional)')
  if st.form_submit_button('Add source') and board.strip():
   with db() as c:
    try: c.execute('INSERT INTO board_sources(platform,board,label) VALUES(?,?,?)',(platform,board.strip(),label.strip() or board.strip())); st.success('Source added.')
    except sqlite3.IntegrityError: st.warning('This board slug is already added.')
 with db() as c: rows=c.execute('SELECT * FROM board_sources ORDER BY platform,board').fetchall()
 if rows:
  st.dataframe([dict(x) for x in rows],use_container_width=True,hide_index=True)
  rem=st.selectbox('Remove source',[(x['id'],x['platform']+': '+x['board']) for x in rows],format_func=lambda z:z[1])
  if st.button('Remove selected source'):
   with db() as c: c.execute('DELETE FROM board_sources WHERE id=?',(rem[0],)); st.rerun()

elif nav=='Discover Jobs':
 st.subheader('Discover jobs from configured boards')
 with db() as c: sources=c.execute('SELECT * FROM board_sources').fetchall()
 if not sources: st.info('Add Greenhouse or Lever board slugs under Job Sources first.')
 if st.button('Fetch listings from all configured sources',type='primary',disabled=not sources):
  total=0; errors=[]; prog=st.progress(0)
  for i,s in enumerate(sources):
   try:
    jobs=fetch_greenhouse(s['board']) if s['platform']=='Greenhouse' else fetch_lever(s['board'])
    for j in jobs: j['company']=s['label'] or s['board']; add_job(j)
    total+=len(jobs)
   except Exception as e: errors.append(f"{s['platform']} / {s['board']}: {e}")
   prog.progress((i+1)/len(sources))
  st.success(f'Fetched {total} listing records. Existing URL duplicates were ignored.')
  if errors: st.warning('\n'.join(errors))
 st.markdown('### Add a job manually')
 with st.form('manual'):
  title=st.text_input('Job title'); company=st.text_input('Company'); location=st.text_input('Location'); url=st.text_input('Job URL'); desc=st.text_area('Description',height=160); posted=st.text_input('Posting date (optional)')
  if st.form_submit_button('Add job'):
   if url.strip(): add_job({'title':title,'company':company,'location':location,'url':url,'description':desc,'source':'Manual','posted':posted}); st.success('Added if URL was not already in tracker.')
   else: st.error('Job URL is required for duplicate protection.')

elif nav=='Job Tracker':
 st.subheader('Application tracker')
 with db() as c: rows=c.execute('SELECT * FROM jobs ORDER BY score DESC,created DESC').fetchall()
 if rows:
  statuses=['Discovered','Shortlisted','Preparing application','Awaiting approval','Applied','Email sent','Application verified','Follow-up scheduled','Recruiter response','Interview scheduled','Assessment','Rejected','Withdrawn','Offer received','Closed']
  status_filter=st.multiselect('Filter statuses',statuses,default=statuses[:5]+['Applied','Email sent','Interview scheduled'])
  query=st.text_input('Search company, title or description')
  filtered=[dict(r) for r in rows if r['status'] in status_filter and (not query or query.lower() in (r['title']+' '+r['company']+' '+r['description']).lower())]
  st.dataframe([{k:r[k] for k in ['id','title','company','location','source','posted','score','status','url']} for r in filtered],use_container_width=True,hide_index=True)
  ids=[r['id'] for r in filtered]
  if ids:
   selected=st.selectbox('Select job to update',ids,format_func=lambda id:next((f"#{id} — {r['title']} @ {r['company']}" for r in filtered if r['id']==id),str(id)))
   r=next(x for x in filtered if x['id']==selected)
   st.markdown(f"**{r['title']} — {r['company']}**")
   st.markdown(f"[Open job listing]({r['url']})")
   st.write(r['description'][:4000])
   with st.form('update'):
    newstatus=st.selectbox('Status',statuses,statuses.index(r['status']) if r['status'] in statuses else 0); notes=st.text_area('Notes',r['notes']);
    if st.form_submit_button('Update record'):
     with db() as c: c.execute('UPDATE jobs SET status=?,notes=? WHERE id=?',(newstatus,notes,selected)); st.success('Updated.'); st.rerun()
  csvdata='\n'.join([','.join(['id','title','company','location','url','score','status'])]+[','.join('"'+str(r[k]).replace('"','""')+'"' for k in ['id','title','company','location','url','score','status']) for r in filtered])
  st.download_button('Export filtered tracker CSV',csvdata,'applications.csv','text/csv')
 else: st.info('No jobs yet. Configure sources or add jobs manually.')

elif nav=='Application Pack':
 st.subheader('Generate a tailored application pack')
 with db() as c: rows=c.execute('SELECT * FROM jobs ORDER BY score DESC').fetchall()
 if not rows: st.info('Add or discover jobs first.')
 else:
  jobs=[dict(r) for r in rows]; sel=st.selectbox('Select job',jobs,format_func=lambda j:f"{j['title']} — {j['company']} (match {j['score']}%)")
  p=get_profile(); textprof=p['profile_text']; desc=sel['description']
  common=set(re.findall(r'[a-zA-Z][a-zA-Z0-9+#.]{3,}',desc.lower())) & set(re.findall(r'[a-zA-Z][a-zA-Z0-9+#.]{3,}',textprof.lower()))
  st.write('Potential overlapping keywords:',', '.join(sorted(common)[:80]) or 'No overlap found')
  st.warning('This simple local generator uses verified profile text and keywords; review all content before sending. It does not make AI model calls.')
  resume=st.text_area('Resume/profile content to use',textprof,height=180)
  if st.button('Generate application pack'):
   jobwords=set(re.findall(r'[a-zA-Z][a-zA-Z0-9+#.]{3,}',desc.lower())); profwords=set(re.findall(r'[a-zA-Z][a-zA-Z0-9+#.]{3,}',resume.lower())); missing=sorted(jobwords-profwords)
   relevant=sorted(jobwords & profwords)
   cover=f"Dear Hiring Team,\n\nI am interested in the {sel['title']} opportunity at {sel['company']}. My background includes the experience, education and skills described in my profile, and I am keen to apply them in this role.\n\n{resume[:1800]}\n\nI would welcome the opportunity to discuss my application. Thank you for your consideration.\n\nRegards,\n{p['name']}"
   email=f"Subject: Application for {sel['title']} – {sel['company']}\n\nDear Hiring Team,\n\nI am writing to apply for the {sel['title']} position at {sel['company']}. I have attached my resume for your consideration and would appreciate the opportunity to discuss the role.\n\nRegards,\n{p['name']}\n{p['email']}\n{p['phone']}"
   pack=f"APPLICATION PACK\nRole: {sel['title']}\nCompany: {sel['company']}\nListing: {sel['url']}\n\nCOVER LETTER\n{cover}\n\nEMAIL DRAFT\n{email}\n\nMATCHED KEYWORDS (check they accurately describe you):\n{', '.join(relevant)}\n\nOTHER JOB DESCRIPTION TERMS (do not add unless true):\n{', '.join(missing[:100])}\n"
   st.text_area('Editable application pack',pack,height=600)
   st.download_button('Download application pack TXT',pack,f"application_{sel['company']}_{sel['title']}.txt".replace('/','_'),'text/plain')
   st.caption('Drafts are templates, not AI-generated claims. Verify every statement and tailor before sending.')

elif nav=='Free Job Feeds':
 st.subheader('Free public job feeds')
 st.caption('Fetches publicly accessible listings from free feeds. Results can be broad and may include roles outside India; review each listing and eligibility.')
 if st.button('Fetch jobs from free feeds',type='primary'):
  feed,errs=fetch_free_feeds(); p=get_profile(); tracks=[x for x in p['tracks'].split(',') if x]; prefs=(p['preferences'] or '').lower()
  # Filter broadly by selected track and profile terms, but include all fetched listings for review.
  progress=st.progress(0); n=0
  for i,j in enumerate(feed):
   if j.get('url'): add_job(j); n+=1
   progress.progress((i+1)/max(1,len(feed)))
  st.success(f'Processed {n} listings. Duplicate links are ignored.')
  if errs: st.warning('Some feeds could not be reached: '+ ' | '.join(errs))
 with db() as c: recent=c.execute('SELECT title,company,location,source,score,status,url FROM jobs ORDER BY created DESC LIMIT 100').fetchall()
 if recent: st.dataframe([dict(r) for r in recent],use_container_width=True,hide_index=True)
 st.markdown('**Sources:** Arbeitnow and Remotive public feeds. Availability, freshness, and feed policies may change. No scraping of login-protected job boards is performed.')

elif nav=='Dashboard':
 p=get_profile()
 with db() as c: rows=c.execute('SELECT * FROM jobs').fetchall()
 total=len(rows); applied=sum(1 for r in rows if r['status'] in ['Applied','Email sent','Application verified','Follow-up scheduled','Recruiter response','Interview scheduled','Assessment','Offer received']); interviews=sum(1 for r in rows if r['status']=='Interview scheduled'); high=sum(1 for r in rows if r['score']>=80)
 a,b,d,e=st.columns(4); a.metric('Jobs collected',total); b.metric('High matches ≥80',high); d.metric('Applications tracked',applied); e.metric('Interviews',interviews)
 st.subheader('Top matches')
 if rows: st.dataframe([dict(r) for r in sorted(rows,key=lambda r:r['score'],reverse=True)[:10]],use_container_width=True,hide_index=True)
 else: st.info('Start by adding public ATS sources or manually adding jobs under Discover Jobs.')
 st.markdown('### Quick start')
 st.markdown('1. Add your verified candidate information under **Candidate Profile**.\n2. Add company Greenhouse or Lever board slugs under **Job Sources**.\n3. Fetch listings under **Discover Jobs**.\n4. Review matches and update statuses under **Job Tracker**.\n5. Generate application drafts under **Application Pack**.')

else:
 st.subheader('Settings & safety')
 st.markdown('**Version 2 safety design:** public feed collection (Arbeitnow/Remotive), configured ATS boards, manual listings, matching, tracking and application-pack drafts. No automatic emails are sent and no application form is submitted.')
 st.markdown('**Planned modules:** resume document tailoring, follow-up reminders, recruiter research, optional AI provider integration and permitted browser form automation with user review.')
 st.markdown('**Free service limits:** public ATS endpoints may change or impose limits. Job boards may restrict automated access. This app does not bypass CAPTCHA, logins, MFA or access restrictions.')
 if st.button('Recalculate match scores for all jobs'):
  p=get_profile(); tracks=[x for x in p['tracks'].split(',') if x]
  with db() as c:
   rows=c.execute('SELECT id,title,description FROM jobs').fetchall()
   for r in rows: sc,_=score_job(r['title'],r['description'],tracks,p['profile_text']); c.execute('UPDATE jobs SET score=?,track=? WHERE id=?',(sc,','.join(tracks),r['id']))
  st.success('Scores recalculated.')

st.sidebar.caption('Local project storage: ./data')
