"""Nautilus 1.231.0 funding experiment; isolated, not product code.

The custom module proves a wallet extension hook only, not a complete perpetual
accounting/margin model. Settlement marks are explicit synthetic fixtures.
"""
from decimal import Decimal as D
from pathlib import Path
import hashlib
import json
import sys
import warnings

import nautilus_trader as nt
from nautilus_trader.backtest.engine import BacktestEngine
from nautilus_trader.backtest.models import LatencyModel
from nautilus_trader.backtest.modules import SimulationModule
from nautilus_trader.backtest.config import SimulationModuleConfig
from nautilus_trader.config import BacktestEngineConfig,LoggingConfig
from nautilus_trader.model.currencies import USDT
from nautilus_trader.model.data import QuoteTick,FundingRateUpdate
from nautilus_trader.model.enums import AccountType,OmsType,OrderSide
from nautilus_trader.model.objects import Money
from nautilus_trader.test_kit.providers import TestInstrumentProvider as P
from nautilus_trader.trading.strategy import Strategy

HERE=Path(__file__).resolve().parent
BASE=1767254395000000000 # 07:59:55 UTC
SETTLE=BASE+5_000_000_000


class FundingWalletModule(SimulationModule):
    def __init__(self,instrument,mark):
        super().__init__(SimulationModuleConfig())
        if mark is None:
            raise ValueError('missing_settlement_mark')
        self.instrument=instrument
        self.mark=D(mark)
        self.cashflows=[]
        self.done=False

    def process(self,ts_now):
        if self.done or ts_now<SETTLE:
            return
        update=self.exchange.cache.funding_rate(self.instrument.id)
        if update is None:
            return
        due=update.next_funding_ns if update.next_funding_ns is not None else update.ts_event
        if due!=SETTLE or ts_now<due:
            return
        if ts_now>SETTLE:
            raise ValueError('late_rate_or_missing_boundary_event')
        signed_qty=sum((p.quantity.as_decimal() * (-1 if p.is_short else 1)
                        for p in self.exchange.cache.positions_open(instrument_id=self.instrument.id)),D(0))
        cashflow=-signed_qty*self.mark*update.rate
        self.exchange.adjust_account(Money(cashflow,USDT))
        self.cashflows.append({'settlement_ns':due,'signed_qty':str(signed_qty),'mark':str(self.mark),'rate':str(update.rate),'cashflow':str(cashflow)})
        self.done=True

    def log_diagnostics(self,logger):pass
    def reset(self):self.done=False;self.cashflows=[]


class ProbeStrategy(Strategy):
    def __init__(self,instrument,side,mode):
        super().__init__()
        self.instrument=instrument;self.side=side;self.mode=mode
        self.fills=[];self.funding=[];self.rejections=[];self.entered=False;self.closed=False

    def on_start(self):
        self.subscribe_quote_ticks(self.instrument.id)
        self.subscribe_funding_rates(self.instrument.id)

    def on_funding_rate(self,rate):
        self.funding.append({'event':rate.ts_event,'next':rate.next_funding_ns,'rate':str(rate.rate)})

    def on_quote_tick(self,tick):
        enter=BASE if self.mode!='enter_after' else SETTLE+1_000_000_000
        close=BASE+2_000_000_000 if self.mode=='close_before' else SETTLE+2_000_000_000
        if self.mode=='enter_after':close=SETTLE+3_000_000_000
        if not self.entered and tick.ts_event>=enter:
            self.entered=True
            self.submit_order(self.order_factory.market(instrument_id=self.instrument.id,order_side=self.side,quantity=self.instrument.make_qty(D('0.010'))))
        if self.entered and not self.closed and tick.ts_event>=close:
            self.closed=True;self.close_all_positions(self.instrument.id)

    def on_order_filled(self,event):self.fills.append({'ts':event.ts_event,'side':str(event.order_side),'price':str(event.last_px),'commission':str(event.commission)})
    def on_order_rejected(self,event):self.rejections.append(str(event.reason))


