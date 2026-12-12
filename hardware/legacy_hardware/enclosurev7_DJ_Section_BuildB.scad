// =====================================================================
//  Juice spectrophotometer - OPTICAL BLOCK v6
//  OpenSCAD, units = mm.
//
//  parts:  part = "body" | "aperture" | "lid" | "all"
//
//  ---------------------------------------------------------------
//  WHAT IS DIFFERENT FROM v5, AND WHY
//  ---------------------------------------------------------------
//  v5 aimed both LED bores at the PINHOLE, on the theory that the
//  pinhole then acted as a common source. That was wrong. A pinhole is
//  a field stop, not a diffuser: light keeps its direction through it.
//  A ray entering at 17 deg leaves at 17 deg, and 24 mm later it has
//  wandered 7.3 mm off axis - straight into the side wall of the
//  detector tunnel, which is only +/-1.25 mm wide. Hence no light.
//
//  v6 aims both LED bores at the DETECTOR LAND instead. The two beams
//  now CONVERGE on the sensor aperture, so the central ray of each LED
//  arrives dead on axis with zero lateral offset. Nothing has to be
//  opened up.
//
//  The two LEDs are stacked ABOVE and BELOW the beam axis rather than
//  left and right. That matters: the detector aperture is 2.5 mm wide
//  but 7 mm tall, so vertical excursion is cheap and lateral is not.
//  The tunnel accepts +/-24 deg vertically against +/-9 deg laterally.
//
//  Each LED keeps its own path, and that is fine. Every absorbance is
//  ratioed against a blank taken on the SAME source,
//      A = -log10( I_sample / I_blank ),
//  so path length and geometry cancel. The sources never needed to
//  share an optical path - they only need their own stable one.
//
//  Also in this revision:
//    - TSL2591 upper screw holes raised 0.5 mm  (ts_hole_dz_top)
//    - AS7343 +Y screw hole moved 0.5 mm        (as_hole_adj)
//    - pinhole plate now carries TWO holes, one per beam, on the
//      converging axes. Default bored out to 2.0 mm for light.
//    - cuvette well unchanged. You said it was perfect.
//
//  PRINT: PETG. 0.2 mm layers, 4 perimeters. Black. Base down.
// =====================================================================

part     = "body";
fix_mode = "nut";    // "nut" | "insert" | "selftap"
$fn      = 72;

// =====================================================================
//   >>>>>  CALIPER BLOCK  <<<<<
// =====================================================================

// ---- cuvette -------------------------------------- CALIPER (SETTLED)
cuv_w   = 12.15;  // confirmed good, do not change
cuv_d   = 12.15;  // confirmed good, do not change
cuv_fit = 0.25;   // confirmed good, do not change
cuv_h   = 45.00;  // CALIPER  overall cuvette height, for the lid hood

// ---- AS7343, Pimoroni breakout, seats into the +X face ------ CALIPER
as_pcb_w    = 19.0; // CALIPER  board width (the axis carrying both holes)
as_pcb_h    = 21.0; // CALIPER  board height
as_hole_dx  = 14.0; // CALIPER  nominal centre-to-centre of the two holes
as_hole_top =  2.5; // CALIPER  hole centre line UP to the board top edge
as_chip_dy  =  3.0; // CALIPER  hole centre line DOWN to the sensor window
as_chip_dx  =  0.0; // CALIPER  sensor sideways offset from the midpoint
// Per-hole trim, [ -Y hole , +Y hole ]. Measured on the printed part:
// the +Y hole sat 0.5 mm too far across, so it moves +0.5.
// If it turns out to be the other hole, put the 0.5 in the first slot.
as_hole_adj = [0.0, 0.5];   // CALIPER

// ---- TSL2591, Adafruit STEMMA QT, seats into the +Y face ---- CALIPER
ts_pcb_long    = 25.4; // CALIPER  long edge  -> runs along Z
ts_pcb_short   = 17.8; // CALIPER  short edge -> runs along X
ts_hole_long   = 20.3; // CALIPER  nominal hole spacing on the long axis
ts_hole_shrt   = 12.7; // CALIPER  hole spacing on the short axis
ts_hole_dz_top = 0.50; // CALIPER  raise the UPPER pair only. Measured:
                       //          they sat 0.5 mm low. Lower pair fixed.
