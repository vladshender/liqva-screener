# Liqva

A local lab for honest testing of trading setups on years of price history.
You describe a setup in words, an AI coding agent adds it as a module, and Liqva shows what it would have done in the past and whether it beats random entries.

![Result of a hypothesis: two answers in plain words, the limits of the result, the years and what to do next](documents/images/hypothesis-result.png)

*Synthetic data from the test suite, not a real market. The interface is in Ukrainian. The two questions at the top ask whether the setup earns after the spread and whether it beats random entries. Here both answers are "not visible", because both ranges include zero.*

## From an idea to a conclusion

```mermaid
flowchart LR
    idea["Setup<br/>in words"] --> code["Module<br/>in code"]
    code --> run["Run on years<br/>of history"]
    run --> result["Result in R vs<br/>random entries"]
    result -->|"change, run again"| code
    result --> final["Final check on<br/>a reserved year"]
    result --> compare["Compare<br/>variants"]
    compare -.-> backtest["Backtest<br/>(planned)"]
    classDef planned stroke-dasharray: 6 4
    class backtest planned
```

R is the distance from the entry to the stop: a trade that hits its stop loses about 1R. Dashed parts do not exist yet.

## Why the result can be trusted

- **Only what was known.** An entry uses only candles that had already closed at that moment.
- **Random entries.** Each trade is compared with 100 random entries at the same hour of the day, under the same exit rules.
- **Spread.** Results are shown before and after the spread. The spread in the file is the lowest of each minute, so real costs are higher.
- **Range, not just an average.** A 95% interval shows how uncertain the average is. If it includes zero, the answer is "not visible", not "yes". With too little data there is no interval.
- **Attempt counter.** Liqva counts how many variants were tried, because the best of many can look good by luck.
- **Reserved year.** Ordinary hypothesis runs cannot use 2026. It is kept for one final check of a chosen variant.

## How it is built

```mermaid
flowchart LR
    file["History file"] --> store[("Local store")]
    store --> calc["Calculation"]
    new["New setup:<br/>its own module"] ==> setups
    subgraph registries["Registries"]
        setups["Setups"]
        conditions["Conditions"]
        plans["Trade plans"]
    end
    registries --> calc
    calc --> api["Local API"]
    api --> screen["Screen<br/>and report"]
```

The calculation does not know the names of setups. A new one is a module in `backend/liqva/domain/setups/` and one line in the registry there. Conditions describe the larger timeframe; plans set the target, the stop and the exit.

The backend is Python with FastAPI, SQLite and DuckDB. The frontend is React with TypeScript.

## What works and what is planned

| Part | Status |
|---|---|
| Import of MT5 minute bars for FX | Works |
| Hypothesis runs on one period or up to 30 separate years of FX data | Works |
| Three example setups, three trade plans, two larger-timeframe conditions | Works |
| Entry hours and a required state of the larger timeframe | Works |
| Results in R answered in plain words, random entries, run history, Markdown report | Works |
| List of the trades and cases of a run, to check them against an MT5 chart | Works |
| A new run from the settings of an earlier one | Works |
| Final check on the reserved year | Works |
| Market charts and event studies, including BTC | Works |
| Side-by-side comparison of variants | Works |
| Backtest with order execution | Planned |
| FX account and prop-firm rules | Planned |

## Quick start

You need Windows, Python 3.13 (64-bit) and Node.js 24. Run in PowerShell from the repository folder:

```powershell
py -3.13 -m venv .venv
.venv/Scripts/python -m pip install --only-binary=:all: -r requirements.lock
npm.cmd ci --prefix frontend
npm.cmd --prefix frontend run build
.venv/Scripts/python scripts/provision_fixture.py data/demo-inbox
$env:PYTHONPATH = 'backend'
$env:LIQVA_INBOX = Join-Path $PWD 'data/demo-inbox'
$env:LIQVA_DATA_ROOT = Join-Path $PWD 'data/demo-runtime'
.venv/Scripts/python -m liqva --open
```

The app opens in your browser. Go to «Дані», open «Дані для графіків і криптовалют», import the Spot source, then press «Відкрити графік» to see its chart. This demo is a few minutes of made-up BTC trades; checking a setup needs your own MT5 export, see [the full guide](documents/RUNNING.md). Press Ctrl+C to stop.

## More

- [Step-by-step user guide](instructions/index.html): one offline page in Ukrainian; download it and open it in a browser. The screenshots show made-up data, not a real market
- [Installation, launch, data and checks](documents/RUNNING.md) and [all documentation](documents/README.md), both in Ukrainian
- [Third-party licences and notices](NOTICE.md)

Liqva is a research tool, not financial advice. It places no real orders and has no connection to a trading account.
The project has no open-source licence of its own.

Charts: TradingView Lightweight Charts™, Copyright (c) 2025 TradingView, Inc. <https://www.tradingview.com/>
