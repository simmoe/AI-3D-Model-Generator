"""Test OpenSCAD-teknikker for rendertid og korrekthed."""
import subprocess
import tempfile
import os

SCAD = "/Applications/OpenSCAD-2021.01.app/Contents/MacOS/OpenSCAD"

tests = {
    "hull_handle": """
hull() {
    translate([40, 0, 80]) rotate([0, 90, 0]) cylinder(h=4, r=8, $fn=30);
    translate([40, 0, 20]) rotate([0, 90, 0]) cylinder(h=4, r=8, $fn=30);
}
""",
    "ergonomic_handle": """
hull() {
    translate([45, 0, 90]) rotate([0, 90, 0]) cylinder(h=5, d=14, $fn=30);
    translate([55, 0, 70]) rotate([0, 90, 0]) cylinder(h=5, d=12, $fn=30);
    translate([55, 0, 40]) rotate([0, 90, 0]) cylinder(h=5, d=12, $fn=30);
    translate([45, 0, 20]) rotate([0, 90, 0]) cylinder(h=5, d=14, $fn=30);
}
""",
    "vent_slots_radial": """
difference() {
    cylinder(h=100, d=90, $fn=40);
    cylinder(h=100.02, d=86, $fn=40);
    for (i = [0:5]) {
        rotate([0, 0, i * 60])
        translate([40, -1.5, 30 + i*8])
        cube([10, 3, 15]);
    }
}
""",
    "snap_fit_tab": """
union() {
    cube([3, 8, 10]);
    translate([3, 0, 8]) rotate([0, 30, 0]) cube([2, 8, 3]);
}
""",
    "feet_conical": """
for (a = [0, 90, 180, 270]) {
    rotate([0, 0, a])
    translate([30, 0, 0])
    cylinder(h=3, d1=10, d2=8, $fn=20);
}
""",
    "screw_posts": """
difference() {
    union() {
        for (a = [0, 90, 180, 270]) {
            rotate([0, 0, a])
            translate([35, 0, 0])
            cylinder(h=8, d=8, $fn=20);
        }
    }
    for (a = [0, 90, 180, 270]) {
        rotate([0, 0, a])
        translate([35, 0, -0.01])
        cylinder(h=8.02, d=2.5, $fn=20);
    }
}
""",
    "ribs_internal": """
for (a = [0, 90, 180, 270]) {
    rotate([0, 0, a])
    translate([38, -1, 0])
    cube([5, 2, 80]);
}
""",
    "lip_for_lid": """
difference() {
    cylinder(h=5, d=90, $fn=40);
    translate([0, 0, -0.01])
    cylinder(h=5.02, d=86, $fn=40);
}
""",
    "cup_body_hollow": """
$fn = 40;
difference() {
    cylinder(h=100, d=90);
    translate([0, 0, 2])
    cylinder(h=99, d=86);
}
""",
    "lid_with_lip": """
$fn = 40;
union() {
    cylinder(h=3, d=92);
    translate([0, 0, 3])
    difference() {
        cylinder(h=5, d=86);
        translate([0, 0, -0.01])
        cylinder(h=5.02, d=82);
    }
}
""",
    "rotate_extrude_profile": """
$fn = 40;
rotate_extrude()
polygon(points=[
    [35, 0], [45, 0], [45, 2], [44, 2],
    [44, 100], [45, 100], [45, 102],
    [35, 102], [35, 100], [36, 100],
    [36, 2], [35, 2]
]);
""",
    "full_cup_assembly": """
$fn = 40;
wall = 2;
od = 90;
id = od - wall*2;
h = 100;

// Krop
difference() {
    cylinder(h=h, d=od);
    translate([0, 0, wall])
    cylinder(h=h, d=id);
    // Ventilationsslots
    for (i = [0:5]) {
        rotate([0, 0, i*60])
        translate([od/2-wall/2, -1.5, 60 + i*5])
        cube([wall+1, 3, 12]);
    }
}

// Lip til laag
translate([0, 0, h])
difference() {
    cylinder(h=3, d=od);
    translate([0, 0, -0.01])
    cylinder(h=3.02, d=id-1);
}

// Haandtag
translate([od/2, 0, 0])
hull() {
    translate([0, 0, 80]) rotate([0, 90, 0]) cylinder(h=5, d=14);
    translate([10, 0, 65]) rotate([0, 90, 0]) cylinder(h=5, d=12);
    translate([10, 0, 35]) rotate([0, 90, 0]) cylinder(h=5, d=12);
    translate([0, 0, 20]) rotate([0, 90, 0]) cylinder(h=5, d=14);
}

// Foedder
for (a = [0, 90, 180, 270]) {
    rotate([0, 0, a])
    translate([30, 0, 0])
    cylinder(h=3, d1=10, d2=8);
}
""",
}

for name, code in tests.items():
    with tempfile.NamedTemporaryFile(suffix=".scad", mode="w", delete=False) as f:
        f.write(code)
        scad = f.name
    stl = scad.replace(".scad", ".stl")
    r = subprocess.run([SCAD, "-o", stl, scad], capture_output=True, text=True, timeout=60)
    ok = r.returncode == 0 and os.path.exists(stl)
    time_line = [l for l in r.stderr.split("\n") if "rendering time" in l.lower()]
    t = time_line[0].split("time:")[1].strip() if time_line else "?"
    sz = os.path.getsize(stl) if ok and os.path.exists(stl) else 0
    status = "OK" if ok else "FAIL"
    print(f"{name:28s} {status:4s}  {t:20s}  {sz:>8d} bytes")
    if not ok:
        print(f"  ERR: {r.stderr[:200]}")
    os.unlink(scad)
    if os.path.exists(stl):
        os.unlink(stl)