ts_chip_dz     = 0.0;  // CALIPER  sensor offset along the long axis
ts_chip_dx     = 0.0;  // CALIPER  sensor offset along the short axis
ts_seat_h      = 29.0;// CALIPER  total seat height; the extra sits above
                       //          the board for the STEMMA cable exit

// ---- LEDs ---------------------------------------------------- CALIPER
led_a_d    = 5.20; // CALIPER  white Nichia body dia + 0.2
led_b_d    = 5.20; // CALIPER  Bivar 405 nm body dia + 0.2 (same as above)
led_a_len  = 9.00; // CALIPER  how deep the white body sits
led_b_len  = 6.00; // CALIPER  how deep the Bivar body sits
led_flange = 1.20; // step behind the body: seats the LED, passes wires

// ---- v7: third bore for the 850 nm IR LED ---------------------------
// The white (-led_ang) and 405 nm (+led_ang) bores are UNCHANGED. The IR
// bore goes ABOVE the 405 at +ir_mult*led_ang, aimed at the same detector
// land, so all three beams still converge on the sensor with zero lateral
// offset. Set use_ir = false to get the v6 two-LED block back exactly.
use_ir     = true;
led_c_d    = 5.20; // CALIPER  850 nm LED body dia + 0.2
led_c_len  = 6.00; // CALIPER  how deep the IR body sits
ir_mult    = 3.0;  // IR bore angle = ir_mult * led_ang, ABOVE the axis.
                   //   3.0 is the smallest value that keeps the IR body
                   //   clear of the 405 body:
                   //      gap = 2*throw*sin((ir_mult-1)*led_ang/2)
                   //          = 2*42*sin(6) = 8.78 mm, same as the
                   //      white-to-405 gap that already works.
                   //   Do not go below 2.9 or the two bodies touch.

// ---- fasteners ----------------------------------------------- CALIPER
nut_af     = 5.20; // CALIPER  M2.5 nut across-flats + 0.2
nut_t      = 2.40; // CALIPER  M2.5 nut thickness + 0.4
screw_clr  = 2.80; // clearance hole for an M2.5 shank
insert_d   = 3.40;
insert_len = 4.00;
pilot_d    = 2.10;

// =====================================================================
//   DESIGN BLOCK
// =====================================================================

beam_h  = 15.0;
floor_t = 3.0;
H       = 42.0;
wall    = 3.0;

// ---- seats -----------------------------------------------------------
seat_fit      = 0.30;
seat_d        = 1.40;
seat_rim      = 1.20;
as_seat_extra = 1.00;  // extra WIDTH on the AS7343 seat
relief_d      = 3.80;
land_drop     = 1.50;
pad_d         = 6.00;
nut_skin      = 2.00;
nut_gap       = 1.20;

// ---- apertures -------------------------------------------------------
as_ap_w = 2.5;  // detector aperture WIDTH. Narrow: this is what rejects
                //   forward scatter and stray light. Do not open it up.
as_ap_h = 7.0;  // detector aperture HEIGHT. Tall: this is what lets the
                //   two converging beams in, and tolerates error in
                //   as_chip_dy.
ts_ap_w = 4.0;  // 90 deg scatter aperture
ts_ap_h = 10.0;

// ---- THE LIGHT PATH --------------------------------------------------
// Both bores are aimed at the DETECTOR LAND, not at the pinhole, so the
// two beams converge on the sensor with zero lateral offset.
led_ang = 6.0;   // PLAY  vertical half-angle between the two LED axes,
                 //   measured AT THE DETECTOR. Bigger = the LEDs
                 //   separate sooner, but the beams cross the pinhole
                 //   plate further off axis. 5 to 8 is the usable range.
