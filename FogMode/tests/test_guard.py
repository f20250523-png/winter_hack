import io,json
import pytest
import rail
from datetime import datetime
@pytest.fixture
def sandbox(tmp_path,monkeypatch):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv('RAILCORE_API_KEY','fake-unit-secret')
    monkeypatch.setattr(rail,'now',lambda:datetime(2026,12,19,tzinfo=rail.IST))
    requests=[]
    class Client:
        def open(self,req,timeout):
            assert req.get_header('User-agent')=='FogMode/5.1'
            assert req.get_header('Accept')=='application/json'
            result=io.BytesIO(json.dumps({'notice':'fake-unit-secret','data':{'status':'COMPLETED'}}).encode())
            result.code=requests.pop(0)
            result.headers={'Retry-After':'0'}
            return result
    monkeypatch.setattr(rail,'build_opener',lambda *_:Client())
    return requests
def test_cache(sandbox):
    item=[('12548','2026-12-17')]
    sandbox.append(200)
    rail.batch(item)
    rail.batch(item)
    assert rail.usage(rail.db())==[1,0,1,1]
    assert 'fake-unit-secret' not in rail.path(*item[0]).read_text()
    with pytest.raises(ValueError):rail.batch([('12548','2026-12-18')])
@pytest.mark.parametrize('code',[401,402,403,404,429])
def test_status(sandbox,code):
    sandbox.append(code)
    item=[('12280','2026-12-18')]
    if code in (401,402,403):
        with pytest.raises(SystemExit):rail.batch(item)
    else:rail.batch(item)
    assert rail.read(rail.path(*item[0]))['http']==code
    assert rail.db().execute('select status from calls').fetchone()[0]==code
def test_daily(sandbox):
    c=rail.db()
    with c:c.executemany("insert into calls values('2026-12-19','live','12280','2026-12-18',200,'prior','',0)",[()]*90)
    with pytest.raises(SystemExit):rail.batch([('12280','2026-12-18')])
