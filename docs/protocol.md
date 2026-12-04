# Hello Fairy Bluetooth protocol

These are my notes on how the Hello Fairy lights talk over Bluetooth Low Energy.
Most of this comes from community reverse-engineering. Each section says how much
of it I've checked on my own lights.

| Status          | Meaning                                   |
|-----------------|-------------------------------------------|
| ✅ confirmed    | Tested on real hardware                   |
| ⚠️ unconfirmed  | From community notes, not yet tested      |
| 💭 my guess     | Inferred from patterns in the known packets |

## Connection

✅ My light advertises as `Hello Fairy-` followed by a device-specific suffix,
so `fairyctl scan` marks it with `*`.

The light exposes a serial-style GATT service with two characteristics:

| Role   | UUID                                   |
|--------|----------------------------------------|
| Write  | `49535343-8841-43f4-a8d4-ecbe34729bb3` |
| Notify | `49535343-1e4d-4bd9-ba61-23c647249616` |

⚠️ Both characteristics belong to Microchip's serial ("transparent UART") service,
`49535343-fe7d-4ae5-8fa9-9fafd205e455`, judging by their UUIDs. bleak doesn't need
it, but Web Bluetooth (`fairyctl app`) has to name it before connecting.

To control the light, write packets to the write characteristic. Subscribe to
the notify characteristic to see its replies.

## Packet format

Every packet starts with `0xAA` and ends with a checksum byte. The checksum is
the sum of all the bytes before it, modulo 256.

💭 All the known packets fit this frame:

```
AA  <command>  <length>  <payload: length bytes>  <checksum>
```

The second byte looks like a command group. The third is the number of payload
bytes. `fairyctl.protocol.frame()` builds packets this way. If a packet turns up
that doesn't fit, this is the first assumption to revisit.

Multi-byte numbers are unsigned 16-bit big-endian (high byte first).

## Commands

### Power ✅

```
AA 02 01 01 AE    on
AA 02 01 00 AD    off
```

### Colour ✅

```
AA 03 07 01 <hue:2> <saturation:2> <brightness:2> <checksum>
```

| Field      | Range    | Notes                                      |
|------------|----------|--------------------------------------------|
| hue        | 0–359    | degrees on the colour wheel, 0 = red       |
| saturation | 0–1000   | 0 = white, 1000 = full colour              |
| brightness | 100–1000 | steps of 100, so ten levels                |

Example: full red is `AA 03 07 01 00 00 03 E8 03 E8 8B`. I tested this one:
the light turned red and replied with the ACK `AA 03 00 AD`. So colour packets use
the same simple checksum as power.

### Preset ✅

```
AA 03 04 02 <preset:1> <brightness:2> <checksum>
```

`preset` is 1–58 and brightness works the same way as for colour.
Example: preset 1 at full brightness is `AA 03 04 02 01 03 E8 9F`. I tested this
one: it starts a Santa animation and the light replies with `AA 03 00 AD`, the
same ACK as for colour.

Presets I've identified so far:

| Preset | Effect          |
|--------|-----------------|
| 1      | Santa animation |

The status packet (below) reports more of the light's own animations by number,
chosen with the remote. These haven't been tried with the preset command yet:
2 snow, 7 pumpkin, 18 flower, 58 text, 64 dinosaur, 68 Einstein, 116 fireworks,
124 shopping figure, 125 sale sign, 126 price tag.

## Notifications

| Starts with | Length | Meaning                         |
|-------------|--------|---------------------------------|
| `AA 01`     | varies | status, see below               |
| `AA ..`     | 4      | ACK, for example `AA 02 00 AC`  |

✅ My light acknowledges every command I've tested with a 4-byte ACK:

| Sent           | ACK received  |
|----------------|---------------|
| power (`02`)   | `AA 02 00 AC` |
| colour (`03`)  | `AA 03 00 AD` |
| preset (`03`)  | `AA 03 00 AD` |

💭 The ACK seems to be an empty frame (`AA <command> 00 <checksum>`) that echoes
the command byte of the packet it acknowledges.

