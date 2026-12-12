"""Build one offline HTML from the pinned public corpus and public definitions."""
import argparse
import json

from .protocol import DATA, HERE, EXCLUDED, data_file, read, verify_release


def render():
    verify_release()
    corpus = {"world": json.loads(data_file("public/public.json")),
              "fields": json.loads(data_file("schema/field_schema.json"))["fields"],
              "excluded": sorted(EXCLUDED), "catalog": read(HERE / "cue_catalog.json")}
    # Escape HTML-significant characters even in non-executable script elements.
    data = json.dumps(corpus, ensure_ascii=False, separators=(",", ":"))
    data = data.replace("<", r"\u003c").replace(">", r"\u003e").replace("&", r"\u0026")
    layout = (HERE / "browser_template.html").read_text(encoding="utf-8")
    js = (HERE / "browser.js").read_text(encoding="utf-8")
    return layout.replace("/*APP*/", js).replace("/*CORPUS*/", data).encode()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true", help="fail on an out-of-date HTML file")
    args = parser.parse_args()
    html = HERE / "Sol500.html"
    blob = render()
    if args.check:
        if html.read_bytes() != blob:
            raise SystemExit("Sol500.html differs from its source files")
    else:
        html.write_bytes(blob)
    print(f"{html.name}: {len(blob):,} bytes")