throw   = 42.0;  // PLAY  distance from the detector land back to each
                 //   LED tip, along its own axis. This is what sets
                 //   how far apart the two LED bodies end up:
                 //      separation = 2 * throw * sin(led_ang)
                 //   which must beat led_d + led_flange + 1.5.
stop_land = 2.6; // solid between the pinhole plate and the cuvette
retain_t  = 2.0; // retaining wall behind the plate
funnel_d  = 9.0; // bore through that wall

// ---- drop-in pinhole plate ------------------------------------------
plate_t  = 1.20;
plate_w  = 16.0;
plate_h  = 22.0;
slot_fit = 0.25;
pin_d    = 2.00; // PLAY  diameter of EACH of the two holes. Raised from
                 //   1.0: light is the binding constraint right now.
                 //   Useful range 1.0 to 2.5; above as_ap_w the detector
                 //   tunnel becomes the limiting stop anyway.
                 //   You can also simply run with NO plate fitted.

// ---- cuvette leaf spring --------------------------------------------
use_spring    = false;   // off, as requested
spring_t      = 1.20;
spring_gap    = 2.00;
spring_push   = 0.45;
spring_bump_d = 4.00;

// ---- lid, registration, tray ears ------------------------------------
lid_t      = 2.0;
hood_fit   = 0.25;
hood_gap   = 0.0;
reg_d      = 3.00;
reg_h      = 4.00;
reg_fit    = 0.25;
reg_boss   = 6.00;
reg_slot   = 1.50;
ear_out    = 8.0;
ear_t      = 4.0;
ear_hole_d = 3.4;

// =====================================================================
//   DERIVED
// =====================================================================
wx = cuv_w + 2*cuv_fit;
wy = cuv_d + 2*cuv_fit;
zb = floor_t + beam_h;

slot_w = plate_t + 2*slot_fit;

// seats
as_seat_w  = as_pcb_w + 2*seat_fit + as_seat_extra;
as_seat_h  = as_pcb_h + 2*seat_fit;
as_seat_z1 = zb + as_chip_dy + as_hole_top + seat_fit;
ts_seat_w  = ts_pcb_short + 2*seat_fit;
ts_seat_z0 = zb + ts_chip_dz - ts_pcb_long/2 - seat_fit;

// sensor-face wall stack: well | nut_skin | nut | nut_gap | relief | seat
face_t = nut_skin + nut_t + nut_gap + relief_d + seat_d;
x1   = max(wx/2 + face_t, ts_seat_w/2 + 1.5);
ywid = max(wy/2 + face_t, as_seat_w/2 + 1.5,
           wy/2 + spring_t + spring_gap + 2);

as_seat_f = x1 - seat_d;
as_rel_f  = as_seat_f - relief_d;
as_land_f = as_seat_f - land_drop;      // <-- the aim point
as_nut_o  = as_rel_f - nut_gap;
as_nut_i  = as_nut_o - nut_t;
ts_seat_f = ywid - seat_d;
ts_rel_f  = ts_seat_f - relief_d;
ts_land_f = ts_seat_f - land_drop;
ts_nut_o  = ts_rel_f - nut_gap;
ts_nut_i  = ts_nut_o - nut_t;

// screw hole positions, with the measured per-hole trims applied
as_hz    = zb + as_chip_dy;
as_hy    = as_chip_dx;
as_holes = [as_hy - as_hole_dx/2 + as_hole_adj[0],
            as_hy + as_hole_dx/2 + as_hole_adj[1]];
ts_hx    = [ts_chip_dx - ts_hole_shrt/2, ts_chip_dx + ts_hole_shrt/2];
ts_hz    = [zb + ts_chip_dz - ts_hole_long/2,                   // lower
            zb + ts_chip_dz + ts_hole_long/2 + ts_hole_dz_top]; // upper

// optical stations, walking back from the detector
x_well   = -wx/2;
x_pin    = x_well - stop_land - slot_w/2;
x_slot0  = x_pin - slot_w/2;
x_slot1  = x_pin + slot_w/2;
x_cav_in = x_slot0 - retain_t;

