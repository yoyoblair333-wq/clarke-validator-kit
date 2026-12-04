from settlement import charts, run


def test_charts_render(tmp_path):
    s = run.main(["--no-charts"])
    charts.draw_all(s, tmp_path)
    for name in ("appeal_survival.png", "residual_risk.png", "appeal_timing_contrast.png", "tier_latency.png"):
        assert (tmp_path / name).stat().st_size > 10_000
