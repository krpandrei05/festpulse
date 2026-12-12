import numpy as np

from festpulse_ml.data.masking import FILL, mask_regions


def test_ignored_regions_are_filled_grey_and_the_rest_is_untouched():
    image = np.zeros((10, 20, 3), dtype=np.uint8)

    out = mask_regions(image, [(2.0, 3.0, 5.0, 6.0)])

    assert (out[3:6, 2:5] == FILL).all()
    out[3:6, 2:5] = 0
    assert not out.any()
    assert not image.any()  # the input is not modified


def test_regions_past_the_border_are_clipped_and_fractional_edges_cover_partial_pixels():
    image = np.zeros((10, 20, 3), dtype=np.uint8)

    out = mask_regions(image, [(17.5, -4.0, 30.0, 2.2)])

    filled = np.argwhere(out[:, :, 0] == FILL)
    assert filled[:, 0].min() == 0 and filled[:, 0].max() == 2    # rows 0..2 (2.2 covers part of row 2)
    assert filled[:, 1].min() == 17 and filled[:, 1].max() == 19  # cols 17..19