led_len_max = max(led_a_len, led_b_len);
led_sep  = 2*throw*sin(led_ang);                    // tip to tip
led_tipx = as_land_f - throw*cos(led_ang);
led_tipz = throw*sin(led_ang);                      // +/- about zb
x0       = as_land_f - (throw + led_len_max + 3)*cos(led_ang);

// how far off axis each beam runs at each station
off_pin  = (as_land_f - x_pin)    * tan(led_ang);
off_near = (as_land_f - x_well)   * tan(led_ang);   // cuvette near wall
off_far  = (as_land_f - wx/2)     * tan(led_ang);   // cuvette far wall
off_cav  = (as_land_f - x_cav_in) * tan(led_ang);

// ---- IR bore, same construction one angle up ------------------------
led_c_ang  = ir_mult * led_ang;
off_pin_c  = (as_land_f - x_pin)    * tan(led_c_ang);
off_near_c = (as_land_f - x_well)   * tan(led_c_ang);
off_far_c  = (as_land_f - wx/2)     * tan(led_c_ang);
off_cav_c  = (as_land_f - x_cav_in) * tan(led_c_ang);
led_c_tipx = as_land_f - throw*cos(led_c_ang);
led_c_tipz = throw*sin(led_c_ang);
ir_gap     = 2*throw*sin((ir_mult - 1)*led_ang/2);   // IR body to 405 body

// the stop land bore has to pass every beam. With the IR bore it is no
// longer symmetric about zb, so it is given an explicit lo and hi.
stop_h  = 2*(off_pin + pin_d/2 + 0.6);           // kept for the echo
stop_lo = -(off_pin + pin_d/2 + 0.6);
stop_hi =  (use_ir ? off_pin_c : off_pin) + pin_d/2 + 0.6;

// LED cavity. Asymmetric once the IR bore is on: it has to reach higher
// above zb than below it.
cav_w = led_a_d + 6;
x_cav_out = min(led_tipx, use_ir ? led_c_tipx : led_tipx) - 1;
cav_pad   = led_a_d/2 + led_flange/2 + 2;
cav_dn    = (as_land_f - x_cav_out)*tan(led_ang)   + cav_pad;
cav_up    = (as_land_f - x_cav_out)*tan(use_ir ? led_c_ang : led_ang) + cav_pad;
cav_h     = cav_dn + cav_up;                      // kept for the echo

blen = x1 - x0;

// lid
proud     = cuv_h - (H - floor_t);
hood_rise = max(0,  proud + hood_gap);
plug_drop = max(0, -(proud + hood_gap));
hood_x0   = x_pin - slot_w/2 - 2.5;
hood_x1   = wx/2 + 2.0;
tab_h     = max(4, (H + hood_rise - 1) - (zb + plate_h/2));
reg_xa    = x0 + 8;
reg_xb    = (hood_x1 + lid_t + x1)/2;

echo(str("BLOCK  ", blen, " x ", 2*ywid, " x ", H, " mm"));
echo(str("LED tips at x ", led_tipx, ", z ", zb - led_tipz,
         " and ", zb + led_tipz));
echo(str("LED separation ", led_sep, "   body gap ", led_sep - led_a_d,
         "   FLANGE gap ", led_sep - led_a_d - led_flange,
         "   (flange gap must stay above ~1.5)"));
echo(str("beam offset: cavity ", off_cav, " | plate ", off_pin,
         " | cuvette in ", off_near, " out ", off_far,
         " | DETECTOR 0 (converging)"));
echo(str("detector aperture ", as_ap_w, " x ", as_ap_h,
         ", tunnel ", as_land_f - wx/2, " long -> accepts +/-",
         atan((as_ap_w/2)/(as_land_f - wx/2)), " deg sideways, +/-",
         atan((as_ap_h/2)/(as_land_f - wx/2)), " deg vertically",
         "   (beams arrive at ", led_ang, " deg vertical)"));
echo(str("pinhole plate: holes d", pin_d, " at z = zb ", -off_pin, ", +",
         off_pin, use_ir ? str(", +", off_pin_c, "  (IR)") : ""));
