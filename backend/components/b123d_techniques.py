# ============================================================
# build123d Teknik-Reference — verificerede patterns
# ============================================================
# Denne fil bruges som reference i AI-prompts.
# Alle patterns er testet med build123d 0.10.0 paa macOS.
# Kopiér og tilpas variablerne til din del.
# ============================================================

# --- PATTERN 1: Hul cylinder (kop, vase, roer) ---
# Brug naar: Cylindriske beholdere, kopper, vaser, runde enclosures
#
# import build123d as bd
# import sys
# OUTPUT_PATH = sys.argv[1]
# wall = 2
# outer_r = 35
# height = 80
# with bd.BuildPart() as part:
#     bd.Cylinder(radius=outer_r, height=height)
#     bd.offset(amount=-wall, openings=part.faces().sort_by(bd.Axis.Z)[-1:])
# bd.export_stl(part.part, OUTPUT_PATH)
#
# Note: offset() med openings= laver shell. Render: <0.2s

# --- PATTERN 2: Ergonomisk haandtag (sweep/loft) ---
# Brug naar: Kopper, krus, vaerktoejer, greb
#
# # Haandtagsprofil som extruded sketch paa siden
# with bd.BuildSketch(bd.Plane.XZ) as sk:
#     with bd.BuildLine():
#         bd.Line((attach_r, top_z), (attach_r + curve_out, mid_z + 10))
#         bd.Line((attach_r + curve_out, mid_z + 10), (attach_r + curve_out, mid_z - 10))
#         bd.Line((attach_r + curve_out, mid_z - 10), (attach_r, bot_z))
#     bd.make_face()
# bd.extrude(amount=thick / 2, both=True)
#
# Note: Line-baseret profil giver fuld kontrol over kurven. Render: <0.1s

# --- PATTERN 3: Rektangulaert enclosure (kasse med afrundede kanter) ---
# Brug naar: Elektronik-kabinetter, bokse, rektangulaere enclosures
#
# with bd.BuildPart() as part:
#     bd.Box(length=width, width=depth, height=height)
#     bd.fillet(part.edges().filter_by(bd.Axis.Z), radius=corner_r)
#     bd.offset(amount=-wall, openings=part.faces().sort_by(bd.Axis.Z)[-1:])
#
# Note: fillet() FOER offset() — ellers kan shell fejle. Render: <0.3s

# --- PATTERN 4: Ventilationshuller (radiale) ---
# Brug naar: Elektronik-kabinetter, kopper, enclosures der skal koele
#
# with bd.BuildSketch(top_face) as vent_sk:
#     with bd.PolarLocations(radius, count=8):
#         bd.SlotOverall(width=12, height=3)  # width SKAL vaere > height!
# bd.extrude(amount=-depth, mode=bd.Mode.SUBTRACT)
#
# Note: SlotOverall(width=STOERSTE_maal, height=MINDSTE_maal). width SKAL vaere stoerre end height!

# --- PATTERN 5: Ventilationshuller (lineaere) ---
# Brug naar: Sider af kabinetter, flader der skal ventileres
#
# with bd.BuildSketch(side_face) as vent_sk:
#     with bd.Locations([(0, i * spacing, 0) for i in range(count)]):
#         bd.SlotOverall(width=slot_len, height=slot_w)
# bd.extrude(amount=-wall - 1, mode=bd.Mode.SUBTRACT)

# --- PATTERN 6: Snap-fit tab ---
# Brug naar: Laag-samling, klip-fastgoerelse
#
# with bd.Locations([(x, y, z)]):
#     with bd.BuildSketch(bd.Plane.XZ):
#         with bd.BuildLine():
#             bd.Polyline([(0, 0), (0, tab_h), (hook, tab_h - 1), (0, tab_h - 2)])
#         bd.make_face()
#     bd.extrude(amount=tab_w / 2, both=True)

# --- PATTERN 7: Koniske foedder ---
# Brug naar: Stabilitet, luft under bunden
#
# with bd.Locations(positions):
#     bd.Cone(bottom_radius=5, top_radius=3, height=4, mode=bd.Mode.ADD)
#
# Note: Placer 3-4 foedder symmetrisk. Render: <0.05s

