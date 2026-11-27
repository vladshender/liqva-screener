"""Isolated architecture experiment. NOT a product backtesting engine.

Synthetic hand-checkable scenarios test contracts, not trading profitability.
The installed Nautilus 1.x wheel is exercised separately from the Decimal oracle.
"""
from __future__ import annotations

from decimal import Decimal as D
from hashlib import sha256
import inspect
import json
from pathlib import Path
import platform
import subprocess
import sys
import time

HERE = Path(__file__).resolve().parent


def canonical(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"))


def reference_cases():
    # No order may use an execution event older than signal availability.
    signal = {"market": "spot", "cvd": D("3"), "available_us": 60}
    trades = [(59, D("100")), (61, D("101"))]
    fill = next((t, p) for t, p in trades if t > signal["available_us"])
    assert fill == (61, D("101"))
    cross = {"signal_market": "spot", "execution_market": "perpetual", "signal_available_us": 60, "fill_us": fill[0], "fill_price": str(fill[1])}
    bid0, ask0, bid1, ask1 = map(D, ("1.1000", "1.1002", "1.1010", "1.1012"))
    long = (bid1-ask0)*1000
    short = (bid0-D("1.0992"))*1000
    assert long == short == D("0.8000")
    fx = {"long_ask_entry_bid_exit_gross_usd": str(long), "short_bid_entry_ask_exit_gross_usd": str(short)}
    minutes = [{"start": n*60, "available": (n+1)*60, "close": n+1} for n in range(10)]
    def features(prefix, cutoff):
        known = [b for b in prefix if b["available"] <= cutoff]
        return [(b["start"], b["close"]) for b in known], [(300,5)] if len(known)>=5 else []
    for cutoff in range(0,601):
        prefix = [b for b in minutes if b["available"] <= cutoff]
        assert features(minutes,cutoff) == features(prefix,cutoff)
    assert not features(minutes,299)[1] and features(minutes,300)[1] == [(300,5)]
    mtf = {"prefix_cutoffs_checked":601,"five_minute_first_available":300}
    q,mark,rate = D("10"),D("100"),D("0.001")
    long_funding = -q*mark*rate
    short_funding = q*mark*rate
    assert long_funding == D("-1") and short_funding == D("1")
    assert D("10")+long_funding == D("9")
    funding={"long_cashflow":str(long_funding),"short_cashflow":str(short_funding),"gross_10_net_after_funding":str(D('10')+long_funding)}
    payload={"dataset":"immutable-sha-A","strategy":"sha-code-A","params":{"threshold":"3"},"seed":7,"execution":"next-event-v1","engine":"oracle-v1"}
    a=sha256(canonical(payload).encode()).hexdigest(); b=sha256(canonical(dict(payload)).encode()).hexdigest()
    assert a==b
    assert sha256(canonical({**payload,"execution":"next-event-v2"}).encode()).hexdigest()!=a
    repro={"same_manifest_same_hash":True,"changed_execution_changes_hash":True}
    def allowed(coverage, funding_present, quote_age):
        return coverage == 'complete' and funding_present and quote_age<=5
    assert not allowed('unknown',True,0) and not allowed('excluded',True,0)
    assert not allowed('complete',False,0) and not allowed('complete',True,6)
    gaps={"unknown_no_signal":True,"excluded_no_fill":True,"missing_funding_blocks_strict_run":True,"stale_quote_blocks_fill":True}
    # Simple declared isolated-margin oracle, not the historical Binance account model.
    equity = D('10')+(D('90')-D('100'))
    maintenance = D('90')*D('0.005')
    assert equity <= maintenance
    return {"spot_cvd_perp":cross,"forex_bid_ask":fx,"multi_timeframe":mtf,"funding":funding,"reproducibility":repro,"gaps":gaps,
            "isolated_margin_oracle":{"equity":str(equity),"maintenance":str(maintenance),"liquidation_trigger":True,
                                       "mark_ohlc_intrabar_order":"ambiguous; no exact liquidation timestamp claim"}}


def native_cases():
    import nautilus_trader as nt
    from nautilus_trader.backtest.engine import BacktestEngine
    from nautilus_trader.backtest.models import LatencyModel
    from nautilus_trader.config import BacktestEngineConfig, LoggingConfig
    from nautilus_trader.model.currencies import USD,USDT
    from nautilus_trader.model.data import QuoteTick,TradeTick,FundingRateUpdate
    from nautilus_trader.model.enums import AccountType,OmsType,OrderSide,AggressorSide
    from nautilus_trader.model.identifiers import TradeId
    from nautilus_trader.model.objects import Money
    from nautilus_trader.test_kit.providers import TestInstrumentProvider as P
    from nautilus_trader.trading.strategy import Strategy

    # One millisecond latency and a later market event; no same-bar-close fills.
    base = 1767254398000000000  # 2026-01-01 07:59:58 UTC

    class Trial(Strategy):
        def __init__(self, execution, signal=None, side=OrderSide.BUY, qty='1000'):
            super().__init__()
            self.execution,self.signal,self.side,self.qty=execution,signal,side,qty
            self.seen=0; self.cvd=D(0); self.fills=[]; self.rejections=[]

        def on_start(self):
            self.subscribe_quote_ticks(self.execution.id)
            if self.signal:
                self.subscribe_trade_ticks(self.signal.id)

        def place(self, side):
            self.submit_order(self.order_factory.market(instrument_id=self.execution.id,order_side=side,quantity=self.execution.make_qty(D(self.qty))))

        def on_quote_tick(self,tick):
            self.seen+=1
            if not self.signal and self.seen==1:
                self.place(self.side)
            if self.seen==4:
                self.close_all_positions(self.execution.id)

        def on_trade_tick(self,tick):
            self.cvd += tick.size.as_decimal() * (1 if tick.aggressor_side==AggressorSide.BUYER else -1)
            if self.cvd==D('3'):
                self.place(OrderSide.BUY)

        def on_order_filled(self,event):
            self.fills.append({"instrument":str(event.instrument_id),"side":str(event.order_side),"price":str(event.last_px),"qty":str(event.last_qty),"commission":str(event.commission),"ts":event.ts_event})

        def on_order_rejected(self,event):
            self.rejections.append(str(event.reason))

    def run(side,kind='fx',funding=False):
        execution=P.default_fx_ccy('EUR/USD') if kind=='fx' else P.btcusdt_perp_binance()
        signal=P.btcusdt_binance() if kind=='cross' else None
        engine=BacktestEngine(config=BacktestEngineConfig(logging=LoggingConfig(bypass_logging=True)))
        currency=USD if kind=='fx' else USDT
        venue=execution.id.venue
        engine.add_venue(venue=venue,oms_type=OmsType.NETTING,account_type=AccountType.MARGIN,
                         starting_balances=[Money(100000,currency)],base_currency=currency,default_leverage=D('10'),
                         latency_model=LatencyModel(base_latency_nanos=1_000_000))
        engine.add_instrument(execution)
        if signal: engine.add_instrument(signal)
        if kind=='fx':
            # Entry at quote2, exit at quote5 after the close instruction at quote4.
            quotes=[('1.1000','1.1002'),('1.1000','1.1002'),('1.1000','1.1002'),
                    (('1.1010','1.1012') if side==OrderSide.BUY else ('1.0990','1.0992')),
                    (('1.1010','1.1012') if side==OrderSide.BUY else ('1.0990','1.0992'))]
        else:
            quotes=[('50000.0','50000.1')]*5
        data=[]
        for i,(bid,ask) in enumerate(quotes):
            t=base+i*1_000_000_000
            data.append(QuoteTick(execution.id,execution.make_price(D(bid)),execution.make_price(D(ask)),execution.make_qty(D('100000')),execution.make_qty(D('100000')),t,t))
        engine.add_data(data)
        if signal:
            t=base+500_000_000
            engine.add_data([TradeTick(signal.id,signal.make_price(D('50000.0')),signal.make_qty(D('3')),AggressorSide.BUYER,TradeId('signal-1'),t,t)])
        if funding:
            t=base+2_000_000_000
            engine.add_data([FundingRateUpdate(execution.id,D('0.001'),t,t,interval=480,next_funding_ns=t)])
        strategy=Trial(execution,signal,side,qty='1000' if kind=='fx' else '0.010')
        engine.add_strategy(strategy)
        engine.run()
        account=engine.cache.account_for_venue(venue)
        report={"fills":strategy.fills,"rejections":strategy.rejections,"final_balance":str(account.balance_total(currency))}
        engine.dispose()
        assert not report['rejections'], report
        assert len(report['fills'])==2, report
        return report

    long=run(OrderSide.BUY)
    short=run(OrderSide.SELL)
    assert D(long['fills'][0]['price'])==D('1.1002') and D(long['fills'][1]['price'])==D('1.1010'),long
    assert D(short['fills'][0]['price'])==D('1.1000') and D(short['fills'][1]['price'])==D('1.0992'),short
    assert long['final_balance']=='100000.76 USD' and short['final_balance']=='100000.76 USD'
    cross=run(OrderSide.BUY,'cross')
    assert all(f['instrument']=='BTCUSDT-PERP.BINANCE' for f in cross['fills']),cross
    assert cross['fills'][0]['ts']>base+500_000_000,cross
    repeat=run(OrderSide.BUY,'cross')
    assert repeat==cross,(repeat,cross)
    unfunded=run(OrderSide.BUY,'perp')
    funded=run(OrderSide.BUY,'perp',True)
    balance=lambda r:D(r['final_balance'].split()[0].replace(',','').replace('_',''))
    funding_difference=balance(funded)-balance(unfunded)
    expected=D('-0.50000000')
    return {"version":nt.__version__,"fx_long":long,"fx_short":short,"spot_cvd_perp":cross,"repeat_identical":True,
            "funding_probe":{"baseline":unfunded,"with_funding_update":funded,"observed_balance_difference":str(funding_difference),
                             "expected_cashflow":"-0.50000000","native_settlement_matches_oracle":funding_difference==expected},
            "liquidation_option_in_installed_signature":'liquidation_enabled' in (BacktestEngine.add_venue.__doc__ or ''),
            "limits":"Synthetic tiny data. No real archive integration, full-history streaming, historical margin, performance or profitability qualification."}


def main():
    start=time.perf_counter()
    result={"python":sys.version,"platform":platform.platform(),"reference":reference_cases()}
    try:
        result['native']=native_cases()
        result['native_smoke_status']='PASS'
    except Exception as exc:
        import traceback
        result['native_smoke_status']='FAILED'
        result['native_error']=repr(exc)
        result['traceback']=traceback.format_exc()
    result['elapsed_s']=time.perf_counter()-start
    result['full_engine_qualification']='NOT_QUALIFIED: native funding cashflow mismatch and liquidation/streaming tests pending'
    result['script_sha256']=sha256(Path(__file__).read_bytes()).hexdigest()
    result['environment']=subprocess.check_output([sys.executable,'-m','pip','freeze'],text=True).splitlines()
    (HERE/'backtest-poc.json').write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print(json.dumps(result,ensure_ascii=False,indent=2))
    if result['native_smoke_status']!='PASS':
        raise SystemExit(1)


if __name__=='__main__':
    main()
