# Substation relay data gateway, rev A: status and review notes

Author: Lemuel Buabeng Siaw
Date: 2026-12-02

## Files

- relay_gateway.kicad_sch: full schematic, 155 parts, netlist checked pin by pin (530 connections, 0 mismatches)
- relay_gateway.kicad_pcb: 4-layer board, 120 x 90 mm, fully routed, planes filled
- fab/: Gerber (X2), Excellon drill (PTH and NPTH separate), job file and pick-and-place CSV, exported from the routed board
- bom.csv: bill of materials
- schematic.pdf: printable schematic
- tools/router/: the scripts used to fix the placement and route the board (see "How the board was routed")

The board was made with KiCad 7 and opens in KiCad 10, which will offer to upgrade it. Run Edit > Fill All Zones and the DRC after opening.

## Stack-up

L1 components and signals; L2 GND plane (separate GND_ISO485 and GND_ISO232 islands); L3 +3V3 plane, +3V8 plane under the modem, VISO islands; L4 signals.
Isolation barriers are 6 mm copper-free strips on all layers. The ADM2587E and ADM3251E straddle them.

## Routing status

Complete. 111 nets routed on L1 and L4, with L2 and L3 kept as unbroken planes.

- 4,804 track segments, 448 vias (0.6 mm pad, 0.3 mm drill), about 3.5 m of track
- Track widths: 0.2 mm signals; 0.6 mm VIN_RAW, VIN_F, VIN, +5V, VBUS and the three regulator switch nodes; 0.4 mm VDD_EXT, USIM_VDD, VCC_3V3, VCC_3V8, CHASSIS; 0.35 mm for the antenna line; +3V3A narrows to 0.2 mm because it feeds the 0.5 mm pitch W5500 pins
- Design rules: 0.15 mm clearance, 0.5 mm copper to edge, 0.2 mm minimum drill (thermal vias inside the ESP32 and HSOP footprints)
- DRC with zones filled: 0 unconnected items, 0 clearance, 0 edge clearance, 0 shorts, 0 dangling tracks or vias

The only DRC errors left are four hole-clearance items inside the USB-C footprint (J3): its plastic locating pegs sit 0.19 mm from its own shield pads, against a 0.25 mm board rule. This is the manufacturer's land pattern and copper-free; leave it or add a DRC exclusion. The remaining warnings are silkscreen overlaps and silkscreen on pads, which the fab clips.

## Placement changes made before routing

The placed board had overlaps that would have shorted or blocked routing. They were fixed first:

1. R22, R23, R24, R25 (microSD pull-ups) sat on top of the ESP32 module's bottom row of pins, with their +3V3 vias touching pins 18 to 25. Moved 2 to 4 mm clear, vias moved with them.
2. U9 (BG96) overlapped mounting hole H2. Moved 3.25 mm down.
3. The antenna matching parts R39, C62, C63 were 28 mm from the modem antenna pin. They now sit next to pin 60, with J9 (U.FL) beside them. The RF line is 8.6 mm to the matching network and 4.5 mm on to J9.
4. J8 (microSIM) moved 2.25 mm down to make room for the RF parts. Its card insertion keepout moved with it.
5. J4 (RJ45) overlapped the RS-232 isolation barrier, which put a CHASSIS shield tab inside the 6 mm gap. Moved 4.25 mm left; the full 6 mm barrier is now clear.
6. D5 and C32 nudged clear of the module.
7. TP2, TP5, TP6 (modem USB and debug test points) moved from the far left of the board to the strip above the modem. Their tracks are now 9 to 23 mm instead of 87 to 120 mm.
8. U3 (ESP32-S3-WROOM-1): the footprint's antenna keepout and its wide courtyard were removed on this board and replaced with a courtyard around the module body. Wi-Fi is not used, so copper near the antenna is acceptable. If Wi-Fi is ever needed, use the ESP32-S3-WROOM-1U with an external antenna instead.

The enclosure (../enclosure) was updated to match: RJ45 cutout, SIM window, D5 light hole and LTE bulkhead position.

## How the board was routed

No Freerouting. A purpose-written grid router (tools/router) was used:

- 0.05 mm grid on L1 and L4; pads, existing fanout, keepouts and board edge rasterised with their clearance
- A* search with negotiated congestion (rip-up and reroute until no two nets overlap), via cost about 2 mm of track, preferred direction horizontal on L1 and vertical on L4
- Plane connections that the +3V8 area on L3 cut off from the +3V3 plane (U10 pin 2, C56, C32, U5 pin 28) were found from the DRC and joined with short surface tracks
- Converged in 24 passes, about 2.5 minutes; KiCad DRC is the final check

To rerun: prep.py placed.kicad_pcb, route.py, emit.py, then drc.py and clean.py (see the scripts for paths).

## Review in KiCad before ordering

1. Ethernet pairs are routed as separate 0.2 mm tracks, not coupled pairs. Lengths: TXP 30.5 / TXN 24.3 mm, RXP 42.5 / RXN 26.2 mm. A 16 mm mismatch is about 0.1 ns, small against the 8 ns 100BASE-TX symbol time, but tidy the RX pair with the differential pair tool if you want a cleaner layout.
2. ESP32 USB (USB_DP 85 mm, USB_DN 90 mm) is long because the USB-C jack is at the far corner. This is fine for 12 Mbit/s full speed, which is all the ESP32-S3 supports.
3. The antenna line is 0.35 mm over the L2 ground plane. Confirm the width for 50 ohms with the fab's stack-up calculator (it depends on the L1 to L2 prepreg thickness).
4. Check the regulator layouts (U1, U2, U7): the switch-node and input loops were routed by the tool, not hand-placed.

## Design choices that differ from the first plan

- Modem: Quectel BG96 (LTE-M, NB-IoT, EGPRS fallback). The KiCad library has a verified footprint for it. Check that LTE-M or 2G coverage reaches the substation.
- RS-232: ADM3251E isolated transceiver at 5 V, receive output divided to 3.3 V for the ESP32.
- Power: 9 to 30 V DC input. Feed it from a DIN-rail supply on the station battery, for example MEAN WELL DDR-15L-12 (33.6 to 160 V in, 12 V out).

## Verify before ordering

1. W5500 Ethernet termination (49.9 ohm resistors, 22 nF and 6.8 nF center-tap capacitors) against the current WIZnet reference schematic for integrated-magnetics jacks.
2. HR911105A pin 8 is tied to chassis; the jack LEDs are not used.
3. microSD footprint: pads 10 and 11 (shell) tied to GND on the board; pad 9 (card detect) left open.
4. About 40 vias sit in pads (BG96 inner ground pads, regulator and ESP32 thermal pads). Order with filled and capped vias.
5. The 6 mm barriers give functional isolation against ground potential differences; this is not a certified reinforced barrier.
6. LMR33630 feedback: 100k / 43.2k for 3.3 V and 100k / 35.7k for 3.8 V (VFB = 1.0 V).
7. DB9 is male DTE; use the standard SEL PC cable (such as SEL C234A) to reach the relay port.
