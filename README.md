# pymonta

> Python Montage

Toolset for declarative video montage built on top of ffmpeg.

__Pymonta is experimental software, public API is a subject to change.__

# Dependencies

- ffmpeg (specific version to be specified)

## Features

- Keyword search in transcription with timestamps
- Clip based structuring 
- Integration with Pillow

### Optional features

```bash
pip install pymonta[speech]
```

- Speech recognition with whisper
- Automatic subtitles (srt) generation

# Roadmanp

## Work in progress

- Tests for code

## Planned changes

- Render optimisation 
- Reduce ffmpeg invocation 

# How to use

1. Install latest release file in your environment.
2. Use `pymonta help` for onboarding information
3. Use simple `python video_script.py` to render videos.