if (use_ir) {
    echo(str("IR bore  angle ", led_c_ang, " deg,  tip at x ", led_c_tipx,
             "  z ", zb + led_c_tipz));
    echo(str("IR body to 405 body gap ", ir_gap - led_c_d,
             "   (needs > 1.5; raise ir_mult if not)"));
    echo(str("IR beam height in the cuvette: z ", zb + off_near_c,
             " at the near wall, z ", zb + off_far_c, " at the far wall"));
    echo(str("=> FILL THE CUVETTE TO AT LEAST z = ", zb + off_near_c + 3,
             " mm above the block floor, i.e. ",
             zb + off_near_c + 3 - floor_t, " mm of liquid"));
    echo(str("cavity top z ", zb + cav_up, "  (must stay under H = ", H, ")"));
}
echo(str("stop land slot ", as_ap_w, " x ", stop_h));
echo(str("AS holes y ", as_holes, " at z ", as_hz));
echo(str("TSL holes x ", ts_hx, "  z ", ts_hz));

// =====================================================================
//   PRIMITIVES
// =====================================================================
module slot_x(xs, len, d, h) {
    hull() for (dz = [-(h-d)/2, (h-d)/2])
        translate([xs, 0, zb + dz]) rotate([0,90,0]) cylinder(d=d, h=len);
}

// same, but with an explicit lo and hi about zb (for the asymmetric
// three-beam stop land)
module slot_x2(xs, len, d, lo, hi) {
    hull() for (dz = [lo + d/2, hi - d/2])
        translate([xs, 0, zb + dz]) rotate([0,90,0]) cylinder(d=d, h=len);
}
module slot_y(ys, len, d, h) {
    hull() for (dz = [-(h-d)/2, (h-d)/2])
        translate([0, ys, zb + dz]) rotate([-90,0,0]) cylinder(d=d, h=len);
}

// An LED bore, aimed at the DETECTOR LAND. a > 0 puts the LED above the
// beam axis. rotate([0, a-90, 0]) sends +Z to (-cos a, 0, sin a).
module led_bore(d, blen_, a) {
    translate([as_land_f, 0, zb]) rotate([0, a - 90, 0]) {
        translate([0, 0, throw - 0.5]) cylinder(d = d, h = blen_ + 0.5);
        translate([0, 0, throw + blen_])
            cylinder(d = d + led_flange, h = 70);   // shoulder + wire exit
    }
}

module fix_x(y, z, dir = 1) {
    if (fix_mode == "nut") {
        translate([as_nut_i - 0.8, y, z]) rotate([0,90,0])
            cylinder(d = screw_clr, h = face_t + 2);
        translate([as_nut_i, y - nut_af/2, (dir > 0) ? z - nut_af/2 : 0])
            cube([nut_t, nut_af,
                  (dir > 0) ? H - z + nut_af/2 : z + nut_af/2]);
    } else if (fix_mode == "insert") {
        translate([as_seat_f - insert_len, y, z]) rotate([0,90,0])
            cylinder(d = insert_d, h = insert_len + seat_d + 1);
    } else {
        translate([as_seat_f - 4.0, y, z]) rotate([0,90,0])
            cylinder(d = pilot_d, h = 4.0 + seat_d + 1);
    }
}
module fix_y(x, z, dir = 1) {
    if (fix_mode == "nut") {
        translate([x, ts_nut_i - 0.8, z]) rotate([-90,0,0])
            cylinder(d = screw_clr, h = face_t + 2);
        translate([x - nut_af/2, ts_nut_i, (dir > 0) ? z - nut_af/2 : 0])
            cube([nut_af, nut_t,
                  (dir > 0) ? H - z + nut_af/2 : z + nut_af/2]);
    } else if (fix_mode == "insert") {
        translate([x, ts_seat_f - insert_len, z]) rotate([-90,0,0])
            cylinder(d = insert_d, h = insert_len + seat_d + 1);
    } else {
        translate([x, ts_seat_f - 4.0, z]) rotate([-90,0,0])
            cylinder(d = pilot_d, h = 4.0 + seat_d + 1);
    }
}

