from festpulse_ml.eval.visdrone import parse_visdrone

# VisDrone-DET annotation lines: x, y, w, h, score, category, truncation, occlusion.
# Categories: 0 ignored region, 1 pedestrian, 2 people, 4 car.
SAMPLE = """\
684,8,273,116,0,0,0,0
10,20,5,15,1,1,0,0
100,200,8,12,1,2,0,1
300,300,40,20,1,4,0,0
"""


def test_pedestrians_and_people_become_person_boxes_and_ignored_regions_are_kept_apart():
    people, ignored = parse_visdrone(SAMPLE)

    assert people == [(10.0, 20.0, 15.0, 35.0), (100.0, 200.0, 108.0, 212.0)]
    assert ignored == [(684.0, 8.0, 957.0, 124.0)]


def test_trailing_commas_and_blank_lines_are_tolerated():
    people, ignored = parse_visdrone("\n10,20,5,15,1,1,0,0,\n\n")

    assert people == [(10.0, 20.0, 15.0, 35.0)]
    assert ignored == []
