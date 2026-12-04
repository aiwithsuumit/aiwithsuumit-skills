# AI with Suumit · Documentary skill for Claude

Paste a script and Claude makes a **history-documentary video** that changes style line by line:
Maps · Evidence board · Vintage · Vox-style · Slam · Card · Diagram · Timeline · Counter.

Example: `examples/dubai/` ("How a Pearl Village Became Dubai").

## Install

**Claude desktop app (recommended: renders on your own computer)**
1. Download this skill and unzip it. You get a folder called `aiwithsuumit-documentary`.
2. Put that folder in your skills folder:
   - Mac: `~/.claude/skills/` (in Finder press Cmd+Shift+G and type `~/.claude/skills`)
   - Windows: `C:\Users\<you>\.claude\skills\`
3. Open the Claude desktop app → **Code** tab → choose a folder for your videos.

**claude.ai in the browser**
1. Settings → Capabilities: switch on **Code execution and file creation**.
2. Skills → **Upload skill** and pick `aiwithsuumit-documentary.zip`.
3. Long videos render slowly in the browser. Ask for the draft version (720p) or use the desktop app.

## Use
Copy this prompt and put your script under it:

```
Use the AI with Suumit Documentary skill to turn this script into a documentary video.
Show me the shot plan table first.

<paste your script here>
```

Claude shows a table (which line gets which style). Reply **OK**, and it builds the video.
Optional: record your own voice (or make an AI voice) reading the script, give Claude the MP3,
and the scenes will follow your voice.

## Good to know
- Free and open source (MIT licence): use it for your own videos, including on monetised channels.
- Maps use public-domain Natural Earth data; fonts are open-licence (see `fonts/`).
- Use real public-domain photos where you can, and label drawings or AI images as illustrations.
  Never show fake "historical photos" of real people.

Made by **AI with Suumit**.
