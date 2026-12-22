# Pehredar demo video kit

Put Ahmed's face take at `docs/video/recordings/face.mov` (all 10 lines of `shots.json`, one take, a 1-second pause between lines), then run:

```
python3 docs/video/assemble.py
```

It writes `pehredar-demo.mp4` (about 2 minutes, ForgeHacks cap 3:00): his face full frame on FACE lines, the screen clip with his face in a small box on SCREEN lines, captions from the script. Screen clips were recorded from the demo page on Dec 22 against the fictional Sample Bank.