### Command `01`: status ✅

The light sends its state after every press on its remote control, even a press
that changes nothing (brightness already at its limit). It does this in every mode
I've tried: its own animations, an uploaded picture and a live stream. So a
connected program can notice the remote and react to it.

In scene mode the payload has 8 bytes:

```
AA 01 08 00 <timer> <timer> <power> 02 <scene> 00 <brightness> <checksum>
```

| Byte       | Values seen                                                       |
|------------|-------------------------------------------------------------------|
| timer      | `00` none, `0E` after the remote's 1H, `38` after 4H (both bytes) |
| power      | `00` off, `01` on                                                 |
| mode       | `01` colour, `02` scene, `03` music                               |
| scene      | the built-in animation's number; `C9` (201) while a picture or stream from fairyctl shows |
| brightness | percent, 25 to 100 in steps of 15 from the remote                 |

In colour mode the payload has 11 bytes: the same first five, then hue (0–359),
saturation (0–1000) and brightness (0–1000), two bytes each, like the colour
command. Music mode sends 13 bytes that aren't decoded yet. `fairyctl listen`
decodes the rest, for example `(on, scene, #125, 40%, timer 14)`.

What each remote button reports:

| Button                         | Status change                                  |
|--------------------------------|------------------------------------------------|
| power                          | power byte                                     |
| brightness + / −               | brightness ±15                                 |
| 1H, 4H, timer off              | timer bytes                                    |
| up / down arrows               | scene ±1 (from 201, up gives scene 1)          |
| theme buttons (Santa, pumpkin, …) | a scene from that theme; pressed again, the next one |
| palette                        | colour mode                                    |
| music note                     | music mode                                     |
| speed ±, 4-way arrows, mirror  | nothing changes, but the status is still sent  |
| play/skip                      | nothing is sent                                |

Pressing a theme button, an arrow, palette or music ends fairyctl's picture or
stream: the light starts its own animation. A stream that keeps sending pixels then
mixes into that animation (flashing lines, a too-fast snow), so a program should
stop streaming as soon as the scene leaves 201.

✅ It can then put its content back. Uploading the picture again took 3.6 s from the
status (Santa or blank showing meanwhile); restarting a stream took 0.85 s, a short
flash. From 201 the buttons report: up, Santa and rainbow cycle 1, down 200, pumpkin
7, heart 18, T 58, paw 64, chip 68, fireworks 116, shop 124, palette colour mode
(hue 0, saturation 0), music mode.

Some buttons leave scene 201 alone. The timer buttons flash red or blue but the
content stays. Brightness ± dims it. Speed ± made no visible change to a picture or
stream. The 4-way arrows scroll a still picture upwards in a loop, but made no visible
change to a stream.

### Command `04`: power countdown

✅ While connected (without the phone app), my light keeps sending packets like these:

```
AA 04 04 00 00 15 8B 52    payload 0x0000158B = 5515
AA 04 04 00 00 15 86 4D    payload 0x00001586 = 5510
AA 04 04 00 00 15 81 48    payload 0x00001581 = 5505
```

They fit the frame (command `04`, 4-byte payload, valid checksum).

✅ A timestamped capture shows one packet exactly every 5 seconds, with the
payload dropping by 5 each time. So the payload is the countdown's remaining
time in seconds, as a 4-byte big-endian number. `fairyctl listen` shows it as
`(0:57:45 left)`.