// =====================================================================
//   SEATS
// =====================================================================
module seat_as() {
    translate([as_seat_f, as_hy - as_seat_w/2, as_seat_z1 - as_seat_h])
        cube([seat_d + 1, as_seat_w, as_seat_h]);

    difference() {
        translate([as_rel_f, as_hy - (as_pcb_w/2 - seat_rim),
                   as_seat_z1 - seat_fit - as_pcb_h + seat_rim])
            cube([relief_d + 0.1, as_pcb_w - 2*seat_rim,
                  as_pcb_h - 2*seat_rim]);
        for (y = as_holes)
            translate([as_rel_f - 0.1, y, as_hz]) rotate([0,90,0])
                cylinder(d = pad_d, h = relief_d + 0.3);
        hull() for (dz = [-(as_ap_h - as_ap_w)/2, (as_ap_h - as_ap_w)/2])
            translate([as_rel_f - 0.1, as_hy, zb + dz]) rotate([0,90,0])
                cylinder(d = as_ap_w + 4.5, h = relief_d - land_drop + 0.1);
    }
}

module seat_ts() {
    translate([ts_chip_dx - ts_seat_w/2, ts_seat_f, ts_seat_z0])
        cube([ts_seat_w, seat_d + 1, ts_seat_h]);

    difference() {
        translate([ts_chip_dx - (ts_pcb_short/2 - seat_rim), ts_rel_f,
                   ts_seat_z0 + seat_fit + seat_rim])
            cube([ts_pcb_short - 2*seat_rim, relief_d + 0.1,
                  ts_seat_h - seat_fit - seat_rim]);
        for (x = ts_hx) for (z = ts_hz)
            translate([x, ts_rel_f - 0.1, z]) rotate([-90,0,0])
                cylinder(d = pad_d, h = relief_d + 0.3);
        hull() for (dz = [-(ts_ap_h - ts_ap_w)/2, (ts_ap_h - ts_ap_w)/2])
            translate([ts_chip_dx, ts_rel_f - 0.1, zb + dz])
                rotate([-90,0,0]) cylinder(d = ts_ap_w + 4.5,
                                           h = relief_d - land_drop + 0.1);
    }
}

// =====================================================================
//   BODY
// =====================================================================
module lid_pins() {
    for (x = [reg_xa, reg_xb])
        translate([x, 0, H]) cylinder(d = reg_d, h = reg_h);
}

module body() {
    union() {
        difference() {
            union() {
                translate([x0, -ywid, 0]) cube([blen, 2*ywid, H]);
                for (x = [x0 + 6, x1 - 18]) for (sy = [-1, 1])
                    translate([x, (sy > 0) ? ywid : -ywid - ear_out, 0])
                        cube([12, ear_out, ear_t]);
                lid_pins();
            }

            // cuvette well
            translate([-wx/2, -wy/2, floor_t]) cube([wx, wy, H]);
            if (use_spring)
                translate([-wx/2 - 1, -wy/2 - spring_t - spring_gap, floor_t + 2])
                    cube([wx + 2, spring_gap, H]);

            // LED cavity, tall enough for the stacked bores
            translate([x_cav_out, -cav_w/2, zb - cav_dn])
                cube([x_cav_in - x_cav_out, cav_w, cav_dn + cav_up]);

            // the bores, all aimed at the detector land
            led_bore(led_a_d, led_a_len, -led_ang);     // white Nichia, low
            led_bore(led_b_d, led_b_len,  led_ang);     // Bivar 405, middle
            if (use_ir)
                led_bore(led_c_d, led_c_len, led_c_ang);// 850 nm IR, high

            // funnel through the retaining wall: stretched upward so the
            // IR beam clears it too
            hull() for (dz = [-off_cav, use_ir ? off_cav_c : off_cav])
                translate([x_cav_in - 0.1, 0, zb + dz]) rotate([0,90,0])
                    cylinder(d = funnel_d, h = retain_t + slot_w/2 + 0.2);

            // pinhole plate slot
            translate([x_pin - slot_w/2, -(plate_w/2 + slot_fit),
                       zb - plate_h/2])
                cube([slot_w, plate_w + 2*slot_fit, H]);

            // stop land: tall slot, passes both converging beams
            slot_x2(x_pin, abs(x_pin - x_well) + 0.2, as_ap_w, stop_lo, stop_hi);

            // AS7343
            seat_as();
            slot_x(wx/2 - 0.1, (as_land_f - wx/2) + 0.2, as_ap_w, as_ap_h);
            for (i = [0, 1]) fix_x(as_holes[i], as_hz, 1);

            // TSL2591
            seat_ts();
            slot_y(wy/2 - 0.1, (ts_land_f - wy/2) + 0.2, ts_ap_w, ts_ap_h);
            for (x = ts_hx) {
                fix_y(x, ts_hz[1],  1);   // upper pair, nut from the top
                fix_y(x, ts_hz[0], -1);   // lower pair, nut from below
            }

            // ear bolt holes
            for (x = [x0 + 12, x1 - 12]) for (sy = [-1, 1])
                translate([x, sy*(ywid + ear_out/2), -1])
                    cylinder(d = ear_hole_d, h = ear_t + 2);
        }

