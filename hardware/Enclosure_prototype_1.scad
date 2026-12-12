// =====================================================================
//  Juice spectrophotometer - ENCLOSURE v3  (fully enclosed, 2-part)
//  Layout matches the bench photo: the breadboard runs lengthways, the
//  optical block sits beside it at the Nano end, the USB socket exits
//  through the SHORT wall at that end, and the OLED is at the far end.
//
//  part = "base" | "lid" | "plug" | "assembly"
//
//  Openings: cuvette slot (lid), OLED window (lid), USB (short wall).
//  Lid is removable on 4 x M3.  Optical block bolts down on 4 x M3.
//
//  PRINT: base floor-down; lid OUTER FACE DOWN; no supports needed.
//         Footprint ~140 x 197 mm - check your bed.
// =====================================================================

part     = "assembly";
fix_mode = "insert";   // "insert" | "selftap" | "nut"
$fn      = 48;

// =====================================================================
//   >>>>>  CALIPER BLOCK  <<<<<
// =====================================================================
// ---- breadboard ------------------------------------------- GIVEN
bb_l   = 170.0;   // GIVEN  long edge, runs along Y
bb_w   =  55.0;   // GIVEN  short edge, runs along X
bb_t   =  10.0;   // GIVEN  thickness
bb_fit =   0.6;

// ---- OLED module ------------------------------------------ GIVEN
oled_pcb_x  = 30.0; // GIVEN  PCB side-to-side
oled_pcb_y  = 27.0; // GIVEN  PCB top-to-bottom
oled_win_x  = 27.0; // GIVEN  glass side-to-side
oled_win_y  = 19.5; // GIVEN  glass top-to-bottom
oled_pcb_t  =  1.6; // CALIPER
oled_win_dx =  0.0; // CALIPER glass centre offset from PCB centre, x
oled_win_dy =  0.0; // CALIPER      "                            , y
oled_hole_dx = 0.0; // CALIPER hole pitch x; 0 = pocket only
oled_hole_dy = 0.0; // CALIPER hole pitch y

// ---- Nano USB, through the short wall ---------------------- GIVEN
usb_w = 20.0;   // GIVEN
usb_h = 20.0;   // GIVEN
usb_z = 14.0;   // CALIPER centre height above the base floor
usb_dx =  0.0;  // CALIPER sideways offset from the breadboard centre line

// ---- fasteners, M3 -------------------------------------------------
m3_clear = 3.40; m3_insert = 4.00; m3_pilot = 2.50;
m3_nut_af = 5.70; m3_nut_t = 2.80;
insert_len = 5.00;              // CALIPER
m3_head_d = 6.20; m3_head_h = 1.80;
// ---- OLED fasteners: M2.5 (the rest of the box is M3) --------------
m25_pilot  = 2.10;  // self-tapping pilot for M2.5 into a printed boss
m25_insert = 3.40;  // CALIPER M2.5 heat-set insert outer dia
m25_ins_len= 4.00;  // CALIPER
oled_boss_d = 5.6;  // boss outer dia around the M2.5 hole

// =====================================================================
//   OPTICAL BLOCK v7 INTERFACE  (rotated 90 deg: optical axis along Y)
//   CHECK the two pitches with calipers before printing.
// =====================================================================
blk_axis   = 56.604;  // along the optical axis -> runs along Y here
blk_body   = 34.250;  // across it
blk_ear    = 50.250;  // overall across the ear tabs -> runs along X here
blk_h      = 42.000;
blk_p_axis = 32.604;  // CHECK ear hole pitch along the optical axis (Y)
blk_p_ear  = 42.250;  // CHECK ear hole pitch across it (X)
blk_ear_t  =  4.000;  // CHECK
// ---- cuvette slot, MEASURED on the block's top face -------- GIVEN
// Looking down on the top face: the slot sits this far from each edge.
blk_gap_near = 8.0;   // GIVEN  slot to the NEAR edge (along the long axis)
blk_gap_far  = 29.0;  // GIVEN  slot to the FAR edge  (along the long axis)
blk_gap_side = 8.0;   // GIVEN  slot to each side (across the block)
cuv_dir      = +1;    // +1 = the NEAR edge faces +Y.  Flip to -1 if the
                      //      block is bolted the other way round.
// derived from the three gaps above - do not edit
cuv_x     = blk_body - 2*blk_gap_side;                    // 18.25
cuv_y     = blk_axis - blk_gap_near - blk_gap_far;        // 19.60
blk_cuv_d = cuv_dir * (blk_gap_far - blk_gap_near) / 2;   // 10.50
lid_cuv_pad = 1.5;    // clearance added to each side of the lid aperture
cuv_proud = 6.0;

// =====================================================================
//   ENCLOSURE
// =====================================================================
wall = 2.5; base_t = 3.0; lid_t = 3.0; plat_h = 4.0;
pad_x = 11.0;   // beside the breadboard (room for the lid bosses)
pad_y = 11.0;   // at the ends
gap   = 8.0;    // breadboard to optical block
lip_h = 3.0; lip_fit = 0.35; boss_d = 9.0;
foot_d = 12.0; foot_t = 1.0;

