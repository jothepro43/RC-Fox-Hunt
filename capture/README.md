# Capture: Radio 2 logger

Records the fox's signal strength at each parked stop. It saves the shared team JSON, plus a raw log of the radio details for every packet, including rejected ones and why.

## Try it without a radio

```
python capture/test_logger.py
python capture/logger.py --replay capture/sample-raw.jsonl
```

The replay prints three accepted readings and six skipped packets, then writes `capture/sample-raw.json`. Load that file with **Merge JSON** in `index.html`. The sample is synthetic.

## Use it with Radio 2

Connect the **search car's** radio by USB. Close the Meshtastic web client or any other app using it.

```
pip install -r capture/requirements.txt
python capture/logger.py --port COM10 --fox "!a1b2c3d4"
```

Use the fox's own node ID. On the UNO Q the port will look like `/dev/ttyACM0` or `/dev/ttyUSB0`, and the ID needs single quotes: `'!a1b2c3d4'`.

Wait for "Listening" before you type. The radio stores packets while nothing is connected and hands them over in one burst. The logger ignores that burst, so old pings cannot land in a new stop.

| Type | When |
|---|---|
| `stop 30 0` | Parked at 30 m east, 0 m north |
| `done` | Before driving away |
| `drop` | To remove the last stop after a mistake |
| `quit` | At the end of the round |

Three readings is the target. If fewer arrive after three transmission intervals, type `done` anyway. An empty stop is valid.

**If you see "FOX HEARD, but no usable RSSI":** the fox may be very close. In a bench test the Muzi Base Duo reported an RSSI of 0 with the fox beside it, and normal values once the fox was moved away. The team JSON shows such a stop as empty, so tell whoever is reading the map.

## Phone page on the UNO Q

```
python capture/server.py --fox '!a1b2c3d4'
```

This runs in place of `logger.py`, since only one program can use the radio at a time. Open port 8080 on the board's address from a phone on the same network to log stops, set the search area and see the next stop. There is no login, so use a private network. Rounds are saved in `~/fox-hunt/data` in the shared team format.

## Automatic pings from the fox

Meshtastic's Range Test sender works with this logger. It sends with a hop count of 0, so radios do not relay it. The logger and `stops.js` accept a hop count of 0 only for Range Test packets from the fox. All other packets still need a positive `hopStart` equal to `hopLimit`. The receiver needs the fox's channel key to recognize a ping.

## Files

Files go in `capture/logs/`, which Git ignores because they contain node IDs. Message text and positions are never saved.
