import pytest
from app.calculators import calculate_fabric_consumption, calculate_costing


def test_knit_fabric_matches_hand_calculation():
    """Hand check: body 70x100cm + 2 sleeves 20x36cm = 0.844 m2/pc @180 GSM."""
    r = calculate_fabric_consumption("tshirt", "knit", 180, 150, [{"size": "M", "quantity": 1000}], 85, 3)
    assert r["method"] == "knit_weight_method"
    assert r["total_pieces"] == 1000
    assert r["per_size"][0]["area_per_piece_m2"] == pytest.approx(0.844, rel=1e-3)
    net_kg = 0.844 * 180 / 1000 * 1000
    expected_kg = net_kg / 0.85 * 1.03
    assert r["required_kg"] == pytest.approx(expected_kg, rel=1e-3)
    expected_m = expected_kg * 1000 / (180 * 1.5)
    assert r["required_meters"] == pytest.approx(expected_m, rel=1e-3)
    assert r["required_yards"] == pytest.approx(expected_m * 1.09361, rel=1e-3)


def test_woven_fabric_uses_marker_length_method():
    r = calculate_fabric_consumption("shirt", "woven", 120, 150, [{"size": "M", "quantity": 1000}], 80, 5)
    assert r["method"] == "woven_marker_length_method"
    assert r["pieces_per_width"] == 1  # 100cm full width vs 150cm fabric
    net_m = ((0.70 * 2) + (0.20 * 2)) * 1000
    expected_m = net_m / 0.80 * 1.05
    assert r["required_meters"] == pytest.approx(expected_m, rel=1e-3)
    assert r["required_kg"] == pytest.approx(expected_m * 1.5 * 120 / 1000, rel=1e-3)


def test_size_breakdown_sums():
    r = calculate_fabric_consumption(
        "polo", "knit", 200, 160,
        [{"size": "S", "quantity": 100, "chest_width_cm": 46},
         {"size": "M", "quantity": 200, "chest_width_cm": 50},
         {"size": "L", "quantity": 300, "chest_width_cm": 54}],
        88, 2,
    )
    assert r["total_pieces"] == 600
    assert sum(s["quantity"] for s in r["per_size"]) == 600
    assert r["per_size"][2]["weight_per_piece_kg"] > r["per_size"][0]["weight_per_piece_kg"]
    assert r["required_kg"] > r["net_kg"]


def test_pieces_per_width_for_narrow_fabric():
    r = calculate_fabric_consumption("trouser", "woven", 300, 300, [{"size": "M", "quantity": 10}], 80, 3)
    assert r["pieces_per_width"] == 3  # 100cm garment width fits 3x in 300cm


def test_costing_usd_is_deterministic():
    r = calculate_costing(fabric_kg=100, fabric_cost_per_kg=5, trims_cost=50, cutting_cost=100,
                          sewing_cost=200, quantity=1000, currency="USD", exchange_rate_bdt_per_usd=120)
    subtotal = 500 + 50 + 300
    fob_total = subtotal * 1.05 * 1.03 * 1.10
    assert r["subtotal"] == pytest.approx(subtotal)
    assert r["fob_total"] == pytest.approx(fob_total, rel=1e-6)
    assert r["fob_per_piece"] == pytest.approx(fob_total / 1000, rel=1e-3)
    assert r["fob_per_piece_bdt"] == pytest.approx(r["fob_per_piece_usd"] * 120, rel=1e-3)
    assert "FOB" in r["formulas"][3]


def test_costing_bdt():
    r = calculate_costing(fabric_kg=100, fabric_cost_per_kg=600, quantity=1000,
                          currency="BDT", exchange_rate_bdt_per_usd=120)
    assert r["currency"] == "BDT"
    assert r["fob_per_piece_usd"] > 0
    assert r["fob_per_piece_usd"] * 120 == pytest.approx(r["fob_per_piece_bdt"], rel=1e-3)


def test_cm_overrides_cutting_sewing():
    r = calculate_costing(cm_cost=400, cutting_cost=100, sewing_cost=200, quantity=100)
    assert r["cm_total"] == 400


@pytest.mark.parametrize("eff,wastage", [(0, 3), (101, 3), (85, -1), (85, 60)])
def test_invalid_inputs_raise(eff, wastage):
    with pytest.raises(ValueError):
        calculate_fabric_consumption("tshirt", "knit", 180, 150, [{"size": "M", "quantity": 10}], eff, wastage)


def test_zero_quantity_raises():
    with pytest.raises(ValueError):
        calculate_fabric_consumption("tshirt", "knit", 180, 150, [{"size": "M", "quantity": 0}], 85, 3)


def test_costing_zero_quantity_raises():
    with pytest.raises(ValueError):
        calculate_costing(quantity=0)