⚠️ The community notes for the
[hello_fairy_ble](https://github.com/nzrutman/hello_fairy_ble/blob/main/PROTOCOL.md)
Home Assistant integration describe `04` as a power countdown. You *write* it with
4 bytes of seconds and the power state to switch to when it runs out, and `0`
cancels it. The notifications I receive carry only the 4 bytes of seconds, with no target
power byte.

✅ Where my countdown came from: switching the light off in the phone app
starts a 1-hour countdown, and when it runs out the light switches again. Once
it has run out, `fairyctl listen` shows no more countdown packets. My curtain
also switched off in the middle of an animation, at about the time the
countdown should have run out.

`fairyctl listen` prints every notification with its type and whether the
checksum is valid.

✅ The light accepts only one connection at a time. While the phone app is
connected it stops advertising, and `fairyctl` can't find it.

## Info request ✅

```
AA 00 00 AA
```

This asks the light to describe itself. I found it in the hello_fairy_ble notes.
My 20×20 curtain replies with command `00` and a 31-byte payload:

```
AA 00 1F 34 2E 37 2E 32 32 35 30 32 35 00 00 00 00 00 00 00 00 00 00
         01 90 14 01 14 02 03 02 07 08 03 93
```

| Payload bytes | Value here         | Meaning                          |
|---------------|--------------------|----------------------------------|
| 0–4           | `"4.7.2"` (ASCII)  | firmware version 💭              |
| 5–9           | `"25025"` (ASCII)  | model number 💭                  |
| 10–19         | zeros              | unknown                          |
| 20–21         | `01 90` = 400      | number of LEDs                   |
| 22            | `14` = 20          | columns                          |
| 23            | `01`               | unknown                          |
| 24            | `14` = 20          | rows                             |
| 25            | `02`               | unknown                          |
| 26            | `03`               | DIY type (3 = per-pixel curtain) |
| 27–30         | `02 07 08 03`      | unknown                          |

💭 The ASCII text could be one string, `"4.7.225025"`. I split it into five
characters each because the community saw model 25025 with firmware 4.6.0.

The community has verified picture uploads only on this profile: 400 LEDs,
20 × 20, DIY type 3. `fairyctl info` sends the request and decodes the reply.

## DIY pictures (curtain lights) ✅

Curtain lights can show a picture with a colour per LED. This section is based on
[fairycurtain](https://github.com/ekoppen/fairycurtain) (MIT) and hello_fairy_ble.
They worked it out from a Bluetooth capture of the official app on a 20×20
curtain. ✅ `fairyctl picture` works on my curtain too, which has newer firmware
(4.7.2, theirs was 4.6.0).

### Pixels

Each LED takes a single byte:

| Byte    | Meaning                                  |
|---------|------------------------------------------|
| 0–180   | hue in steps of 2° (0 = red, 60 = green) |
| `FE`    | off                                      |
| `FF`    | white                                    |
| `FD`    | ❓ probably brown, see below              |

There's no per-pixel brightness or saturation. `fairyctl` turns very dark
colours off and very pale ones white.

❓ The official Android app sent `FD` for the trunk of a
Christmas tree drawn in its editor, so it is likely a brown or another fixed colour
like `FE` and `FF`. Found in the app's own log, which prints every packet it writes;
not yet tried from fairyctl.

Each strand hangs top to bottom, and the light numbers the LEDs strand by strand.
Seen from the front with (0, 0) at the top left, pixel (x, y) has index `x × 20 + y`.

### Commands

`D0` controls DIY mode. Its 4-byte payload is `<effect> <brightness 0–100> <speed 0–100> <action>`:

| Effect | Meaning                    |
|--------|----------------------------|
| 0      | still                      |
| 1–4    | move up, down, left, right |
| 5, 6   | blink, breathe             |
| 7–10   | loop up, down, left, right |

`DA` carries pixel data: a slot number, then up to 79 entries of
`<index: 2 bytes> <pixel byte>`. A still picture uses slot `01`, and an
animation uses slots `01` and `02`. A full packet is 242 bytes, which needs a
Bluetooth MTU of at least 245. The notes say smaller packets don't work, so
`fairyctl picture` checks the MTU first. `fairyctl info` prints it too.

### Upload sequence

| Step | Packet                     | Pause after |
|------|----------------------------|-------------|
| 1    | power on                   | 0.1 s       |
| 2    | `D0`, action `03`          | 0.05 s      |
| 3    | `D0`, action `00`          | 0.28 s      |
| 4–9  | six `DA` packets (5 × 79 + 5 pixels) | 0.3 s, 1.2 s after the last |
| 10   | `D0`, action `04`          | 0.05 s      |
| 11   | `D0`, action `01` (show)   | –           |

The meanings of actions `03`, `00` and `04` aren't known. They're simply what the
app sends. Changing the effect later only needs step 11 again. The notes don't
mention any ACKs for `D0` or `DA`.

fairycurtain also sends five setup packets once per connection
(`AA 00 00 AA`, `AA 01 00 AB`, `AA 20 03 00 01 00 CE`, `AA 0C 00 B6`, `AA AF 00 59`)
and a clock sync (`05`). Most of these aren't understood. ✅ My curtain shows pictures without them,
so `fairyctl` doesn't send them.

## Animations ✅

The light can store two pictures and switch between them by itself. The
[hello_fairy_ble](https://github.com/nzrutman/hello_fairy_ble) notes document the
packets from an Android capture of the official app. They report that playback
was physically confirmed on an earlier build. ✅ It works on my curtain
(firmware 4.7.2) too, and keeps playing until told otherwise.
`fairyctl animation` sends the captured sequence exactly as recorded:

| Step | Packet                              | Pause after |
|------|-------------------------------------|-------------|
| 1    | power on                            | 0.1 s       |
| 2    | `AA D0 04 05 64 64 07 52`           | 0.025 s     |
| 3    | `AA D7 02 01 00 84` (slot 1 begins) | 0.025 s     |
| 4    | `AA D0 04 05 64 64 00 4B`           | 0.25 s      |
| 5–10 | six `DA` packets for slot 1         | 0.3 s each  |
| 11   | `AA D7 02 01 02 86` (slot 1 ends)   | 0.025 s     |
| 12   | `AA D7 02 02 00 85` (slot 2 begins) | 0.025 s     |
| 13–18| six `DA` packets for slot 2         | 0.3 s each  |
| 19   | `AA D7 02 02 02 87` (slot 2 ends)   | 0.025 s     |
| 20   | `AA D0 04 05 64 64 02 4D` (play)    | 0.025 s     |
| 21   | `AA DC 01 00 87`                    | –           |

- `D7` marks a slot: `<slot> <00 = begin, 02 = end>`.
- `DC` sets the playback style. `00` is said to be blink and `01` breathe.
- `D0` action `02` plays the animation.
- The leading `05` and action `07` aren't understood, so they're kept exactly as captured.
- ✅ Up to **eight** pictures work, although the app only ever sends two. Slots 3
  and up follow slot 2's pattern: for slot 3 that's `AA D7 02 03 00 86`, six `DA`
  packets with slot byte `03`, then `AA D7 02 03 02 88`. A counting test (each
  frame showing its number) cycles 1–8 on my curtain. Sent 16 frames, it still
  cycles 1–8 and ignores the rest. No packet sets how long each picture is shown.
- ✅ The third byte of the animation's `D0` packets sets the speed. At the
  captured value (`64` = 100) the switching is very fast. Lower values are
  slower, and 0 looks best on my curtain, so `fairyctl animation` uses 0 unless
  you pass `--speed`.

## Live pixel updates ✅

The official app's drawing editor sends each stroke to the light as you draw.
Found in the app's own log (Android bug report, December 2026), which prints
every packet it writes. It is not a new protocol. It uses the same `D0` and `DA`
packets as a picture upload, but each `DA` packet carries **only the pixels that
changed**:

| Step | Packet                                   | Seen in the log       |
|------|------------------------------------------|-----------------------|
| 1    | `D0`, action `03`, then action `01`      | opening the editor    |
| 2    | `C4` with no payload                     | no reply              |
| 3    | `D0`, action `00`                        | begin                 |
| 4    | `DA 01 <index> <pixel> ...`, 1–14 pixels | one every ~0.3 s      |
| 5    | `D0`, action `04`, then action `01`      | leaving the editor    |

- The `D0` packets are `00 64 64 <action>`, identical to fairyctl's picture upload.
- The app logs `sendBeadMap: N points → 1 packet, HS=false, frame=1`, so the slot
  byte is the frame being edited. The app calls `C4` `SaturationDIYColorsCMD`;
  `HS` may mean pixels with hue and saturation, which this light (firmware 4.7.2)
  doesn't seem to offer.
- The editor never re-sends the whole picture, so the light seems to keep the
  slot's pixels and patch only the ones sent.
- Each `DA` write was confirmed in about 17 ms. The 0.3 s between packets is the
  app batching touches, not a limit of the light.
- The app also once sent `D0 00 64 0F 06` when opening the DIY page. Action `06`
  isn't understood.

✅ Tried from fairyctl (steps 1, 3, 4 and 5, without `C4`): the light shows each
`DA` packet straight away. A dot walked across row 10 at the app's pace, and a
red column swept across the curtain at 3, 9 and 21 steps per second, and with no
pauses at all (one packet of 40 pixels per step), ending exactly where it should.
The light acknowledges each `D0` (`aa d0 00 7a`) but not `DA`. After `D0` action
`04` and `01`, the last frame stays on.

The frame's length is a single byte, so a `DA` packet could carry at most 84
pixels (1 + 84 × 3 = 253 bytes of payload), whatever the Bluetooth MTU. ✅ But the
light ignores a packet of 84 pixels (257 bytes): 79, as the app sends, is the most.

✅ Speed: the light works through `DA` packets one at a time and queues whatever it
can't keep up with. A packet of 1 pixel costs about as much as one of 79, so the
cost is per packet: on three more connections (December 2026, MTU 512), bursts of 30
packets went through at 24, 46 and 42 a second with 1 pixel each and at 22–25, 39–51
and 30–39 with 79 pixels each. The rate depends on the Bluetooth connection: 10, 24
and 44 packets a second on three earlier connections from the same laptop (likely one
packet per connection event). Once, streaming a scene, a connection managed only
about 3 a second throughout; why is unknown. Sent faster, the queue grows, and the
light goes on playing it long after the sender stops.

✅ The begin packet alone (`D0`, action `00`) with a new brightness sets the
brightness during a live session: after a press on the remote's brightness buttons
the curtain went straight back to it, with only a slight glitch, and the stream
went on. A whole new session (end, then begin) showed a short black screen instead.
`fairyctl menu` sends it after every brightness press, which the menu uses as left
and right.

✅ The info request (`AA 00 00 AA`) works during a live session and its reply waits
behind the queued pixel packets: overloading the light for 4 s, the reply time grew
steadily from 0.1 to 3.3 s, and the pixels sent afterwards still showed.
`fairyctl.streaming` uses this to find each connection's pace: it asks once a second
and knows when the reply should come if the light keeps the pace it assumes. It
speeds up while replies come within 150 ms of that and slows down when they are more
than 400 ms late, sending nothing more while a reply is that overdue, so the queue
stays short however slow the connection. Each frame gets the packets the pace allows
before the next frame; a frame that changes more pixels sends those furthest from
what the light shows first and the rest later. Changes of a few degrees of hue
hardly show, so they only fill room left in packets that go out anyway, until they
have waited a few frames.

✅ The light shows each `DA` packet the moment it arrives, so a frame sent as two
packets shows as two quick updates and then a pause. Streaming the Mandelbrot dive at
6 fps with about two packets a frame looked choppy, with updates coming in pairs.
So a frame gets a second packet only for a packet's worth of changes of 20 degrees
or more, and smaller leftovers wait a frame. At 12 fps with smaller zoom steps, it
went out as one packet a frame, evenly spaced (476 of 480 frames shown).

`fairyctl stream` and the web app's Live section use this to play scenes frame by
frame: as many frames as you like, at a pace set by the sender, sending only the
pixels that changed.

## Open questions

- What do the status's music mode bytes and its first byte mean, and why does the timer
  count 14 an hour? Are its scene numbers the same as the preset command's?
- What do presets 2–58 look like, and are they the same on every Hello Fairy model?
- Are there commands for speed, timers or music mode?
