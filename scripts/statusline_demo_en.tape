# Records docs/statusline.en.gif for the README.
# Run from the repo root: vhs scripts/statusline_demo_en.tape
# Then refresh the website's reduced-motion still from the last frame:
#   ffmpeg -y -i docs/statusline.en.gif -update 1 /tmp/statusline.en.png && cwebp -lossless -z 9 /tmp/statusline.en.png -o docs/statusline.en.webp
Output docs/statusline.en.gif

Set Shell bash
Set FontSize 27
Set Width 1950
Set Height 165
Set Padding 15
Set TypingSpeed 60ms

Env TT_LANG en

Type "python3 scripts/make_statusline_demo.py"
Sleep 500ms
Enter
Sleep 3s
