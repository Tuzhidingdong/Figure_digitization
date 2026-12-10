from __future__ import annotations

import math

from PIL import Image, ImageDraw

from scientific_figure_data.models import AxisCalibration
from scientific_figure_data.raster import map_explicit_polyline, trace_monotonic_color


def test_monotonic_color_trace_orders_only_real_source_pixels_across_noisy_fragments(
    tmp_path,
):
    image_path = tmp_path / "noisy_broken_monotonic_color_trace.png"
    image = Image.new("RGB", (300, 180), "white")
    draw = ImageDraw.Draw(image)
    color = (224, 34, 46)
    plot_box = (15, 15, 285, 165)

    def curve_y(pixel_x: int) -> int:
        fraction = pixel_x - 30
        return int(round(118 - 0.17 * fraction + 2.0 * math.sin(fraction / 23.0)))

    # Three genuine source fragments from one left-to-right curve. The short
    # gaps must remain gaps: fragment association may group the path, but may
    # not insert pixels between its source segments.
    for start_x, end_x in ((30, 88), (96, 154), (162, 250)):
        draw.line(
            [(x, curve_y(x)) for x in range(start_x, end_x + 1)],
            fill=color,
            width=3,
        )

    # A tiny same-colour side spur models a noisy branch at a curve junction.
    branch_x = 128
    branch_y = curve_y(branch_x)
    draw.line(
        [(branch_x, branch_y), (branch_x + 1, branch_y + 2)],
        fill=color,
        width=1,
    )
    image.save(image_path)

    points, qc = trace_monotonic_color(
        str(image_path),
        color,
        0,
        None,
        None,
        plot_box=plot_box,
        associate_full_span_fragments=True,
    )

    assert points, qc
    pixel_xs = [int(point.pixel_x) for point in points]
    assert all(left <= right for left, right in zip(pixel_xs, pixel_xs[1:]))
    assert len(pixel_xs) == len(set(pixel_xs))
    assert all(float(point.pixel_x).is_integer() for point in points)
    assert all(float(point.pixel_y).is_integer() for point in points)
    assert qc["generated_pixels"] == 0
    assert qc["interpolated_pixels"] == 0
    assert qc["pixel_x_ordering"]["status"] == "STRICTLY_INCREASING"
    assert qc["pixel_x_ordering"]["one_source_pixel_per_integer_x_column"] is True
    assert len(points) == sum(
        segment["point_count"] for segment in qc["path_segments"]
    )
    assert qc["path_segment_count"] >= 2, qc

    with Image.open(image_path) as source:
        assert all(
            source.getpixel((int(point.pixel_x), int(point.pixel_y))) == color
            for point in points
        ), "Every emitted coordinate must identify a matching pixel in the source image."


def test_map_explicit_polyline_preserves_non_monotonic_cv_eis_order():
    x_calibration = AxisCalibration(
        axis="x", unit=None, slope=1.0, intercept=0.0, anchors=[], rmse=0.0
    )
    y_calibration = AxisCalibration(
        axis="y", unit=None, slope=-1.0, intercept=100.0, anchors=[], rmse=0.0
    )
    explicit_path = [
        (10, 40),
        (28, 22),
        (17, 55),
        (12, 63),
        (34, 18),
    ]

    mapped = map_explicit_polyline(
        explicit_path, x_calibration, y_calibration
    )

    assert [(point.pixel_x, point.pixel_y) for point in mapped] == [
        (float(pixel_x), float(pixel_y))
        for pixel_x, pixel_y in explicit_path
    ]
    assert [point.point_index for point in mapped] == list(range(len(explicit_path)))
    assert any(
        left.pixel_x > right.pixel_x
        for left, right in zip(mapped, mapped[1:])
    )
