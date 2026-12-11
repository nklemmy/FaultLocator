// Enclosure for the substation relay data gateway board (120 x 90 mm, 4-layer)
// Author: Lemuel Buabeng Siaw. Units: mm. Print base and lid flat, PETG or ASA recommended.
part = "both";            // "base", "lid" or "both"

// ---------------- parameters ----------------
bw = 120; bh = 90; bt = 1.6;      // board size and thickness
clr = 1.0;                        // gap between board edge and inner wall
front_gap = 1.6;                  // front wall gap: lets the DB9 flange sit against the inside of the wall
wall = 2.5; floor_t = 2.0; lid_t = 2.0;
standoff = 5.0;                   // board underside height above floor
above = 16.0;                     // free height above board top (RJ45 is about 13.5 mm)
boss_d = 9; screw_pilot = 2.6; screw_clear = 3.4;  // M3 self-tapping into corner bosses

iw = bw + 2*clr; ih = bh + clr + front_gap;
ow = iw + 2*wall; oh = ih + 2*wall;
zb = floor_t + standoff + bt;     // board top surface height
H  = zb + above;                  // wall height
// board coordinates (x right, y down from the board's top edge) to enclosure coordinates
function X(x) = wall + clr + x;
function Y(y) = wall + front_gap + (bh - y);

holes = [[3.5,3.5],[116.5,3.5],[3.5,86.5],[116.5,86.5]];
corners = [[0,0],[ow,0],[0,oh],[ow,oh]];

module rbox(w,h,d,r=3){ hull() for(x=[r,w-r]) for(y=[r,h-r]) translate([x,y,0]) cylinder(r=r,h=d,$fn=40); }

module base(){
  difference(){
    union(){
      rbox(ow,oh,H);
      for(c=corners) translate([c[0],c[1],0]) cylinder(d=boss_d,h=H,$fn=40);
      // mounting ears for panel screws (M4)
      for(y=[oh*0.25,oh*0.75]) for(s=[-1,1])
        translate([s<0? -10 : ow, y-6, 0]) cube([10,12,3]);
    }
    // cavity
    translate([wall,wall,floor_t]) cube([iw,ih,H]);
    // lid screw pilots
    for(c=corners) translate([c[0],c[1],H-12]) cylinder(d=screw_pilot,h=13,$fn=24);
    // ear holes
    for(y=[oh*0.25,oh*0.75]) for(s=[-1,1]) translate([s<0? -5 : ow+5, y, -1]) cylinder(d=4.5,h=5,$fn=24);
    // DIN-rail clip holes in floor (two M4, 25 mm apart, for a screw-on DIN clip)
    for(dx=[-12.5,12.5]) translate([ow/2+dx, oh/2, -1]) cylinder(d=4.3,h=floor_t+2,$fn=24);

    // ---- left wall: DC IN (J1) and RS-485 (J6) screw terminals ----
    translate([-1, Y(18.6), zb-0.5]) cube([wall+2, 12.2, 11]);
    translate([-1, Y(77.7), zb-0.5]) cube([wall+2, 17.2, 11]);
    // ---- front wall (board bottom edge): RJ45 (J4) and DB9 (J7) ----
    translate([X(40.2)-8.4, -1, zb-0.3]) cube([16.8, wall+2, 14.0]);
    translate([X(75.5), -1, zb+6.3]) rotate([-90,0,0]) dshell(10.2, 8.4, 5.6);
    for(dx=[-12.5,12.5]) translate([X(75.5)+dx, -1, zb+6.3]) rotate([-90,0,0]) cylinder(d=3.3,h=wall+2,$fn=24);
    // ---- right wall: USB-C (J3) and SMA bulkhead for the LTE antenna pigtail ----
    translate([ow-wall-1, Y(70)-5.0, zb+1.65-2.1]) rotate([0,0,0]) cube([wall+2, 10.0, 4.2]);
    translate([ow-wall-1, Y(38), zb+8]) rotate([0,90,0]) cylinder(d=6.6,h=wall+2,$fn=36);
    // ---- back wall: ventilation slots ----
    for(i=[0:9]) translate([wall+20+i*8, oh-wall-1, zb+3]) cube([3, wall+2, 9]);
  }
  // board standoffs with M3 pilot holes
  for(h=holes) translate([X(h[0]),Y(h[1]),floor_t-0.01]) difference(){
    cylinder(d=6.5,h=standoff,$fn=32); translate([0,0,-1]) cylinder(d=screw_pilot,h=standoff+2,$fn=24); }
}
// D-sub opening: trapezoid with rounded corners, top width a, bottom width b, height h
module dshell(a,b,h){ linear_extrude(wall+2) hull(){
  for(p=[[-a/2+1,h/2-1],[a/2-1,h/2-1],[-b/2+1,-h/2+1],[b/2-1,-h/2+1]]) translate(p) circle(r=1,$fn=20); } }

module lid(){
  difference(){
    union(){
      rbox(ow,oh,lid_t);
      for(c=corners) translate([c[0],c[1],0]) cylinder(d=boss_d,h=lid_t,$fn=40);
      // locating lip that sits inside the walls
      difference(){ translate([wall+0.3,wall+0.3,-1.5]) cube([iw-0.6,ih-0.6,1.5]);
                    translate([wall+1.8,wall+1.8,-2]) cube([iw-3.6,ih-3.6,3]); }
    }
    for(c=corners) translate([c[0],c[1],-2]) cylinder(d=screw_clear,h=lid_t+3,$fn=24);
    // status LED windows (fill with clear resin or fit 3 mm light pipes)
    for(p=[[23.5,6],[52.25,31],[45.5,28],[34.5,29],[42,45],[45.5,45],[82,3]])
      translate([X(p[0]),Y(p[1]),-2]) cylinder(d=2.6,h=lid_t+3,$fn=20);
    // pin holes for RESET and BOOT buttons
    for(p=[[35.5,26],[41,26]]) translate([X(p[0]),Y(p[1]),-2]) cylinder(d=2.2,h=lid_t+3,$fn=20);
    // access windows: terminal screws, SIM, microSD, debug header
    translate([X(0.5),Y(18.6),-2]) cube([9.5,12.2,lid_t+3]);
    translate([X(0.5),Y(77.7),-2]) cube([9.5,17.2,lid_t+3]);
    translate([X(94),Y(54.55),-2]) cube([17.5,15.6,lid_t+3]);
    translate([X(58),Y(49.4),-2]) cube([16.5,18.7,lid_t+3]);
    translate([X(28.3),Y(36.3),-2]) cube([4.4,12,lid_t+3]);
    // debossed labels
    for(t=[["DC IN 9-30V",X(13),Y(13)],["RS-485",X(13),Y(70)],["SIM",X(97),Y(57.25)],["SD",X(62),Y(52)],
           ["PWR",X(21),Y(9)],["LINK ACT",X(39),Y(48)],["NET",X(85),Y(4)],
           ["ETHERNET",X(32.8),Y(84)],["RS-232",X(69),Y(84)],["USB",X(108),Y(73)],["LTE",X(113),Y(41)]])
      translate([t[1],t[2],lid_t-0.6]) linear_extrude(1) text(t[0],size=2.4,font="Liberation Sans:style=Bold");
    translate([X(60),Y(64),lid_t-0.6]) linear_extrude(1) text("SUBSTATION RELAY GATEWAY",size=3.2,halign="center",font="Liberation Sans:style=Bold");
  }
}
if(part=="base") base();
if(part=="lid") lid();
if(part=="both"){ base(); translate([0,0,H+12]) lid(); }
