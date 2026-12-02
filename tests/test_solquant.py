import unittest
from engine.backtester import run_backtest
from engine.clmm_simulator import simulate_clmm_position


class TestSolQuant(unittest.TestCase):
    def test_backtest_monotonic_uptrend(self):
        candles = [
            {"ts": 1700000000 + i * 3600, "open": 10 + i * 0.2, "high": 10.3 + i * 0.2, "low": 9.9 + i * 0.2, "close": 10.1 + i * 0.2, "volume": 1000.0}
            for i in range(60)
        ]
        res = run_backtest(candles, strategy="ema_cross", initial_capital_usd=1000.0)
        self.assertGreater(res["final_equity_usd"], 1000.0)
        self.assertGreaterEqual(res["max_drawdown_pct"], 0.0)
        self.assertEqual(res["candles_count"], 60)

    def test_clmm_zero_shock_zero_il(self):
        res = simulate_clmm_position(
            current_price=150.0,
            range_lower_pct=-20.0,
            range_upper_pct=25.0,
            deposit_usd=1000.0,
            pool_tvl_usd=500000.0,
            pool_volume_24h_usd=300000.0,
            fee_tier_pct=0.25,
            holding_days=30,
        )
        self.assertGreater(res["capital_efficiency_x"], 1.0)
        zero = [s for s in res["scenarios"] if s["price_shock_pct"] == 0][0]
        self.assertAlmostEqual(zero["impermanent_loss_pct"], 0.0, places=2)
        self.assertGreater(zero["net_vs_hodl_usd"], 0.0)


if __name__ == "__main__":
    unittest.main()
