import time

from app.analysis import design_zones as dz
from app.analysis.design_scene import check


def fitting(name, count, looks, w, d, h, wall=False, seat=False):
    return dz.Fitting(
        name=name, count=count, looks_like=looks, width_m=w, depth_m=d, height_m=h,
        against_wall=wall, seat_at_it=seat,
    )  # fmt: skip


POTTERY = [
    dz.Area(
        name="Shop and welcome",
        where="entrance",
        fittings=[fitting("Sales counter", 1, "counter", 1.4, 0.6, 1.0)],
    ),
    dz.Area(
        name="Throwing area",
        where="middle",
        fittings=[
            fitting("Throwing wheel", 5, "round_machine", 0.7, 0.7, 0.6, seat=True),
            fitting("Wedging table", 1, "table", 1.5, 0.75, 0.9),
        ],
    ),
    dz.Area(
        name="Kiln and drying",
        where="back",
        fittings=[
            fitting("Kiln", 1, "machine", 0.9, 0.9, 1.5, wall=True),
            fitting("Drying rack", 3, "shelf", 1.2, 0.5, 2.0, wall=True),
        ],
    ),
]


def test_a_pottery_studio_gets_its_wheels_and_kiln():
    began = time.perf_counter()
    scene, info = dz.generate(POTTERY, 9, 7, "workshop", 0.8)
    assert time.perf_counter() - began < 10
    labels = [o.label for o in scene.objects]
    assert labels.count("Throwing wheel") == 5 and "Kiln" in labels
    assert labels.count("Stool") == 5
    assert not [i for i in check(scene) if i.severity == "error"]
    assert "Kiln" in info["note"]  # said to be a plain stand-in
    kiln = next(o for o in scene.objects if o.label == "Kiln")
    side = {0: kiln.z, 180: 7 - kiln.z, 270: kiln.x, 90: 9 - kiln.x}
    assert side[kiln.rotation] <= 0.45 + 0.13  # its back is to a wall
    # The oven end of the room is not the entrance.
    assert kiln.z < scene.room.depth / 2


def test_what_does_not_fit_is_named():
    big = [
        dz.Area(
            name="Hall",
            where="middle",
            fittings=[fitting("Loom", 8, "machine", 2.0, 1.8, 1.6)],
        )
    ]
    scene, info = dz.generate(big, 5, 4, "workshop", 0.8)
    left = 8 - sum(o.label == "Loom" for o in scene.objects)
    assert left and f"Loom ×{left}" in info["note"]
    assert not [i for i in check(scene) if i.severity == "error"]
