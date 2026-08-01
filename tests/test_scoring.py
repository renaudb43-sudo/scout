from scout.scoring import ScoreInput, score_listing
SET={"budget_target_min":"5000","budget_target_max":"15000","budget_exceptional_max":"35000","preferred_volume_min":"12","preferred_volume_max":"17","preferred_payload_min":"900","max_mileage":"250000","min_year":"2008","estimated_transport":"500","estimated_repairs":"1500","estimated_admin":"600"}
def test_good_vehicle():
    r=score_listing(ScoreInput("fourgon",12000,120000,2018,14,1100,14600,21000,True,250,3500,"2"),SET)
    assert r.score>=80 and r.negotiation_ceiling>0
def test_bad_payload():
    r=score_listing(ScoreInput("food-truck",14000,260000,2006,8,400,18000,15000,True,20,3500,"4"),SET)
    assert r.score<60