def run(side,mode='hold',rate='0.001',extension=False,preannounce=False,duplicate=False,with_rate=True):
    instrument=P.btcusdt_perp_binance()
    module=FundingWalletModule(instrument,'50000') if extension else None
    engine=BacktestEngine(config=BacktestEngineConfig(logging=LoggingConfig(bypass_logging=True)))
    engine.add_venue(venue=instrument.id.venue,oms_type=OmsType.NETTING,account_type=AccountType.MARGIN,
                     starting_balances=[Money(100000,USDT)],base_currency=USDT,default_leverage=D('10'),
                     latency_model=LatencyModel(base_latency_nanos=1_000_000),modules=[module] if module else [])
    engine.add_instrument(instrument)
    quotes=[]
    for n in range(10):
        t=BASE+n*1_000_000_000
        quotes.append(QuoteTick(instrument.id,instrument.make_price(D('50000.0')),instrument.make_price(D('50000.1')),
                                instrument.make_qty(D('100000')),instrument.make_qty(D('100000')),t,t))
    engine.add_data(quotes)
    if with_rate:
        event=SETTLE-1_000_000_000 if preannounce else SETTLE
        data=[FundingRateUpdate(instrument.id,D(rate),event,event,interval=480,next_funding_ns=SETTLE)]
        if duplicate:data.append(FundingRateUpdate(instrument.id,D(rate),event,event,interval=480,next_funding_ns=SETTLE))
        engine.add_data(data)
    strategy=ProbeStrategy(instrument,side,mode);engine.add_strategy(strategy)
    try:
        engine.run()
        balance=engine.cache.account_for_venue(instrument.id.venue).balance_total(USDT).as_decimal()
        cached=engine.cache.funding_rate(instrument.id)
        positions=engine.cache.positions_closed(instrument_id=instrument.id)
        result={'balance':str(balance),'funding_callbacks':strategy.funding,'cached_rate':str(cached.rate) if cached else None,
                'fills':strategy.fills,'rejections':strategy.rejections,'cashflows':module.cashflows if module else [],
                'closed_position_realized_pnl':[str(p.realized_pnl) for p in positions]}
        assert not strategy.rejections and len(strategy.fills)==2,result
        if with_rate:assert strategy.funding and cached is not None,result
        if mode=='close_before':assert strategy.fills[-1]['ts']<SETTLE
        if mode=='enter_after':assert strategy.fills[0]['ts']>SETTLE
        return result
    finally:engine.dispose()


def main():
    cases=[]
    for label,side,mode,rate,preannounce,duplicate in [
        ('long_positive',OrderSide.BUY,'hold','0.001',False,False),
        ('short_positive',OrderSide.SELL,'hold','0.001',False,False),
        ('long_negative',OrderSide.BUY,'hold','-0.001',False,False),
        ('short_negative',OrderSide.SELL,'hold','-0.001',False,False),
        ('closed_before',OrderSide.BUY,'close_before','0.001',False,False),
        ('entry_after',OrderSide.BUY,'enter_after','0.001',False,False),
        ('preannounced',OrderSide.BUY,'hold','0.001',True,False),
        ('duplicate',OrderSide.BUY,'hold','0.001',False,True),
    ]:
        baseline=run(side,mode,with_rate=False)
        native=run(side,mode,rate,preannounce=preannounce,duplicate=duplicate)
        custom=run(side,mode,rate,extension=True,preannounce=preannounce,duplicate=duplicate)
        q=D('0') if mode!='hold' else (D('0.01') if side==OrderSide.BUY else D('-0.01'))
        expected=-q*D('50000')*D(rate)
        native_diff=D(native['balance'])-D(baseline['balance'])
        custom_diff=D(custom['balance'])-D(baseline['balance'])
        assert native_diff==0,(label,native_diff)
        assert custom_diff==expected,(label,custom_diff,expected)
        assert len(custom['cashflows'])==1,custom
        assert native['closed_position_realized_pnl']==custom['closed_position_realized_pnl']
        cases.append({'case':label,'expected':str(expected),'native_difference':str(native_diff),'extension_difference':str(custom_diff),
                      'native':native,'extension':custom})
    try:FundingWalletModule(P.btcusdt_perp_binance(),None)
    except ValueError as exc:assert str(exc)=='missing_settlement_mark'
    else:raise AssertionError('missing mark accepted')
    package=Path(nt.__file__).parent
    source={}
    for relative in ['backtest/engine.pyx','backtest/modules.pyx','backtest/config.py','data/engine.pyx']:
        body=(package/relative).read_bytes();source[relative]={'sha256':hashlib.sha256(body).hexdigest(),'funding_mentions':[i for i,l in enumerate(body.decode('utf-8').splitlines(),1) if 'funding' in l.lower()]}
    result={'version':nt.__version__,'python':sys.version,'pass':True,'cases':cases,'missing_mark_rejected':True,
            'installed_source':source,'script_sha256':hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
            'conclusion':'Native rate delivery/cache is not cash settlement in this Cython1.x engine. SimulationModule wallet extension works; closed-position PnL remains unchanged. Not full engine qualification.',
            'harness_correction':'Initial entry_after test tried closing before the pending entry had filled. Close moved one tick later; no library/product changes.',
            'limits':['Synthetic fixed mark; no real historical margin/liquidation.','Custom module is research only, single settlement, not production-ready.',
                      'Same-time fill/settlement ordering, open-position reporting, balance-insufficiency, missing-rate and multi-settlement schedules need further qualification.']}
    (HERE/'funding-investigation.json').write_text(json.dumps(result,indent=2)+'\n',encoding='utf-8')
    print(json.dumps({'pass':True,'cases':[{'case':x['case'],'expected':x['expected'],'native':x['native_difference'],'extension':x['extension_difference']} for x in cases]},indent=2))


if __name__=='__main__':
    warnings.filterwarnings('ignore',message='Timestamp.utcnow is deprecated.*')
    main()
