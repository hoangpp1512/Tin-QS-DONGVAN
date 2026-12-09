# -*- coding: utf-8 -*-
"""Doc noi dung Issue, lay link bai bao va ghi vao links.txt."""
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
LINKS = os.path.join(HERE, "links.txt")


def field(body, names):
    for name in names:
        m = re.search(r"^\s*" + name + r"\s*:\s*(.+)$", body, re.I | re.M)
        if m:
            return m.group(1).strip()
    return ""


def main():
    body = os.environ.get("ISSUE_BODY", "")
    url = ""
    m = re.search(r"https?://[^\s<>()\[\]\"']+", body)
    if m:
        url = m.group(0).rstrip(".,;)")

    if not url:
        print("Khong tim thay link trong noi dung.")
        return 1

    title = field(body, ["Tiêu đề", "Tieu de", "Title"])
    group = field(body, ["Nhóm", "Nhom", "Group"]).lower()
    if group not in ("local", "national"):
        group = "auto"

    title = re.sub(r"\s*\|\s*", " ", title).strip()[:180]

    lines = []
    if os.path.exists(LINKS):
        with open(LINKS, encoding="utf-8") as f:
            lines = f.read().splitlines()

    for ln in lines:
        if ln.strip().startswith("#"):
            continue
        if ln.split("|")[0].strip() == url:
            print("Link da co trong danh sach.")
            with open(os.environ.get("GITHUB_OUTPUT", os.devnull), "a", encoding="utf-8") as f:
                f.write("added=0\n")
            return 0

    entry = url
    if title or group != "auto":
        entry += " | " + title + " | " + group
    lines.append(entry)

    with open(LINKS, "w", encoding="utf-8") as f:
        f.write("\n".join(lines).rstrip() + "\n")

    print("Da them:", entry)
    with open(os.environ.get("GITHUB_OUTPUT", os.devnull), "a", encoding="utf-8") as f:
        f.write("added=1\n")
        f.write("url=%s\n" % url)
    return 0


if __name__ == "__main__":
    sys.exit(main())
