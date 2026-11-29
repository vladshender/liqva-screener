from pathlib import Path
import sys,json,tempfile
sys.path.insert(0,str(Path.cwd()))
sys.path.insert(0,str(Path.cwd()/'backend'))
from tests.integration.test_native_metadata import client
from tests.integration.test_crypto_ingest import source,row
from liqva.crypto_ingest import ingest
from liqva.dataset_pins import create_owned
from liqva.domain.v2 import MarketType
with tempfile.TemporaryDirectory(dir='tmp/api-ui-01b') as tmp:
    tmp=Path(tmp).resolve(); root=tmp/'v2'
    for symbol in ('BTCUSDT','ETHUSDT','SOLUSDT'):
        for market in (MarketType.SPOT,MarketType.PERP):
            item=source(tmp,[row(market=market)],symbol=symbol,market=market,name=symbol+market)
            old=ingest(item,root)['revision_id']
    pin=create_owned(root,item.series.id,old)
    ingest(source(tmp,[row('2025-01-02',market=market,event_id='2')],symbol=symbol,market=market,period='2025-01-02',name='next'),root)
    with client(tmp,root) as c:
        result={key:c.get('/api/v2/native'+route).json() for key,route in [('datasets','/datasets'),('pins','/pins'),('pin','/pins/'+pin['pin_id']),('status','/status')]}
    result['provenance']={'base':'7663f90c28c733c506d1eafb1dfede3f0cf633bf','command':'.venv/Scripts/python -B tmp/api-ui-01b/capture.py','kind':'actual TestClient HTTP; synthetic six identities, old pin after publication; isolated temporary roots'}
    Path('frontend/src/api/native.fixture.json').write_text(json.dumps(result,indent=2)+'\n',encoding='utf-8')
