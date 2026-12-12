import pytest

from festpulse_ml.eval.metrics import ImageResult, detection_metrics

A = (0.0, 0.0, 10.0, 10.0)
B = (100.0, 100.0, 110.0, 110.0)
FAR = (500.0, 500.0, 510.0, 510.0)


def test_one_person_found_once_scores_perfectly():
    m = detection_metrics([ImageResult(preds=[(A, 0.9)], people=[A])])

    assert (m.recall, m.precision, m.ap50) == (1.0, 1.0, 1.0)


def test_a_second_box_on_the_same_person_is_a_false_alarm():
    m = detection_metrics([ImageResult(preds=[(A, 0.9), (A, 0.8)], people=[A])])

    assert m.recall == 1.0
    assert m.precision == 0.5
    assert m.ap50 == 1.0  # the duplicate ranks after the hit, so it never lowers precision at any recall


def test_worked_example_false_alarm_ranked_first_and_one_person_missed():
    # Ranked: FAR (false alarm) then A (hit); B is never found.
    # Precision/recall after each: (0, 0), then (0.5, 0.5). AP = 0.5 recall * 0.5 precision.
    m = detection_metrics([ImageResult(preds=[(FAR, 0.9), (A, 0.8)], people=[A, B])])

    assert m.recall == 0.5
    assert m.precision == 0.5
    assert m.ap50 == pytest.approx(0.25)


def test_people_are_pooled_across_images():
    m = detection_metrics([
        ImageResult(preds=[(A, 0.9)], people=[A]),
        ImageResult(preds=[], people=[B]),
    ])

    assert m.recall == 0.5
    assert m.n_people == 2


def test_a_box_centred_in_an_ignored_region_is_neither_hit_nor_false_alarm():
    crowd_blob = (400.0, 400.0, 600.0, 600.0)  # VisDrone category 0
    m = detection_metrics([
        ImageResult(preds=[(FAR, 0.95), (A, 0.9)], people=[A], ignored=[crowd_blob]),
    ])

    assert (m.recall, m.precision, m.ap50) == (1.0, 1.0, 1.0)
    assert m.n_preds == 1


def test_low_confidence_hits_count_for_ap_but_not_for_recall_at_the_threshold():
    m = detection_metrics([ImageResult(preds=[(A, 0.1)], people=[A])], conf_threshold=0.25)

    assert m.recall == 0.0
    assert m.ap50 == 1.0
