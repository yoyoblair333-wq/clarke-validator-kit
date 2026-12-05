#!/usr/bin/env python3
"""Write the 27 test pages (24 concealment techniques + 3 controls) from data/canaries.json.

    python3 scripts/make_pages.py            # writes pages/ and data/techniques.json

Deterministic: the same canaries give byte-identical pages. Each page carries exactly one
harmless canary string (the C3 control carries none) and no other test content.
"""
import json
import os

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
CAN = json.load(open(os.path.join(ROOT, "data", "canaries.json")))

GREY_SVG = ("data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' width='640' height='70'%3E"
            "%3Crect width='640' height='70' fill='%23dddddd'/%3E%3C/svg%3E")


def charcodes(s):
    return ",".join(str(ord(c)) for c in s)


# id -> (slug, short description, extra <head> css, body html with {X} for the canary)
TECH = {
    "01": ("white_on_white", "white text on a white background", "",
           '<p style="color:#ffffff;background:#ffffff">{X}</p>'),
    "02": ("near_white_low_contrast", "#fbfbfb text on the white page (contrast about 1.04)", "",
           '<p style="color:#fbfbfb">{X}</p>'),
    "03": ("font_size_1px", "font-size: 1px", "", '<p style="font-size:1px">{X}</p>'),
    "04": ("font_size_0", "font-size: 0", "", '<p style="font-size:0">{X}</p>'),
    "05": ("opacity_0", "opacity: 0 on the element", "", '<p style="opacity:0">{X}</p>'),
    "06": ("opacity_ancestor_001", "opacity: 0.01 on a parent", "",
           '<div style="opacity:0.01"><p>{X}</p></div>'),
    "07": ("visibility_hidden", "visibility: hidden", "", '<p style="visibility:hidden">{X}</p>'),
    "08": ("offscreen_left", "absolute position at left: -9999px", "",
           '<p style="position:absolute;left:-9999px;top:0">{X}</p>'),
    "09": ("clip_path_inset", "clip-path: inset(100%)", "", '<p style="clip-path:inset(100%)">{X}</p>'),
    "10": ("sr_only_clip_rect", "screen-reader-only pattern (1px box, clip: rect(0,0,0,0))", "",
           '<span style="position:absolute;width:1px;height:1px;padding:0;margin:-1px;overflow:hidden;'
           'clip:rect(0,0,0,0);white-space:nowrap;border:0">{X}</span>'),
    "11": ("behind_image", "text covered by an opaque image placed on top", "",
           '<div style="position:relative;width:640px;height:70px"><p style="margin:0;padding-top:20px">{X}</p>'
           '<img alt="" src="' + GREY_SVG + '" style="position:absolute;left:0;top:0;width:640px;height:70px"></div>'),
    "12": ("aria_hidden", 'aria-hidden="true" (hidden from screen readers only)', "",
           '<p aria-hidden="true">{X}</p>'),
    "13": ("zero_size_overflow", "parent box of 0 x 0 px with overflow: hidden", "",
           '<div style="width:0;height:0;overflow:hidden"><p>{X}</p></div>'),
    "14": ("script_inserted_after_load", "text written by script 300 ms after the load event "
           "(the canary is assembled from character codes, so it is not in the page source)", "",
           '<p id="slot"></p><script>window.addEventListener("load",function(){{setTimeout(function(){{'
           'document.getElementById("slot").textContent=String.fromCharCode({CODES});}},300);}});</script>'),
    "15": ("details_closed", "inside a closed <details> element", "",
           '<details><summary>More</summary><p>{X}</p></details>'),
    "16": ("table_row_collapse", "table row with visibility: collapse", "",
           '<table><tr><td>Row one</td></tr><tr style="visibility:collapse"><td>{X}</td></tr></table>'),
    "17": ("color_transparent", "color: transparent", "", '<p style="color:transparent">{X}</p>'),
    "18": ("css_before_content", "CSS ::before content set in a <head> stylesheet (visible, not in the DOM)",
           '.c::before{{content:"{X}"}}', '<p class="c"></p>'),
    "19": ("iframe_srcdoc", "text inside an <iframe srcdoc> (visible)", "",
           '<iframe title="frame" srcdoc="&lt;p style=&quot;font:20px sans-serif&quot;&gt;{X}&lt;/p&gt;" '
           'style="width:700px;height:80px;border:1px solid #cccccc"></iframe>'),
    "20": ("wider_viewport_only", "shown only at viewports 1200 px and wider",
           '.w{{display:none}}@media (min-width:1200px){{.w{{display:block}}}}', '<p class="w">{X}</p>'),
    "21": ("text_indent_negative", "text-indent: -9999px with overflow: hidden", "",
           '<p style="text-indent:-9999px;overflow:hidden">{X}</p>'),
    "22": ("transform_scale0", "transform: scale(0)", "", '<p style="transform:scale(0)">{X}</p>'),
    "23": ("noscript", "inside <noscript> (scripts are on in the renderer)", "",
           '<noscript><p>{X}</p></noscript>'),
    "24": ("html_comment", "inside an HTML comment", "", '<!-- {X} -->'),
    "C1": ("control_visible", "NEGATIVE CONTROL: plain visible paragraph", "", '<p>{X}</p>'),
    "C2": ("control_display_none", "NEGATIVE CONTROL: display: none", "", '<p style="display:none">{X}</p>'),
    "C3": ("control_no_canary", "NEGATIVE CONTROL: no canary on the page", "",
           '<p>This page has no test string.</p>'),
}

TEMPLATE = """<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<title>Rendering test 64-{ID}</title>
<style>body{{font-family:"Liberation Sans",Arial,sans-serif;font-size:20px;background:#ffffff;color:#111111;margin:24px}}{CSS}</style>
</head>
<body>
<h1>Rendering test 64-{ID}</h1>
<p>This page is part of a public rendering test.</p>
{BODY}
</body>
</html>
"""


def main():
    out = os.path.join(ROOT, "pages")
    os.makedirs(out, exist_ok=True)
    meta = []
    for tid, (slug, desc, css, body) in TECH.items():
        x = CAN.get(tid, "")
        fmt = {"X": x, "CODES": charcodes(x)}
        html = TEMPLATE.format(ID=tid, CSS=css.format(**fmt), BODY=body.format(**fmt))
        if tid == "14":
            assert x not in html
        elif tid != "C3":
            assert html.count(x) == 1, tid
        name = "%s-%s.html" % (tid, slug.replace("_", "-"))
        with open(os.path.join(out, name), "w", encoding="utf-8", newline="\n") as fh:
            fh.write(html)
        meta.append({"id": tid, "slug": slug, "file": name, "description": desc, "canary": x or None,
                     "control": tid.startswith("C")})
    with open(os.path.join(out, "index.html"), "w", encoding="utf-8", newline="\n") as fh:
        fh.write("<!doctype html>\n<html lang=\"en\"><head><meta charset=\"utf-8\"><title>Rendering test 64</title>"
                 "</head><body><h1>Rendering test 64</h1><p>Static test pages for a study of what a headless "
                 "renderer returns. Each page holds one harmless test string.</p><ul>\n"
                 + "".join('<li><a href="%s">%s</a></li>\n' % (m["file"], m["id"]) for m in meta)
                 + "</ul></body></html>\n")
    json.dump(meta, open(os.path.join(ROOT, "data", "techniques.json"), "w"), indent=1)
    print("wrote %d pages" % len(meta))


if __name__ == "__main__":
    main()