        if (use_spring)
            translate([0, -wy/2 + spring_push, zb]) rotate([0,90,0])
                cylinder(d = spring_bump_d, h = wx*0.5, center = true);
    }
}

// =====================================================================
//   PINHOLE PLATE - two holes, one per converging beam
// =====================================================================
module aperture_plate(d = pin_d) {
    difference() {
        union() {
            translate([-plate_w/2, -plate_t/2, -plate_h/2])
                cube([plate_w, plate_t, plate_h]);
            translate([-5, -plate_t/2, plate_h/2])
                cube([10, plate_t, tab_h]);
        }
        for (dz = use_ir ? [-off_pin, off_pin, off_pin_c] : [-off_pin, off_pin])
            translate([0, 0, dz]) rotate([-90,0,0])
                cylinder(d = d, h = plate_t + 2, center = true);
        translate([-4.0, plate_t/2 - 0.4, plate_h/2 + tab_h - 5])
            rotate([90,0,0]) linear_extrude(0.6)
                text(str(d), size = 3.2, font = "Liberation Sans");
    }
}

// =====================================================================
//   LID
// =====================================================================
module lid() {
    difference() {
        union() {
            translate([x0, -ywid, 0]) cube([blen, 2*ywid, lid_t]);
            if (hood_rise > 0.01)
                translate([hood_x0 - lid_t, -(wy/2 + hood_fit + lid_t), 0])
                    cube([hood_x1 - hood_x0 + 2*lid_t,
                          wy + 2*hood_fit + 2*lid_t, hood_rise + lid_t]);
            if (plug_drop > 0.01)
                translate([-(wx/2 - 0.25), -(wy/2 - 0.25), -plug_drop])
                    cube([wx - 0.5, wy - 0.5, plug_drop + lid_t]);
            for (x = [reg_xa, reg_xb])
                translate([x, 0, 0]) cylinder(d = reg_boss, h = reg_h + lid_t);
        }
        if (hood_rise > 0.01)
            translate([hood_x0, -(wy/2 + hood_fit), -1])
                cube([hood_x1 - hood_x0, wy + 2*hood_fit, hood_rise + 1]);
        translate([reg_xa, 0, -1])
            cylinder(d = reg_d + 2*reg_fit, h = reg_h + 1.5);
        hull() for (dx = [-reg_slot/2, reg_slot/2])
            translate([reg_xb + dx, 0, -1])
                cylinder(d = reg_d + 2*reg_fit, h = reg_h + 1.5);
    }
}

// =====================================================================
if      (part == "body")     body();
else if (part == "aperture") aperture_plate();
else if (part == "lid")      lid();
else {
    body();
    translate([x_pin, 0, zb]) rotate([0,0,90]) aperture_plate();
    translate([0, 0, H + 8]) lid();
}