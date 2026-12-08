

PLOT_BOX = (20, 20, 380, 270)


def _extract_marker_series(*args, **kwargs):
    from scientific_figure_data.marker_extractor import extract_marker_series

    return extract_marker_series(*args, **kwargs)


def _canvas():
    import pytest

    image_module = pytest.importorskip("PIL.Image")
    draw_module = pytest.importorskip("PIL.ImageDraw")
    image = image_module.new("RGB", (400, 300), "white")
    return image, draw_module.Draw(image)


def _nearest_point(points, expected):
    ex, ey = expected
    return min(
        points,
        key=lambda point: (point["pixel_x"] - ex) ** 2
        + (point["pixel_y"] - ey) ** 2,
    )


def test_solid_circle_and_hollow_square_are_separate_color_series(tmp_path):
    image, draw = _canvas()
    circle_centers = [(55, 70), (105, 100), (155, 130), (205, 160)]
    square_centers = [(55, 210), (105, 205), (155, 200), (205, 195)]
    for center in circle_centers:
        x, y = center
        draw.ellipse((x - 5, y - 5, x + 5, y + 5), fill=(220, 35, 45))
    for center in square_centers:
        x, y = center
        draw.rectangle((x - 5, y - 5, x + 5, y + 5), outline=(35, 80, 210), width=2)
    source = tmp_path / "solid_and_hollow.png"
    image.save(source)

    result = _extract_marker_series(source, PLOT_BOX, audit_path=tmp_path / "audit.png")

    assert len(result["series"]) == 2, result
    assert sorted(series["point_count"] for series in result["series"]) == [4, 4]
    red = next(series for series in result["series"] if series["source_lab_center"][1] > 50)
    blue = next(series for series in result["series"] if series is not red)
    assert len(red["points"]) == len(circle_centers)
    assert len(blue["points"]) == len(square_centers)
    for expected in circle_centers:
        point = _nearest_point(red["points"], expected)
        assert abs(point["pixel_x"] - expected[0]) <= 1.5
        assert abs(point["pixel_y"] - expected[1]) <= 1.5
    for expected in square_centers:
        point = _nearest_point(blue["points"], expected)
        assert abs(point["pixel_x"] - expected[0]) <= 1.5
        assert abs(point["pixel_y"] - expected[1]) <= 1.5
        assert point["morphology"]["shape"] == "HOLLOW"
    assert result["audit_image_path"] == str(tmp_path / "audit.png")
    assert (tmp_path / "audit.png").is_file()
    assert all(
        point["provenance"] == "DIRECT_MARKER_CENTROID" for point in result["points"]
    )


def test_axis_spines_on_plot_box_edges_do_not_bias_background_estimate(tmp_path):
    import pytest

    image_module = pytest.importorskip("PIL.Image")
    draw_module = pytest.importorskip("PIL.ImageDraw")
    image = image_module.new("RGB", (320, 260), "white")
    draw = draw_module.Draw(image)
    draw.rectangle((30, 25, 295, 230), outline=(35, 35, 35), width=2)
    red_centers = [(55, 75), (100, 95), (145, 120), (190, 145), (235, 170)]
    blue_centers = [(55, 190), (100, 180), (145, 170), (190, 160), (235, 150)]
    for x, y in red_centers:
        draw.ellipse((x - 5, y - 5, x + 5, y + 5), fill=(220, 35, 45))
    for x, y in blue_centers:
        draw.rectangle((x - 5, y - 5, x + 5, y + 5), fill=(35, 80, 210))
    source = tmp_path / "axis_spines_at_plot_edges.png"
    image.save(source)

    result = _extract_marker_series(source, (30, 25, 295, 230))

    assert len(result["series"]) == 2, (
        f"diagnostics={result['diagnostics']}; "
        f"overlaps={result['overlap_regions']}; "
        f"rejected={result['rejected_regions']}"
    )
    observed_counts = sorted(series["point_count"] for series in result["series"])
    assert observed_counts == [5, 5], {
        "counts": observed_counts,
        "points_by_series": {
            series["series_id"]: [
                (point["pixel_x"], point["pixel_y"])
                for point in series["points"]
            ]
            for series in result["series"]
        },
        "overlaps": result["overlap_regions"],
        "rejected": result["rejected_regions"],
        "diagnostics": result["diagnostics"],
    }
    assert result["diagnostics"]["candidate_count"] == 10
    for expected in red_centers + blue_centers:
        point = _nearest_point(result["points"], expected)
        assert abs(point["pixel_x"] - expected[0]) <= 1.5
        assert abs(point["pixel_y"] - expected[1]) <= 1.5