# --- PATTERN 8: Skrueposter ---
# Brug naar: Samling af to dele med skruer
#
# with bd.Locations(post_positions):
#     bd.Cylinder(radius=post_r, height=post_h)
# # Skruehuller
# with bd.Locations(post_positions):
#     bd.Cylinder(radius=screw_r, height=post_h + 1, mode=bd.Mode.SUBTRACT)

# --- PATTERN 9: Lip/kant til laag ---
# Brug naar: Laag der skal sidde fast paa en base
#
# # Paa basen: indvendig kant
# with bd.BuildPart() as base:
#     bd.Cylinder(radius=outer_r, height=height)
#     bd.offset(amount=-wall, openings=base.faces().sort_by(bd.Axis.Z)[-1:])
#     # Lip: ekstra indvendig ring i toppen
#     with bd.BuildSketch(base.faces().sort_by(bd.Axis.Z)[-1]):
#         bd.Circle(radius=outer_r - wall)
#         bd.Circle(radius=outer_r - wall - lip_w, mode=bd.Mode.SUBTRACT)
#     bd.extrude(amount=lip_h)
#
# # Paa laaget: ydre ring der passer udenom
# with bd.BuildPart() as lid:
#     bd.Cylinder(radius=outer_r, height=lid_h)
#     # Indvendig spor til lip
#     with bd.BuildSketch(lid.faces().sort_by(bd.Axis.Z)[0]):
#         bd.Circle(radius=outer_r - wall + tolerance)
#         bd.Circle(radius=outer_r - wall - lip_w - tolerance, mode=bd.Mode.SUBTRACT)
#     bd.extrude(amount=-lip_h, mode=bd.Mode.SUBTRACT)

# --- PATTERN 10: Forstærkningsribber ---
# Brug naar: Tynde vaegge der skal styrkes
#
# for angle in [0, 90, 180, 270]:
#     with bd.BuildSketch(bd.Plane.XZ.rotated((0, 0, angle))):
#         bd.Rectangle(rib_thickness, rib_height)
#     bd.extrude(amount=rib_length / 2, both=True)

# --- PATTERN 11: Fillet kanter (SIKKERT) ---
# Brug naar: Afrundede kanter (ergonomi, aestetik)
#
# VIGTIGT: Fillet fejler hvis radius er for stor. Brug ALTID try/except.
# Fillet ALDRIG alle kanter paa en gang — vaelg specifikke kanter.
#
# try:
#     bd.fillet(part.edges().filter_by(bd.Axis.Z), radius=min(2, wall * 0.4))
# except ValueError:
#     pass  # Spring over hvis radius er for stor
#
# Note: Radius SKAL vaere < halvdelen af mindste tilstoedende flade. Hold radius <= 2mm for sikkerhed.

# --- PATTERN 12: Komponent-slot (udskæring til elektronik) ---
# Brug naar: PCB, Arduino, Raspberry Pi, sensorer
#
# with bd.Locations([(comp_x, comp_y, comp_z)]):
#     bd.Box(
#         length=comp_w + tolerance * 2,
#         width=comp_d + tolerance * 2,
#         height=comp_h + tolerance,
#         mode=bd.Mode.SUBTRACT
#     )

# --- PATTERN 13: Port-udskæring (USB, strøm, etc.) ---
# Brug naar: Aabninger i vaegge til kabler/stik
#
# # Placer paa vaeggens midte-face
# with bd.BuildSketch(wall_face) as port_sk:
#     bd.Rectangle(port_w + 1, port_h + 1)
# bd.extrude(amount=-wall - 1, mode=bd.Mode.SUBTRACT)

# --- PATTERN 14: Loft mellem profiler (organiske former) ---
# Brug naar: Koniske kopper, vaser med skiftende profil
#
# with bd.BuildPart() as part:
#     with bd.BuildSketch(bd.Plane.XY):
#         bd.Circle(radius=bottom_r)
#     with bd.BuildSketch(bd.Plane.XY.offset(height)):
#         bd.Circle(radius=top_r)
#     bd.loft()
#     bd.offset(amount=-wall, openings=part.faces().sort_by(bd.Axis.Z)[-1:])
#
# Note: Loft mellem to cirkler = konisk form. Shell bagefter. Render: <0.3s
