# ffmpeg: what the scripts do, and the traps on the way

Read this before changing a filter graph, or when an encode fails or comes out wrong. Each entry is something that
went wrong once.

## Recording (capture.py, take.py)

```
ffmpeg -f avfoundation -capture_cursor 0 -framerate 60 -pixel_format nv12 -i "N:none" \
       -vf crop=W:H:X:Y -c:v h264_videotoolbox -b:v 40M -pix_fmt yuv420p screen.mp4
```

- **The screen's index is not stable.** avfoundation numbers cameras first, then screens, and the numbers move when a
  display or a phone is connected. Never write `N` down: `capture.py find` looks for the console on every screen.
- **The crop is in pixels, the window is in points.** On a high-density display there are two pixels to a point, and the
  window's content starts below its title bar. `find` matches the console's own picture against the screen instead of
  doing that arithmetic, and writes even numbers (the encoder refuses odd ones).
- **Stop it with `q` on its standard input**, not a signal: killed, the file has no index and will not open.
  `Take` does this even when the take script fails, because a recorder left running keeps filming the screen.
- **Hardware encoder, fixed high rate.** `libx264` could not keep sixty frames a second of a 3.4k window while the
  console was drawing; `h264_videotoolbox` at 40M can, and the take stays clean enough to be scaled and encoded twice
  more. `capture.py test` counts the frames actually written.
- **The picture runs behind the marks.** The recorder is started a second before the take's clock, and its first frame
  comes some tenths of a second after it is started, so a step shows about 0.6 s after its mark. That offset is one
  number per machine; measure it (`take.py lag`) rather than trusting 0.6.
- **Permission.** The program that runs ffmpeg needs Screen Recording permission, asked for on the first run; without
  it the recording is black or the recorder exits at once.
- `-capture_cursor 0` keeps the pointer out; nothing keeps a notification out. Record only the window and switch
  notifications off.

## Cutting a take (assemble.py, `stretches`)

Each segment of a cut is its own input, so that each can have its own speed:

```
-ss A -t (B-A) -i screen.mp4      (per segment)
[k:v]setpts=(PTS-STARTPTS)/SPEED,scale=...,pad=...,setsar=1,fps=60,format=yuv420p,settb=1/60[sk]
[a][b]concat=n=2:v=1:a=0,settb=1/60[j]                      where the take runs on
[a][b]xfade=transition=fade:duration=F:offset=START[j]      where it skips ahead
```

- **`settb=1/60` after every step that feeds `xfade`.** `xfade` needs both inputs on the same time base and frame rate
  and fails with "First input link main timebase ... do not match" otherwise; `concat` resets the time base, so it is
  set again after it.
- **`fps=60` before `settb`**, so that a sped-up stretch is resampled to real frames rather than carrying timestamps
  a sixtieth of a sixtieth apart.
- **`xfade`'s offset is where the second input starts in the first's time**, which is the segment's start in the cut
  (the fade already taken off), not the first input's length.
- **`-ss` before `-i`** seeks by decoding from the keyframe before, which is frame-exact when re-encoding, and fast.
  After `-i` it would decode the whole take for every segment.
- **Scale with `flags=lanczos` and pad to the frame** in the same chain. The fitted size is computed from the take's
  own size, to even numbers; the padding takes the console's background colour so the bars do not show.
- Parts are encoded at CRF 12 and the whole at CRF 18: two generations, the first nearly lossless.

## Overlays (captions, title)

```
-loop 1 -framerate 60 -t LENGTH -i caption.png
[k:v]format=rgba,fade=t=in:st=A:d=0.35:alpha=1,fade=t=out:st=B-0.35:d=0.35:alpha=1[o]
[base][o]overlay=0:0:enable='between(t,A,B)'[v]
```

- **No `drawtext` here**: this ffmpeg is built without it (no freetype). All text is drawn by Pillow into PNGs, which
  also sets type properly. Contact sheets are labelled the same way.
- **`alpha=1` on both fades**, or the fade goes to black instead of to transparent.
- **`-t` on every looped image**, or the graph never ends.
- A held first frame under a title is `tpad=start_duration=H:start_mode=clone`.

## The whole

Parts are chained with `xfade`, each offset being the part's start in final time (the sum of the lengths before it
less one crossfade each). Every part is first brought to one size, rate, pixel format and time base, so that a clip
made elsewhere joins in. `-movflags +faststart` so that it plays while it loads.

## Frames from a script (map_card.py)

Raw RGB frames are piped into `ffmpeg -f rawvideo -pix_fmt rgb24 -s WxH -r 60 -i -`. Draw what does not change once,
draw only the moving band per frame, and draw that band at twice its size and reduce it: Pillow's lines and circles
are not smoothed otherwise. Six hundred frames take about a minute.

## Sound (mix.py)

- **`amix=normalize=0`.** By default `amix` divides by the number of inputs, and with eighty of them the mix is
  inaudible; its level also drifts as inputs end. Levels are set per layer in dB instead.
- **Cut to length by samples.** After that many `amix` inputs a time-based `atrim` ended the mix where the first bed
  did. The mix is re-stamped (`asetpts=N/SR/TB`), padded and trimmed by sample count: `apad=whole_len=N,atrim=end_sample=N`.
- **`adelay=MS:all=1`**: without `all=1` only the first channel is delayed.
- **Ducking is a volume expression, not a compressor.** Sidechain compression pumped on consonants and let the music
  back up inside short pauses. One expression on the music bus, the largest of a ramp per line (down over 0.3 s before
  the line, up over 0.6 s after), with `eval=frame`, is exact and silent. Forty lines make a long expression; it works.
- **A splice is two trims and `acrossfade=d=0.3:c1=qsin:c2=qsin`** (equal power), each trim reaching 0.15 s past the
  splice point so that the fade is centred on it.
- **Two-pass `loudnorm`, kept linear.** One pass measures; a gain brings the mix to target; `alimiter` (limit -2 dBFS,
  `level=false`) holds the few peaks that gain would push over; a second measurement feeds `loudnorm` with
  `measured_*` values and `linear=true`. Without the limiter, peaks force `loudnorm` into its dynamic mode, which rides
  the level audibly. The script prints which mode it ended in.
- **`aresample=48000` after `loudnorm`**: it outputs 192 kHz.
- The picture is copied (`-c:v copy`), so a re-mix takes seconds and never touches the image.

## Reading results

- Length: `ffprobe -v error -show_entries format=duration -of csv=p=0 FILE`.
- One frame: `ffmpeg -ss T -i FILE -frames:v 1 OUT.png` (`sheet.py` does many).
- Loudness over time: `ebur128=metadata=1,ametadata=mode=print:key=lavfi.r128.M:file=-` (`listen.py`).
- From a shell, pass times as separate words: an unquoted variable holding several times is not split by zsh. The
  scripts call ffmpeg with argument lists for that reason.
