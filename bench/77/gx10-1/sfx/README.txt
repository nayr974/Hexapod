Task 77 Part A -- the tool cue, before and after. Both 16 kHz mono, all five
variants of the bank in order, separated by 0.35 s of silence, rendered at
family volume 1.0 (no output Gain applied -- the robot plays these through
shell/audio.py's 0.75).

  tool-0.8.1-synth.wav   body 0.8.1: synthesised tick bursts, matched to the
                         old app's ENVELOPE. 0.392 / 0.445 / 0.522 / 0.541 /
                         0.447 s, peak 0.2500 full scale.
  tool-ported.wav        body 0.8.2: the old app's own recording, ported.
                         Five 3.5" floppy-drive seeks (freesound.org, CC0;
                         RRRobot robot/src/rrrobot/audio/filler_sounds.py
                         :143-145), 0.380 / 0.640 / 0.380 / 0.360 / 0.360 s,
                         peak 0.2500 (the recording's own 0.25098 normalised
                         to TOOL_PEAK).

The samples are RRRobot's _TOOL_SAMPLES_B64 decoded byte for byte; the blob
itself is not copied under bench/ -- it lives in
body/src/body/shell/sfx_tool_pcm.py, which is what the wheel ships.
