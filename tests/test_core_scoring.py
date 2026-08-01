from scout_core import AcquisitionProfile, VehicleCandidate, score_vehicle


def test_good_vehicle_scores_high():
    result = score_vehicle(
        VehicleCandidate(
            category="fourgon",
            price=12_000,
            mileage=120_000,
            year=2018,
            volume_m3=14,
            payload_kg=1_050,
            ptac_kg=3_500,
            critair="2",
            market_value=20_000,
            total_estimated_cost=14_000,
            description_length=300,
        ),
        AcquisitionProfile(),
    )
    assert result.score >= 80
    assert result.confidence >= 70
    assert result.recommendation in {"contacter rapidement", "compléter les contrôles puis contacter"}


def test_low_payload_is_strongly_penalized():
    good = VehicleCandidate(category="fourgon", price=12_000, mileage=120_000, year=2018, volume_m3=14, payload_kg=1_000)
    bad = VehicleCandidate(category="fourgon", price=12_000, mileage=120_000, year=2018, volume_m3=14, payload_kg=450)
    profile = AcquisitionProfile()
    assert score_vehicle(good, profile).score > score_vehicle(bad, profile).score + 20


def test_missing_data_reduces_confidence():
    complete = VehicleCandidate(
        category="fourgon", price=12_000, mileage=120_000, year=2018,
        volume_m3=14, payload_kg=1_000, ptac_kg=3_500, critair="2",
        market_value=18_000, total_estimated_cost=14_000, description_length=250,
    )
    incomplete = VehicleCandidate(category="fourgon", price=12_000)
    profile = AcquisitionProfile()
    assert score_vehicle(complete, profile).confidence > score_vehicle(incomplete, profile).confidence
