from festpulse_ml.data.yolo_format import to_yolo_lines


def test_a_person_box_becomes_a_normalised_centre_and_size_line():
    # 100 x 50 image; box x 10..30, y 5..25 -> centre (20, 15), size 20 x 20.
    lines = to_yolo_lines([(10.0, 5.0, 30.0, 25.0)], width=100, height=50)

    assert lines == ["0 0.200000 0.300000 0.200000 0.400000"]


def test_boxes_are_clipped_to_the_image_and_empty_ones_dropped():
    lines = to_yolo_lines(
        [(-10.0, 40.0, 10.0, 60.0),      # half outside left and bottom
         (120.0, 10.0, 130.0, 20.0)],    # fully outside
        width=100, height=50,
    )

    assert lines == ["0 0.050000 0.900000 0.100000 0.200000"]
