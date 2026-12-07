import contextlib,json,sqlite3,time,uuid
from pathlib import Path


def encoded(value):return json.dumps(value,ensure_ascii=False,allow_nan=False,separators=(',',':'))

class Store:
    def __init__(self,path):
        self.path=Path(path);self.path.parent.mkdir(parents=True,exist_ok=True)
        with self.db() as c:
            c.executescript('''
            PRAGMA journal_mode=WAL;
            CREATE TABLE IF NOT EXISTS state(key TEXT PRIMARY KEY,payload TEXT NOT NULL,updated REAL NOT NULL);
            CREATE TABLE IF NOT EXISTS cache(key TEXT PRIMARY KEY,payload TEXT NOT NULL,expires REAL NOT NULL);
            CREATE TABLE IF NOT EXISTS symbols(symbol TEXT PRIMARY KEY,name TEXT,exchange TEXT,kind TEXT,payload TEXT,updated REAL);
            CREATE INDEX IF NOT EXISTS symbols_kind ON symbols(kind,exchange);
            CREATE TABLE IF NOT EXISTS details(symbol TEXT PRIMARY KEY,payload TEXT,updated REAL);
            CREATE TABLE IF NOT EXISTS changes(seq INTEGER PRIMARY KEY AUTOINCREMENT,kind TEXT,key TEXT,payload TEXT);
            CREATE TABLE IF NOT EXISTS jobs(id TEXT PRIMARY KEY,action TEXT,status TEXT,request TEXT,payload TEXT,priority INTEGER,created REAL,updated REAL);
            CREATE TABLE IF NOT EXISTS forecasts(symbol TEXT,session TEXT,model TEXT,maturity TEXT,expected REAL,entry REAL,exit REAL,actual REAL,payload TEXT,PRIMARY KEY(symbol,session,model));
            ''')
    @contextlib.contextmanager
    def db(self):
        c=sqlite3.connect(self.path,timeout=20);c.row_factory=sqlite3.Row
        try:yield c;c.commit()
        except BaseException:c.rollback();raise
        finally:c.close()
    def get(self,key,default=None):
        with self.db() as c:r=c.execute('SELECT payload FROM state WHERE key=?',(key,)).fetchone()
        return json.loads(r['payload']) if r else default
    def set(self,key,value):
        with self.db() as c:c.execute('INSERT INTO state VALUES(?,?,?) ON CONFLICT(key) DO UPDATE SET payload=excluded.payload,updated=excluded.updated',(key,encoded(value),time.time()))
    def cached(self,key):
        with self.db() as c:r=c.execute('SELECT payload FROM cache WHERE key=? AND expires>?',(key,time.time())).fetchone()
        return json.loads(r['payload']) if r else None
    def cache(self,key,value,ttl):
        with self.db() as c:c.execute('INSERT INTO cache VALUES(?,?,?) ON CONFLICT(key) DO UPDATE SET payload=excluded.payload,expires=excluded.expires',(key,encoded(value),time.time()+ttl))
    def symbol(self,symbol):
        with self.db() as c:r=c.execute('SELECT payload FROM symbols WHERE symbol=?',(symbol,)).fetchone()
        return json.loads(r['payload']) if r else None
    def put_symbols(self,rows,merge=True):
        now=time.time()
        with self.db() as c:
            for row in rows:
                if merge:
                    old=c.execute('SELECT payload FROM symbols WHERE symbol=?',(row['symbol'],)).fetchone()
                    if old:row={**json.loads(old['payload']),**row}
                payload=encoded(row)
                c.execute('INSERT INTO symbols VALUES(?,?,?,?,?,?) ON CONFLICT(symbol) DO UPDATE SET name=excluded.name,exchange=excluded.exchange,kind=excluded.kind,payload=excluded.payload,updated=excluded.updated',(row['symbol'],row.get('name',''),row.get('exchange',''),row.get('kind','stock'),payload,now))
                c.execute('INSERT INTO changes(kind,key,payload) VALUES(?,?,?)',('symbol',row['symbol'],payload))
    def directory(self,q='',kind='stock',exchange='',sort='symbol',limit=50,offset=0):
        conditions=['1'];args=[]
        if q:conditions.append('(symbol LIKE ? ESCAPE "\\" OR name LIKE ? ESCAPE "\\")');pattern='%'+q.replace('\\','\\\\').replace('%','\\%').replace('_','\\_')+'%';args += [pattern,pattern]
        if kind!='all':conditions.append('kind=?');args.append(kind)
        if exchange:conditions.append('exchange=?');args.append(exchange)
        order={'symbol':'symbol','forecast':"json_extract(payload,'$.forecast.expected_return') DESC NULLS LAST,symbol",'market_cap':"json_extract(payload,'$.market_cap') DESC NULLS LAST,symbol"}.get(sort,'symbol')
        where=' AND '.join(conditions)
        with self.db() as c:
            total=c.execute('SELECT count(*) FROM symbols WHERE '+where,args).fetchone()[0]
            rows=c.execute('SELECT payload FROM symbols WHERE '+where+' ORDER BY '+order+' LIMIT ? OFFSET ?',(*args,limit,offset)).fetchall()
        return {'total':total,'items':[json.loads(r['payload']) for r in rows]}
    def all_symbols(self,kind='stock'):
        with self.db() as c:rows=c.execute('SELECT symbol FROM symbols WHERE kind=? ORDER BY CASE WHEN exchange IN ("OTC","OOTC","OTCM") THEN 1 ELSE 0 END,symbol',(kind,)).fetchall()
        return [r['symbol'] for r in rows]
    def detail(self,symbol):
        with self.db() as c:r=c.execute('SELECT payload FROM details WHERE symbol=?',(symbol,)).fetchone()
        return json.loads(r['payload']) if r else self.symbol(symbol)
    def put_detail(self,symbol,value):
        payload=encoded(value)
        with self.db() as c:
            c.execute('INSERT INTO details VALUES(?,?,?) ON CONFLICT(symbol) DO UPDATE SET payload=excluded.payload,updated=excluded.updated',(symbol,payload,time.time()))
            c.execute('INSERT INTO changes(kind,key,payload) VALUES(?,?,?)',('detail',symbol,payload))
    def create_job(self,request):
        key=request.get('external_id') or uuid.uuid4().hex[:16];existing=self.job(key)
        if existing:return existing
        action=request['action'];now=time.time();value={'id':key,'action':action,'status':'queued','progress':0,'message':'Queued','created_at':now,'request':request}
        with self.db() as c:c.execute('INSERT INTO jobs VALUES(?,?,?,?,?,?,?,?)',(key,action,'queued',encoded(request),encoded(value),0 if action=='research' else 1 if action=='analyze' else 2,now,now))
        return value
    def job(self,key):
        with self.db() as c:r=c.execute('SELECT payload FROM jobs WHERE id=?',(key,)).fetchone()
        return json.loads(r['payload']) if r else None
    def jobs(self):
        with self.db() as c:rows=c.execute("SELECT payload FROM jobs ORDER BY CASE WHEN status IN ('queued','running') THEN 0 ELSE 1 END,created DESC LIMIT 50").fetchall()
        return [json.loads(r['payload']) for r in rows]
    def update_job(self,key,**values):
        with self.db() as c:
            c.execute('BEGIN IMMEDIATE');r=c.execute('SELECT payload,status FROM jobs WHERE id=?',(key,)).fetchone()
            if not r:return None
            value={**json.loads(r['payload']),**values,'updated_at':time.time()}
            if r['status']=='cancelled' and values.get('status')!='cancelled':value['status']='cancelled'
            c.execute('UPDATE jobs SET status=?,payload=?,updated=? WHERE id=?',(value['status'],encoded(value),time.time(),key))
        return value
    def claim(self,research=False):
        with self.db() as c:
            c.execute('BEGIN IMMEDIATE');r=c.execute("SELECT id,payload FROM jobs WHERE status='queued' AND (action='research')=? AND COALESCE(json_extract(payload,'$.retry_at'),0)<=? ORDER BY priority,updated LIMIT 1",(int(research),time.time())).fetchone()
            if not r:return None
            value=json.loads(r['payload']);value['status']='running'
            c.execute("UPDATE jobs SET status='running',payload=?,updated=? WHERE id=?",(encoded(value),time.time(),r['id']))
        return value
    def recover(self):
        for j in self.jobs():
            if j['status']=='running':self.update_job(j['id'],status='queued',message='Resuming after service restart')
    def changes(self,after=0,limit=120):
        with self.db() as c:rows=c.execute('SELECT seq,kind,key,payload FROM changes WHERE seq>? ORDER BY seq LIMIT ?',(after,limit)).fetchall()
        return [{'seq':r['seq'],'kind':r['kind'],'key':r['key'],'payload':json.loads(r['payload'])} for r in rows]
    def coverage(self,session):
        with self.db() as c:
            r=c.execute("SELECT count(*) total,sum(kind='stock') equities,sum(kind='etf') etfs,sum(json_extract(payload,'$.forecast.session')=?) predicted,sum(json_extract(payload,'$.forecast.session') IS NOT NULL AND json_extract(payload,'$.forecast.session')!=?) stale,sum(json_extract(payload,'$.status')='failed') failed FROM symbols",(session,session)).fetchone()
        return {k:int(r[k] or 0) for k in r.keys()}
