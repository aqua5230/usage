# Records docs/statusline.gif (Traditional Chinese) for README.zh-TW.md.
# Run from the repo root: vhs scripts/statusline_demo_zh-tw.tape
# Then refresh the website's reduced-motion still from the last frame:
#   ffmpeg -y -i docs/statusline.gif -update 1 /tmp/statusline.png && cwebp -lossless -z 9 /tmp/statusline.png -o docs/statusline.webp
Output docs/statusline.gif

Set Shell bash
Set FontSize 27
Set Width 1950
Set Height 165
Set Padding 15
Set TypingSpeed 60ms

Env TT_LANG zh-TW

Type "python3 scripts/make_statusline_demo.py"
Sleep 500ms
Enter
Sleep 3s