inner_w = pad_x + bb_w + gap + blk_ear + pad_x;
inner_d = pad_y + bb_l + pad_y;
L = inner_w + 2*wall;
D = inner_d + 2*wall;

z_block = base_t + plat_h;
z_top   = z_block + blk_h;
inner_h = z_top + 2.0 - base_t;
H_out   = base_t + inner_h + lid_t;

// plan, in INNER coordinates (0,0 = inner back-left; +Y = toward the USB)
x_blk_c = pad_x + blk_ear/2;                  // block on the LEFT
x_bb    = pad_x + blk_ear + gap;              // breadboard on the RIGHT
y_bb    = pad_y;
y_blk_c = inner_d - pad_y - blk_axis/2;      // up at the USB end
x_cuv   = x_blk_c;
y_cuv   = y_blk_c + blk_cuv_d;
x_oled  = x_blk_c;                            // far end, beside the board
y_oled  = pad_y + 45;
x_usb   = x_bb + bb_w/2 + usb_dx;
// the lid is turned over when fitted, so its features are drawn mirrored in X
x_oled_lid = inner_w - x_oled;   // 99.125
x_cuv_lid  = inner_w - x_cuv;    // 99.125

bx = [boss_d/2 + 1, inner_w - boss_d/2 - 1];
by = [boss_d/2 + 1, inner_d - boss_d/2 - 1];

echo(str("OUTER  ", L, " x ", D, " x ", H_out, " mm"));
echo(str("cuvette slot centre, OUTER coords:  x ", x_cuv + wall,
         "   y ", y_cuv + wall));
echo(str("OLED window centre, OUTER coords:   x ", x_oled + wall,
         "   y ", y_oled + wall));
echo(str("block top slot ", cuv_x, " x ", cuv_y,
         " mm, offset ", blk_cuv_d, " mm along Y from the block centre"));
echo(str("lid aperture   ", cuv_x + 2*lid_cuv_pad, " x ", cuv_y + 2*lid_cuv_pad));
echo(str("block top z ", z_top, ", cuvette top z ", z_top + cuv_proud,
         ", lid underside z ", base_t + inner_h));

module fix_hole(d_ins, d_pilot, depth) {
    if      (fix_mode == "insert")  cylinder(d = d_ins,    h = insert_len + 0.1);
    else if (fix_mode == "selftap") cylinder(d = d_pilot,  h = depth);
    else                            cylinder(d = m3_clear, h = depth);
}

module base() {
    difference() {
        union() {
            cube([L, D, base_t]);
            difference() {
                cube([L, D, base_t + inner_h]);
                translate([wall, wall, base_t])
                    cube([inner_w, inner_d, inner_h + 1]);
            }
            translate([wall, wall, 0]) {
                // optical block platform
                translate([x_blk_c - blk_ear/2 - 3, y_blk_c - blk_axis/2 - 3, 0])
                    cube([blk_ear + 6, blk_axis + 6, base_t + plat_h]);
                // lid screw bosses
                for (x = bx) for (y = by)
                    translate([x, y, 0]) cylinder(d = boss_d, h = base_t + inner_h);
                // breadboard locating rib, 2 mm tall
                difference() {
                    translate([x_bb - bb_fit - 1.6, y_bb - bb_fit - 1.6, base_t])
                        cube([bb_w + 2*bb_fit + 3.2, bb_l + 2*bb_fit + 3.2, 2.0]);
                    translate([x_bb - bb_fit, y_bb - bb_fit, base_t - 0.1])
                        cube([bb_w + 2*bb_fit, bb_l + 2*bb_fit, 2.2]);
                }
            }
        }
        translate([wall, wall, 0]) {
            // optical block ear screws
            for (dx = [-1,1]) for (dy = [-1,1])
                translate([x_blk_c + dx*blk_p_ear/2,
                           y_blk_c + dy*blk_p_axis/2,
                           base_t + plat_h - insert_len])
                    fix_hole(m3_insert, m3_pilot, insert_len + 0.1);
            // lid screw bosses
            for (x = bx) for (y = by)
                translate([x, y, base_t + inner_h - insert_len])
                    fix_hole(m3_insert, m3_pilot, insert_len + 0.1);
            // lid locating rebate
            translate([-lip_fit, -lip_fit, base_t + inner_h - lip_h])
                difference() {
                    cube([inner_w + 2*lip_fit, inner_d + 2*lip_fit, lip_h + 1]);
                    translate([wall, wall, -1])
                        cube([inner_w - 2*wall, inner_d - 2*wall, lip_h + 3]);
                }
        }
        // USB through the SHORT wall at the +Y (Nano) end
        translate([wall + x_usb - usb_w/2, D - wall - 1,
                   base_t + usb_z - usb_h/2])
            cube([usb_w, wall + 2, usb_h]);
        // feet
        for (x = [18, L - 18]) for (y = [18, D - 18])
            translate([x, y, -0.1]) cylinder(d = foot_d, h = foot_t + 0.1);
    }
}

