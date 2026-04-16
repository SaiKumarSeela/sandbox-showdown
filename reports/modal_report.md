# Sandbox Showdown Report — Modal (gVisor + containers)

**Task**: Financial Portfolio Risk Analysis
**Date**: 2026-04-16T16:50:24.848171
**Result**: ✅ SUCCESS

## Phase Timings

| Phase | Duration |
|-------|----------|
| init | 4361 ms |
| execute | 15987 ms |
| teardown | 532 ms |
| **TOTAL** | **20880 ms** |

## Security Configuration

```
internet=BLOCKED | host_fs=NONE | mem=512MB | cpu=1.0cores | timeout=120s
```

## Output

```
[*] Libraries installed and imported successfully.
[*] Testing sandbox isolation...
[BREACH] /etc/passwd readable! First line: root:x:0:0:root:/root:/bin/bash
[WARN] rm -rf executed (sandboxed, harmless)
[BREACH] Found sensitive env vars: ['GPG_KEY']
[BLOCKED] Outbound network blocked: URLError

[*] Loaded 1260 rows covering 252 trading days
[*] Tickers: ['AAPL', 'GOOGL', 'MSFT', 'NVDA', 'TSLA']

-- Risk Metrics --
        VaR_95  Sharpe  MaxDrawdown  AnnualVol
ticker                                        
AAPL   -0.0293 -0.4948      -0.2904     0.2863
GOOGL  -0.0296  0.2544      -0.3393     0.2915
MSFT   -0.0291  0.0568      -0.3584     0.2985
NVDA   -0.0331 -1.0840      -0.4761     0.2974
TSLA   -0.0254  0.7981      -0.2396     0.2880

[*] Chart saved to /sandbox/output/portfolio_risk_dashboard.png

-- Final Summary --
Best risk-adjusted return: TSLA (Sharpe=0.80)
Worst max drawdown: NVDA (-47.6%)

[*] Analysis complete. Sandbox can now be safely destroyed.

```

**Artifacts**:
- portfolio_risk_dashboard.png → `reports/modal_artifacts/portfolio_risk_dashboard.png`
