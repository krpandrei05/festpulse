import numpy as np

from festpulse_ml.eval.lighting import is_night


def test_a_dark_frame_is_night_and_a_bright_one_is_day():
    dark = np.full((72, 128, 3), 25, dtype=np.uint8)
    bright = np.full((72, 128, 3), 140, dtype=np.uint8)

    assert is_night(dark)
    assert not is_night(bright)


def test_a_few_stage_lights_do_not_turn_night_into_day():
    frame = np.full((72, 128, 3), 20, dtype=np.uint8)
    frame[:6, :10] = 255  # a lit stage in one corner, under 1% of the pixels

    assert is_night(frame)


def test_grayscale_frames_work_and_the_threshold_is_a_parameter():
    grey = np.full((72, 128), 70, dtype=np.uint8)

    assert not is_night(grey, max_mean_luma=60)
    assert is_night(grey, max_mean_luma=80)