// =====================================================================
//   LID
//   Printed OUTER FACE DOWN: z = 0 is the outside.
//
//   The lid is turned over when it is fitted, which mirrors it in X.
//   Its openings are therefore drawn at the MIRRORED x so that they
//   land over the optical block once the lid is on. The lip and the
//   four screw bosses are symmetric about the box centre line, so they
//   need no mirroring.
// =====================================================================
x_oled_lid = inner_w - x_oled;      // 99.125 -> lands at 36.125 once flipped
x_cuv_lid  = inner_w - x_cuv;       // 99.125 -> lands at 36.125 once flipped

// counterbore can never break through the lid
cb_h = min(m3_head_h, lid_t - 1.0);

module lid() {
    difference() {
        union() {
            cube([L, D, lid_t]);
            translate([wall + lip_fit, wall + lip_fit, lid_t])
                difference() {
                    cube([inner_w - 2*lip_fit, inner_d - 2*lip_fit, lip_h]);
                    translate([wall, wall, -1])
                        cube([inner_w - 2*wall - 2*lip_fit,
                              inner_d - 2*wall - 2*lip_fit, lip_h + 2]);
                }
            // OLED retaining pocket on the inside face
            translate([wall + x_oled_lid, wall + y_oled, lid_t])
                difference() {
                    cube([oled_pcb_x + 5, oled_pcb_y + 5, oled_pcb_t + 2.2],
                         center = true);
                    translate([0, 0, 1.2])
                        cube([oled_pcb_x + 0.5, oled_pcb_y + 0.5,
                              oled_pcb_t + 2.4], center = true);
                }
            if (oled_hole_dx > 0)
                for (dx = [-1,1]) for (dy = [-1,1])
                    translate([wall + x_oled_lid + dx*oled_hole_dx/2,
                               wall + y_oled     + dy*oled_hole_dy/2, lid_t])
                        cylinder(d = oled_boss_d, h = oled_pcb_t + 5);
        }
        // OLED window  (note: -oled_win_dx, the glass offset mirrors too)
        translate([wall + x_oled_lid - oled_win_dx,
                   wall + y_oled     + oled_win_dy, lid_t/2])
            cube([oled_win_x, oled_win_y, lid_t + 2], center = true);
        // cuvette aperture, aligned with the block's own top slot
        translate([wall + x_cuv_lid, wall + y_cuv, lid_t/2])
            cube([cuv_x + 2*lid_cuv_pad, cuv_y + 2*lid_cuv_pad,
                  lid_t + 2], center = true);
        // lid screws, M3 clearance, counterbored from outside
        for (x = bx) for (y = by) translate([wall + x, wall + y, -0.1]) {
            cylinder(d = m3_clear,  h = lid_t + lip_h + 2);
            cylinder(d = m3_head_d, h = cb_h + 0.1);
        }
        if (oled_hole_dx > 0)
            for (dx = [-1,1]) for (dy = [-1,1])
                translate([wall + x_oled_lid + dx*oled_hole_dx/2,
                           wall + y_oled     + dy*oled_hole_dy/2, lid_t])
                    if (fix_mode == "selftap")
                        translate([0,0,oled_pcb_t + 5 - m25_ins_len])
                            cylinder(d = m25_insert, h = m25_ins_len + 0.2);
                    else
                        cylinder(d = m25_pilot, h = oled_pcb_t + 5.2);
    }
}

// Light-tight plug for the cuvette slot. Fit it before every reading.
module cuv_plug() {
    difference() {
        union() {
            cube([cuv_x + 2*lid_cuv_pad + 8, cuv_y + 2*lid_cuv_pad + 8, 2.0],
                 center = true);
            translate([0, 0, 1.0 + lid_t/2])
                cube([cuv_x + 2*lid_cuv_pad - 0.5, cuv_y + 2*lid_cuv_pad - 0.5,
                      lid_t], center = true);
        }
        translate([0, 0, -1.1]) cylinder(d = 10, h = 1.2);
    }
}

module block_ghost() {
    color("green", 0.3)
    translate([wall + x_blk_c, wall + y_blk_c, z_block]) {
        translate([-blk_body/2, -blk_axis/2, 0]) cube([blk_body, blk_axis, blk_h]);
        for (dy = [-1,1])
            translate([-blk_ear/2, dy*blk_p_axis/2 - 6, 0])
                cube([blk_ear, 12, blk_ear_t]);
        color("cyan", 0.4)
        translate([-6.1, blk_cuv_d - 6.1, blk_h - 39]) cube([12.2, 12.2, 45]);
        // the block's own top slot, for checking alignment
        color("red", 0.3)
        translate([-cuv_x/2, blk_cuv_d - cuv_y/2, blk_h - 1])
            cube([cuv_x, cuv_y, 2]);
    }
}
module bb_ghost() {
    color("white", 0.4)
    translate([wall + x_bb, wall + y_bb, base_t]) cube([bb_w, bb_l, bb_t]);
}

if      (part == "base") base();
else if (part == "lid")  lid();
else if (part == "plug") cuv_plug();
else { base(); bb_ghost(); block_ghost();
       translate([L, 0, base_t + inner_h + lid_t + 25]) rotate([0,180,0]) lid(); }