def test_markers_on_thin_connecting_lines_are_detected_without_line_points(tmp_path):
    image, draw = _canvas()
    centers = [(45, 80), (100, 105), (155, 130), (210, 155), (265, 180)]
    draw.line(centers, fill=(45, 150, 85), width=2)
    for x, y in centers:
        draw.ellipse((x - 5, y - 5, x + 5, y + 5), fill=(45, 150, 85))
    source = tmp_path / "markers_and_line.png"
    image.save(source)

    result = _extract_marker_series(source, PLOT_BOX)

    assert len(result["series"]) == 1, result
    assert result["series"][0]["point_count"] == len(centers), result
    for expected in centers:
        point = _nearest_point(result["points"], expected)
        assert abs(point["pixel_x"] - expected[0]) <= 1.5
        assert abs(point["pixel_y"] - expected[1]) <= 1.5
    assert result["diagnostics"]["candidate_count"] == len(centers)


def test_dense_overlapping_platform_is_reported_without_synthetic_points(tmp_path):
    image, draw = _canvas()
    # Three colored marker series crowd into a single visually inseparable band.
    for x in range(80, 240, 9):
        draw.ellipse((x - 5, 52 - 5, x + 5, 52 + 5), fill=(220, 35, 45))
        draw.rectangle((x - 5, 55 - 5, x + 5, 55 + 5), fill=(35, 80, 210))
        draw.ellipse((x - 5, 58 - 5, x + 5, 58 + 5), outline=(35, 160, 80), width=2)
    source = tmp_path / "dense_platform.png"
    image.save(source)

    result = _extract_marker_series(source, PLOT_BOX)

    assert result["status"] == "DENSE_OVERLAP_UNCERTAIN", result
    assert result["overlap_regions"], result
    assert all(
        item["status"] == "DENSE_OVERLAP_UNCERTAIN" for item in result["overlap_regions"]
    )
    assert result["source_pixel_integrity"]["generated_pixels"] == 0
    assert result["source_pixel_integrity"]["interpolated_pixels"] == 0
    assert all(
        point["provenance"] == "DIRECT_MARKER_CENTROID" for point in result["points"]
    )


def test_legend_exclusion_box_removes_markers_before_detection(tmp_path):
    image, draw = _canvas()
    visible_centers = [(55, 100), (105, 120), (155, 140)]
    legend_centers = [(280, 70), (310, 70)]
    for center in visible_centers + legend_centers:
        x, y = center
        draw.ellipse((x - 5, y - 5, x + 5, y + 5), fill=(210, 45, 55))
    source = tmp_path / "legend_excluded.png"
    image.save(source)

    result = _extract_marker_series(
        source,
        PLOT_BOX,
        legend_exclusion_boxes=[[265, 55, 325, 85]],
    )

    assert sum(series["point_count"] for series in result["series"]) == len(visible_centers)
    assert all(
        not (265 <= point["pixel_x"] < 325 and 55 <= point["pixel_y"] < 85)
        for point in result["points"]
    )
    assert result["diagnostics"]["legend_pixels_removed"] > 0


def test_filled_triangles_and_hollow_diamonds_work_with_grayscale_series(tmp_path):
    image, draw = _canvas()
    triangle_centers = [(65, 75), (115, 90), (165, 105)]
    diamond_centers = [(65, 175), (115, 185), (165, 195)]
    for x, y in triangle_centers:
        draw.polygon([(x, y - 6), (x - 6, y + 5), (x + 6, y + 5)], fill=(90, 90, 90))
    for x, y in diamond_centers:
        draw.polygon(
            [(x, y - 6), (x + 6, y), (x, y + 6), (x - 6, y)],
            outline=(175, 175, 175),
            width=2,
        )
    source = tmp_path / "gray_triangle_diamond.png"
    image.save(source)

    result = _extract_marker_series(source, PLOT_BOX)

    assert len(result["series"]) == 2, result
    assert sorted(item["point_count"] for item in result["series"]) == [3, 3]
    for expected in triangle_centers + diamond_centers:
        point = _nearest_point(result["points"], expected)
        assert abs(point["pixel_x"] - expected[0]) <= 1.5
        assert abs(point["pixel_y"] - expected[1]) <= 1.5


def test_same_gray_color_uses_marker_morphology_to_split_series(tmp_path):
    image, draw = _canvas()
    solid_centers = [(70, 80), (125, 105), (180, 130)]
    hollow_centers = [(70, 190), (125, 190), (180, 190)]
    for x, y in solid_centers:
        draw.ellipse((x - 5, y - 5, x + 5, y + 5), fill=(95, 95, 95))
    for x, y in hollow_centers:
        draw.rectangle((x - 5, y - 5, x + 5, y + 5), outline=(95, 95, 95), width=2)
    source = tmp_path / "same_color_different_morphology.png"
    image.save(source)

    result = _extract_marker_series(source, PLOT_BOX)

    assert len(result["series"]) == 2, result
    assert sorted(item["point_count"] for item in result["series"]) == [3, 3]
    assert {point["morphology"]["shape"] for point in result["points"]} == {
        "HOLLOW", "SOLID_OR_FILLED"
    }
