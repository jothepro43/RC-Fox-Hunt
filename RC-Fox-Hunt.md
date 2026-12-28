# RC LoRa fox hunt

**Joseph · Jacob · Mark**  |  Build day on the farm

**Can an RC car find a hidden radio using only signal strength?** One of us hides a Meshtastic transmitter, the *fox*. The RC car then drives itself between stops. At each stop it measures the signal, updates a map and decides where to drive next. Before the reveal, we'll see whether our algorithm can beat a person looking at the same readings.

**One fox, one RC car, one goal: the car finds the fox.** Everything we build (radio logging, the search algorithm and the map) serves that single car. The fox is Mark's Heltec V4, node name Fox. The car is the Traxxas Slash, carrying one receiving radio. The other radios are spares for testing. The car controls its own steering and throttle from the first hunt. One of us holds the remote only as an emergency stop.

### Our radios

| Radio | Hardware | Notes |
|---|---|---|
| Muzi Works Base Duo | Meshtastic base board with dual-band LoRa | [Meshtastic device page](https://meshtastic.org/docs/hardware/devices/muziworks/muzi-base/) |
| faketec v4 | DIY nRF52840 Meshtastic node with a Heltec HT-RA62 (SX1262) LoRa module | Sub-GHz only, so the Base Duo must use the same sub-GHz band |
| Heltec V3 (Mark) | ESP32-S3 board with an SX1262 LoRa radio | Sub-GHz only. [Meshtastic device page](https://meshtastic.org/docs/hardware/devices/heltec-automation/lora32/#v3v31) |
| Heltec V4 (Mark) | ESP32-S3 board with an SX1262 LoRa radio | Sub-GHz only. Node name: Fox. [Meshtastic device page](https://meshtastic.org/docs/hardware/devices/heltec-automation/lora32/#v4) |

**[Open the offline field log](./RC-Fox-Hunt.html)** · Save the HTML beside this brief and open it in a browser. Try **Practice lap**, then **New field round**. Enter stops manually or import a compatible JSON file. **Save JSON** before closing. The field log runs locally and has no live radio connection.

## How it works

```text
    Hidden fox                   RC search car                      Pit table
  ┌─────────────┐    LoRa    ┌──────────────────────┐          ┌────────────────┐
  │ Radio 1     │ ─────────► │ Radio 2 → UNO Q      │ ───────► │ Laptop + map   │
  │ No position │            │ Save readings locally│  Wi-Fi   │ Next stop?     │
  └─────────────┘            └──────────────────────┘  or file └───────┬────────┘
                                      ▲                               │
                                      └─── next stop, car drives itself ┘
```

**LoRa carries the clue.** Radio 2 measures how strongly it heard the fox. The car's position comes from our marked course. We don't need GPS for the first run.

**Wi-Fi carries the results.** We can use the house network for a bench test. Down the slope, try a nearby hotspot with the UNO Q and laptop on the same network. Check that the devices can reach each other. If the link drops, keep recording on the car and transfer the log when it returns. For live decisions without Wi-Fi, walk up to the parked car and enter verified readings manually.

## Start together, then split up

First, put the fox and the car's receiver on the table. Send one test message and confirm we can see the sender, packet ID, hop information and received signal strength (RSSI). Save a sample so everyone can build against the same data.

| Suggested lead | What to build in parallel | First handoff |
| --- | --- | --- |
| Mark · radio and logging | Set up the fox, verify direct packets and test reading Radio 2 from the UNO Q. Record raw packets locally with timestamps and stop numbers. | Three distinct readings from one parked position, plus a sample we should reject. |
| Jacob · search algorithm | Use the sample below to rank stops. Try estimating a location from several strong stops and propose the next place to test. | A guess in meters, a next stop and a short reason. |
| Joseph · car and map | Mount the receiver, UNO Q and power bank on the Slash. Mark the course and plot each stop on the laptop. | One slow test lap and a map that can replay the readings. |

Swap roles freely. Once the equipment works, choose a hider, a safety operator with the emergency stop, and a recorder. Only the hider sees the true location until the guesses are locked.

### Working with Claude and ChatGPT

Share this file and one private project folder or repository. Use one group chat for decisions. Each person gives their assistant this brief and the task from their row. Keep changes in separate folders so nobody overwrites someone else's work.

| Folder | Owner | What goes there |
| --- | --- | --- |
| `capture/` | Mark | Radio interface, packet filtering and log export |
| `model/` | Jacob | Location estimate, next-stop logic and tests |
| `demo/` | Joseph | Map, field controls and replay |

**Paste into each AI session**

> Read RC-Fox-Hunt.md. I'm [name]. Work only in my assigned folder. Use the shared JSON below and keep the other two components working. Build the smallest testable version first. Report what you changed, how to test it and what you need from the others. Ask the team before changing the data format.

The chats are independent. Share decisions and sample files explicitly. A useful update is “Mark · three direct readings saved · sample ready for Jacob · USB power still needs testing.”

## Bench checklist

- [ ] Charge the fox, the car's receiver, the RC battery and a separate power bank for the electronics. Secure the gear clear of the wheels and drivetrain. Keep the receiver antenna upright.
- [ ] Use our own two nodes (Base Duo and faketec v4) on matching region, preset and channel. Disable fox position reports and hide old location pins. Use numbered test messages. If using Meshtastic Range Test, follow the [preset timing guidance](https://meshtastic.org/docs/configuration/module/range-test/) and stop it after the run.
- [ ] Test the connection from **Radio 2 to the UNO Q**. If the node provides USB serial, try a data cable and a powered USB-C host hub with power delivery. Confirm the UNO Q can actually read packets while powered from the field setup. [UNO Q hardware guide](https://docs.arduino.cc/hardware/uno-q/)
- [ ] If that connection takes too long, use a compatible phone or laptop alongside the parked receiver. Only use a view that shows the fox ID, direct path and per-packet RSSI. Skip ambiguous readings.
- [ ] Compare stationary readings with the car electronics off and on. Then disconnect Wi-Fi and verify that a saved stop survives. Until automatic logging works, use the manual field log.

## Run the first hunt

Pick a clear patch well away from livestock, roads and the creek. Keep the car in sight and use slow passes. Mark the southwest corner as **(0, 0)**. The sketch uses meters east and north. Scale it to the ground we have.

```text
 North
  20 m    D ───────────────── C
          │                   │
  10 m    │      E (15,10)    │    A → B → C → D is the first lap.
          │                   │    E is an optional center check.
   0 m    A ───────────────── B
          0 m      15 m      30 m    East →
```

1. **Hide the fox.** The hider privately records its east and north offsets, keeps it stationary and starts the timer. Keep it clear of the driving path.
2. **Send the car to the four corners.** It drives itself and, at each stop, parks facing the same direction. Aim for three distinct direct packets. After three scheduled transmission intervals, record however many arrived and move on. Ignore packets received in motion.
3. **Check the source.** Count each packet ID once. A relay can make us chase the last transmitter. Use only packets from the fox with a verified direct radio path. Reject internet-delivered packets. When reading raw Meshtastic metadata, a positive `hopStart` equal to `hopLimit` is a conservative direct-path check. Range-test messages from our fox arrive as 0/0, which also counts as direct. Leave missing or ambiguous metadata out. [Meshtastic packet fields](https://github.com/meshtastic/protobufs/blob/master/meshtastic/mesh.proto)
4. **Pick two more stops.** Compare the median RSSI at each stop. For example, −75 dBm is stronger than −90 dBm. Try a point toward the center and one to the side of the strongest stop. Stay inside the course. Reflections, slopes and trees can move the apparent peak.
5. **Lock three guesses.** The recorder writes down an independent human guess before seeing the algorithm's answer. Save the algorithm's guess and the strongest measured stop as a simple baseline. All three use the same six stops.
6. **Reveal and measure.** Measure each guess's distance from the fox. Rotate the hider, move the fox and repeat. A second round near the tree line can show how terrain changes the result.

## Shared data

One file per round. This example is **synthetic**. The offsets describe the receiver. Each list holds verified RSSI readings in dBm from one stop. An empty list means no verified packets arrived. Preserve the raw packet log separately so we can check it later.

```json
{
  "version": 1,
  "mode": "practice",
  "stops": [
    {"car": 1, "east_m": 0,  "north_m": 0,  "direct_dbm": [-93, -90, -92]},
    {"car": 1, "east_m": 30, "north_m": 0,  "direct_dbm": [-81, -84, -82]},
    {"car": 1, "east_m": 30, "north_m": 20, "direct_dbm": [-75, -71, -73]},
    {"car": 1, "east_m": 0,  "north_m": 20, "direct_dbm": [-88, -87, -85]}
  ]
}
```

For a real run, set `mode` to `"field"`. Keep `car` at `1` for our single receiver. In the example, C wins the baseline with a median of **−73 dBm**. That makes C a good place to investigate. It doesn't establish the fox's distance or bearing.

**Jacob's first experiment** — Take the three strongest distinct stops and average their coordinates with weights 3, 2 and 1 in descending signal order. This gives a guess of **(25, 13.3) m** in the example. Test it against simply choosing C. If we have fewer than three valid stops, collect more data.

## Scoreboard

Smallest distance to the fox wins each round. For each guess, calculate `error_m = sqrt((guess_east - fox_east)² + (guess_north - fox_north)²)`.

| Round | Terrain | Time | Verified packets | Human guess error | Strongest stop error | Algorithm error |
| --- | --- | --- | --- | --- | --- | --- |
| 1 | Open grass | | | | | |
| 2 | Tree line | | | | | |
| 3 | New hiding spot | | | | | |

**A successful build day** means we get one blind round, a saved log, a plotted guess and a measured error. If we have time, run several rounds and compare median error. The car should complete the round without anyone steering it.

**For X or LinkedIn** — Open with the car rolling out and the question “Can an RC car find a hidden radio?” Cut to the signal map filling in, freeze the guesses, then reveal the fox and show the actual errors. Crop out addresses, coordinates, node IDs and network details. A failed guess near the trees is worth showing if we can explain what we learned.
