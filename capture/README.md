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

| Type | When |
|---|---|
| `stop 30 0` | Parked at 30 m east, 0 m north |
| `done` | Before driving away |
| `drop` | To remove the last stop after a mistake |
| `quit` | At the end of the round |

Three readings is the target. If fewer arrive after three transmission intervals, type `done` anyway. An empty stop is valid.

Files go in `capture/logs/`, which Git ignores because they contain node IDs. Message text and positions are never saved.
